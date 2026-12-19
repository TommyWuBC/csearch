# Sources for REVIEW.md (read 2026-11-28)

**Verification levels:**
- **[V]:** read in the paper's own text or tables (arXiv HTML; the first ~40k characters of each page were read
  verbatim), or in a PDF extracted to text.
- **[S]:** from a model-written summary of the part of the page past the verbatim window. Plausible but unchecked;
  verify before quoting externally.
- **[A]:** abstract, or a search-result snippet quoting the abstract.
- **[O]:** our own runs. Reproduce with `experiments/2026-11-theory/analysis.py`, or see the cited report.

Metric warning: SweRank, LocAgent and SweRank+ report **Acc@k = all target functions in the top k**. Our top-1 means
**any** target function ranked first. Compare trends across papers, not raw numbers.

## Code localization (SWE-bench era)

**SweRank: Software Issue Localization with Code Ranking** (Reddy et al., Salesforce; arXiv 2505.07849; ICLR
2026). https://arxiv.org/html/2505.07849
- [V] Pipeline: a bi-encoder retriever (SweRankEmbed: Small 137M from CodeRankEmbed; Large 7B from
  GTE-Qwen2-7B-Instruct), then a listwise LLM reranker (SweRankLLM: Small 7B from CodeRankLLM; Large 32B from
  Qwen-2.5-32B-Instruct).
  - The reranker is trained on the first generated token, the positive's id. Pretrained on RankZephyr data. No RL,
    no teacher.
- [V] SweLoc training data:
  - 3,387 repos from the top 11k PyPI packages; SWE-bench and LocBench repos excluded.
  - 67,341 (PR, codebase) pairs, one instance per modified function.
  - Kept only if the positive ranks in the top 20 under CodeRankEmbed; 15 hard negatives each.
  - Mean query length: 382.6 tokens.
- [V] SWE-bench-Lite (274 tasks), function Acc@5 / Acc@10:

  | Method | Acc@5 | Acc@10 |
  |---|---|---|
  | BM25 | 31.8 | 36.9 |
  | CodeRankEmbed | 51.8 | 58.8 |
  | GTE-Qwen2-7B | 63.1 | 70.4 |
  | SweRankEmbed-Small | 63.1 | 74.5 |
  | SweRankEmbed-Large | 71.9 | 82.1 |
  | GPT-4.1 reranker | 81.8 | 88.0 |
  | SweRankLLM-Small (7B) | 79.6 | 86.1 |
  | SweRankLLM-Large (32B) | 81.4 | 88.7 |
  | LocAgent, Claude-3.5 | 73.4 | 77.4 |
  | OpenHands, Claude-3.5 | 68.3 | 70.1 |

- [V] LocBench function Acc@10: CodeRankEmbed 47.9; LocAgent, Claude-3.5 59.3; OpenHands, Claude-3.5 59.1.
- [S] LocBench function Acc@10: SweRankEmbed-Small 58.6, SweRankEmbed-Large 63.2, SweRankLLM-Large 71.3.
- [S] Cost and speed:
  - Cost per query: SweRankLLM-7B $0.011, 32B $0.015; LocAgent with Claude $0.66.
  - Latency: 7B 12.5 s; LocAgent with GPT-4o 85.3 s.
  - Tokens per issue: SweRank 78,409 prompt + 741 output; LocAgent 234k + 1.9k.
- [V] Agents take about 7–10 rounds, about $0.66 per example with Claude-3.5.
- Contamination: only repo-level exclusion; no post-cutoff analysis beyond LocBench.
- **Relevance:** the main evidence that trained open models can match frontier-LLM reranking cheaply. Also, our
  own test of SweRankEmbed-Small on post-cutoff commits did not reproduce its edge.

**SweRank+: Multilingual, Multi-Turn Code Ranking** (arXiv 2512.20482). https://arxiv.org/html/2512.20482v1
- [V] SweLocMulti: 10 languages, 4,060 repos, 56,279 PRs, 155,663 instances. JavaScript 4,254; TypeScript 11,410;
  Python 49,973.
