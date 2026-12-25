"""Opt-in AI-assisted lookup behind `csearch ask` (owner-approved scope change, LOG 2026-12-24 "R90b").

csearch's own search returns up to 100 candidates; Claude Haiku picks five, Claude Sonnet puts them in order. The
prompts are the research pipeline F2's (experiments/2026-11-research/pick.py, finalists.py). Alongside, a lean Claude
Code agent (Sonnet, read-only Read/Grep/Glob) searches the repository itself; the two five-lists are merged by vote
(research T, LOG 2026-12-25: 254/279 within five on spent unseen sets, vs 240 without the agent). This module is
outside `core/`, which stays free of generative calls (I2). It calls the `claude` CLI (the user's Claude Code login)
and reads no API keys. All CLI processes start before the local search, so their start-up overlaps it.
"""

from __future__ import annotations

import json
import logging
import math
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

from csearch.core.config import RepoConfig
from csearch.core.engine import chunk_result, query_repository
from csearch.core.index.embedder import Embedder
from csearch.core.index.lexical import words
from csearch.core.index.store import IndexStore
from csearch.core.schema import QueryResult, ResultItem

logger = logging.getLogger(__name__)

PICK_MODEL = "claude-haiku-5-5@low"
ORDER_MODEL = "claude-sonnet-5-5@low"
CANDIDATES = 100
SEARCH_DEPTH = 150
PICK_LINES = 10
ORDER_LINES = 150
MAX_QUERY = 6000  # characters; long pasted messages are cut
MAX_CODE_CHARS = 120_000  # whole pick prompt; line limits alone do not bound minified code
MAX_ORDER_CHARS = 8000  # per candidate in the ordering prompt
TIMEOUT_S = 120
SYSTEM = "You are a precise assistant for code search. Follow the requested output format exactly."
AGENT_MODEL = "claude-sonnet-5-5"
AGENT_WAIT_S = 30  # from the agent's start; the slowest of 279 measured runs took 22 s
AGENT_SYSTEM = ("You are a code search agent in a read-only copy of a repository. Use the Grep, Glob and Read tools to "
                "find code. Follow the requested output format exactly.")
AGENT_PROMPT = """Here is a question about this codebase:
<question>
{query}
</question>
Find the function(s) or method(s) whose code answers it (the code that implements or explains what it asks about). \
Reply with up to 5 locations as `path:line` (path relative to the repository root, line = where the function starts), \
best first, one per line, and nothing else."""
LOCATION = re.compile(r"([\w./\[\]()@+-]+\.[A-Za-z]+):(\d+)")

PICK_PROMPT = """A developer searched the "{repo}" codebase with this request:
<request>
{query}
</request>
Below are {n} candidate code chunks. Pick the 5 that best answer the request (the code that actually implements \
what it is about, or would have to change for it), best first. First, in at most three short sentences, reason \
about which behaviour the request is really about and where it would be fixed or implemented. Then, on the last \
line, output JSON: {{"best": [<id>, <id>, <id>, <id>, <id>]}}

{body}"""
ORDER_PROMPT = """A developer asked this question about the "{repo}" codebase:
<question>
{query}
</question>
A search narrowed it down to these {n} functions. Read their code and decide which one actually answers the question: \
the code that implements or explains what it asks about, not code that merely calls it or looks similar. \
Output only JSON ranking all {n}, best first: {{"best": [<id>, ...]}}

{body}"""


class AskError(RuntimeError):
    """The AI step failed; callers fall back to plain search results."""


