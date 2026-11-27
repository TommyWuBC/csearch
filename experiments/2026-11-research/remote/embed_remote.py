"""Remote (GPU) embedding of an export made by export_texts.py; output matches embed.py's .npz format.

  python embed_remote.py <model> <export dir> <out dir> [maxlen=512] [batch=64]
Models are pinned; the nomic-bert ones run their reviewed modeling code (trust_remote_code).
"""

from __future__ import annotations

import gzip
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

CR_Q = "Represent this query for searching relevant code: "
QWEN_Q = "Instruct: Given a question about a codebase, retrieve the code that implements it\nQuery: "
MODELS = {  # name: (hf id, revision, query prefix, remote code)
    "swerank-small": ("Salesforce/SweRankEmbed-Small", "745d2a06103a66d3cfa600aa52fc0d3523010daa", CR_Q, True),
    "coderank": ("nomic-ai/CodeRankEmbed", "3c4b60807d71f79b43f3c4363786d9493691f8b1", CR_Q, True),
    "qwen3-0.6b": ("Qwen/Qwen3-Embedding-0.6B", None, QWEN_Q, False),
    "granite-r2-small": ("ibm-granite/granite-embedding-small-english-r2", None, "", False),
}


def main() -> None:
    name, src, dst = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    args = dict(a.split("=", 1) for a in sys.argv[4:] if "=" in a)
    hf, rev, qp, remote = MODELS[name]
    m = SentenceTransformer(hf, revision=rev, trust_remote_code=remote, device="cuda",
                            model_kwargs={"torch_dtype": torch.float16})
    m.max_seq_length = int(args.get("maxlen", 512))
    bs = int(args.get("batch", 64))
    dst.mkdir(parents=True, exist_ok=True)

    def enc(texts):
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        v = m.encode([texts[i] for i in order], batch_size=bs, normalize_embeddings=True, convert_to_numpy=True)
        out = np.zeros_like(v)
        out[order] = v
        return out.astype(np.float16)

    qs = [json.loads(line) for line in (src / "queries.jsonl").read_text().splitlines()]
    np.savez(dst / f"q.{name}.npz", ids=np.array([q["id"] for q in qs]), v=enc([qp + q["query"] for q in qs]))
    for hyde in sorted({h for q in qs for h in q["hyde"]}):
        sel = [q for q in qs if hyde in q["hyde"]]
        np.savez(dst / f"q.{name}.hyde-{hyde}.npz", ids=np.array([q["id"] for q in sel]),
                 v=enc([q["hyde"][hyde] for q in sel]))
    for f in sorted((src / "texts").glob("*.jsonl.gz")):
        repo = f.name[: -len(".jsonl.gz")]
        out = dst / f"{repo}.{name}.code.npz"
        if out.exists():
            continue
        t0 = time.time()
        rows = [json.loads(line) for line in gzip.open(f, "rt")]
        np.savez(out, keys=np.array([r["h"] for r in rows]), v=enc([r["t"] for r in rows]))
        print(f"{repo} {name}: {len(rows)} texts in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
