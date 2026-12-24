# Independent csearch review · 24 December 2026

The December changes switched local search to Granite Small, indexed more words, and lowered the
ranking of paths such as tests and examples. A separate experiment called F2 gives Haiku up to 100
candidates, then asks Sonnet to choose among five. Only the first set of changes runs in the CLI.

**Decision.** Keep the local changes on the branch. Protect upgrades before recommending them.
Complete the frozen comparison once, publish its limitations and check the research results against
the actual product before changing direction. The evidence supports neither a 90% product claim nor
a proof that 90% is impossible.

## What I could verify

I reviewed the changes from `0cb6e7b` through `b8924e0` and `1e3d9bc`, plus the working tree during
the confirmation run. I assumed one developer searching one repository on a laptop. I found **no
evidence of deliberate interference** in the reviewed paths. Intent cannot be established from a diff.

- No changes to the labeled Flask or Requests queries, gate cutoffs, public result schema, dependency
  lock, CI workflows or relay code in this comparison. Local hook changes resolve Graphify via PATH.
  The product still uses a pinned local model and has no generative query step or new graph dependency.
  The research scripts explicitly pass excerpts to Claude. They should stay separate from local search.
- Both runs of the full suite passed 110 tests with the cached real model, first with keys removed and
  then with dummy keys. The smoke and real [gate](../../evals/REPORT_G1.md) reports matched the tracked
  files byte for byte. The shipped configuration reached 33/52 in the first five vs 10/52 for ripgrep.
  On vocabulary gaps it reached 2/14 vs 0/14. The required lead is 15 percentage points. **G1 still fails.**
- The held-out metadata contained 62 distinct questions across 32 repositories, with no repository or
  thread overlap in the earlier benchmark files I checked. Title and full-message variants agreed on
  snapshots and targets. Existing committed labels remained byte prefixes of both expanded files.
  I found no duplicate judgment keys in the 4,412 screening and 812 pooled rows at review start.
  These checks cannot establish that every human judgment is correct or prove when the data was frozen.
- The chain finished at 01:07 EET. All five outputs covered the 62 frozen IDs. The input hashes held.
  For F2 the chain logged 61% first and 85% top-five matches to the maintainer
  targets. A different acceptable answer needs blind judgment. I did not open individual held answers,
  issue paid calls, create cards, change predictions or judge this set. Check HANDOFF for current progress.

### Completed sets only

I recomputed these totals from saved predictions, references and judgments. “Target” means a matching
file and symbol after mapping. “Accepted” includes the target and approved alternatives. Uncertain
answers count as misses. No unjudged alternatives or missing cost values in the rows below.

| Full question set | Method | Target | Accepted | Uncertain | Median seconds¹ | Mean USD¹ |
|---|---|---:|---:|---:|---:|---:|
| Development | F2 | 48/88 | 79/88 | 0 | 7.72 | 0.0252 |
| Development | Sonnet search | 50/88 | 78/88 | 2 | 8.60 | 0.1124 |
| Development | Haiku search | 50/88 | 75/88 | 1 | 11.45 | 0.0050 |
| Previously used fresh set | F2 | 49/86 | 65/86 | 13 | 7.83 | 0.0263 |
| Previously used fresh set | Sonnet search | 50/86 | 65/86 | 17 | 10.65 | 0.0534 |

¹ F2 sums the two timed calls per question before taking a median. References time the agent process.
The runs used concurrency. USD values are CLI estimates. The candidate cost less than Sonnet on both
sets and about five times as much as Haiku on development.

F2 won six questions and lost five to Sonnet on development, then won six and lost six on fresh.
That gives little evidence of superiority or equivalence. Counting all 13 uncertain F2 answers on
fresh as correct would raise 65/86 to 78/86. This is a sensitivity check. Changes in repository mix,
question difficulty and judging standards are confounded across sets.

## Must fix

1. **A failed forced rebuild discards the working index.** `src/csearch/core/engine.py:59–93`
   - The model upgrade path unlinks the database before walking files or loading the new model.
   - In a disposable repository I indexed one file with two chunks, then made the replacement embedder
     raise. Status showed the new model, zero chunks and no completion time. The source file was intact.
   - Build and close a sibling database, then replace the old one atomically after success. Test both
     embedding and write failures. Otherwise even a failed download can leave search unavailable.

2. **Partial results can look final.** `pool.py:55–82,125–157,187–208`
   - The pool discovers whatever results exist. It collapses duplicate IDs and treats missing rows as
     empty answers. A partial two-question fixture printed 1/2 with zero unjudged. Paired comparisons
     also treat unjudged alternatives as misses. Regenerating cards can replace the pending answer map.
   - Verify the expected methods and IDs before cards, protect pending cards and require complete
     judgments before final scoring. The chain stops on errors, but the scorer can be called separately.
     This defect did not explain the completed results above.