- [V] SWE-PolyBench Acc@5 / Acc@10:

  | Stack | Acc@5 | Acc@10 |
  |---|---|---|
  | CodeRankEmbed | 27.1 | 33.4 |
  | Qwen3-Embedding-0.6B | 30.7 | 37.2 |
  | SweRankEmbedMulti-Small (0.6B) | 39.0 | 47.1 |
  | + SweRankLLMMulti-Small (7B) | 53.2 | 59.5 |
  | SweRankEmbedMulti-Large (8B) + GPT-4.1 | 55.7 | 61.8 |
  | SweRankEmbedMulti-Large + SweRankLLMMulti-Large (32B) | 58.3 | 63.2 |

- [V] LocBench Acc@10, best stack: 72.0.
- [V] Multi-turn SweRankAgent (GPT-5 driving the trained ranker as a tool) vs single query, Acc@10: +3.1 PolyBench,
  +6.4 SWE-bench-Multilingual, +2.6 Lite, +1.5 LocBench, +2.3 Verified.
- [V] Single-turn reformulation (5 GPT-5 rewrites): −1.7 to +0.4.
- **Relevance:** adaptivity helps even over a strong trained ranker; query rewriting does not.

**LocAgent: Graph-Guided LLM Agents for Code Localization** (Chen et al.; ACL 2025; arXiv 2503.09089).
https://arxiv.org/html/2503.09089
- [V] LocBench: 560 instances (bug 242, feature 150, security 29, performance 139). Bug issues were created after
  October 2024. Patches touching more than 5 files or more than 10 functions were excluded.
- [V] Graph: directory, file, class and function nodes; contain, invoke, import and inherit edges. Tools:
  SearchEntity, TraverseGraph, RetrieveEntity.
- [V] Motivation: issues name symptoms, not root causes, and dense retrieval struggles with implicit dependencies.
- [V] SWE-bench-Lite function Acc@5 / Acc@10:

  | Method | Acc@5 | Acc@10 |
  |---|---|---|
  | BM25 | 31.8 | 36.9 |
  | CodeRankEmbed | 51.8 | 58.8 |
  | Agentless, Claude-3.5 | 58.8 | 58.8 |
  | SWE-agent, Claude-3.5 | 64.2 | 64.6 |
  | OpenHands, Claude-3.5 | 68.3 | 70.1 |
  | LocAgent, Qwen-7B fine-tuned | 64.2 | 71.5 |
  | LocAgent, Qwen-32B fine-tuned | 71.9 | 77.0 |
  | LocAgent, Claude-3.5 | 73.4 | 77.4 |

- [V] Fine-tuning: 433 Claude-3.5 trajectories plus 335 from the fine-tuned 32B model (self-improvement), LoRA SFT.
  Cost $0.66 → $0.09 per example.
- [S] Ablation (7B fine-tuned, function Acc@10): full 71.5; without TraverseGraph 66.1; without SearchEntity 53.3.
- **Relevance:** distilling an agent into an open model works on SWE-bench (768 trajectories). Structure helps when
  an agent selects which neighbours to follow.

**SpIDER: Spatially Informed Dense Embedding Retrieval for Software Issue Localization** (Chaudhari et al., JHU/AWS;
arXiv 2512.16956). PDF extracted to text.
- [V] Graph-based candidate expansion of dense results, with an LLM selector. Recall@20: +5 to +12 points along
  containment edges, +11 to +19 along call edges. Python, Java, JS and TS (SWE-PolyBench, SWE-bench Verified,
  Multi-SWE-bench).
- [V] Limits:
  - The selector, not the graph, bounds recall: 79–89% of the unfiltered neighbourhood's recall is kept.
  - With dense rankers, 22–62% of instances have at least one target beyond rank 500.
- **Relevance:** structure needs a selector (our blind expansion failed). First-stage recall caps one-shot methods.

**Agentless** (Xia et al. 2024; arXiv 2407.01489). https://arxiv.org/html/2407.01489v2
- [A] Hierarchical localization (files → classes/functions → edit locations) with an LLM over a repo skeleton.
- [S] Weaker when exploration beyond the query is needed (per LocAgent).

**CoRNStack** (Suresh et al.; ICLR 2025; arXiv 2412.01007).
- [A] A large filtered contrastive code dataset from The Stack v2; CodeRankEmbed (137M); a 7B listwise code
  reranker.
- [A] SWE-bench-Lite function top-1: 67.5% with reranker vs 50.0% retriever only (search summary of their Table 6).

