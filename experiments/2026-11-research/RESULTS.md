# How far does cheap code search go? Results (2026-11-27)

**Question:** given a real change request (a bug report, a feature request, or a commit message), how often can a
cheap search tool point to the function that has to change, compared with a coding agent (Claude Code, Sonnet)?
How much does each step cost?

## Benchmark

- **702 real change requests:**
  - 220 SWE-bench Verified issues (Python).
  - 174 SWE-PolyBench issues (JS/TS).
  - 308 human commit messages from 8 repos, committed Aug–Nov 2026, after the models' training data.
- **Ground truth:** the functions the real change edited, at the commit before the change. Grading is strict: the
  predicted function must be the edited function.
- **Split:**
  - Every decision was made on **dev (221)**.
  - **Test (481)** was scored once per frozen configuration.
  - The benchmark file hash is pinned in `PLAN.md`.

## Main result (test, 481 questions; agent: 45-question sample)

| Method | AI calls | Right function first | In top 5 | Right file first | Cost / search | Median time |
|---|---|---|---|---|---|---|
| Keywords only (BM25) | 0 | 23% | 41% | 41% | $0 | < 0.1 s |
| Local: small embedder (granite-small, 47M) + keywords | 0 | 27% | 54% | 51% | $0 | < 0.1 s |
| Local + one Haiku pick of 100 (frozen on dev) | 1 | 54% | 75% | 78% | $0.006 | 5.2 s |
| **Haiku query expansion + local + Haiku pick of 50** | 2 | **59%** | **81%** | **79%** | **$0.006** | **8.7 s** |
| Claude Code agent (Sonnet, read-only tools) | 4 turns (median) | 89% | 96% | — | $0.116 | 12 s |

**Fair grading.** Strict grading counts a miss whenever the tool names a different function. Examples are the
caller one step above the fix, or the enclosing block. A blind judge (Sonnet) read each miss next to the real
diff and decided whether it was a reasonable place to start.

| Questions | Agent: strict → fair | One call: strict → fair | Two calls: strict → fair |
|---|---|---|---|
| Dev sample (45) | 78% → **96%** | 51% → **82%** | 58% → **82%** |
| Test sample (45) | 89% → **96%** | 64% → **87%** | 67% → **82%** |

**In one sentence:** the best cheap pipeline finds the right function first 59% of the time (81% in its top 5),
and about 82–87% under fair grading. The agent scores 96%. The pipeline costs about 1/18 as much, but is only
1.4–2.3× faster, because the agent's median search takes just 12 s.

## What moved the needle (dev, first answer / top 5)

1. **Letting a small LLM pick from a local shortlist:** 28% / 52% → 52% / 73%. Retrieval puts the right function
   in its top 100 about 89% of the time; ordering is the hard part.
2. **A bigger shortlist with shorter snippets (100 × 10 lines instead of 50 × 20):** → 54% / 79%.
3. **Asking the picker to reason for a few sentences before answering:** → 57% / 81%, at the same cost
   (+1.5 s).
4. **Query expansion before retrieval** (Haiku guesses identifiers and a code snippet; also used as a HyDE
   vector): raises the pool's recall at 100 from 85–89% to 94–95%.
   - On dev it looked unnecessary once the picker saw 100 candidates.
   - On test it is clearly worth it: +5 points first answer, +6 points top 5 (paired sign test p = 0.01 and
     0.001).
   - Dev, at 221 questions, was too small to show this.
5. **Next candidate, dev only:** expansion + reasoning pick of 100 gets **59% / 83%** on dev, the best dev result
   so far. It has not been scored on test: the test results already informed that choice. A new held-out set
   (for example, commits after 2026-11-22) should decide it.

## What did not help (all measured on dev)

- **Index-time AI descriptions of every function:** no gain on real requests. They helped only on synthetic
  "where is X" questions.
- **Call-graph expansion** (adding callers and callees of the top hits): negative.
- **Off-the-shelf cross-encoder rerankers:** made ranking worse (28% → 22% first answer).
- **Fine-tuned local rerankers:** 2.7k training requests from 16 non-benchmark repos.
  - MiniLM: 17% / 36%.
  - ModernBERT trained on a cluster GPU: 25% / 53%, against 28% / 52% without one.
  - The judgement about which code has to change still needs an LLM.
- **Specialised code-search embedders:**
  - SweRank-Small beats our small embedder on its own (27% / 49% vs 20% / 43%). The edge disappears once keywords
    are mixed in.
  - Its pick gains are only on SWE-bench (possibly training-data overlap), not on the post-cutoff commits.
  - CodeRank: worse.
- **A Sonnet picker:** 64% first answer, but it costs as much as the whole agent.

## Caveats

- The agent and judge numbers come from 45-question samples, so ±5–7 points is noise. The pipelines' 481-question
  test numbers are good to about ±2 points.
- The judge is a Claude model, and "a reasonable place to start" is a lenient bar. All systems were judged blind,
  with the same prompt.
- Costs are what `claude -p` reports. Each call carries about 20k tokens of fixed CLI context (about $0.0009 and
  2 s for an empty prompt). A direct API call would be cheaper and faster, but needs an API key, which this
  project avoided.
- A reproducibility bug was fixed during this run. Keyword scores were summed in a per-process random order, which
  flipped near-ties in about 1 question in 481. Everything above was rescored after the fix.

## Reproduce

All scripts are in this folder; `LOG.md` has the full notebook. The two pipelines are:
```
# one call
uv run python experiments/2026-11-research/pick.py g0-100x10-think test 'model=granite-r2-small fuse=rrf w=1 prior=1' n=100 lines=10 model=haiku think=1
uv run python experiments/2026-11-research/run.py test 'model=granite-r2-small fuse=rrf w=1 prior=1 pick=g0-100x10-think'
# two calls
uv run python experiments/2026-11-research/qx.py haiku test
HYDE=haiku uv run python experiments/2026-11-research/embed.py granite-r2-small code
uv run python experiments/2026-11-research/pick.py gh-50x20 test 'model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku' n=50 lines=20 model=haiku
uv run python experiments/2026-11-research/run.py test 'model=granite-r2-small hyde=haiku fuse=rrf w=1 prior=1 qx=haiku pick=gh-50x20'
```
