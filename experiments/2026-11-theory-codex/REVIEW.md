# Feasibility and design principles for csearch

Codex independent review, 2026-11-28.

**A useful, fast, inexpensive code search tool is feasible. The stronger promise—agent-level change localization, almost always correct on the first result, with subsecond latency and little local memory—is not established by our results or the papers reviewed here.** These are different claims. Our experiments have exposed avoidable limitations of one implementation, but that does not establish how cheaply those limitations can be removed.

My recommendation is to organize csearch around **preserving useful evidence and spending computation where the request requires it**. Maintain a cheap, broad search over the current repository; let detailed inspection change both the ranking and, when necessary, the search itself. A larger final model cannot compensate for an answer eliminated earlier. A smaller model cannot reliably infer repository facts omitted from its input. Both observations matter more than choosing another embedding checkpoint.

This review distinguishes mathematical deductions, findings from existing runs, published evidence, and design hypotheses. The source-linked reading notes are at the end. No new retrieval experiments, training, or model calls were run. [EVIDENCE.md](EVIDENCE.md) contains arithmetic generated from the existing caches and explicit memory assumptions. Operational handoff and devlog entries included Claude's short review summary; his separate review, bibliography, and analysis program were not opened. This is a separately developed argument, not a fully blinded review.

## The task determines what accuracy means

The phrase “code search” covers several different inference problems.

| Request | What identifies a useful answer | Main difficulty |
|---|---|---|
| “Find the definition of `send_static_file`” | Symbol identity and scope | Resolving names and versions |
| “Where do we stop users from changing their session cookie?” | Existing behavior, possibly expressed in different vocabulary | Translating intent into implementation concepts |
| “Redirecting to another host must not leak credentials” | Code whose modification would produce the desired behavior | Relating symptoms and requirements to an intervention |
| “Why does this happen only after reconnecting?” | A causal explanation involving state and interacting components | Acquiring evidence that the initial query may not contain |

The original Flask/Requests questions largely concern locating existing behavior. The current 303-request holdout concerns finding functions changed by real commits. Success on the first does not imply success on the second. Nor does failure on the second establish that the original navigation product is impossible.

