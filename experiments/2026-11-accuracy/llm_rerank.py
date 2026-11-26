"""Ceiling test: an LLM picks the best 5 of the first-stage top N. Saved in the rerank cache format
(CACHE/rr.llm-<model>.json, picked ids get scores N..N-4, the rest 0), so evaluate.py can use rr=llm-<model> rrb=0.01.

  uv run python experiments/2026-11-accuracy/llm_rerank.py <model> <N> <suite set> '<first-stage spec>' [cache-name]
Failed calls are never cached. A matching request fingerprint is required when resuming.
"""

from __future__ import annotations

import json
import hashlib
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from common import CACHE, suites
from evaluate import parse
from first_stage import Repo, stage1

PROMPT = """A developer searched the "{repo}" codebase with: "{query}"
Below are {n} candidate code chunks. Pick the 5 that best answer the question (the code that actually implements \
what they asked), best first. Output only JSON: {{"best": [<id>, <id>, <id>, <id>, <id>]}}

{body}"""


def prompt_for(repo: str, query: str, cands: list[tuple[int, dict]]) -> str:
    body = "\n\n".join(f"### id={i} {c['file']}:{c['start']} {c['name']}\n{c.get('doc', '')[:300]}\n"
                       + "\n".join(c["text"].splitlines()[:40]) for i, c in cands)
    return PROMPT.format(repo=repo, query=query, n=len(cands), body=body)


def pick(prompt: str, ids: list[int], model: str) -> dict:
    start = time.monotonic()
    out = subprocess.run(["claude", "-p", "--model", model, "--tools", "", "--no-session-persistence",
                          "--setting-sources", "user", "--output-format", "json", prompt],
                         capture_output=True, text=True, timeout=600)
    if out.returncode:
        raise RuntimeError(f"Claude exited {out.returncode}; no result cached: "
                           f"{(out.stderr or out.stdout)[-300:]}")
    try:
        envelope = json.loads(out.stdout)
        if envelope.get("is_error"):
            raise ValueError("Claude returned is_error")
        m = re.search(r"\{.*\}", envelope.get("result", ""), re.S)
        best = json.loads(m.group(0))["best"] if m else None
        if (not isinstance(best, list) or len(best) != min(5, len(ids))
                or any(type(i) is not int or i not in ids for i in best)
                or len(set(best)) != len(best)):
            raise ValueError("expected distinct candidate IDs, best first")
    except (ValueError, KeyError, TypeError):
        raise RuntimeError("Invalid Claude ranking; no result cached") from None
    return {"best": best, "wall_seconds": time.monotonic() - start,
            "cost_usd": envelope.get("total_cost_usd"), "usage": envelope.get("usage")}


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    temporary.replace(path)


def main():
    model, n, sets, spec = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    name = sys.argv[5] if len(sys.argv) > 5 else f"llm-{model}"
    path = CACHE / f"rr.{name}.json"
    meta_path = CACHE / f"rr.{name}.meta.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    cfg = parse(spec)
    jobs = []
    for suite in suites(*sets.split(",")):
        repo = Repo(suite.repo_path)
        qvecs = [np.load(CACHE / f"{suite.name}.{m}.q.npy") for m in cfg["model"].split("+")]
        for qi, q in enumerate(suite.queries):
            qv = [v[qi] for v in qvecs]
            hits = stage1(repo, q.query, qv if len(qv) > 1 else qv[0], cfg)[:n]
            cands = [(i, repo.chunks[i]) for i, _ in hits]
            prompt = prompt_for(repo.name, q.query, cands)
            fingerprint = hashlib.sha256((model + "\n" + spec + "\n" + prompt).encode()).hexdigest()
            if q.id in cache and meta.get(q.id, {}).get("fingerprint") == fingerprint:
                continue
            jobs.append((q.id, prompt, [i for i, _ in cands], fingerprint))
    failure = None
    with ThreadPoolExecutor(4) as pool:
        futures = {pool.submit(pick, j[1], j[2], model): j for j in jobs}
        for future in as_completed(futures):
            if future.cancelled():
                continue
            qid, _prompt, ids, fingerprint = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                failure = failure or exc
                for pending in futures:
                    pending.cancel()
                continue  # Preserve successful in-flight calls before reporting the failure.
            scores = {str(i): 0.0 for i in ids}
            for rank, i in enumerate(result.pop("best")):
                scores[str(i)] = float(n - rank)
            cache[qid] = scores
            meta[qid] = {"fingerprint": fingerprint, "spec": spec, "model": model, "n": n, **result}
            save(path, cache)
            save(meta_path, meta)
            print(f"{name}: saved {qid}", flush=True)
    if failure is not None:
        raise failure
    print(f"{name}: ranked {len(jobs)} queries", flush=True)


if __name__ == "__main__":
    main()