class ClaudeProcess:
    """One `claude -p` call whose process starts before its prompt is known."""

    def __init__(self, model: str, runner: Callable[..., subprocess.Popen] = subprocess.Popen) -> None:
        exe = shutil.which("claude")
        if exe is None:
            raise AskError("`claude` (Claude Code CLI) is not on PATH")
        name, _, effort = model.partition("@")
        self.cost = None
        self._proc = runner(
            # stream-json input: the process waits for its prompt as long as needed (plain stdin times out)
            [exe, "-p", "--model", name, *(["--effort", effort] if effort else []), "--tools", "",
             "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json",
             "--verbose", "--system-prompt", SYSTEM, "--setting-sources", "", "--strict-mcp-config",
             "--disable-slash-commands"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def ask(self, prompt: str) -> str:
        timer = threading.Timer(TIMEOUT_S, self._proc.kill)
        timer.start()
        try:
            message = {"type": "user", "message": {"role": "user", "content": prompt}}
            self._proc.stdin.write(json.dumps(message) + "\n")
            self._proc.stdin.close()
            result = None
            for line in self._proc.stdout:
                if line.strip() and (event := json.loads(line)).get("type") == "result":
                    result = event
                    break
        except (OSError, ValueError) as exc:
            raise AskError(f"claude call failed: {exc}") from exc
        finally:
            timer.cancel()
        if result is None:
            raise AskError(f"claude gave no result (exit {self._proc.poll()}): {self._proc.stderr.read()[-200:]}")
        if result.get("is_error"):
            raise AskError(f"claude failed: {str(result.get('result'))[:200]}")
        self.cost = result.get("total_cost_usd")
        return str(result.get("result", ""))

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()


class AgentProcess:
    """Claude Code searching the repository on its own, read-only; it runs while csearch searches, picks and orders."""

    def __init__(self, repo_root: Path, query: str, runner: Callable[..., subprocess.Popen] = subprocess.Popen) -> None:
        exe = shutil.which("claude")
        if exe is None:
            raise AskError("`claude` (Claude Code CLI) is not on PATH")
        self._t0 = time.monotonic()
        self._proc = runner(
            [exe, "-p", "--model", AGENT_MODEL, "--tools", "Read,Grep,Glob", "--output-format", "json",
             "--no-session-persistence", "--system-prompt", AGENT_SYSTEM, "--setting-sources", "",
             "--strict-mcp-config", "--disable-slash-commands", "--", AGENT_PROMPT.format(query=_query_text(query))],
            cwd=repo_root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def locations(self) -> list[tuple[str, int]]:
        """The cited `path:line`s, best first; waits at most until AGENT_WAIT_S after the start."""
        try:
            out, _ = self._proc.communicate(timeout=max(0.0, AGENT_WAIT_S - (time.monotonic() - self._t0)))
            data = json.loads(out)
        except subprocess.TimeoutExpired as exc:
            raise AskError(f"the search agent took over {AGENT_WAIT_S} s") from exc
        except (OSError, ValueError) as exc:
            raise AskError(f"search agent failed: {exc}") from exc
        logger.info("csearch ask: agent %.1f s, $%s", time.monotonic() - self._t0, data.get("total_cost_usd"))
        if self._proc.returncode or data.get("is_error"):
            raise AskError(f"search agent failed: {str(data.get('result'))[:200]}")
        return [(f, int(line)) for f, line in LOCATION.findall(str(data.get("result", "")))][:5]

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.kill()
            self._proc.wait()


def vote(*lists: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Units in more lists first, then by best position; ties keep the earlier list's order. Top five."""
    score: dict[tuple[str, str], tuple[int, int]] = {}
    for ranked in lists:
        for pos, unit in enumerate(ranked):
            votes, best = score.get(unit, (0, 99))
            score[unit] = (votes + 1, min(best, pos))
    return sorted(score, key=lambda u: (-score[u][0], score[u][1]))[:5]


def _agent_items(config: RepoConfig, locations: list[tuple[str, int]]) -> list[ResultItem]:
    """Each cited line -> the innermost non-module chunk containing it (a class only if nothing smaller), deduplicated;
    lines outside every chunk are dropped."""
    items: dict[tuple[str, str], ResultItem] = {}
    root = str(config.repo_root.resolve()) + "/"
    with IndexStore(config.db_path) as store:
        paths = store.list_file_paths()
        for cited, line in locations:
            cited = cited.removeprefix(root).removeprefix("./")
            path = cited if cited in paths else next((p for p in paths if p.endswith("/" + cited)), None)
            inside = [c.chunk for c in store.list_chunks(path) if c.chunk.kind != "module"
                      and c.chunk.start_line <= line <= c.chunk.end_line] if path else []
            if inside:
                chunk = min(inside, key=lambda c: (c.kind == "class", c.end_line - c.start_line))
                if (chunk.file_path, chunk.name) not in items:
                    item = chunk_result(config, chunk, rank=len(items) + 1, score=0.0, matched_via=["ai_agent"])
                    items[(chunk.file_path, chunk.name)] = item.model_copy(
                        update={"explanation": "Found by a Claude Code search agent that read the repository."})
    return list(items.values())


def _with_agent(agent: AgentProcess | None, config: RepoConfig, found: QueryResult, ours: list[ResultItem],
                limit: int) -> QueryResult:
    """Our five merged by vote with the agent's (the agent's list first); our five alone if the agent fails."""
    theirs: list[ResultItem] = []
    if agent is not None:
        try:
            theirs = _agent_items(config, agent.locations())
        except AskError as exc:
            logger.warning("csearch ask: %s; using csearch's own picks", exc)
        finally:
            agent.close()
    if not theirs:
        return found.model_copy(update={"results": ours[:limit]})
    key = lambda r: (r.file_path, r.symbol)  # noqa: E731
    by_unit = {key(r): r for r in theirs} | {key(r): r for r in ours}
    both = {key(r) for r in theirs} & {key(r) for r in ours}
    results = []
    for rank, unit in enumerate(vote([key(r) for r in theirs], [key(r) for r in ours])[:limit], start=1):
        tags = ["ai_agent"] if unit in both else []
        results.append(by_unit[unit].model_copy(update={
            "rank": rank, "matched_via": [*tags, *by_unit[unit].matched_via],
            "explanation": ("Also found by a Claude Code search agent. " if unit in both else "")
            + by_unit[unit].explanation}))
    return found.model_copy(update={"results": results, "no_confident_match": False})


def parse_best(text: str, n: int) -> list[int]:
    """The last {"best": [...]} in a reply: min(5, n) distinct ids in range."""
    found = re.findall(r'\{\s*"best"\s*:\s*\[[^\]]*\]\s*\}', text)
    if not found:
        raise AskError("no ranking JSON in the reply")
    best = json.loads(found[-1])["best"]
    if (not isinstance(best, list) or len(best) != min(5, n) or len(set(map(str, best))) != len(best)
            or any(type(i) is not int or not 0 <= i < n for i in best)):
        raise AskError(f"bad ids in the reply: {best}")
    return best


def excerpt(text: str, lines: int, weight: dict[str, float], name: str) -> str:
    """First line, signature and the best query-matching lines (with neighbours), in source order."""
    rows = text.splitlines()
    if len(rows) <= lines:
        return text
    short = re.escape(name.rsplit(".", 1)[-1])
    defines = re.compile(rf"(?<![\w$]){short}\s*[(:=<{{]|\bclass\s+{short}\b") if short else None
    sig = next((i for i, row in enumerate(rows) if defines and defines.search(row)), 1)
    keep = {0, sig} if lines > 1 else {0}
    score = [sum(weight.get(t, 0.0) for t in sorted(set(words(row)))) for row in rows]
    for i in sorted(range(1, len(rows)), key=lambda i: (-score[i], i)):
        if len(keep) >= lines or score[i] <= 0:
            break
        keep.update(j for j in (i, i - 1, i + 1)[:lines - len(keep)] if 0 <= j < len(rows))
    for i in range(len(rows)):  # unused budget goes to the top lines
        if len(keep) >= lines:
            break
        keep.add(i)
    out, prev = [], -1
    for i in sorted(keep):
        if i != prev + 1:
            out.append("    ...")
        out.append(rows[i])
        prev = i
    return "\n".join(out + (["    ..."] if prev < len(rows) - 1 else []))


def _weights(config: RepoConfig, query: str) -> dict[str, float]:
    """Query word -> idf over the whole index (as the research pick): words common in the repo mark few lines."""
    with IndexStore(config.db_path) as store:
        n, df = store.count_chunks(), store.document_frequencies(sorted(set(words(query, drop_stopwords=True))))
    return {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}


def _code(config: RepoConfig, item: ResultItem) -> str:
    try:
        rows = (config.repo_root / Path(item.file_path)).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return item.snippet
    return "\n".join(rows[item.start_line - 1:item.end_line])


def _query_text(query: str) -> str:
    return query if len(query) <= MAX_QUERY else query[:MAX_QUERY] + "\n[...]"


def ask_repository(
    config: RepoConfig,
    embedder: Embedder,
    query: str,
    *,
    limit: int = 5,
    start: Callable[[str], ClaudeProcess] = ClaudeProcess,
    agent: Callable[[Path, str], AgentProcess] | None = AgentProcess,
) -> QueryResult:
    """Search, let Claude pick and order the best five, and merge them by vote with a Claude Code agent's five. Any AI
    failure falls back to the rest (plain search results if everything fails)."""
    if not 1 <= limit <= 5:
        raise ValueError("ask returns 1 to 5 results")
    searcher = None
    if agent is not None:
        try:
            searcher = agent(config.repo_root, query)
        except AskError as exc:
            logger.warning("csearch ask: %s; no search agent", exc)
    try:
        return _ask(config, embedder, query, limit, start, searcher)
    finally:
        if searcher is not None:
            searcher.close()


def _ask(config: RepoConfig, embedder: Embedder, query: str, limit: int, start: Callable[[str], ClaudeProcess],
         searcher: AgentProcess | None) -> QueryResult:
    calls: list[ClaudeProcess] = []
    try:
        calls = [start(PICK_MODEL), start(ORDER_MODEL)]
    except AskError as exc:
        logger.warning("csearch ask: %s; showing plain search results", exc)
    t0 = time.monotonic()
    # Searched deeper than CANDIDATES: module chunks and further pieces of a split symbol are dropped below.
    found = query_repository(config, embedder, query, limit=SEARCH_DEPTH)
    pool: dict[tuple[str, str], ResultItem] = {}  # one candidate per symbol, no module chunks (as in research F2)
    for item in found.results:
        if item.kind != "module":
            pool.setdefault((item.file_path, item.symbol), item)
    pool = list(pool.values())[:CANDIDATES]
    if not calls or len(pool) <= 1:
        return _with_agent(searcher, config, found, found.results[:5], limit)
    try:
        t1 = time.monotonic()
        texts = [_code(config, item) for item in pool]
        weight, budget = _weights(config, query), min(6000, MAX_CODE_CHARS // len(pool))
        body = "\n\n".join(f"### id={i} {item.file_path}:{item.start_line} {item.symbol}\n"
                           + excerpt(text, PICK_LINES, weight, item.symbol)[:budget]
                           for i, (item, text) in enumerate(zip(pool, texts, strict=True)))
        repo = config.repo_root.name
        picked = parse_best(calls[0].ask(PICK_PROMPT.format(repo=repo, query=_query_text(query), n=len(pool),
                                                              body=body)), len(pool))
        t2 = time.monotonic()
        body = "\n\n".join(f"### id={i} {pool[j].file_path}:{pool[j].start_line} {pool[j].symbol}\n"
                           + "\n".join(texts[j].splitlines()[:ORDER_LINES])[:MAX_ORDER_CHARS]
                           for i, j in enumerate(picked))
        order = parse_best(calls[1].ask(ORDER_PROMPT.format(repo=repo, query=_query_text(query), n=len(picked),
                                                              body=body)), len(picked))
        logger.info("csearch ask: search %.1f s, pick %.1f s, order %.1f s, $%s + $%s", t1 - t0, t2 - t1,
                    time.monotonic() - t2, calls[0].cost, calls[1].cost)
    except AskError as exc:
        logger.warning("csearch ask: %s; showing plain search results", exc)
        return _with_agent(searcher, config, found, found.results[:5], limit)
    finally:
        for call in calls:
            call.close()
    results = [pool[picked[i]].model_copy(update={
        "rank": rank, "matched_via": ["ai_pick", *pool[picked[i]].matched_via],
        "explanation": "Chosen by Claude from csearch's top candidates. " + pool[picked[i]].explanation,
    }) for rank, i in enumerate(order, start=1)]
    return _with_agent(searcher, config, found, results, limit).model_copy(update={"no_confident_match": False})
