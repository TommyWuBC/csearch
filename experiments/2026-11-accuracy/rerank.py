"""Score first-stage candidates with a reranker; caches CACHE/rr.<name>.json = {query id: {chunk index: score}}.

  uv run python experiments/2026-11-accuracy/rerank.py <reranker> <N> <suite sets> '<first-stage spec>' ...
"""

from __future__ import annotations

import json
import sys
import time

import numpy as np
import torch
from common import CACHE, suites
from evaluate import parse
from first_stage import Repo, stage1

INSTRUCT = "Given a developer's question about a codebase, judge whether this code is what the question is looking for"
RERANKERS = {
    "qwen3-rr-0.6b": "Qwen/Qwen3-Reranker-0.6B",
    "qwen3-rr-4b": "Qwen/Qwen3-Reranker-4B",
    "gte-rr": "Alibaba-NLP/gte-reranker-modernbert-base",
    "bge-rr": "BAAI/bge-reranker-v2-m3",
}
MAX_LEN = 1024


def doc_text(c: dict) -> str:
    return f"File: {c['file']}\nSymbol: {c['name']}\n{c['text'][:6000]}"


def qwen_scorer(hf: str):
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(hf, padding_side="left")
    dtype = torch.float32 if "0.6B" in hf else torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(hf, torch_dtype=dtype).to("mps").eval()
    yes, no = tok.convert_tokens_to_ids("yes"), tok.convert_tokens_to_ids("no")
    pre = tok.encode('<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the '
                     'Instruct provided. Note that the answer can only be "yes" or "no".<|im_end|>\n<|im_start|>user\n',
                     add_special_tokens=False)
    suf = tok.encode("<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", add_special_tokens=False)

    @torch.no_grad()
    def score(query: str, docs: list[str]) -> list[float]:
        out = []
        for i in range(0, len(docs), 4):
            texts = [f"<Instruct>: {INSTRUCT}\n<Query>: {query}\n<Document>: {d}" for d in docs[i : i + 4]]
            enc = tok(texts, truncation=True, max_length=MAX_LEN - len(pre) - len(suf), add_special_tokens=False)
            enc = {"input_ids": [pre + ids + suf for ids in enc["input_ids"]]}
            batch = tok.pad(enc, padding=True, return_tensors="pt").to("mps")
            logits = model(**batch).logits[:, -1, :].float()
            out += (logits[:, yes] - logits[:, no]).tolist()
        return out

    return score


def cross_encoder_scorer(hf: str):
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(hf, device="mps", max_length=MAX_LEN)
    return lambda query, docs: [float(s) for s in model.predict([(query, d) for d in docs], batch_size=8)]


name, n, sets, *specs = sys.argv[1:]
path = CACHE / f"rr.{name}.json"
cache = json.loads(path.read_text()) if path.exists() else {}
scorer = None
t0, pairs = time.time(), 0
for suite in suites(*sets.split(",")):
    repo = Repo(suite.repo_path)
    for spec in specs:
        cfg = parse(spec)
        qvecs = np.load(CACHE / f"{suite.name}.{cfg['model']}.q.npy") if cfg["fuse"] != "bm25" else None
        for qi, q in enumerate(suite.queries):
            hits = stage1(repo, q.query, None if qvecs is None else qvecs[qi], cfg)[: int(n)]
            have = cache.setdefault(q.id, {})
            todo = [i for i, _ in hits if str(i) not in have]
            if not todo:
                continue
            if scorer is None:
                hf = RERANKERS[name]
                scorer = qwen_scorer(hf) if name.startswith("qwen3") else cross_encoder_scorer(hf)
            for i, s in zip(todo, scorer(q.query, [doc_text(repo.chunks[i]) for i in todo])):
                have[str(i)] = s
            pairs += len(todo)
        path.write_text(json.dumps(cache))
print(f"{name}: scored {pairs} new pairs in {time.time() - t0:.0f}s", flush=True)
