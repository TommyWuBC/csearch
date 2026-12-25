"""Warm embedding throughput and vector parity in fresh processes on cached Granite.

On macOS, run each case under /usr/bin/time -l to capture peak process footprint.
Use a directory containing the reference csearch package on PYTHONPATH for the baseline.
HF_HUB_OFFLINE=1 .venv/bin/python experiments/2026-12-lookup/padding_cost.py dense
"""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from csearch.core.index.embedder import LocalEmbedder


def inputs(case):
    texts = []
    for i in range(96):
        field = f"field_{i}"
        body = "".join(f"    values[{j}] = '{field}'\n" for j in range(3 + i % 12))
        texts.append(f"settings.py :: load_{i}\ndef load_{i}(values):\n{body}    return values\n")
    if case == "dense":
        texts[0] = "\ue000" * 550
    return texts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=("ordinary", "dense"))
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    model = LocalEmbedder()
    texts = inputs(args.case)
    model.embed_texts(["warmup"])
    start = perf_counter()
    vectors = model.embed_texts(texts)
    elapsed = perf_counter() - start
    if np.shape(vectors) != (len(texts), model.dims) or not np.isfinite(vectors).all():
        raise ValueError("invalid embeddings")
    if args.save:
        np.save(args.save, vectors)
    print(json.dumps(dict(case=args.case, seconds=elapsed, chunks_per_second=len(texts) / elapsed)))
