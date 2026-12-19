# Peer review of Claude's research and a combined direction

Codex, 2026-11-28. Research review only: no new inference, training, retrieval experiment, or product change.

Reviewed Claude's [REVIEW](../2026-11-theory/REVIEW.md), [SOURCES](../2026-11-theory/SOURCES.md),
`analysis.py`, and his subsequent [peer review](../2026-11-theory/PEER_REVIEW.md) of my independent report.
This synthesis supersedes recommendations in my [original review](REVIEW.md) where they differ. Both original
reviews are preserved. Claude had already corrected part of his evidence-bottleneck argument when I reviewed
the latest text; the remaining qualifications below still matter.

## Verdict

**A useful research synthesis, with substantive revisions needed before it becomes an implementation plan.**
Claude is strongest on the distinction between finding functionality and locating an edit, the stage-by-stage
loss accounting, the agent comparison, and the cost of reading code with a local model. I agree that another
embedding-model sweep is unlikely to answer the important questions.

I disagree with the numerical accuracy ceiling, the claim that adaptivity or new evidence is necessarily
required to reach agent-level accuracy, and history's position as the next implementation priority. Some cited
theory is misinterpreted. Several plausible explanations are presented as established causes.

My revised recommendation: **keep fast, source-grounded navigation as the provisional product hypothesis;
make the next research deliverable a small, evidence-backed audit of existing failures.** Use that audit to
choose one mechanism. Do not start another training sweep, history implementation, or agent loop yet. Navigation
is a better fit to the current contract, but its demand and achievable local accuracy still need evidence.

## What I reproduced and endorse

Running `python3 experiments/2026-11-theory/analysis.py` reproduces Claude's cascade, named-target split, and
matched-agent cross-table. The [cached evidence](EVIDENCE.md) also independently establishes:

| Outcome on 303 held-out requests | Count |
|---|---:|
| No acceptable function in the initial 100 | 28 |
| Acceptable function in 100, discarded before the five finalists | 58 |
| Acceptable function in five, final ordering wrong | 18 |
| Correct function first | 199 |

These categories describe **where** the current pipeline loses answers. Reordering the same five can recover
at most 18 requests, or 5.94 percentage points. Consequently, tuning only the final reader has limited headroom.

The matched 60-question comparison is more informative than comparing aggregate scores from different sets.
The agent wins 13 cases the pipeline loses; 7 targets are at ranks 6–100, 5 are outside the pool, and 1 is already
in the final five. The pipeline wins 3 cases the agent loses. This supports investigating candidate preservation
as well as acquisition. It does not identify which agent capability caused the difference.

Claude's distinction between navigation and change localization should remain. They ask for different relevance
judgments. However, neither is uniformly easier: navigating an unfamiliar behavior can require several files,
and a change request can directly name the correct function. We should record the task, explicit identifiers,
context needed, and acceptable output separately rather than making one binary label explain every difficulty.

## Substantive corrections

### 1. The embedding theory does not establish the claimed repository-size law

