"""Offline re-ranking with a local LLM re-ranker (Qwen3-Reranker) over a local ranking's top K. No API calls.

  uv run python experiments/2026-12-lookup/rerank.py <split> [model=Qwen/Qwen3-Reranker-0.6B] [k=50] [base=L3]
      [render=focus: query-matching lines instead of the beginning, same text caps]
Writes .work/runs/<spec>.<split>.json in run.py's per-query format (so pool.py can judge its top-1s) and prints
strict acc@1/acc@5 and seconds per search. Candidate text = the unit's indexed text (path :: name, docstring, code),
first 60 lines / 3,000 characters.
"""

from __future__ import annotations

import json
import hashlib
import sys
import time
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "2026-11-research"))
from lib import CACHE, WORK, queries  # noqa: E402
from pick import excerpt, focus_weights, save  # noqa: E402
from run import Repo, candidate_fingerprint, parse, rank, score_query  # noqa: E402

BASES = {"L3": "model=granite-r2-small fuse=rrf w=1 prior=1",
         "A1": "model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku"}
INSTRUCT = ("Given a developer's question about a codebase, judge whether this code is where the answer is: "
            "the function that implements or explains what the question asks about.")
PREFIX = ("<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct "
          "provided. Note that the answer can only be \"yes\" or \"no\".<|im_end|>\n<|im_start|>user\n")
SUFFIX = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
MAX_LENGTH = 1536


class Reranker:
    def __init__(self, name: str):
        self.dev = "mps" if torch.backends.mps.is_available() else "cpu"
        self.tok = AutoTokenizer.from_pretrained(name, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(name, torch_dtype=torch.float16).to(self.dev).eval()
        self.yes, self.no = self.tok.convert_tokens_to_ids("yes"), self.tok.convert_tokens_to_ids("no")
        self.revision = self.model.config._commit_hash

    def inputs(self, query: str, docs: list[str]):
        # Reserve the answer suffix before truncating: otherwise we score a continuation of code.
        prefix = self.tok.encode(PREFIX, add_special_tokens=False)
        suffix = self.tok.encode(SUFFIX, add_special_tokens=False)
        texts = [f"<Instruct>: {INSTRUCT}\n<Query>: {query}\n<Document>: {d}" for d in docs]
        enc = self.tok(texts, padding=False, truncation=True, add_special_tokens=False,
                       return_attention_mask=False, max_length=MAX_LENGTH - len(prefix) - len(suffix))
        enc["input_ids"] = [prefix + ids + suffix for ids in enc["input_ids"]]
        return self.tok.pad(enc, padding=True, return_tensors="pt").to(self.dev)

    @torch.no_grad()
    def scores(self, query: str, docs: list[str], batch: int = 8) -> list[float]:
        out = []
        for i in range(0, len(docs), batch):
            enc = self.inputs(query, docs[i:i + batch])
            # No generation follows: retain neither KV cache nor unused all-position vocabulary logits.
            logits = self.model(**enc, logits_to_keep=1, use_cache=False).logits[:, -1, [self.no, self.yes]].float()
            out += torch.softmax(logits, dim=-1)[:, 1].tolist()
        return out


def doc_of(text: str, weight: dict[str, float] | None = None, name: str = "") -> str:
    return excerpt(text, 60, weight, name)[:3000]


def main() -> None:
    split = sys.argv[1]
    args = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)
    name, k, base = args.get("model", "Qwen/Qwen3-Reranker-0.6B"), int(args.get("k", 50)), args.get("base", "L3")
    render = args.get("render", "head")
    if render not in {"head", "focus"}:
        raise ValueError("render must be head or focus")
    qs = sorted(queries(split), key=lambda q: (q["repo"], q["id"]))
    if not qs or k <= 0:
        raise ValueError("need a nonempty split and positive k")
    spec = f"rerank model={name.split('/')[-1]} k={k} base={base} version=2"
    if render != "head":
        spec += f" render={render}"
    path = CACHE / f"{spec.replace(' ', '_')}.{split}.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    rr, rows, walls = Reranker(name), [], []
    code_hash = hashlib.sha256(Path(__file__).read_bytes() + Path(excerpt.__code__.co_filename).read_bytes()).hexdigest()
    repo, current_repo = None, None
    for q in qs:
        if q["repo"] != current_repo:
            repo = None  # Release the preceding repo before loading another; avoid retaining all indexes.
            repo, current_repo = Repo(q["repo"]), q["repo"]
        u = repo.u
        ranked = rank(repo, q, parse(BASES[base]), k=k)
        fingerprint = [name, rr.revision, code_hash, BASES[base], candidate_fingerprint(u, q, ranked)]
        if cache.get(q["id"], {}).get("fingerprint") != fingerprint:
            t0 = time.perf_counter()
            weight = focus_weights(repo, q["query"], u.key[u.rows(q["commit"])]) if render == "focus" else None
            s = rr.scores(q["query"], [doc_of(u.texts[u.key[r]], weight, u.name[r]) for r in ranked])
            wall = time.perf_counter() - t0
            assert len(s) == len(ranked) and all(0.0 <= x <= 1.0 for x in s)
            cache[q["id"]] = {"fingerprint": fingerprint, "scores": s, "wall_s": wall}
            save(path, cache)
        s = cache[q["id"]]["scores"]
        walls.append(cache[q["id"]]["wall_s"])
        assert len(s) == len(ranked) and all(0.0 <= x <= 1.0 for x in s)
        order = [r for _, r in sorted(zip(s, ranked), key=lambda p: -p[0])]  # stable on ties
        rows.append({**score_query(u, q, order), "wall_s": walls[-1]})
        print(f"{len(rows)}/{len(qs)} {q['id']} {walls[-1]:.1f}s", flush=True)
    (WORK / "runs" / f"{spec.replace(' ', '_')}.{split}.json").write_text(json.dumps(rows))
    n = len(rows)
    walls.sort()
    print(f"== {spec}\n   n={n} acc@1 {sum(r['rank'] == 1 for r in rows) / n:.2f} "
          f"acc@5 {sum(r['rank'] is not None and r['rank'] <= 5 for r in rows) / n:.2f} "
          f"median {walls[n // 2]:.1f}s p90 {walls[int(n * .9)]:.1f}s per search (re-rank only)")


if __name__ == "__main__":
    main()