**SoRFT** (Ma et al.; ACL 2025; arXiv 2502.20127).
- [A] Issue resolving split into file, function and line localization plus editing. Rejection-sampled SFT, then
  rule-based RL (PPO); for file localization the reward is the F-beta overlap with the gold set.
- **Relevance:** an RL recipe for localization with free labels from PRs.

**The SWE-Bench Illusion** (Liang, Garg, Zilouchian Moghaddam 2025; arXiv 2506.12286).
- [A] From issue text alone, models name the buggy file up to 76% of the time on SWE-bench Verified, against about
  53% on repos outside SWE-bench. Evidence of memorization.
- **Relevance:** discount SWE-bench numbers; prefer post-cutoff sets.

**Retrieval-Oriented Code Representations in Agentic Bug Localization** (Caumartin, Chen, Costa; arXiv 2607.11046,
July 2026). PDF extracted to text.
- [V] File-level localization on Long Code Arena and SWE-bench Verified.
  - Role-aware LLM summaries beat file paths by up to 40% Hit@5, at a footprint 10.4–20.9× smaller than raw code.
  - Combining representations adds up to 31.9%; LLM post-ranking up to 42.0%.
  - Agentless case study: 94% Hit@6 (+4.7).
  - No representation dominates; raw code is sometimes most effective but costly.
- **Relevance:** compressed views can work for files. Our function-level descriptions did not help, but they were
  compared against code, not against paths.

## Retrieval theory

**On the Theoretical Limitations of Embedding-Based Retrieval** (Weller et al.; ICLR 2026; arXiv 2508.21038).
https://arxiv.org/html/2508.21038v2
- [V] If every k-subset of n documents must be retrievable with margin γ, then C(n,k) ≤ (1 + 1/γ)^d, so the needed
  dimension grows like k·log(n/k).
- [V] Best-case optimized ("free") embeddings, top-2: the critical n is extrapolated to about 500k documents at
  d=512 and about 4M at d=1024.
- [S] LIMIT recall@100: BM25 93.6; ModernColBERT (multi-vector) 54.8; 7–8B single-vector embedders 3–19.
- **Relevance:** a real limit, but not binding for top-1 in repos of 10k–100k functions.

**Critique** (Archish S et al., Microsoft Research India; arXiv 2603.29519). https://arxiv.org/html/2603.29519v1
- [V] For a fixed query/document set, 2k+1 dimensions suffice (sign-rank). The LIMIT failures are better explained
  by domain shift and "drowning": P(some negative outscores the relevant document) ≈ exp(−Θ(d/n)) for single
  vectors, against exp(−Θ(d/log n)) for multi-vector.
- [V] Fine-tuning lifts single-vector Recall@10 from about 1% to about 40%, and multi-vector from 40% to 98%. Adding
  1M passages drops single-vector Recall@10 by about 20%.
- **Relevance:** bigger repos hurt single vectors; in-domain training matters most.

**BRIGHT: reasoning-intensive retrieval** (Su et al.; ICLR 2025; arXiv 2407.12883).
- [A] Strong embedders collapse when relevance needs reasoning (59 on a standard leaderboard → 18 nDCG@10).
- [A] LLM chain-of-thought query rewriting: up to +12.2 points.
- **Relevance:** the same mechanism as our query expansion.

**Rank1** (Weller et al.; COLM 2025; arXiv 2502.18418).
- [A] Rerankers distilled from 635k R1 reasoning traces on MS MARCO. Strong on BRIGHT; quantized versions retain
  performance.

**Rank-R1** (Zhuang et al.; SIGIR 2026) and **ReasonRank** (Liu et al.; arXiv 2508.07050).
- [A] Reasoning rerankers trained with RL; GRPO with only relevance labels in Rank-R1's case.
- [A] Rank-R1 14B is reported to surpass RankGPT-4 on BRIGHT. ReasonRank 7B and 32B are reported 3–5 points above
  the prior state of the art.

**RankZephyr** (Pradeep et al. 2023; arXiv 2312.02724).
- [A] A 7B listwise reranker distilled from GPT-3.5 (100k queries) and GPT-4 (5k queries). About GPT-4 level on
  TREC DL (72.4 vs 73.1 average nDCG in one comparison).

