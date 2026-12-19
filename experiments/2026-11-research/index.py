"""Per-repo union of every benchmark snapshot: one row per chunk occurrence. Rows share text keys, so a function
unchanged across snapshots is embedded, described and tokenized once. No torch here.

  Units.load(repo)  (built and cached on first use: .work/cache/<repo>.units.pkl)
"""

from __future__ import annotations

import hashlib
import json
import math
import pickle
import sys
from collections import Counter

import numpy as np
from lib import CACHE, DESC, HERE, TRAIN, chunk_db, lookup_all, path_prior, queries, slug, snapshot

sys.path.insert(0, str(HERE.parent / "2026-11-accuracy"))
from first_stage import toks  # noqa: E402  (camelCase/snake_case splitting + light stemming, as before)


def doc_text(path: str, c: dict) -> str:
    doc = f"{c['doc']}\n" if c.get("doc") and c["doc"] not in c["text"] else ""
    return f"{path} :: {c['name']}\n{doc}{c['text']}"


class Units:
    VERSION = 1

    @classmethod
    def load(cls, repo: str) -> "Units":
        path = CACHE / f"{slug(repo)}.units.pkl"
        commits = sorted({q["commit"] for q in queries() + queries(file=TRAIN) + queries("hold") + queries("hold2") + queries("hold3") + lookup_all() if q["repo"] == repo})
        if path.exists():
            u = pickle.loads(path.read_bytes())
            if u.version == cls.VERSION and u.commits == commits:
                return u
        u = cls(repo, commits)
        path.write_bytes(pickle.dumps(u, protocol=5))
        return u

    def __init__(self, repo: str, commits: list[str]):
        self.repo, self.commits, self.version = repo, commits, self.VERSION
        db = chunk_db(repo)
        self.entries: dict[tuple[str, str], tuple[int, int]] = {}
        files, starts, ends, kinds, names, keys = [], [], [], [], [], []
        key_of: dict[str, int] = {}
        self.texts: list[str] = []
        blob_cache: dict[tuple[str, str], list[dict]] = {}
        for commit in commits:
            for path, sha, lang in snapshot(repo, commit):
                if (path, sha) in self.entries:
                    continue
                if (sha, lang) not in blob_cache:
                    row = db.execute("SELECT chunks FROM blobs WHERE sha=? AND lang=?", (sha, lang)).fetchone()
                    blob_cache[(sha, lang)] = json.loads(row[0]) if row else []
                lo = len(files)
                for c in blob_cache[(sha, lang)]:
                    t = doc_text(path, c)
                    if t not in key_of:
                        key_of[t] = len(self.texts)
                        self.texts.append(t)
                    files.append(path)
                    starts.append(c["start"])
                    ends.append(c["end"])
                    kinds.append(c["kind"])
                    names.append(c["name"])
                    keys.append(key_of[t])
                self.entries[(path, sha)] = (lo, len(files))
        self.file, self.kind, self.name = files, kinds, names
        self.start, self.end = np.array(starts, np.int32), np.array(ends, np.int32)
        self.key = np.array(keys, np.int32)
        self.prior = np.array([path_prior(f) for f in files], np.float32)
        self.impl = np.array([p == 1.0 and k != "module" for p, k in zip(self.prior, kinds)], bool)
        impl_keys = np.zeros(len(self.texts), bool)
        impl_keys[self.key[self.impl]] = True
        self.impl_keys = impl_keys  # which unique texts get a vector / a description
        self.name_of_key = [""] * len(self.texts)
        for k, n in zip(keys, names):
            self.name_of_key[k] = n

    def rows(self, commit: str) -> np.ndarray:
        spans = [self.entries[(p, s)] for p, s, _ in snapshot(self.repo, commit)]
        return np.concatenate([np.arange(lo, hi, dtype=np.int32) for lo, hi in spans]) if spans else np.zeros(0, np.int32)

    def descriptions(self) -> list[str]:
        """Index-time descriptions per unique text ('' where none), from .work/desc/<repo>.json keyed by text."""
        path = DESC / f"{slug(self.repo)}.json"
        have = json.loads(path.read_text()) if path.exists() else {}
        return [have.get(desc_key(t), "") for t in self.texts]


def desc_key(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:20]


class BM25:
    """Shared term counts, scored with statistics from only the queried snapshot."""

    def __init__(self, docs: list[str], k1: float = 1.2, b: float = 0.75):
        tfs = [Counter(toks(d)) for d in docs]
        lens = np.array([sum(c.values()) for c in tfs], np.float32)
        post: dict[str, tuple[list[int], list[int]]] = {}
        for i, c in enumerate(tfs):
            for t, f in c.items():
                ids, fs = post.setdefault(t, ([], []))
                ids.append(i)
                fs.append(f)
        n = len(docs)
        self.n, self.post = n, {}
        self.lens, self.k1, self.b = lens, k1, b
        for t, (ids, fs) in post.items():
            self.post[t] = (np.array(ids, np.int32), np.array(fs, np.float32))

    def scores(self, query_tokens: list[str], keys: np.ndarray | None = None) -> np.ndarray:
        s = np.zeros(self.n, np.float32)
        keys = np.arange(self.n) if keys is None else np.unique(keys)
        if not len(keys):
            return s
        active = np.zeros(self.n, bool)
        active[keys] = True
        avg = float(self.lens[keys].mean()) or 1.0
        for t in sorted(set(query_tokens)):  # fixed float32 summation order; set order varies per process
            if t in self.post:
                ids, f = self.post[t]
                keep = active[ids]
                ids, f = ids[keep], f[keep]
                idf = math.log(1 + (len(keys) - len(ids) + 0.5) / (len(ids) + 0.5))
                s[ids] += idf * f * (self.k1 + 1) / (
                    f + self.k1 * (1 - self.b + self.b * self.lens[ids] / avg)
                )
        return s

    @staticmethod
    def load(units: Units, with_desc: bool = False) -> "BM25":
        path = CACHE / f"{slug(units.repo)}.bm25{'-desc' if with_desc else ''}.pkl"
        descriptions = units.descriptions() if with_desc else []
        signature = (2, units.commits, len(units.texts), desc_key(json.dumps(descriptions)))
        if path.exists():
            bm, sig = pickle.loads(path.read_bytes())
            if sig == signature:
                return bm
        docs = units.texts
        if with_desc:
            docs = [f"{d}\n{t}" if d else t for t, d in zip(units.texts, descriptions)]
        bm = BM25(docs)
        path.write_bytes(pickle.dumps((bm, signature), protocol=5))
        return bm
