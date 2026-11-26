# Brainstorm brief: what should the csearch project do next? (facts only, 2026-11-25)

## The project and the person
- **csearch:** a local CLI that finds code from a plain-English question ("where do we validate the checkout form")
  and returns ranked `file:line` locations. It is free and open source, with no server. The engine chunks code with
  tree-sitter (Python, TS/TSX, JS), embeds the chunks with a local model, and stores everything in one SQLite file.
- **Original vision:** a fast, offline, no-AI alternative to asking an AI agent; a VS Code extension later.
- **The owner:** a solo CS student acting as PM; AI agents (Claude Code, Codex) write all the code. They have Claude
  and ChatGPT subscriptions and an Apple M5 Mac with 24 GB. The tool is free; success means **real people choose to use
  it**. Resume-only value counts as failure.
- **The owner's stated bar for continuing:**
  1. **Top-1 correct ≥ 90%:** the first result is the right code, consistently.
  2. **As an agent skill, finding code with csearch costs significantly fewer tokens than the agent searching
     manually,** so agents prefer it, and it must be very reliable.

## Measured results (all from experiments today)
Metric: "top-k" = the exact function is among the first k results (any overlap with a labeled span).
"File" = the right file is in the top 5 files.

**Blind question sets.** Questions were written by an agent that never saw the code; answers were labeled separately.
- *dev:* 52 questions on Flask + Requests, human-approved, used for tuning.
- *held-out:* 59 questions on umami (TS web app, ~120k lines), httpie (Python CLI), fastify (JS framework) and
  apptrack (the owner's private TS app). Labeled by a Claude agent, not human-reviewed. Settings were fixed before scoring.

| Method | dev top-1 | dev top-5 | held-out top-1 | held-out top-5 | held-out file |
|---|---|---|---|---|---|
| Original shipped engine (jina-v2 embeddings + BM25, RRF) | — | ~44–48% | not run | not run | — |
| Keyword search (BM25) + test-file down-weighting | 29% | 46% | 27% | 51% | 59% |
| **Improved local** (Qwen3-Embedding-0.6B; tests/examples/generated ×0.3; 20-line slices of long functions) | 58% | 75% | **49%** | **78%** | 90% |
| Improved local + Claude Haiku re-ranks the top 30 (via the owner's `claude` CLI login) | 90% | 98% | **86%** | **90%** | 92% |
| Claude Code (Sonnet) asked directly, using its own grep/read | 96% (26 q) | 100% | **100%** | **100%** | 100% |

Held-out top-5 per repo, improved local / +Haiku: umami 60/73, httpie 93/100, fastify 71/93, apptrack 87/93.

**Other findings:**
- **Where the answer is in the local results.** It is in the top 30 for 91–98% of questions, so ordering is the
  bottleneck. Small local cross-encoder rerankers (gte-modernbert, bge-v2-m3, Qwen3-Reranker-0.6B) gave ≈0 gain.
  Qwen3-Reranker-4B needed over 1 s per candidate on the M5 (30+ s per search), so it was abandoned.
- **Index-time plain-English descriptions** of each function, written by Haiku: dev top-1 improved 54→62%, top-5
  unchanged.
- **A judge.** An independent Claude judge, which never saw the labels, agreed with them (77% vs 75% strict). The
  misses are real.
- **Semble's benchmark.** Semble is a competitor; it has 304 code-aware, AI-written questions on 15 Py/JS/TS repos
  with file-level labels. Improved local scores 94–95% top-5 there, nDCG@10 about 0.81–0.86. Semble's published
  per-language numbers are 0.876 for Python, 0.904 for JS and 0.735 for TS.
- **Speed and cost.**
  - Local query: about 0.1 s.
  - Haiku re-rank: median 3.9 s, about $0.004 per search at API prices.
  - Claude Code Sonnet asked directly: median 6–7 s, about $0.10–0.13 per question at API prices, median 3 turns.
    Each fresh session includes the fixed system prompt, so this is not the marginal cost inside an ongoing session.
  - Indexing with Qwen3-0.6B on the M5 GPU: about 10 chunks/s (a 120k-line repo is about 15–20 min); a 149M model
    runs about 4× faster at slightly lower accuracy.
- **Parser coverage.** A parser fix raised the share of TypeScript code that ends up in any chunk from 29–48% to 91–97%.

**Untested:**
- Real in-session token savings: an agent with csearch available vs without, on real tasks.
- Whether agents reliably choose a csearch skill over grep.
- Semble's own accuracy on these blind questions.

## Duplication study (a pivot idea that was tested)
- **The idea:** a "duplicate guard" that warns an agent when it re-creates code that already exists.
- **Replays in the owner's repos:** Sonnet re-created known duplicates 72% of the time, 50% with a precise warning.
- **Public data.** There were 53 AI-heavy repos (≥30% of commits AI-tagged, ≥100 stars, ≥10k lines), 56 human repos
  from before 2022, and 38 recent repos with no AI tags.
  - AI-heavy repos have *less* copy-paste: jscpd median 1.15%, against 5.09% and 1.98%.
  - Within the same repos, AI-tagged commits add near-copies at about the same rate as untagged commits.
  - About a third of near-copies are harmful.
  - Semantic ("same job, different code") duplicates were not measured.

## Market notes (from web research; vendor claims unverified)
- **Claude Code** finds code with grep/glob/read. Cursor has reportedly moved toward "instant grep" over its
  semantic index.
- **Semble (MinishLab):** a static embedding model plus BM25 plus ranking heuristics. It claims about 98% fewer tokens
  than "grep + read files" in a modeled comparison, ships an MCP server and agent installers, and publishes a
  benchmark.
- **Others:** ColGrep / LateOn-Code (LightOn), grepai, claude-context (Zilliz), osgrep, mgrep, cocoindex-code, and
  LSP/symbol tools for agents.
- **Handoff tools:** handing work between Claude Code and Codex at usage limits is a crowded space, with 10+ tools.
