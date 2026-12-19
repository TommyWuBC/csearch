# Code search from first principles: why cheap search lags, and what is possible

Written 2026-11-28 by Claude Code at the owner's request: step back from trial and error and reason, in an academic
way, about how code search works, why our pipeline still trails a coding agent, and whether csearch's goals can be
met. The goals are fast, accurate, cheap and low memory, preferably offline.

- **Method:** a literature review plus analysis of runs we already have. No new experiments or model calls.
- **Sources:** each cited result is in `SOURCES.md`, with how carefully it was checked.
- **Our numbers:** reproduce with `uv run python experiments/2026-11-theory/analysis.py`.

---

## Summary

1. **"Code search" covers two different problems.**
   - *Concept location* asks "where do we validate the checkout form?"; relevance there is topical.
   - *Change localization* asks "what has to change to fix X?"; relevance there is causal.
   - On concept questions, our cheap pipeline already reaches 86% top-1 on held-out data. On change requests it
     reaches 50–66%, and the agent 78–89%.
   - The software-engineering literature treats these as separate problems: feature location vs bug localization.
2. **Change localization is an inference, not a lookup.** A request describes behaviour; the code describes
   mechanism. Deciding which function, if edited, produces the requested behaviour means reasoning about the code,
   and often comparing candidates with each other.
3. **Our losses fall at three measurable stages**, each with a known theoretical cause. On the new-repo holdout:
   - Retrieval recall: 91%.
   - Selection under compressed evidence: 79%.
   - Final judgement: 92% with Sonnet.
4. **The agent's whole advantage is on requests that do not name the code.**
   - Requests that name the target: our pipeline 93%. The agent's 60-question sample has only 5 such requests (4
     right).
   - Requests that don't (86% of the holdout): pipeline 61%, agent 78%. On the same 55 questions: agent 43,
     pipeline 33.
   - The agent wins there by *adaptive search*: what it looks for next depends on what it just read. A one-shot
     pipeline cannot do that, by construction.
