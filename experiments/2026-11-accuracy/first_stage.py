"""First-stage retrieval (dense, BM25, fusion, path priors) in pure numpy, shared by evaluate.py and rerank.py."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

import numpy as np
from common import CACHE, WORD, chunks

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])")
STOP = frozenset("a an and are as at be by can do does for from has have how i if in is it its of on or our so that "
                 "the their them then there this to us was we what when where which who why will with code "
                 "function functions logic handle handles handled happen happens get gets make makes".split())


def stem(t: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def toks(text: str, drop_stop: bool = False) -> list[str]:
    out = []
    for w in WORD.findall(text):
        parts = [p for p in re.split(r"[_$]+", _CAMEL.sub("_", w)) if p]
        for p in [w, *parts] if len(parts) > 1 else parts:
            p = p.lower()
            if not (drop_stop and p in STOP):
                out.append(stem(p))
    return out


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.2, b: float = 0.75):
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=np.float32)
        self.avg = float(self.len.mean()) if docs else 1.0
        df = Counter(t for d in self.tf for t in d)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b
        self.post: dict[str, list[int]] = {}
        for i, d in enumerate(self.tf):
            for t in d:
                self.post.setdefault(t, []).append(i)

    def scores(self, q: list[str]) -> np.ndarray:
        s = np.zeros(len(self.tf), dtype=np.float32)
        for t in set(q):
            for i in self.post.get(t, ()):
                f = self.tf[i][t]
                s[i] += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return s


TEST = re.compile(r"(?:^|/)(?:tests?|__tests__|spec|testing|e2e|cypress|playwright)(?:/|$)|(?:^|/)test_[^/]*\.py$|"
                  r"[^/]*_test\.py$|\.(?:test|spec)\.[jt]sx?$|(?:^|/)conftest\.py$")
OTHER = re.compile(r"(?:^|/)(?:_?examples?|docs?|docs?_src|compat|_compat|legacy|benchmarks?|scripts)(?:/|$)")
GENERATED = re.compile(r"(?:^|/)(?:generated|__generated__)(?:/|$)|\.generated\.[jt]sx?$")


def path_prior(file: str) -> float:
    if TEST.search(file) or OTHER.search(file) or GENERATED.search(file):
        return 0.3
    if file.endswith(".d.ts") or Path(file).name in ("__init__.py", "index.ts", "index.js"):
        return 0.6
    return 1.0


class Repo:
    """Per-repo cached state: chunks, BM25, priors, dense matrices per (model, template)."""

    def __init__(self, path: Path):
        self.name = path.name
        self.chunks = chunks(path)
        self.bm25 = BM25([toks(f"{c['file']} {c['name']} {c.get('doc', '')} {c['text']}") for c in self.chunks])
        self.prior = np.array([path_prior(c["file"]) for c in self.chunks], dtype=np.float32)
        self._dense: dict[str, np.ndarray] = {}

    def bm25_sum(self) -> BM25:
        """Keyword index that also covers the index-time descriptions (CACHE/<repo>.summaries.json)."""
        if not hasattr(self, "_bm25_sum"):
            summ = json.loads((CACHE / f"{self.name}.summaries.json").read_text())
            self._bm25_sum = BM25([toks(f"{c['file']} {c['name']} {summ.get(str(i), '')} {c.get('doc', '')} {c['text']}")
                                   for i, c in enumerate(self.chunks)])
        return self._bm25_sum

    def win_parents(self) -> np.ndarray:
        if not hasattr(self, "_win"):
            self._win = np.array(json.loads((CACHE / f"{self.name}.win.json").read_text()), dtype=np.int64)
        return self._win

    def dense(self, model: str, template: str) -> np.ndarray:
        key = f"{model}.{template}"
        if key not in self._dense:
            self._dense[key] = np.load(CACHE / f"{self.name}.{key}.npy")
        return self._dense[key]


def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = float(x.min()), float(x.max())
    return (x - lo) / (hi - lo) if hi > lo else np.ones_like(x)


def stage1(repo: Repo, qtext: str, qvec: np.ndarray | None, cfg: dict, k: int = 50) -> list[tuple[int, float]]:
    """Return [(chunk index, score)] best first. cfg keys: fuse ('dense'|'bm25'|'rrf'|'blend'), w (lexical weight),
    prior (bool), sat (per-file saturation decay, 0=off), kind filter."""
    n = len(repo.chunks)
    dense = np.zeros(n, np.float32)
    if qvec is not None:  # model "a+b" averages the cosine scores of both models (qvec is then a list)
        models = cfg["model"].split("+")
        for model, qv in zip(models, qvec if len(models) > 1 else [qvec]):
            one = repo.dense(model, cfg["tpl"]) @ qv
            if cfg.get("win"):  # a long chunk scores as its best 20-line slice, if that is higher
                np.maximum.at(one, repo.win_parents(), repo.dense(model, "win") @ qv)
            if cfg.get("sum"):  # mix in the description-augmented vector
                one = np.maximum(one, repo.dense(model, "sum") @ qv)
            if cfg.get("alt"):  # alt=<template>: a chunk scores as the better of its two vectors
                one = np.maximum(one, repo.dense(model, cfg["alt"]) @ qv)
            dense += one / len(models)
        if cfg.get("skiplow"):  # simulate not embedding down-weighted files (tests/examples/generated) at all
            dense = np.where(repo.prior < 1.0, -1.0, dense)
    lex = (repo.bm25_sum() if cfg.get("lexsum") else repo.bm25).scores(toks(qtext, drop_stop=True))
    fuse, w = cfg.get("fuse", "dense"), cfg.get("w", 0.5)
    if fuse == "dense":
        score = dense.copy()
    elif fuse == "bm25":
        score = lex.copy()
    elif fuse == "rrf":
        score = np.zeros(n, np.float32)
        for vec, weight in ((dense, 1.0), (lex, w)):
            top = np.argsort(-vec)[:100]
            score[top] += weight / (60 + np.arange(1, len(top) + 1))
    else:  # blend normalized scores over the union of each leg's top 100
        cand = np.union1d(np.argsort(-dense)[:100], np.argsort(-lex)[:100])
        score = np.full(n, -1.0, np.float32)
        score[cand] = (1 - w) * _minmax(dense[cand]) + w * _minmax(lex[cand])
    if cfg.get("prior"):
        score = np.where(score > 0, score * repo.prior, score / np.maximum(repo.prior, 1e-6))
    if cfg.get("nomodule"):
        score = np.where([c["kind"] == "module" for c in repo.chunks], score - 10, score)
    order = np.argsort(-score)
    sat = cfg.get("sat", 0.0)
    if not sat:
        return [(int(i), float(score[i])) for i in order[:k]]
    picked, per_file = [], Counter()
    for i in order[: k * 4]:  # greedy per-file decay, as in Semble
        f = repo.chunks[i]["file"]
        picked.append((int(i), float(score[i]) * (sat ** per_file[f])))
        per_file[f] += 1
    picked.sort(key=lambda p: -p[1])
    return picked[:k]