This distinction has academic precedent. **CodeSearchNet** separately constructed documentation-derived training pairs and a small set of real search queries with human judgments. Its discussion identifies ambiguity, missing context, and reversed operations as problems; it also warns that unannotated relevant results can distort evaluation. **CoIR** broadens retrieval across tasks and shows that model rankings on general text retrieval need not transfer to code. Neither benchmark supplies a universal code-search accuracy scale. [CodeSearchNet, §§2–3](https://arxiv.org/html/1909.09436v3), [CoIR, §§3 and 5.4](https://arxiv.org/html/2407.02883v3).

Our changed-function labels are useful, reproducible evidence of where a particular developer acted. They are not exhaustive judgments of every useful starting location or every valid alternative fix. Conversely, returning one related function does not establish that all locations required for a change were found. The current holdout explicitly reports both any-target and all-target results. Keep both meanings intact; do not relax the labels to rescue a failing system.

For this review, the deployment assumption is one current repository snapshot with repeated developer searches. Historical snapshots in the research cache are evaluation infrastructure, not a requirement to index a project's entire history in the product.

## What first principles can establish

Let the query be Q, the repository be R, and the intended target be Y. A search system chooses an answer from evidence E that it extracts from R. With a single correct target, even an ideal decision rule has accuracy

`A*(E) = E[max_y P(Y = y | Q, E)]`.

For several acceptable targets, replace the posterior for a single label with the probability that the chosen result is acceptable. This is a way to express the problem, not a quantity our current evaluator estimates.

Three consequences follow.

**Some uncertainty belongs to the request.** If two subsystems are equally consistent with “fix the cache” and the user has not identified which cache, no scoring algorithm can recover that missing intention from the words alone. Extra context, a clarifying question, or several results can resolve the ambiguity. This is not a claim that most of our misses are ambiguous; we have not measured that fraction.

**Some uncertainty is introduced by the representation.** If the distinguishing branch appears below the snippet cutoff, the reader has lost evidence. For fixed background knowledge, replacing raw evidence with a deterministic summary cannot increase the information available to an ideal observer. A summary can nevertheless help a computationally limited model by making important facts easier to use. Generated summaries also draw on pretrained knowledge; that knowledge supplies useful priors, not guaranteed new facts about this repository.

**Some uncertainty is introduced by the decision procedure.** The evidence can be present but interpreted or ranked incorrectly. This is where better training, interaction between query and code, or more capable reasoning can help.

These causes require different remedies. Compression addresses resource use. Better supervision addresses a learned decision boundary. Reading a caller addresses missing context. None substitutes for all the others.

First-principles reasoning can rule out an architecture with an insufficient candidate ceiling or identify unnecessary serial work. It cannot deduce the attainable accuracy of a particular small model on future repositories. Academic reasoning should narrow the hypotheses and identify necessary conditions; eventual controlled measurement is still needed to establish feasibility.

## How the retrieval methods make their tradeoffs

**Lexical retrieval** indexes terms and their locations. Rare identifiers, error strings, field names, and paths often identify code much more precisely than a broad semantic description. BM25 weights matching terms using frequency and document length. Identifier splitting helps bridge naming conventions. Its basic weakness is a query whose useful words do not occur in the indexed representation.

**Single-vector retrieval** precomputes one vector per code unit and scores a query with a dot product or cosine similarity. Its efficiency comes from doing most document computation before the query arrives. The document encoder must decide what to preserve without knowing which future detail will matter. A function that validates, retries, logs, and updates state must represent all these roles in the same vector. A compact vector may retrieve the general topic while failing to distinguish a particular condition, direction, or side effect.

This is an architectural pressure, not a theorem that embeddings cannot represent program behavior. The required distinctions, training distribution, capacity, and representation all matter. Increasing the number of dimensions also does not automatically teach a model the right distinctions.

**Hybrid retrieval** combines these signals. Our reciprocal-rank fusion rewards candidates appearing high in either list, especially both. Fusion creates no new evidence for functions missed by both legs. Because it uses ranks, it also discards score magnitudes and does not learn that an exact error string should matter more for one request than broad semantic similarity. That makes it a reasonable robust baseline, not a calibrated probability of correctness.

**Joint query–code ranking** examines the request and a candidate together. A cross-encoder can condition attention on the actual request rather than preselecting all relevant features at index time. A generative listwise model can also compare competing candidates. Both spend more query-time work; neither can restore candidates removed before its input. A discriminative ranker can emit a score without generating a long answer, but its accuracy still depends on the training task and the evidence it receives.

Two intermediate approaches show that the choice is broader than “BM25 or a large LLM”:

- **Learned sparse retrieval** predicts weighted vocabulary terms, including useful expansions, while retaining an inverted index. SPLADE v2 includes a document-only variant that moves the neural expansion work to indexing. This is a concrete route to semantic matching without a generative query-time call. Its evidence is passage retrieval, not our issue-localization workload; code-specific vocabulary and training remain open questions. Expanded postings also consume space and search work. [SPLADE v2, §3](https://arxiv.org/html/2109.10086v1).
- **Late interaction** retains multiple token vectors and matches each query token to relevant document tokens. ColBERTv2 uses this richer matching with compressed representations; its 20- or 36-byte token encodings reduce the otherwise large index. It preserves more query-specific matching opportunities than a single dot product, at the price of more vectors and computation. It is not a program interpreter, and its published passage-retrieval gains do not establish a gain for csearch. [ColBERTv2, §§3.1–3.3](https://arxiv.org/html/2112.01488v3).

These methods motivate design possibilities. They are not a recommendation to implement another collection of retrieval legs.

## What our existing results actually locate

The strongest frozen pipeline retrieves 100 candidates, has Haiku select five using short excerpts, then has Sonnet inspect those five more fully. Its first-stage query expansion is already model-assisted. The numbers below therefore do not describe the local-only engine.

The cached results partition all 303 requests exactly:

| Outcome | Requests | Share |
|---|---:|---:|
| No labeled answer in the initial 100 | 28 | 9.2% |
| Answer in 100 but discarded before the five finalists | 58 | 19.1% |
| Answer in five, but final reader does not rank it first | 18 | 5.9% |
| Final reader ranks an acceptable answer first | 199 | 65.7% |

The exact chain is

`275/303 × 217/275 × 199/217 = 199/303`.

In words: 90.8% initial coverage, 78.9% shortlist survival conditional on coverage, and 91.7% final-reader success conditional on receiving an answer. No independence assumption is needed: these are nested events. The counts, membership checks, and cache checksums are in [EVIDENCE.md](EVIDENCE.md); the original study is [HOLDOUT.md](../2026-11-research/HOLDOUT.md).

**Deduction:** perfect reordering of the existing five can add at most 5.94 percentage points. Of the final pipeline's 104 failures, 86—82.7%—occur before the final reader has an acceptable choice. On the matched 60-question agent sample, a perfect selector of those five would succeed on 40 questions; the agent succeeds on 47. Replacing only the last model cannot close that observed gap.

**A second constraint:** the fixed initial pool itself caps top-1 at 90.8%. Reaching at least 90% on these 303 questions would require 273 of the 275 covered questions to be ranked correctly, or 99.3% conditional success. “The answer is usually somewhere in 100” leaves much less slack than it first appears.

**Hypothesis, not deduction:** the ten-line selection excerpts conceal evidence needed to retain the correct candidate. This is plausible, and the later detailed-reading stage improves results. But the error partition does not tell us whether those 58 selection misses arise from hidden code, misunderstood code, inadequate repository context, distracting candidates, or another cause. The finalist comparison also changes the prompt, computation, and sometimes model. It does not isolate snippet length as the causal variable.

The agent can inspect additional files and reformulate its search. Our fixed pipeline cannot do that. Its advantage is consistent with better evidence acquisition, but the comparison does not isolate that mechanism from model capability, tools, input formatting, or the slightly different span-versus-function scoring rules.

## What the strongest relevant papers support

**Specialization can improve ranking substantially.** SweRank trains retrieval and listwise ranking on issue-to-modified-function examples with hard negatives. It reports beating several agent baselines. However, its “small” reranker has 7B parameters; its reported 12.5-second average uses an 80 GB A100 GPU over 50 SWE-bench Lite instances. Its localization Acc@k requires all targets in the first k, rather than our any-target top-1 measure. This supports task-specific training and efficient ranking as serious alternatives to agent loops. It does not demonstrate subsecond, low-memory, 90% top-1 change localization. [SweRank, §§3–5 and Appendix G](https://arxiv.org/html/2505.07849v2).

**Adaptation is different from generating more guesses upfront.** SweRank+ compares a fixed search, multiple query reformulations, and an iterative search that incorporates retrieved evidence. Its Table 4 favors iterative search across the reported benchmarks; reformulation alone is mixed or worse. The comparison uses function Acc@10, substantial ranking models, and GPT-5 as the agent. It supports the hypothesis that later searches should depend on discoveries, not a numerical promise for csearch. [SweRank+, §§4 and 5.3](https://arxiv.org/html/2512.20482v1).

**Structure can make exploration more useful.** LocAgent gives the agent searchable entities and typed relationships. Its ablations find benefits from both lexical search and graph traversal. These are results for an interactive localization system, not evidence that a graph-neighbor bonus improves a fixed ranked list. The reported efficient local alternatives are still 7B/32B models, and their dollar comparisons use hosted inference prices. [LocAgent, §§3 and 5.4–5.7](https://arxiv.org/html/2503.09089v2).

**Retrieval units and reading units need not be identical.** Agentless first identifies files, then declarations in file skeletons, then detailed edit locations. Its mechanism illustrates using different representations at successive stages. Hierarchies can also prune the right branch too early; a file-first design is not automatically superior to function search. [Agentless, §3.1](https://arxiv.org/html/2407.01489v2).

**Query expansion helps translation, not repository-specific discovery.** HyDE generates a hypothetical relevant document and embeds it to retrieve real documents. This supplies a learned prior about what an answer might look like. Our inference is that it can bridge wording differences but cannot guarantee discovery of a project-specific connection it has not observed. A plausible imagined implementation can also point at the wrong subsystem. [HyDE, method and evaluation](https://aclanthology.org/2023.acl-long.99.pdf).

Together, these papers leave room for progress. They do not imply that an arbitrarily small system can match an arbitrarily capable agent. Our unsuccessful small-ranker runs likewise do not prove a lower bound: those runs jointly tested a particular model, supervision, input truncation, and training procedure. Distillation transfers patterns the student can express from its own inputs; it cannot reliably transfer a teacher's access to unseen callers by providing only a function prefix.

## Speed and memory require separate budgets

For serial model-assisted stages, an approximate latency accounting is

`T = T_startup + T_local_search + Σ(T_queue/network + T_prefill + output_tokens / decode_rate)`.

A query expansion must finish before retrieval can use it. Candidate selection must finish before a finalist can read the selection. These are dependencies; running more benchmark workers raises throughput but does not remove one user's serial wait. Reducing prompt overhead can reduce cost without removing the critical path. Our current CLI timings are implementation measurements, not a fundamental latency floor for all hosted inference.

Ordinary encoder retrieval does not require autoregressive generation. That gives it a structural latency advantage. But “vector search takes milliseconds” can omit model startup and query encoding. PLAID's efficient late-interaction search explicitly excludes query encoding from its reported latency and uses server hardware. It establishes that token matching can be engineered efficiently at scale, not our cold laptop response time. [PLAID, §5.1](https://arxiv.org/html/2205.09707v1).

For one-vector retrieval, the vector payload is `N × d × bytes_per_dimension`. The following are **illustrative arithmetic**, assuming 100,000 functions, not measurements of the deployed csearch engine:

| Representation | Vector payload |
|---|---:|
| One 384-dimensional FP32 vector per function | 153.6 MB |
| One 384-dimensional FP16 vector per function | 76.8 MB |
| One 384-dimensional INT8 vector per function | 38.4 MB |
| 128 token vectors per function, each 128-dimensional FP16 | 3,276.8 MB |
| Same token count, 20–36 bytes per compressed token vector | 256.0–460.8 MB |

Those totals exclude weights, source text, lexical postings, IDs, codebooks, quantization metadata, temporary tensors, and runtime overhead. A hypothetical 47M-parameter FP16 encoder has 94 MB of raw weights; a 0.6B model has 1.2 GB. Even a 7B model at four bits has 3.5 GB of raw weights before inference overhead. Weight compression and vector compression address different parts of the budget.

Matryoshka representation learning trains useful nested embedding prefixes, allowing retrieval with fewer dimensions. This can reduce vector storage and matching work; it does not, by itself, remove the encoder that produces the representation. Its original retrieval demonstrations also are not code-localization results. [Matryoshka Representation Learning, §4.3](https://arxiv.org/html/2205.13147v4).

For a modest repository, an exact matrix scan can be a sensible starting point. An approximate nearest-neighbor index adds its own memory and possible candidate loss; it earns its place only when scanning is actually the bottleneck. Likewise, retaining source code on disk and fetching a few spans can be cheap without embedding every surrounding context. Small disk footprint, low resident memory, and low peak memory are distinct properties.

There is also a cold-start tradeoff. Keeping an encoder resident consumes memory; reloading it for each CLI invocation adds latency. A warm-query figure cannot establish both low idle memory and fast first use. This review does not propose a daemon, which is outside the current product scope.

## Cheap searches must remain useful after all costs are counted

Index-time reasoning moves cost rather than eliminating it. An accounting for repeated use is

`effective cost/search = (initial build cost + update costs) / number of searches + query cost`.

Expensive descriptions can be attractive in a stable, frequently searched repository and poor value in a rapidly changing repository searched twice. Every derived representation needs invalidation when its underlying evidence changes. If a description incorporates callers, a caller change can invalidate it even when the described function's body is unchanged.

A summary of what a function currently does is also different from the family of future bug reports that might require changing it. Offline enrichment is more defensible when it preserves reusable, checkable facts—interfaces, conditions, side effects, relationships—than when it guesses all future user intentions. This is a design argument, not evidence that another summary prompt will work.

Conditional computation can improve average economics. Suppose every request pays cheap-stage cost C0 and a fraction p also pays escalation cost C1. Then `E[C] = C0 + p C1`. An analogous expression holds for mean serial latency under fixed stage times. It does not establish the 95th-percentile latency: if a substantial fraction escalates, the slow route remains visible there.

The hard part is deciding when escalation is useful. An RRF score or an LLM's confident wording is not a measured probability of correctness. FrugalGPT learns a scoring function and routing thresholds from labeled outcomes; its published savings are on other tasks and cannot simply be transferred here. [FrugalGPT, §§3–4](https://arxiv.org/html/2305.05176v1).

An idealized bound shows why routing is not magic: improving accuracy by 20 percentage points requires changing at least 20% of answers, even if every changed answer becomes correct and none become worse. Real routing needs more work because it misses errors, escalates some already-correct requests, and sends difficult cases to a fallible fallback. The fallback's overall benchmark accuracy is not its accuracy on that harder subset.

For agent assistance, whole-task economics matter more than lookup price. If search accounts for fraction f of total cost and nothing else changes, accelerating it by factor s yields total cost fraction `(1 − f) + f/s`. At f = 0.10 and s = 10, the reduction is only 9%. Larger savings require changing subsequent reading, retries, or reasoning too. Our earlier [coding-task A/B](../2026-11-ab/REPORT.md) is therefore more relevant to that product promise than a standalone price ratio. This bound is conditional on the rest of the workflow staying unchanged; improved evidence can affect that workflow, but those effects must be demonstrated.

## A coherent direction for csearch

I would pursue a **search design that preserves useful evidence**, with explicit limits on how much reasoning each request receives. The central design question is: what is the cheapest next action that can distinguish the remaining plausible answers?

One formalization is the expected value of another observation. Let B(E) be the best achievable probability of selecting an acceptable answer with the current evidence. An action a, such as reading a caller, reveals additional evidence E'. Its one-step value is `V(a) = E[B(E, E') | E, a] − B(E)`. Spend on that action when its expected benefit justifies its money and latency costs, subject to a memory limit. This is an ideal decision rule, not a claim that we can currently estimate V accurately. A repeated guess without new evidence may still help a fallible model, but it has a different justification from reading information that can distinguish two hypotheses.

For example, after finding two plausible retry handlers, the useful next observation might be which one handles authentication failures. Reading that condition or its caller can resolve the choice. Another generic rewrite of “retry failed requests” may add no such evidence. The policy should respond to the uncertainty that remains after retrieval.

1. **Retain exact anchors and source access.** Symbols, paths, error strings, declarations, and source spans should remain available alongside semantic representations. A compact search representation should point to richer evidence rather than replacing it permanently. This uses code's structured nature without assuming a complete semantic graph exists.
2. **Separate finding candidates from reading them.** Retrieval should favor coverage. Detailed ranking should see the conditions and context relevant to the request. A result can remain a precise function span while the reader consults a class declaration, caller, or surrounding module to judge it. This avoids equating “the unit we return” with “everything needed to understand it.”
3. **Narrow only when the evidence supports narrowing.** A fixed five-result handoff is an information budget, not a natural property of code search. For hard requests, spend the available budget on a discriminating read or a search informed by what was found. Keeping more candidates has a real cost; the goal is useful evidence per unit of work, not a longer list for every query.
4. **Use specialization to amortize recurrent reasoning.** A compact learned scorer is plausible when training examples match the request type, candidate distribution, and visible context. Teaching “which change location fits this issue?” is different from teaching “which function has this topic?” Near-miss functions from the same repository are particularly relevant distinctions. Merely changing model size leaves this mismatch unresolved.
5. **Expose unresolved uncertainty.** A ranked list is often the appropriate result for navigation. An optional deeper localization mode could acquire more evidence when that is worth its delay and expense. If the missing information is user intent or runtime state, another embedding is not the remedy.

This is an architectural hypothesis, not a new implementation plan. Structural navigation and query-time generative reasoning would need to be reconciled with the current graph gate and no-generative-query-path rule before product work. The user has authorized research here, not a change to those rules.

I would **not** choose graph ingestion, version-history mining, a large local LLM, or another model sweep as the immediate next step. Each adds cost or scope before establishing which missing information it would supply. Static relationships are useful when a request needs traversal; they are not a universal relevance prior. Syntax alone also cannot perfectly resolve dynamic dispatch, aliases, or runtime configuration.

## The next decision and the evidence it would require

My recommended primary promise remains fast navigation to existing behavior, with resource limits stated explicitly. Treat stronger change localization as a separate operating point with a larger evidence and inference budget. This preserves the original purpose without presenting its harder research extension as already solved.

Before more implementation, settle a one-page task contract: the intended query distribution; whether success means a useful first location, one exact changed function, or all required locations; representative repository size; cold and warm latency; peak and idle memory; and amortized cost. A 90% exact-first-result requirement, if retained, must apply to that declared workload. It should not be inferred from a small set of successful examples or replaced after failures.

The next scientific question should be **whether the evidence needed to choose correctly can be acquired within that resource budget**. The present arithmetic identifies where to look without selecting a new model. Distinguish requests that need more of the same function, another source location, a better decision over already-visible evidence, or information absent from the repository. Those categories imply different architectures. A common assumption that all misses are “weak embeddings” does not.

Only after that distinction should we choose one mechanism with a predicted effect. For example, if errors predominantly require a condition omitted by short excerpts, a policy for selecting code evidence is justified. If full evidence is present but small scorers fail consistently, task-specific training or a remote scorer is justified. If answers require discoveries beyond the initial pool, a bounded adaptive search is justified. Each hypothesis should state what outcome would contradict it; this is how eventual experiments become tests of explanations rather than another search through settings.

My revised assessment is therefore:

| Goal | Assessment |
|---|---|
| Useful local natural-language navigation with modest memory | Technically plausible and partly supported by our earlier navigation results; quality still depends on the workload |
| Better accuracy than the current fixed pipeline | Concrete headroom exists, especially before final selection; the cost of recovering it is unresolved |
| Cheap change localization using optional remote inference | Already partly demonstrated, with a remaining accuracy gap and no established latency win |
| Agent-level change localization, subsecond, very low memory, almost always exact at rank one | Unsupported as a combined promise; neither a proven impossibility nor an outcome we should currently promise |

“We have not reached the limit” should mean **we have not established the attainable frontier**. It should not mean that enough additional methods will necessarily deliver all four goals together.

## Reading notes and source scope

These are primary papers. The indicated method and evaluation sections were inspected, rather than relying only on abstracts. Reported numerical results belong to their original workloads, model versions, metrics, and hardware.

| Source | Sections used | What it contributes |
|---|---|---|
| [CodeSearchNet](https://arxiv.org/html/1909.09436v3), Husain et al., 2019/2020 | Corpus and challenge construction, qualitative observations, metrics | Distinguishes documentation proxies from human search judgments |
| [CoIR](https://arxiv.org/html/2407.02883v3), Li et al., 2024/2025 | Task taxonomy, length analysis, cross-benchmark ranking, limitations | Makes task transfer and context assumptions explicit |
| [SweRank](https://arxiv.org/html/2505.07849v2), Reddy et al., 2025/2026 | Training construction, ranking objectives, metrics, capacity, latency appendix | Closest direct evidence for specialized issue ranking |
| [SweRank+](https://arxiv.org/html/2512.20482v1), Reddy et al., 2025 | Multilingual training, iterative search, Table 4 | Separates reformulation from evidence-dependent search |
| [LocAgent](https://arxiv.org/html/2503.09089v2), Chen et al., 2025 | Tools, efficiency accounting, ablations, LocBench | Tests structure as part of interactive exploration |
| [Agentless](https://arxiv.org/html/2407.01489v2), Xia et al., 2024 | Hierarchical localization | Separates coarse navigation from detailed inspection |
| [HyDE](https://aclanthology.org/2023.acl-long.99.pdf), Gao et al., 2023 | Hypothetical-document retrieval mechanism | Explains the role of a generated retrieval prior |
| [SPLADE v2](https://arxiv.org/html/2109.10086v1), Formal et al., 2021 | Sparse objectives, document-only variant, training setup | Moves semantic expansion into an inverted-index representation |
| [ColBERTv2](https://arxiv.org/html/2112.01488v3), Santhanam et al., 2022 | Token matching, supervision, residual compression | Exposes the expressivity versus index-size tradeoff |
| [PLAID](https://arxiv.org/html/2205.09707v1), Santhanam et al., 2022 | Search implementation, hardware and latency accounting | Demonstrates efficient matching and its measurement boundaries |
| [Matryoshka Representation Learning](https://arxiv.org/html/2205.13147v4), Kusupati et al., 2022/2024 | Adaptive retrieval | Separates representation dimensionality from encoder cost |
| [FrugalGPT](https://arxiv.org/html/2305.05176v1), Chen et al., 2023 | Learned scoring and budget-constrained routing | Provides a concrete conditional-computation formulation |

The review makes no leaderboard claim about the best available model. None of these sources proves the attainable csearch accuracy at a specified laptop memory and latency limit. That joint constraint is the unresolved research question.