5. **Selection is where most losses happen; missing evidence is a likely but unproven cause.** On the same 5
   candidates, Haiku reading the full code ranks the right one first 82% of the time, vs 71% for its own order from
   10-line glimpses. That comparison also changes list length (100 vs 5), visible reasoning and the prompt, so it
   does not isolate excerpt length (corrected after Codex's peer review; see `PEER_REVIEW.md`).
6. **We use one of the four classic kinds of evidence.** Feature-location research names four sources: text, static
   structure, runtime behaviour and version history. We use text, plus a little structure through path priors.
   Structure helps only with a selector; history, which every git repo has, is untried.
7. **Trained open models can be cheap.** Published systems train 7B listwise rerankers on tens of thousands of real
   issue→fix pairs. They report roughly the accuracy of a GPT-4.1 reranker, at about $0.01 per query.
   - Caveat: much of that evidence is on SWE-bench, which models partly memorized.
   - On post-cutoff data, everyone's numbers drop 15–20 points, as ours did.
8. **"Local, fast and agent-level accurate" is not supported by any current evidence.**
   - On this Mac, a 7–8B model reads about 600 tokens per second.
   - The literature's best rerankers read tens of thousands of tokens per query: minutes, not seconds.
   - Local designs must use tiny models where many tokens are read, and reason only over a few candidates.
9. **There is a ceiling below 100%.** Some requests are too vague to pin down, and ground truth includes incidental
   edits. The agent's strict 78–89% and lenient 96% suggest a strict ceiling around 85–95% on this kind of
   benchmark. We are at 66%, so the gap is real.
10. **Speeding up agents has a bound.** For capable agents, finding the code is not the dominant failure: 60–69% of
    failures happen after they reached the right functions. The total saving is therefore bounded, which matches our
    measured 3–7%. csearch's strongest case is people jumping to code, and concept-type questions.

---

## 1. Two problems that share a name

| | Concept (feature) location | Change localization (bug or feature request) |
|---|---|---|
| Example | "where do we validate the checkout form" | "Fix useDeferredValue lost ping when the deferred render suspends" |
| What makes code relevant | It *is about* the concept (topical) | Changing it *is how* the request gets implemented (causal) |
| Typical evidence | Words and synonyms shared with the code | Behaviour, call relations, where this team puts such logic |
| Literature | Feature or concept location (Biggerstaff; Rajlich; survey: Dit et al. 2013) | IR-based bug localization (BugLocator 2012 onward); SWE-bench-era localization (Agentless, LocAgent, SweRank) |
| Our cheap pipeline, held-out | 86% top-1 (local 49%), 59 questions, `2026-11-accuracy/REPORT.md` | 50–66% top-1 (local 27%), 303 questions, `2026-11-research/HOLDOUT.md` |
| Agent, held-out | 100% (59) | 78% (60) |

The product pitch ("natural-language Ctrl+F") is mostly concept location. Our recent benchmarks measure change
localization, which is harder for every method.

The two are related: a change request is a concept-location problem whose concept is hidden behind a symptom.
LocAgent's paper puts it this way: issue text often names symptoms, not root causes. Their example is an XSS report
whose fix belongs in a shared validation utility.

**Why causal relevance is harder, formally.**
- In concept location, relevance is close to a property of the pair (request, function). A function that implements
  "checkout validation" is relevant whatever else is in the repo.
- In change localization, relevance depends on *alternatives*. When a caller and a callee both mention the symptom,
  the right one is the one that owns the logic, and that is a fact about how the two relate.
- A scorer that rates each function independently (a bi-encoder, or a pointwise reranker) can only get this right if
  each function's representation already encodes its role relative to its neighbours.
- So the problem calls for either *comparison at query time* (listwise reranking, our finalist) or *context at index
  time* (structure-aware representations). It also calls for reasoning about behaviour, which BRIGHT shows
  similarity models do poorly (section 3.4).

## 2. Where the information has to come from

**Counting bits.**
- Naming one function out of N takes about log2 N bits: 13 bits for 10k functions, 17 for 100k.
- A request supplies some of them:
  - Our commit-message questions have a median of 7–8 words.
  - SWE-bench issues have about 174 words; PolyBench issues about 135.
- Whatever the request does not pin down must come from the repository itself, combined with reasoning about what
  the code does.

The data agree: more specific requests are easier for everything.

| Split, method | Request names the target function | Request does not |
|---|---|---|
| Holdout, local search | 56% (43) | 23% (260) |
| Holdout, Haiku pick of 100 | 77% | 47% |
| Holdout, Sonnet finalist | **93%** | **61%** |
| Holdout, agent (60-question sample) | 80% (5) | 78% (55) |
| v1 test, local search | 44% (148) | 20% (333) |
| v1 test, pick of 50 | 75% | 53% |

On v1 test with the pick of 50, the long SWE-bench issues score 66% and the short commit messages 56%. That fits
"more words, more bits", but SWE-bench is also partly memorized by models (Liang et al. 2025), so the gap is not
clean evidence.

**The vocabulary problem.** Furnas et al. (1987) found that two people pick the same word for the same thing with
probability below 0.2. Matching on words alone therefore fails most of the time unless the request quotes the code.
That is why identifier splitting, embeddings and LLM query expansion each helped us.

**Four kinds of evidence (Dit et al.'s taxonomy of feature location):**
1. **Text:** words in code, comments and requests.
2. **Static structure:** calls, imports, inheritance, containment.
3. **Runtime behaviour:** execution traces and tests.
4. **History:** past changes, co-change, similar past reports.

| Method | Text | Structure | Runtime | History |
|---|---|---|---|---|
| Our pipeline | yes | weak: path prior only | no | no |
| Blind call-graph expansion (tried, negative) | yes | yes, unselected | no | no |
| Claude Code agent | yes | yes: reads imports and callers, and follows leads | no | no |
| Classic bug localization (BugLocator, Sisman & Kak, AmaLgam) | yes | some | no | **yes** |

- Classic bug-localization work found that history helps: similar past reports and recently or frequently fixed
  files.
- AmaLgam, which combines history, similar reports and structure, reports 16–46% higher mean average precision than
  earlier techniques: BLUiR, BugLocator, and Sisman & Kak (Wang & Lo 2014).
- History is local and free, and csearch has never used it. Runtime evidence is out of scope: csearch does not run
  code.

**The ceiling.** Some requests cannot be localized from their text, for example "Code review tweaks to varying page
responses implementation and tests and docs". The ground truth also counts every function the commit touched,
including incidental edits.
- The agent's strict score (78% holdout, 89% v1 test) is a lower bound on what is achievable.
- The lenient judge (agent 96%) shows most of its strict misses were reasonable places to start.
- A strict ceiling around 85–95% is a fair working assumption.

## 3. How code search works, and what limits each piece

Every system is a combination of these pieces.

### 3.1 Keyword matching (BM25)
- Scores a function by the rare words it shares with the request.
- Exact and cheap; excellent when the request quotes the code, as with error messages or names.
- Fails whenever the words differ (the vocabulary problem).

### 3.2 Single-vector embeddings (bi-encoders)
- Each function and each request becomes one vector, and relevance is their similarity.
- Bridges synonyms, but each function is compressed into one point, independent of the query and of its neighbours.
- **Dimension limits:** Weller et al. (2025) prove that a fixed dimension caps which top-k sets can be retrieved at
  all. In their best-case experiment, 512 dimensions stop retrieving every top-2 set perfectly at about 500k
  documents. That isn't our binding constraint: we need top-1 in repos of 10k–100k functions.
- **Growth and training mismatch:** a follow-up (Archish et al. 2026) argues the practical failures come from domain
  shift and from "drowning". In their model, the chance that some irrelevant document outscores the relevant one
  grows like exp(−Θ(d/n)) for single vectors, but only like exp(−Θ(d/log n)) for multi-vector (ColBERT-style)
  models. Bigger repos therefore hurt single-vector search more.
- **Training in-domain helps a lot, on in-domain data.** SweRankEmbed-Small (137M) raises SWE-bench-Lite function
  Acc@10 from 58.8 to 74.5 over its base model. When we tried it on our post-cutoff commits, the edge disappeared
  once keywords were mixed in.

### 3.3 Rerankers that read request and code together
- **Cross-encoders and LLM rerankers** read the request and the candidate jointly. That is strictly more expressive
  than comparing two separate vectors, but it costs (number of candidates) × (tokens per candidate) at query time.
- **Listwise rerankers** see many candidates at once and can compare them, which causal relevance needs.
- **Distillation works:**
  - RankZephyr, a 7B model trained on GPT-3.5 and GPT-4 rankings, roughly matches GPT-4 on web search.
  - SweRankLLM-Small (7B) gets 79.6 / 86.1 function Acc@5 / @10 on SWE-bench-Lite. A GPT-4.1 reranker gets 81.8 /
    88.0, and LocAgent with Claude-3.5 73.4 / 77.4.
  - On multilingual SWE-PolyBench, which includes JS/TS, the trained 7B reranker (on a 0.6B retriever) gets
    53.2 / 59.5. GPT-4.1 on a larger 8B retriever gets 55.7 / 61.8.
  - Note: SweRank's Acc@k requires *all* target functions in the top k, which is stricter than our top-1.

### 3.4 Reasoning
- **BRIGHT** (Su et al. 2024) is a benchmark where relevance requires reasoning. A model that scores 59 on a
  standard retrieval leaderboard scores 18 nDCG@10 there. Rewriting the query with LLM reasoning adds up to 12
  points.
- Our query expansion (+5 points on v1 test, significant) is the same effect at small scale.
- Rerankers trained to reason before ranking push further: Rank1 (distilled from 635k R1 reasoning traces), and
  Rank-R1 and ReasonRank (reinforcement learning).
- The cost is generated tokens, which is exactly what makes our API calls slow (section 5).

### 3.5 Structure
- Graph evidence helps when something chooses which neighbours to follow:
  - LocAgent: removing graph traversal costs 5.5 points of function Acc@10 (from a summary of their ablation;
    unverified).
  - SpIDER: expanding dense results along call edges, with an LLM filter, adds 11–19 points of Recall@20.
- Our blind expansion added every caller and callee and made results worse, which fits.
- SpIDER also reports that dense rankers leave at least one target function beyond rank 500 in 22–62% of instances.
  First-stage recall is a hard ceiling for every one-shot method.

### 3.6 Adaptivity: why agents win
- An agent's next search depends on what it just read. It finds the error string, opens the function that raises
  it, then reads its caller.
- IRCoT (Trivedi et al. 2023) states the principle for multi-hop questions: what to retrieve depends on what has
  already been derived. Interleaving retrieval with reasoning improved recall by 11–21 points.
- In code, SweRank+'s multi-turn SweRankAgent adds 1.5–6.4 Acc@10 even over a strong trained ranker. Single-turn
  query reformulation added nothing (−1.7 to +0.4).
- So expansion helps weak retrievers, while adaptivity helps even strong ones.

## 4. Our pipeline through this lens

Our pipeline runs four steps:
1. Haiku guesses search terms and a code snippet.
2. Local search returns the top 100.
3. A Haiku pick chooses 5, seeing 10 lines of each.
4. A finalist reads those 5 in full and orders them.

Accuracy multiplies through the stages:

| Stage | Holdout (new repos) | Dev | What limits it |
|---|---|---|---|
| Right function in the local top 100 | 90.8% | 94.1% | Text-only evidence; single-vector + BM25 |
| ...and kept by the pick's top 5 | 78.9% | 88.0% | **Information bottleneck:** 10 lines per candidate |
| ...and ranked first by the finalist | 91.7% Sonnet / 82.0% Haiku | 90.7% / 84.7% | Judgement (model capability) |
| Product | 65.7% / 58.7% | 75.1% / 70.1% | |

**Is the selection step limited by evidence? Supported, not established.**
- **Confound (raised by Codex's review):** the pick orders 100 candidates with visible reasoning and the default
  prompt; the finalist orders 5 with a lean prompt and no visible reasoning. List length alone could explain the gap.
- **Partly against the pure evidence story (dev):** 50 × 20 lines vs 100 × 10 was within noise, focused excerpts
  gained +3.6 (p = 0.19), and a Haiku finalist choosing 5 of 10 full functions did not gain.
- **Same model, more evidence:** on the same 5 candidates, Haiku reading full code ranks the right one first 82% of
  the time. Haiku's own pick order, from 10-line glimpses, managed 71% (holdout).
- **More samples didn't help:** voting over 2–4 repeated picks did not improve accuracy. The finalist gain therefore
  comes from evidence, not from a second sample.
- **Variance:** identical pick runs change the top answer for 25% of questions; finalist runs are stable (66–70% on
  dev from bases of 54–59%).
- High sampling variance is what a decision near indifference looks like, and a model is near indifference when it
  lacks discriminating evidence.
- In theory, a decision made from a compressed view cannot beat the best decision made from the full view (the data
  processing inequality). That bounds an ideal reader only; a limited model can still gain from a well-chosen
  compression, so the inequality alone does not show our pick is evidence-limited.

**What the agent gets that we don't** (the 60 shared holdout questions, Sonnet finalist):

| | Agent right | Agent wrong |
|---|---|---|
| Pipeline first | 34 | 3 |
| Pipeline: target at ranks 2–5 | 1 | 2 |
| Pipeline: in the pool, ranks 6–100 | **7** | 6 |
| Pipeline: not in the top 100 | **5** | 2 |

- Of the agent's 13 extra wins, 5 are retrieval-recall failures, 7 are selection failures and 1 is judgement.
- On the 55 shared questions that don't name the target, the agent gets 43 and the pipeline 33.

**Why earlier attempts failed, in this light.**
- **Index-time descriptions** add text about what each function does. The hard cases need inference about causes and
  ownership, not more vocabulary.
  - At file level, Caumartin et al. (2026) find short "role-aware" summaries beat file paths and cost 10–21× fewer
    tokens than raw code.
  - Against raw code, results are mixed. Ours were at function level and compared against code.
- **Blind call-graph expansion** adds candidates without a selector, so it dilutes the pool (section 3.5).
- **Local rerankers we trained:**
  - 2.7k examples, against SweLoc's 67k pull requests and SweLocMulti's 156k instances.
  - 40-line windows: the same information bottleneck.
  - Pointwise scoring, where the problem needs comparison.
  - Data starvation is the simplest explanation; the failure doesn't show local reranking is impossible.
- **Off-the-shelf cross-encoders** learned topical web relevance, which is the wrong relevance for this task.
- **Lean CLI calls** saved tokens but no time, because time goes to hidden thinking and output (section 5).

## 5. Speed and memory from hardware physics

A language-model call has two phases:
- **Reading the prompt (prefill):** limited by compute.
- **Writing tokens (decode):** limited by memory bandwidth.

On this Mac (M5, 24 GB, 153 GB/s per Apple):
- **Decode ceiling** ≈ bandwidth ÷ bytes of weights read per token. At 4-bit:
  - 7–8B model (about 4.5 GB): at most about 34 tokens/s.
  - 1.5B (about 1 GB): about 150 tokens/s.
  - 0.6B: about 300 tokens/s.
- **Prefill:** Qwen3-8B measured about 579 tokens/s on an M5 with a 20k-token prompt (MLX, before full
  neural-accelerator support). That is roughly 9 TFLOP/s effective. Scaling by model size gives rough estimates:

| Work | 8B | 1.5B | 0.6B | 0.15B (cross-encoder) |
|---|---|---|---|---|
| Read 100 candidates × 250 tokens (25k tokens) | ~45 s | ~8 s | ~3.5 s | ~1 s |
| Read 5 full functions (~5k tokens) | ~9 s | ~1.7 s | ~0.7 s | — |
| Write 300 reasoning tokens | ~9 s | ~2–3 s | ~1 s | — |
| Weights in memory (4-bit) | ~4.5–5 GB | ~1 GB | ~0.4 GB | ~0.3 GB (fp16) |

- Attention memory adds about 0.15 MB per token for an 8B model: about 0.7 GB at 5k tokens, 3.7 GB at 25k.
- Treat these as order-of-magnitude estimates; they are not measurements.

What follows:
- **A local system must be funnel-shaped in model size.** Use a tiny model where many tokens are read, and a larger
  one only for the last few candidates.
- **Reasoning tokens are the most expensive tokens.** Either distill the reasoning into the weights, so a scorer
  answers with no visible reasoning, or keep it to a few dozen tokens.
- **Published rerankers don't fit this laptop.** Per its paper, SweRank's 7B reranker reads about 78k prompt tokens
  per issue (we haven't verified this figure). That is minutes on this Mac and about 12.5 s on a server GPU.
- **For our cloud pipeline, generated tokens set the floor.** We measured 3.5–5.7 s per call, dominated by 225–770
  hidden thinking tokens that the CLI cannot turn off. With three calls in sequence, about 10 s is a floor whatever
  prompt tuning we do.

## 6. Can the goals be met?

The targets: accurate (top-1 ≥ 80%, ideally agent-level), fast (≤ 3–5 s), cheap (about $0), low memory (≤ 4–6 GB),
and offline if possible.

**Concept location ("where is X"): plausible with known methods. Confidence: moderate to high.**
- A strong teacher exists: a Haiku pick of 30 already gives 86% top-1 on held-out concept questions.
- The relevance is topical, where distilled small rerankers match their teachers (RankZephyr).
- A 0.15–0.6B cross-encoder trained on many teacher-labelled or git-derived pairs would cost about 1–3 s and under
  1.5 GB on this Mac.
- What's missing is proof on *our* queries and code. That is a learning-curve question (section 7).

**Change localization, cheap but cloud-assisted: mostly met.** 66% top-1 on new repos for about $0.025 and 14 s.
Literature suggests a trained open 7B listwise reranker could reach similar accuracy at about $0.01 on a rented GPU.
Getting faster means fewer sequential calls, or an API with thinking turned off.

**Change localization at agent level (≥ 78–80%) in one shot: unlikely with known methods.**
- A one-shot pipeline is capped by first-stage recall × selection × judgement. On the holdout, reaching 80% with the
  Sonnet finalist's 92% judgement would need, for example, 95% pool recall and 92% selection.
- We have 91% recall and 79% selection, and selection already uses an LLM.
- On post-cutoff LocBench, the best trained one-shot stacks report about 71–72% Acc@10, and LocAgent with Claude-3.5
  about 59%. Agents and trained rankers lose 15–20 points from SWE-bench to fresh data (for example, 77 → 59 and
  90 → 72), as we did from dev to holdout.
- Closing the rest of the gap needs adaptivity (re-searching after reading) or new evidence, such as history or
  structure with a selector.

**Change localization at agent level, local, fast and low-memory: no supporting evidence.**
- The known route to that accuracy needs either a 7B+ reasoning model reading many thousands of tokens, which is
  tens of seconds to minutes on this Mac, or an agent loop of several such reads.
- It would take a much better tiny first stage, or small models that reason much better than today's.
- That is a research bet, not an engineering task.

**Value inside agent workflows is bounded (Amdahl's law).**
- If localization is only part of an agent's work, and the agent must read the code to edit it anyway, a perfect,
  free search saves at most that part.
- TRAJEVAL (Kim et al. 2026): 60–69% of SWE-Agent and OpenHands failures already reach and edit the right
  functions.
- Our real-task A/B measured 3–7% savings.
- The strongest product case is therefore people navigating code, and agents asking concept-type questions.

## 7. A principled research agenda

Each item has a hypothesis, a prediction that could fail, and a stop rule. They are ordered by expected value per
effort, given the goals.

1. **Measure the query mix (no model calls).**
   - Label a sample of real csearch-style questions as concept or change.
   - *Prediction:* most product queries are concept-type. If so, optimize for concept location and report change
     localization separately.
   - *Stop rule:* if most are change-type, the cheap-local goal is mostly out of reach (section 6), and the product
     should be positioned as cloud-assisted.
2. **Add history, the missing evidence source (local, no training).**
   - Priors from the repo's own past: functions changed recently or often, functions co-changed with keyword hits,
     and functions fixed by past commits whose messages resemble the request (BugLocator's similar-reports idea).
     All of it uses only history before the snapshot, so nothing leaks.
   - *Prediction:* a gain on commit-message requests, which resemble past commit messages, and little on long
     issues.
   - *Stop rule:* under +3 points of top-5 coverage on a fresh holdout.
3. **Learning curve for a distilled local first-stage reranker.** This decides whether training is worth it.
   - Train a 0.15–0.6B cross-encoder (listwise if possible) on 2k, 10k and 50k pairs mined from git history in
     repos outside every test set. Labels come from git; harder negatives can come from LLM picks.
   - *Prediction from the literature:* accuracy keeps rising with data. Our 2.7k attempt sits at the start of that
     curve.
   - *Stop rule:* flat between 10k and 50k, or no beat over local search plus keywords at 50k.
   - Training fits the free cluster queue; scoring 100 candidates takes about 1–3 s on this Mac.
4. **Bounded adaptivity.**
   - One re-search round: the finalist may name identifiers or strings to look up, and the results are added before
     the final choice.
   - *Prediction:* it recovers some of the "not in the top 100" cases (5 of the agent's 13 extra wins), for one
     extra call.
   - *Stop rule:* no paired gain on dev larger than the 5-point noise floor, then confirmation on a new holdout.
5. **Only if agent assistance is the goal: measure the Amdahl bound first.**
   - From the existing A/B logs, measure what share of the agent's tokens went to finding code.
   - If it is small, no search improvement can make agents much cheaper.

**What to stop doing:**
- Embedder bake-offs and prompt tweaks judged on single dev runs. One run swings by about 5 points, more than most
  of the effects we chased.
- Any new configuration needs paired runs and a fresh holdout.
- The current holdout is spent.

## 8. Limits of this review

- Several literature numbers come from a model-extracted summary of a paper's second half rather than its verbatim
  tables. `SOURCES.md` marks each one; check before quoting externally.
- Benchmarks use different metrics:
  - SweRank and LocAgent: Acc@k with all targets in the top k.
  - Ours: any target in first place.
  - Compare trends, not raw numbers.
- SWE-bench results are inflated by memorization (Liang et al. 2025). Up to 76% of buggy files can be named from
  the issue text alone, against 53% outside SWE-bench. Prefer post-cutoff benchmarks (LocBench, ours).
- The hardware latency table is an estimate from published bandwidth and one third-party prefill measurement, not
  our own measurement.
- The concept-location numbers (86%) come from a 59-question held-out set labelled by an agent, which may bias them
  upward.

## Glossary

- **Recall@k / coverage:** share of questions whose answer is anywhere in the top k.
- **Top-1:** share with the answer first.
- **Bi-encoder:** request and code are embedded separately and compared as vectors. Fast, because code vectors are
  computed once.
- **Cross-encoder / reranker:** a model reads request and code together. More accurate, and the cost is paid per
  candidate per query.
- **Listwise:** the model sees several candidates at once and orders them. **Pointwise:** it scores each alone.
- **Distillation:** train a small model to imitate a big model's outputs or reasoning.
- **Supervised fine-tuning:** train on correct answers, such as the functions a commit changed.
- **Reinforcement learning (RL):** the model tries and is rewarded when right; used to teach brief reasoning.
- **Prefill / decode:** reading the prompt vs writing output. Prefill is limited by compute, decode by memory
  bandwidth.
- **Cascade:** cheap high-recall stage → expensive high-precision stage. Accuracy is the product of the stages.
