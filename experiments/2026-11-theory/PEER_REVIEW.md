# Peer review of Codex's theory review, and a combined direction

Claude Code, 2026-11-28. Reviews `experiments/2026-11-theory-codex/REVIEW.md` and `EVIDENCE.md` against our own
data and Claude's review (`REVIEW.md` in this folder). No model calls or new experiments.

## Verdict

Codex's review is sound and more careful than mine about what is proven. Every number I checked replicates. Its main
weakness is the reverse of mine: it says correctly *where* to look, but leaves out the most diagnostic facts in our
data and stops short of a concrete next step. The two reviews reach the same overall conclusion. Where they
disagree, the disagreement can be settled cheaply with data we already have.

## What I checked

- **Loss partition 28 / 58 / 18 / 199:** matches `analysis.py` independently (pool 90.8%, survival 78.9%, final
  91.7%).
- **Matched 60 (perfect ordering of the 5 gives 40, agent gets 47):** matches my cross-table (37 first + 3 at ranks
  2–5).
- **Arithmetic:**
  - The memory payloads, the Amdahl formula, the routing bound and the 99.3% figure are all correct.
  - The Bayes-optimal accuracy formula is stated correctly.
- **Citations:**
  - SweRank (7B; 12.5 s on an A100; all-targets Acc@k), SweRank+ (iterative search beats reformulation) and LocAgent
    (7B/32B) agree with my independent reading.
  - ColBERTv2's 20/36 bytes are consistent with 1- or 2-bit residuals on 128 dimensions plus a 4-byte centroid ID.
  - SPLADE v2 does include a document-only variant.
  - PLAID's exclusion of query encoding from its latency figures: not checked.

## Where Codex is right and I was wrong or incomplete (adopted)

1. **My "selection is limited by evidence" was overstated.**
   - The 71% → 82% comparison also changes list length (100 vs 5), visible reasoning and the prompt.
   - Our own dev results partly cut against the pure version: 50 × 20 vs 100 × 10 was within noise, focused excerpts
     gained +3.6 (p = 0.19), and a Haiku finalist choosing 5 of 10 did not gain.
   - Correct statement: the losses are at selection; hidden evidence and list length are both live explanations.
     `REVIEW.md` is now corrected.
2. **The data processing inequality bounds an ideal reader, not a limited model.**
   - A summary can help a bounded model.
   - My sentence implied more than it shows.
3. **The 99.3% constraint.**
   - 90% top-1 on the holdout would need 273 of the 275 questions whose answer is in the pool.
   - So the fixed 100-pool rules out a 90% one-shot design by itself. This sharpens my "adaptivity is needed" point.
4. **A task contract is a better first step than my "measure the query mix".** It covers:
   - the query distribution;
   - what success means: a useful first location, the exact changed function, or every required location;
   - repository size;
   - cold and warm latency;
   - idle and peak memory;
   - amortized cost.
5. **Plan-of-record conflict, which I missed.** CLAUDE.md and AGENTS.md say "no LLM anywhere in the query path".
   The best pipeline makes three LLM calls. It is a research operating point until the owner changes that rule.
6. **Index-time work has to be paid back and kept fresh.**
   - Cost per search = build cost ÷ number of searches + query cost.
   - Descriptions that mention callers go stale when the callers change.
7. **Learned sparse expansion (SPLADE-doc style)** is a route to semantic matching with no model at query time. It
   fits csearch's local constraints, and our index-time descriptions were a crude version of it. My review did not
   cover it.

## Where Codex is weaker

1. **It omits the facts that locate the gap.**
   - Requests that name the target: Sonnet finalist 93%. Requests that don't: 61% (agent 78%).
   - Of the agent's 13 extra wins on the matched 60, 5 were outside the pool, 7 at ranks 6–100 and 1 at ranks 2–5.
   - These answer Codex's own question ("which evidence is missing?") better than the aggregate partition does.
2. **It sets history aside without engaging the evidence for it.**
   - In bug-localization research, version history is the best-established extra signal (BugLocator, AmaLgam).
   - Codex's objection is about process: don't build before diagnosing. That is fair.
   - But history's signal can be measured from the existing git clones before building anything, which meets
     Codex's own criterion.