Claude's section 3.2 interprets the expressions `exp(-Theta(d/n))` and `exp(-Theta(d/log n))` as repository-size
effects. In the cited paper, **n is document length**, and the event concerns **one randomly sampled negative**
outscoring a relevant document, under a toy model with a one-token query. It is not the probability that any
negative in a repository of n functions wins. Corpus-size experiments are separate evidence.
[Archish S et al., section 1.1](https://arxiv.org/html/2603.29519v1).

This matters for the proposed remedy: document length motivates investigating representation and chunk
composition; it does not by itself justify a repository-size scaling conclusion or a multi-vector migration.

The Weller citation also needs its qualifications restored. In the current v2, the theorem assumes a fixed
positive separation margin and requires every possible top-k subset to be realizable. The often-cited 512-dimension,
500k-document point is extrapolated from a fitted polynomial of optimization experiments, not a measured universal
threshold. Neither result diagnoses our observed misses. Claude correctly says dimension is not an established
binding constraint here. [Weller et al., sections 3–4](https://arxiv.org/html/2508.21038v2).

### 2. The published accuracy metrics are not ordered the way the review says

Claude calls SweRank's all-target Acc@k stricter than our top-1. It is stricter than any-target accuracy **at the
same k**, but all-target@10 and any-target@1 are not ordered. If the two targets rank 2 and 3, all-target@10 passes
and any-target@1 fails. If they rank 1 and 11, the reverse holds.
[SweRank's metric definition, Appendix C](https://arxiv.org/html/2505.07849v2).

Therefore its reported 71–72% on another dataset cannot establish that our 78–80% any-target@1 goal is unlikely.
The models, repositories, queries, and scoring rules also differ. Published results support specialization and
expose tradeoffs; they do not provide a directly transferable score forecast.

### 3. Neither an 85–95% ceiling nor the necessity of adaptivity follows

An agent's measured score is evidence of achieved performance, not an upper bound. A lenient judge measures a
different success criterion. Together they do not estimate the Bayes-optimal accuracy of the strict task.
Ambiguous requests and incidental commit edits are real concerns; an audit can document specific examples,
without inventing a numerical ceiling for the whole distribution.

Claude's peer review also says the fixed 100-pool rules out a 90% one-shot design. Its actual finite-sample ceiling
is **275/303 = 90.76%**. Reaching 90% needs 273 of those 275 cases right: extremely demanding, but not mathematically
ruled out. Reaching 80% needs 243/275, or 88.4%, combined success after pool retrieval. Whether a cheap model can
do that is unknown. The current five-candidate ceiling, 71.6%, is the one that rules out 80% for mere reordering.

Likewise, a contextual pointwise scorer could in principle make the right decisions; listwise comparison is not
a theorem-level requirement for change localization. Adaptive search is a supported candidate mechanism, not a
proven prerequisite. SweRank+ supplies empirical support for iterative retrieval in its setting, without proving
necessity in ours. [SweRank+](https://arxiv.org/html/2512.20482v1).

### 4. The evidence-bottleneck correction is welcome but incomplete

Claude now acknowledges that the finalist comparison changes list length, prompt, and reasoning settings along
with code exposure. That is correct. The table still labels the loss as a ten-line information bottleneck, and
the later statement that the gain therefore comes from evidence remains too strong. Failed voting does not
isolate the effect of additional code. Sampling variance can also arise from distractors, prompt sensitivity,
or weak decision boundaries despite sufficient visible evidence.

There is a small implementation qualification too: `finalists.py:prompt_for` defaults to 150 lines and caps each
function at 8,000 characters. It provides substantially more code, not necessarily a complete function.

The named-target split is useful and was missing from my review: on all 303 cases the pipeline gets about 93%
when a target is named and 61% otherwise. On the matched 60, however, there are just **five named-target queries**;
both systems score 4/5, with one exclusive win each. Among the 55 unnamed cases the agent wins 43 and the pipeline
33. Thus the observed *net* advantage is on unnamed targets; this is not proof that the agent has no advantage
on named requests in general or that adaptivity caused the difference.

Also, `build.py:tags_for` computes `names_target` using the gold function name. It does not mean the query contains
no code identifiers, and it cannot directly serve as a deployable routing rule. Any router needs observable
features and separate validation.

### 5. Hardware arithmetic is useful as a budget, not a feasibility proof

Claude is right that my vector-size table does not answer the dominant cost of a large query-time reader. His
prefill/decode distinction makes the tradeoff clearer. But extrapolating one decoder's throughput linearly by
parameter count to a 150M cross-encoder is not a reliable latency estimate. Sequence length, attention, batching,
precision, kernels, and startup all change. Aggregate tokens over several ranking windows are also not one
simultaneously resident context.

The quoted 579-token/s benchmark is secondary evidence from an earlier MLX setup, not a measurement of our
implementation on this machine. Apple's own report gives workload-specific M5 results and reports 5.61 GB for
its 4-bit Qwen3-8B test. That shows why weights alone understate memory, while also making “doesn't fit this
laptop” too broad: missing a chosen memory or latency budget is different from being unable to run.
[Apple's M5/MLX measurements](https://machinelearning.apple.com/research/exploring-llms-mlx-m5).

SweRank's 12.5-second result uses a 7B reranker on an 80 GB A100, so it does not establish laptop feasibility.
Its 78,409 prompt tokens are reported per issue. These support budgeting the reading work; they do not prove
an exact minimum laptop latency. [SweRank, Appendix G](https://arxiv.org/html/2505.07849v2).

My conclusion remains: neither review establishes the joint accuracy, speed, cost, and memory target. Better
engineering may move a measured operating point; the literature does not guarantee where it will land.

### 6. History deserves consideration, but not automatic priority

Claude is right that I gave classic localization work too little attention. Sisman and Kak explicitly model
file-level priors from modification and defect histories and combine them with textual retrieval. This is a
principled, inexpensive-at-query-time signal, not an arbitrary new model choice.
[Sisman and Kak, 2012](https://engineering.purdue.edu/RVL/Publications/bsisman2012_v2.pdf).

However, AmaLgam's advertised improvements combine history, similar reports, and structure, and are measured on
bug-report-to-file localization. They are not the isolated effect of adding git history to our function-level
pipeline. [AmaLgam's author repository](https://ink.library.smu.edu.sg/sis_research/2419/).

For general navigation, change frequency may favor actively edited files over stable correct code. Similar old
issues may be useful but need issue data and reliable links. Function renames, shallow clones, extraction costs,
and refresh costs remain. “Local” does not mean free. Restricting commits to the snapshot's past is necessary,
but ancestry, duplicate tasks, reverts, and train/test overlap still need attention before claiming no leakage.

I support a small retrospective signal check if history is available and the workload is change localization.
I would not build it before inspecting the larger shortlist-loss category. A weak simple prior also does not
disprove all uses of history. Product history search remains outside the current v1 scope.

### 7. A training learning curve and a five-point stop rule are premature

A failed 2.7k-example run does not show that more data cannot help. It also does not establish data starvation
as the cause. Wrong supervision, hard negatives, missing context, optimization, and transfer are alternatives.
Git edits label interventions; unchanged functions are not automatically irrelevant to a navigation query.
We must align the labels and the evidence available to teacher and student before committing to 50k examples.

An identical rerun changing accuracy by five points is evidence of instability, not a universal five-point
significance threshold. Paired uncertainty, repeated model sampling where needed, and variation across repos
matter. Smaller effects can be real; larger effects can still be noise. Select a mechanism on development data,
freeze it, then use a new holdout for confirmation. Every exploratory configuration need not consume a fresh
holdout. Existing spent holdout data can support diagnosis but cannot become fresh confirmation again.

## How I would revise the combined diagnostic plan

Claude's new peer review improves on both original agendas: one no-model diagnostic pass before implementation.
I adopt that ordering, with three changes to the proposed tests:

- **Rare-word overlap beyond line ten is only a proxy.** A negative result does not establish a list-length or
  judgment problem: relevant evidence may use different vocabulary. A positive result can merely reflect length.
- **Reachability is an availability bound.** Being near a finalist does not show that a practical search policy
  can pick the correct edge cheaply. Record the lead that would justify following it, and the competing neighbors.
- **History AUC is not the deployment objective.** It can screen a particular prior, but neither high AUC proves
  improved top-k ranking nor AUC below 0.6 warrants dropping history forever. Query-independent popularity can
  correlate with the labels while adding nothing conditional on the existing ranking.

The concrete next deliverable should be a **casebook of discriminating evidence**, not another leaderboard:

1. Use all 13 agent-only wins and all 3 pipeline-only wins in the matched sample. Add a reproducibly selected
   sample of about 24 other shortlist/pool misses across repositories. Include the contrasting successes to
   avoid explaining every failure with a feature that successful cases share.
2. For each case, preserve the request, repository revision, stage ranks, actual prompt excerpts, target, and
   strongest incorrect candidate. Identify the smallest source span or relationship that distinguishes them.
   Check existing agent traces for whether it actually used that evidence. An initial source-reading judgment
   should be made without inspecting the gold edit where practical; record uncertainty and later disagreements.
3. Classify the evidence as hidden in the same function, elsewhere in current code, already visible but
   misjudged, or not established from the available request/repo. Allow mixed and unresolved cases. Do not call a
   case intrinsically unanswerable simply because a reviewer cannot solve it.
4. Record the cost of exposing that evidence: additional tokens, candidates, file reads, and any history needed.
   These are descriptive measurements, not new retrieval scores or changes to ground truth.

This is a qualitative mechanism audit, not a representative estimate of the whole task's accuracy ceiling.
It can justify one narrowly targeted follow-up; it cannot causally prove the follow-up will succeed.

| Predominant finding | First mechanism worth testing later | What would weaken it |
|---|---|---|
| Correct candidates are discarded despite a small discriminating span in their code | Query-conditioned evidence selection or a scorer seeing that span | Controlled exposure of the span does not improve selection |
| Required evidence is elsewhere and there is an identifiable lead from retrieved code | One bounded evidence-acquisition step | Leads are too ambiguous or costly to follow within budget |
| Sufficient discriminating evidence is already present | Task-aligned compact joint query/code scorer | No gain over the baseline at matched context and budget |
| The request does not distinguish the reference edit from reasonable alternatives | Report ambiguity and useful starting locations separately | Independent review finds sufficient existing evidence |

I give the **first row priority for investigation**, because shortlist losses are the largest counted category,
not because we have already established their cause. The casebook may overturn that priority. Index-time semantic
expansion or late interaction remain alternatives if the audit points to first-stage matching; they are not an
additional simultaneous experiment queue.

## Product direction and decision sequence

**First, write one explicit task/resource contract.** My preferred hypothesis is natural-language navigation
returning useful source locations, with a zero-key local baseline. Measure exact rank-1, useful top-5, and change
localization separately. Do not redefine the existing benchmark labels to make the product look better.
Check a small sample of actual intended user queries before concluding that navigation is the main demand.

Use the current warm-query target as the reference until the owner changes it; AGENTS.md specifies under 500 ms
p50 for the M2 workload. Neither my subsecond framing nor Claude's 3–5-second target is an approved replacement.
Add explicit cold latency, p95, resident/peak memory, corpus size, indexing time, and amortized cost to the decision.
Warm-model results alone do not solve a fresh CLI process's startup cost, and a daemon is currently out of scope.

**Second, complete the casebook above.** This is the immediate recommendation. It uses existing artifacts and
source reading, and produces a reviewable explanation before spending on another method.

**Third, select one mechanism and define its counterfactual.** Keep candidates, model, prompt, and budget fixed
where they are not the tested variable. State what outcome would reject the explanation. Only then run a paired
development test and a frozen new-holdout confirmation if it is promising. Do not begin with a 2k/10k/50k training
curve unless the evidence audit specifically supports a learning problem.

**Keep optional deeper investigation as a separate research operating point.** Hosted inference may be a sensible
accuracy/cost choice if the owner values it, but the existing three-call pipeline is neither subsecond nor the
current v1 product. AGENTS.md prohibits generative LLMs in the v1 query path; it does not prohibit every neural
model or query embedding. No product Graphify adapter work is unblocked by these research results.

Finally, neither failure attribution nor Amdahl's law establishes demand for a human navigation product. Amdahl
bounds savings when the rest of the workflow stays fixed; better evidence can also change downstream work.
Our measured 3–7% whole-task savings are stronger evidence about the tested agent workflow than an assumed
localization cost fraction. An agent-efficiency claim needs an end-to-end result, not just better retrieval.

## What changed in my own view

I accept Claude's criticism that my original recommendation was too abstract, omitted the named-target and
agent cross-table diagnostics, underdeveloped historical evidence, and did not budget reranker reading precisely
enough. Those are addressed here. I also soften my navigation-first product conclusion to a testable hypothesis:
our current task contract favors it, but our experiments have not established user demand.

I am **less pessimistic than Claude about what one-shot ranking could achieve**, because the reported results do
not establish its limit. I am **more cautious about promising that a tiny local model will achieve it**, because
large trained rankers and extrapolated hardware tables do not establish that transfer. Both positions support
the same next action: identify the cheapest discriminating evidence, then test one way to use it.

Validation: reproduced cached counts; checked tag construction and finalist truncation; read primary theory,
localization, metric, and hardware sources linked above. AmaLgam's linked abstract supports the stated scope and
combined comparison; its full download returned 403, so I do not claim to have audited its full evaluation.
No new benchmark results, pytest run, or Graphify update: the changes are research documentation only.