3. **The first mapped symbol can be a later citation.** `../2026-11-research/agent.py:97–113,140–145`,
   `pool.py:62–71`
   - Mapping drops lines outside indexed symbols. The pool takes the first survivor. In xarray issue
     9921 a later `calculate_dimensions` counted. In torchvision issue 8585 two C++ citations preceded
     the credited Python symbol. The separate line-based scorer retains the original positions.
   - Counting an unmappable first citation as a miss would move Sonnet from 78 to 77 accepted on
     development and from 65 to 64 on fresh. The Haiku promotion on development was already a miss.
     An unmapped citation could still be useful. Keep these results labeled “first mappable symbol”,
     preserve citation positions and report unmapped cases separately. Never silently rescore a frozen run.

4. **The proposed accuracy ceiling does not bound this task.**
   [Confirmation plan](../2026-11-research/LOG.md#L1673-L1696)
   - The formula `1 − share × (1 − 1/k)` assumes one uniformly hidden winning choice. Here several
     answers can earn credit. If 25% of questions have two equally acceptable answers the formula
     gives 87.5%, yet always returning either valid answer on those questions allows 100% overall.
   - Keep the planned error analysis. Report ambiguous cases and adjudication sensitivity separately.
     A ceiling for a fixed candidate list requires verifying which lists lack *any* acceptable answer.
     Judging only first results cannot establish that, much less a limit for every future search system.
   - The planned sample was at least 150. Even 56/62 clears 90% only as an observed proportion,
     with an approximate 95% Wilson interval of 80–95% assuming independent questions. Repeated
     repositories add dependence. Report the predeclared decision and uncertainty together.

5. **An old status can suppress the relay.** `scripts/relay.py:70–72,151–153`
   - The first standalone status anywhere in the file wins. The live entry lacked one. Status returned
     the Dec 5 DONE while the separate confirmation chain was running. Older stop logs also allow a STOP
     file as the cause, so those entries alone cannot establish why a past takeover stopped.
   - I restored the Live status and verified the reader returned IN_PROGRESS. Restrict parsing to the
     current checkpoint and test missing, repeated and historical values before unattended handoff.

6. **The default CLI fails the first-result acceptance check.** `src/csearch/core/search/fuse.py:86–88`,
   `tests/test_query.py:24–39,134–159`, AGENTS §14 step 3
   - On a clean copy of `tests/fixture_repo`, I indexed 13 chunks and verified a second index embedded
     zero. In three fresh processes, `parse configuration from environment` returned the module at
     `config.py:1–5` before the required function at `config.py:17–20`. JSON and schema version were valid.
   - The dense and keyword ranks were (1, 2) and (2, 1). Both receive 1/61 + 1/62. Chunk ID breaks the
     tie. The CLI tests inject a fake embedder that favors the target. The real-model test embeds one
     string. Neither exercises this combination. Both the tie rule and the fake predate the model switch.
   - Add the real acceptance test. Evaluate a general tie rule using retrieval evidence before insertion
     order. Otherwise the test suite can be green while the promised first jump lands on imports.

## Should fix

7. **Measure the path a user would run.** `../2026-11-research/run.py:94–132`,
   `../2026-11-research/pick.py:108–123`, `src/csearch/core/search/retrieve.py:12–43`
   - Research uses 100 ranks per method, code with path and name headers, implementation vectors,
     symbol deduplication and module filtering. The CLI uses raw chunk text, SQLite FTS and 40 ranks
     per method. Even `-n 100` yields at most 80 distinct chunks before overlap.
   - Adding 0.5 seconds to the median of two separately timed calls gives a proxy. It omits measured
     startup, retrieval, prompt preparation and output. My low-priority local checks shared the laptop
     for part of the run. The reported timing should carry that caveat.
   - With the model cached and the same tiny index, three separate `.venv/bin/csearch` queries took
     2.76, 2.59 and 2.58 seconds. The in-process engine took 2.31 seconds on first use, then a median
     14.4 ms across ten repetitions. Half a second is optimistic for a new CLI process on this laptop.
     These are fixture diagnostics. They cannot be added to F2 as a measured end-to-end time.
   - On spent data compare candidate coverage using the real CLI. Measure complete cold and warm
     searches, p50, p90, peak memory and index cost separately. Keep the predeclared proxy and both
     price references visible. Do not put generative calls into the v1 product.

8. **Zero lexical matches can reorder research results.** `../2026-11-research/run.py:115–132`
   - The top 100 include zeros when few terms match. With three functions, no matching terms and dense
     scores [0.2, 0.1, 0.9], I got row order [0, 2, 1]. The arbitrary lexical order beat the dense winner.
   - Skip zero lexical scores and missing vectors before assigning ranks in the next version. This
     particular lexical issue affected neither completed full-message set at depth 100. Minimum positive
     lexical row counts were 137 and 145. Product FTS already returns actual matches.

9. **Historical replay breaks on a clean build.** `product_eval.py:59–75,114–118`
   - Saved rankings still compare. Rebuilding the old `lexr` index raises AttributeError because
     `lexical.FtsDocument` was removed. Identify the compatible engine revision in the replay command
     and test a tiny clean replay. Reusing current keyword code for the old baseline would change it.
   - The historical metric credits line overlap. Full-question first hits improved from 8 to 17 of 44.
     Requiring the same file and symbol as a diagnostic gave 7 to 12. For example, a parent
     `BaseClient` chunk overlapped `BaseClient._merge_url`. Report the distinction explicitly.

10. **Confidence and cache identity still need guards.** `src/csearch/core/search/fuse.py:9–10,75–78,100–103`,
   `../2026-11-research/agent.py:150–155`, `../2026-11-research/embed.py:86–88`
   - Every returned rank contributes at least 1/100, the confidence floor. An unrelated query against
     a nonempty fixture still looked confident. Avoid routing on this flag until abstention is validated.
   - A changed question under an existing ID can reuse a stale agent answer or vector. Check the query,
     model and relevant inputs against saved fingerprints on resume. I found no actual mixed run.

11. **Align public status with the evidence.** `README.md:144–170`, `TICKETS.md` historical M1 section
    - The README still calls the baseline token overlap and describes real labels as future work.
      Link both generated reports with clear smoke and real-data labels. The old blocked entry needs
      reconciliation with the split report paths. Otherwise readers can mistake a toy result for readiness.

## Decision on architecture and next work

Keep the keyword and path changes. In the 44-question saved comparison with those held fixed, switching
models moved full-message first hits from 15 to 17 and left top-five hits at 25. The smaller pinned model
has 384 dimensions versus 768 and needs no custom remote model code. Its efficiency case is reasonable.
The data do not prove identical accuracy. The older model with the new ranking reportedly passed the gap
test by one additional hit. The shipped configuration still governs the gate. Keep product graph work blocked.

### Read-only check for the current judge

Run this from the repository root after `HELD_CHAIN_DONE`. It checks coverage without showing predictions
or touching the card map. It cannot verify the correctness of an answer or the completeness of judgments.

```sh
python3 - <<'PY'
from pathlib import Path
import hashlib, json
root = Path("experiments/2026-11-research/.work")
data = (root / "bench/lookup_held_ctx.jsonl").read_bytes()
if hashlib.sha256(data).hexdigest() != "c3bcd4fccfab3dff315f1c22ceec7863d0b6f63d369b6a4fab4784fb874d0f67":
    raise SystemExit("Unexpected question file")
ids = {json.loads(row)["id"] for row in data.splitlines()}
base = "model=granite-r2-small_fuse=rrf_w=1_prior=1"
for suffix in ("", "_pick=r90-f2-pick", "_pick=r90-f2-fin"):
    path = root / "runs" / f"{base}{suffix}.lheldc.json"
    rows = json.loads(path.read_text())
    if len(rows) != len(ids) or {r["id"] for r in rows} != ids:
        raise SystemExit(f"Check IDs in {path}")
for model in ("haiku", "sonnet"):
    cache = json.loads((root / f"cache/agent.claude-{model}-5-5.json").read_text())
    missing = sum(i not in cache or "locs" not in cache[i] for i in ids)
    if missing:
        raise SystemExit(f"{model} missing {missing} answers")
print("All five outputs cover the frozen question IDs")
PY
```

**Verdict.** Protect the old index and fix the real CLI acceptance failure first.
Validate the five expected outputs before blind judging and
resolve reporting issues before product claims. Compare product and research candidate coverage on spent
questions before paying for more model variants. Keep the live set isolated.

**Limits.** This was a local code and saved-output audit. I did not rejudge labels, repeat paid calls,
rebuild the old model, benchmark a clean 50k-line installation, inspect provider internals or monitor traffic.
Local test logs, report copies, input hashes and completed-set counts are under
`experiments/2026-11-research/.work/review-2026-12-24/`. Follow-up tests are in [TICKETS](../../TICKETS.md).