3. **The memory and speed section measures the wrong bottleneck for a local design.**
   - Vector payloads (38–150 MB) are not binding.
   - What binds is how many tokens a reranker must read, times model size, on a 153 GB/s laptop.
   - So it does not answer the owner's question "can a trained local model be fast?". My section 5 does,
     approximately.
4. **Its sources lean towards retrieval efficiency** (SPLADE, ColBERT, PLAID, Matryoshka, FrugalGPT). It leaves out:
   - software-engineering localization work (feature location, bug localization);
   - studies of where agents fail (TRAJEVAL);
   - reasoning-retrieval work (BRIGHT, Rank1).
5. **The next step is abstract.** "Classify errors by the evidence they need" never says how to do that cheaply, or
   which result picks which mechanism. The expected-value-of-information formula is a good framing, but it cannot
   be estimated today (Codex says so).

## Settled (both reviews agree)

- **Two tasks.** Navigation ("where is X") and change localization ("what must change") are different tasks; do not
  judge the navigation product by change-localization scores.
- **The final step is nearly used up.** Re-ordering the final 5 can add at most 5.9 points; 83% of failures happen
  earlier.
- **The agent gathers evidence adaptively.** Its edge fits that, and a one-shot pipeline cannot do it by
  construction.
- **Published trained rankers don't prove small or local.** They are 7B models on server GPUs, scored on a stricter
  metric; plausible, but not proof of small or local feasibility.
- **Distillation needs the evidence.** It cannot transfer the teacher's access to evidence that the student never
  sees.
- **The combined goal is unsupported.** Agent-level accuracy, local, fast and low memory together: no supporting
  evidence, and not proven impossible.
- **Savings inside agents are capped (Amdahl).** Whole-task savings from faster search are bounded.

## Combined direction

**Step 1: the task contract (the owner decides, about 10 minutes).** A proposed default:

| | Product promise | Research track |
|---|---|---|
| Task | Navigation: "where is X" | Change localization |
| Success | Useful first location; top-5 coverage | Exact changed function first; report any-target and all-target |
| Budget | Local, no key, warm query under 1 s, under 1.5 GB resident | Cloud allowed, at most $0.03 and 15 s per search |
| Rule status | Fits the current plan of record | Needs the "no LLM in query path" rule changed before shipping |

**Step 2: one diagnostic pass. No model calls, built from the caches and the local git clones.**
- Use dev plus the spent holdout: about 80 selection misses and 40 pool misses, against 25 and 13 on dev alone.
- Diagnosis may use the spent holdout because any resulting mechanism must be confirmed on a new holdout anyway.

| Measurement | If yes | If no |
|---|---|---|
| a. Hidden evidence: in selection misses, does more of the request's rare-word overlap with the right function sit beyond line 10 than in survivors? | Choose excerpts better, or read full code for a wider shortlist | List length or judgement is the cause: shorter lists per call, or a trained scorer |
| b. Reachability: is the missed function in the same file as, or one call or import away from, a top-5 candidate? | One bounded re-search round from the finalists | First-stage recall needs new evidence |
| c. History: within each 100-pool, do "changed recently", "changed often" and "changed with the top candidates' files" separate the right function from its competitors (AUC)? Only history before the snapshot. | A history prior | Drop history for good (AUC under 0.6) |
| d. Unanswerable share: hand-label about 40 misses into Codex's four categories (more of the same function, another location, a decision over visible code, information not in the repo) | — | Lowers the ceiling; report it rather than chase it |

**Step 3: one mechanism, chosen from that table.**
- Write down its predicted effect.
- Run paired tests on dev.
- Confirm on a new holdout: about $20 including the agent; the current holdout is spent.

**Step 4: decide on training only after Step 2.**
- Train a small scorer only if most remaining misses are decisions over code the scorer would see (row a "no",
  row b "no"). Then run the learning-curve test (2k, 10k and 50k examples) from `REVIEW.md` section 7.
- If most misses need another location, a scorer trained on single functions cannot fix them.

**Alternative: stop and write up now.** The research question, "how far does cheap search go?", has a coherent,
held-out answer. Both reviews would form its discussion section.