**IRCoT** (Trivedi et al.; ACL 2023; arXiv 2212.10509).
- [A] "What to retrieve depends on what has already been derived." Interleaving retrieval with chain-of-thought
  reasoning gives +11–21 retrieval-recall points on multi-hop QA; works with 0.7B models.

**The vocabulary problem** (Furnas, Landauer, Gomez, Dumais; CACM 30(11), 1987).
- [A] Two people choose the same term for an object with probability below 0.20. Single-word access fails 80–90% of
  the time; aliasing helps several-fold.

## Classic software-engineering localization

**Dit, Revelle, Gethers, Poshyvanyk, "Feature Location in Source Code: A Taxonomy and Survey"** (J. Software:
Evolution and Process 25(1), 2013).
- [A] Survey of 89 articles. Feature location means finding the starting point in code for a functionality
  (Biggerstaff '94, Rajlich '02).
- The taxonomy's information sources (textual, static, dynamic, historical) frame section 2 of the review.

**BugLocator** (Zhou, Zhang, Lo; ICSE 2012).
- [A] Files of the bug's fix ranked top-1 for more than 30% of bugs, top-5 more than 50%, top-10 more than 60%.
  Uses similar past bug reports.

**Sisman & Kak, "Incorporating Version Histories in IR-Based Bug Localization"** (MSR 2012).
- [A] Time-decayed change history significantly improves IR-based localization.

**AmaLgam** (Wang & Lo; ICPC 2014).
- [A] Combines version history, similar reports and structure. Mean average precision +46.1% over Sisman & Kak,
  +24.4% over BugLocator, +16.4% over BLUiR.

**Sadowski, Stolee, Elbaum, "How Developers Search for Code: A Case Study"** (ESEC/FSE 2015).
- [A] Google developers search about 12 times per weekday (median 6). Queries often target code they know; about a
  third of searches are reformulations; 48% of first queries are code only and 38% natural language only.
- **Relevance:** real search is often navigational (concept/known-item), not change localization.

## Agents and their effort

**Coherence Collapse / TRAJEVAL** (Kim et al. 2026; arXiv 2603.24631).
- [A] Across 16,758 trajectories, 60–69% of failures on SWE-Agent and OpenHands reach and edit the correct
  functions, yet still produce incorrect patches. Localization is not the dominant failure of capable agents.

**How Do AI Agents Spend Your Money?** (Bai et al. 2026; arXiv 2604.22750).
- [A] Agentic tasks use about 1000× the tokens of code chat, and input tokens drive cost. Runs on the same task
  vary up to 30×; more tokens do not mean higher accuracy.

**LoLBench** (Peng et al. 2026; arXiv 2609.37143).
- [A] Incomplete code localization is a major bottleneck on long-horizon tasks. Reference file trees raise resolved
  rates 16–22 points.
- A search-result summary claimed localization takes 52.4% of input tokens. That figure is **not** in the abstract
  and the PDF was too large to read, so it is unverified and not used.

## Hardware

**Apple ML Research, "Exploring LLMs with MLX and the neural accelerators in the M5 GPU"** (Nov 2025).
https://machinelearning.apple.com/research/exploring-llms-mlx-m5
- [A] Base M5: 153 GB/s memory bandwidth (M4: 120). Time to first token 3.3–4× faster than M4; generation 19–27%
  faster.

**Max Weinbach via MacStories** (secondary).
- [A] Qwen3-8B prefill about 579 tokens/s on M5 with a ~20k-token prompt, before full neural-accelerator support in
  MLX.

## Our own evidence

- [O] `experiments/2026-11-accuracy/REPORT.md`, concept-type held-out (59): local 49.2% top-1; local + Haiku pick
  86.4%; agent 100%.
- [O] `experiments/2026-11-research/HOLDOUT.md`, change localization, 303 new-repo questions: local 27.4%; two
  calls 49.5%; + Haiku finalist 58.7%; + Sonnet finalist 65.7%. Agent 78.3% on 60.
- [O] `experiments/2026-11-research/RESULTS.md` (v1 test, noise floor, timing) and `LOG.md`.
- [O] `analysis.py` (this folder): the cascade, the names-target split, request length, and the agent cross-table.
- [O] `experiments/2026-11-ab/REPORT.md`: the real-task A/B, about 3–7% usage saving.
