# Cached evidence and resource arithmetic

Generated 2026-11-28 from existing scored runs using Python standard-library reads only. No retrieval, model inference, training, new queries, or benchmark changes.

## Holdout outcome partition

| Outcome | Requests | Share of 303 |
|---|---:|---:|
| No acceptable target in the initial 100 | 28 | 9.24% |
| Target in 100 but absent from the five finalists | 58 | 19.14% |
| Target in five but Sonnet does not rank it first | 18 | 5.94% |
| Sonnet ranks an acceptable target first | 199 | 65.68% |

- Initial 100 coverage: 275/303 = 90.7591%.
- Five-candidate coverage: 217/303 = 71.6172%.
- Shortlist survival conditional on initial coverage: 217/275 = 78.9091%.
- Final-reader success conditional on shortlist coverage: 199/217 = 91.7051%.
- End-to-end top-1: 199/303 = 65.6766%.
- Upstream share of the final failures: 86/104 = 82.6923%.
- Maximum remaining gain from reordering the same five: 5.9406 percentage points.
- At least 90% top-1 on 303 requires 273 successes: 273/275 = 99.2727% success among currently covered questions.

The saved `rank` is over the same initial 100 after `apply_pick` reorders it; `rank is None` means no labeled target in that pool. This follows `run.py:evaluate`, `apply_pick`, and `score_query`. Finalist membership and pool coverage invariance were asserted before generating this table. These are any-acceptable-target metrics, not all-target recall.

## Matched agent sample

The 60 IDs are selected by the existing `agent.py:sample` SHA1 rule, reproduced without importing the runner. Agent scoring follows its existing file-suffix and line-containment rule.

| Result | Count | Share of 60 |
|---|---:|---:|
| Answer in five finalists | 40 | 66.67% |
| Sonnet finalist top-1 | 37 | 61.67% |
| Sonnet agent top-1 | 47 | 78.33% |

## Illustrative vector payloads

Assume 100,000 current-snapshot functions. Decimal MB and GB. Payload only; no model weights, code, postings, IDs, centroids, scales, runtime buffers or object overhead. No quality preservation is assumed.

| Representation | Calculation in bytes | Payload |
|---|---|---:|
| 384-dimensional FP32 | 100000 × 384 × 4 | 153.6 MB |
| 384-dimensional FP16 | 100000 × 384 × 2 | 76.8 MB |
| 384-dimensional INT8 | 100000 × 384 × 1 | 38.4 MB |
| 128 token vectors per function, 128 dimensions, FP16 | 100000 × 128 × 128 × 2 | 3,276.8 MB |
| 128 token vectors at 20 bytes each | 100000 × 128 × 20 | 256.0 MB |
| 128 token vectors at 36 bytes each | 100000 × 128 × 36 | 460.8 MB |

The 20/36-byte token encodings are the representation in ColBERTv2 section 3.3, not a measured code-search index here. Raw weight payload examples: 47M parameters at FP16 = 94 MB; 0.6B at FP16 = 1,200 MB; 7B at four bits = 3,500 MB, before quantization metadata and inference memory.

## Input checksums

SHA256 values bind this analysis to the cached results:

- `experiments/2026-11-research/.work/bench/holdout.jsonl`: `aa8722b6c2455f2cbb08ea6c5554d5aacdb718f8d2409a17beb43d7243e2e8b3`
- `experiments/2026-11-research/.work/runs/model=granite-r2-small_hyde=haiku_fuse=rrf_w=1_prior=1_qx=haiku_pick=gh-100x10-think.hold.json`: `69c54231403ab00c03dffe8a59f3c0a75d119b3c2bfd83dafb5ec8f865cf0003`
- `experiments/2026-11-research/.work/runs/model=granite-r2-small_hyde=haiku_fuse=rrf_w=1_prior=1_qx=haiku_pick=fin5nt-sonnet-gh100t.hold.json`: `755aa5e16a7ee108d83e4f4e2a45783feef5ac4bdd691893cd280e225da8f743`
- `experiments/2026-11-research/.work/cache/agent.sonnet.json`: `853948aedf00f71bda5802df15deb34d8ac60f91e49ce7613060a726b67f304c`

## Reproduce the outcome partition

Run from the repository root. This reads the existing scored results; it does not invoke the evaluator or any model.

```python
import json
from pathlib import Path

runs = Path("experiments/2026-11-research/.work/runs")
prefix = "model=granite-r2-small_hyde=haiku_fuse=rrf_w=1_prior=1_qx=haiku_pick="
a = json.loads((runs / (prefix + "gh-100x10-think.hold.json")).read_text())
b = json.loads((runs / (prefix + "fin5nt-sonnet-gh100t.hold.json")).read_text())
by_id = {r["id"]: r for r in b}
assert len(a) == len(b) == len(by_id) == 303
assert {r["id"] for r in a} == set(by_id)
assert all(set(r["top"]) == set(by_id[r["id"]]["top"]) for r in a)
assert all((r["rank"] is None) == (by_id[r["id"]]["rank"] is None) for r in a)
pool = sum(r["rank"] is not None for r in a)
shortlist = sum(r["rank"] is not None and r["rank"] <= 5 for r in a)
correct = sum(r["rank"] == 1 for r in b)
print(len(a) - pool, pool - shortlist, shortlist - correct, correct)
# 28 58 18 199
```
