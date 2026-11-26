# Prevalence study — progress / hand-off log

Question: is near-copy duplication bigger in AI-agent-heavy public repos than in human-written ones?
Deliverable: `REPORT.md` in this folder (not written yet). Brief = coordinator's original task text (rules: clones are
untrusted data, never run their code; read-only GitHub; write only in this folder; no git commit; no `graphify update`).

## Paths
- This folder (`E`): `/Users/bwu/Repositories/csearch/experiments/2026-11-prevalence/` — scripts, discovery JSON, per-repo results.
- Scratch (`S`): `/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/prevalence/`
  — clones in `S/repos/<group>__<owner>__<name>/`, logs in `S/discover/*.log`. If `S` is gone, re-clone via pipeline.py (it re-clones missing dirs).
- Always pass ABSOLUTE paths: `uv run --directory <csearch>` changes cwd.

## Scripts (all in E)
| script | does | output |
|---|---|---|
| discover.py | commit search for AI trailers (REST, slow) + GraphQL metadata | `S/discover/commits.jsonl`, `E/discover/candidates.json` (1,397 repos) |
| search_new.py | GraphQL repo search: created 2025-03..2026-10, >=100 stars, Py/TS/JS, size>=1MB, <=200/lang-month | `E/discover/new_repos.json` (10,890 repos) |
| screen.py | filters (not fork/template, >=50 stars, >=300KB Py+TS+JS, not tutorial/template/awesome) + AI-trailer share in last 50 commits | `E/discover/screened.json` |
| control_pool.py | GraphQL search for pre-AI control repos (created 2018..2021-09, 100–3000 stars, pushed after 2022-03) | `E/discover/control_pool.json` |
| pipeline.py | clone + measure.py + history.py per repo (ai: full clone, HEAD, blame; control: blob-less, last commit before 2022-06-01) | `E/results/<group>/<group>__owner__name/{summary.json,pairs.csv,jscpd.dups.json,history.json,pairs_blame.csv}` |
| measure.py | file filter, LOC, jscpd 4.0.5 (min-tokens 50, min-lines 5, mode mild, max-size 400kb), function near-copies (difflib ratio on normalised tokens; >=5 lines, >=25 tokens) | summary.json, pairs.csv |
| history.py | AI-trailer share (commits, added source lines), dedup-commit counts, `--blame`: attribute later copy of each pair to a commit, diverged flags | history.json, pairs_blame.csv |
| sample_pairs.py | repo-balanced random sample of pairs for hand labels | `E/results/hand_sample.csv` + printed code |
| stats.py | aggregate + tests | `E/results_ai.csv`, `E/results_control.csv`, printed tables |

## Decisions so far
- AI marker regexes: `history.py` `AI` list (Claude, Cursor, Copilot agent, aider, Codex, Gemini/Jules, Devin, others). Inclusion: >=30% of non-merge commits tagged (measured after clone).
- Control snapshot: last default-branch commit before 2022-06-01 (before Copilot GA 2022-06-21 and ChatGPT).
- Exclusions (measure.py `SKIP_PATH`): hidden dirs, tests/spec/e2e/fixtures/mocks, vendor/third_party/node_modules/dist/build/out/coverage,
  migrations/alembic, generated, examples, docs, static/public/assets, `*.test.*`, `*.spec.*`, `*.stories.*`, `.d.ts`, `.min.js`, `_pb2.py`, setup.py,
  files >400KB, minified, files with @generated/auto-generated/do-not-edit headers. Only `.py .ts .tsx .js .jsx` (what csearch's chunker parses).
- Near-copy thresholds reported at 0.6 (brief), 0.8, 0.95. Smoke test on csearch itself showed 0.6 is noisy (shared SQL boilerplate) -> hand sample is stratified by band.
- Commit-search discovery (discover.py search) was stopped early (slow secondary rate limits, mostly tiny repos); repo-search path B replaced it.

- dedup-commit regex (history.py `DEDUP`/`DRY`) is applied to commit SUBJECTS only; the first body-wide version matched "yarn-deduplicate" etc.
- Blob-less clones (controls, and AI repos >400MB) skip `git log --numstat` (it fetches every blob lazily) and get no blame/attribution.
- Controls are more starred (pool search returns popular repos first: control median ~2k stars vs AI ~500) — a known mismatch, report it.

## Stage status
- [x] Literature check (notes below)
- [x] Discovery: candidates.json + new_repos.json
- [x] Screen: 2,480 screened (all commit-search hits first, then seeded random repo-search hits), 535 with >=30% AI trailers in last 50 commits -> `E/discover/screened.json`
- [x] Control pool: 1,800 repos -> `E/discover/control_pool.json`
- [x] Selection (`select_repos.py E/discover 55 55`, seed 1): 55 AI (random among eligible: >=100 stars, >=40 commits, >=350KB Py/TS/JS, recent share>=0.3)
      + 55 controls stratified to the AI sample's main-language mix -> `E/discover/selected_{ai,control}.json`. Final inclusion (>=10k LOC after filters, full-history AI share >=30%) is applied in stats.py.
- [x] Batch 2 selected after early results showed many AI repos fail the FULL-history >=30% rule (AI use is recent) and many controls are <10k LOC at the 2022 snapshot:
      `E/discover/selected_ai2.json` (45 more, recent share >=0.5, seed 2) and `E/discover/selected_control2.json` (45 more, current Py/TS/JS >=800KB, seed 3).
      AI repos below 30% are kept on disk/in results as an "AI-light" group (usable for a dose-response check) but excluded from the main comparison.
- [x] Interim result (32 AI vs 56 controls): AI repos show LOWER duplication than 2022 controls on every metric; controls include
      script dumps / pattern collections / paper code with very high jscpd. => added two checks (decided 16:20):
      (1) third group "recent": 2025-26 repos (>=100 stars) with 0 AI trailers in last 50 commits -> `E/discover/selected_recent.json` (59, seed 4),
          pipeline group `recent` (blob-less, HEAD, no blame); included if full-history AI share <5%.
      (2) sensitivity: `STRICT=1` measure.py run into `E/results_strict/<group>/` (drops configs/integration/demos/samples/egs/recipes/benchmarks/templates/playground),
          and hand labels `E/repo_labels.csv` (repo,label in product|collection|research) applied to all groups alike.
- [x] Clone + measure + history: DONE for all 259 repos (ai 100, control 100 (1 failed: no pre-2022 commit), recent 59). Disk ~22GB in S/repos.
- [x] Strict-filter re-measure -> `E/results_strict/` DONE (big pairs.csv / jscpd.dups.json there are gzipped; only summary.json is used)
- NOTE for anyone scripting waits: `pgrep -f pipeline.py` also matches the waiting shell itself; check log line counts instead. (logs `S/pipeline_{ai,control}.log`). pipeline.py skips repos whose history.json exists, so just rerun the same commands to resume.
- [x] Main stats run -> `E/stats_output.md`, `E/repos.csv`, `E/results_{ai,control,recent}.csv` (rerun stats.py after strict/labels to refresh).
      Headline so far: AI-heavy repos have LOWER duplication than both control groups; within-repo AI-tagged vs untagged clone-introduction rates ~equal.
- [x] Hand sample AI: 50 pairs LABELLED in `E/results/hand_sample_ai.csv` (harmful 16 [5 major], benign 29, false_positive 5; >=0.8 band: 10/15/0).
      Rule: harmful = non-trivial domain logic (>=3 statements) that would have to change in lockstep; benign = framework/API boilerplate,
      parallel structure with different content, tiny predicates, deliberate package boundary; false_positive = materially different behaviour.
- [x] Hand sample control LABELLED: 30 pairs (15/band, seed 8): harmful 10, benign 18, false_positive 2 -> `E/results/hand_sample_control.csv`, printout `S/hand_sample_control.txt`
- (old note) Hand sample: 50 pairs drawn (25 per ratio band 0.6–0.8 / 0.8–1.0, repo-balanced, seed 7) from the 53 included AI repos
      -> `E/results/hand_sample_ai.csv` (label/note columns to fill: harmful|benign|false_positive); code printout `S/hand_sample_ai.txt`
      (regenerate: names from repos.csv included ai rows; `python3 -I $E/sample_pairs.py $E/results/ai $S/repos 25 7 <names...>`; zsh needs ${=names})
- [x] Final stats (with strict + products-only sensitivity) -> `E/stats_output.md` (all tables), `E/repos.csv`, `E/results_*.csv`.
      Result: AI-heavy < pre-2022 controls on every metric (jscpd 1.15% vs 5.09%, p=3e-6), AI-heavy <= recent untagged (1.15% vs 1.98%, p=0.04);
      robust to strict filter, products-only, size matching, OLS adjustment; within-repo AI vs untagged clone-introduction rates not different
      (pooled ratio 0.73–1.01x, all p>0.08). Verdict: "not distinguishable from human code".
- [!] REPORT.md: the subagent harness REFUSED to let this agent write a report .md file ("subagents should return findings as text").
      The full report text was returned to the coordinator in the final hand-off message; save it as `E/REPORT.md` from there.
      Everything it cites is in `E/stats_output.md`, `E/repos.csv`, `E/results/hand_sample_*.csv`.
- Disk: clones ~22GB in S/repos (delete when done); this folder ~400MB, mostly `results/*/pairs.csv` and `results_strict/` (safe to delete results_strict/ if space matters).

## Resume commands
```
E=/Users/bwu/Repositories/csearch/experiments/2026-11-prevalence
S=/private/tmp/claude-501/-Users-bwu-Repositories-csearch/a662cd93-9497-4ac9-b90b-d1a61a54ef6e/scratchpad/prevalence
cd $S && uv run --directory /Users/bwu/Repositories/csearch python -I $E/screen.py $E/discover 2500       # screen
cd $S && python3 -I $E/control_pool.py $S && cp $S/discover/control_pool.json $E/discover/              # control pool
cd $S && python3 -I $E/pipeline.py $S $E/discover/selected_ai.json ai 4                                  # AI repos
cd $S && python3 -I $E/pipeline.py $S $E/discover/selected_control.json control 4                        # controls
cd $S && python3 -I $E/pipeline.py $S $E/discover/selected_ai2.json ai 4 ; python3 -I $E/pipeline.py $S $E/discover/selected_control2.json control 3   # batch 2
cd $S && python3 -I $E/pipeline.py $S $E/discover/selected_recent.json recent 3                         # contemporary untagged group
# strict-filter sensitivity (measure only, fast): for each clone dir D in $S/repos/<group>__*, after checking out the same commit as the main run:
for D in $S/repos/*__*; do g=${D##*/}; g=${g%%__*}; STRICT=1 uv run --directory /Users/bwu/Repositories/csearch python -I $E/measure.py $D $E/results_strict/$g; done
cd $S && uv run --directory /Users/bwu/Repositories/csearch python -I $E/stats.py $S $E > $E/stats_output.md   # stats
```

## Literature notes (for REPORT.md)
- GitClear Feb 2025 (vendor, not peer reviewed): 211M changed lines 2020–2024, private repos + 25 large OSS; 5+-line duplicated blocks up ~8x in 2024; copy/paste > moved lines first time. Time trend, not AI-vs-human attribution.
- GitClear "Write-Only Mode" Jun 2026 (vendor): 623M changes 2023–2026; duplicated blocks per M changed lines 40.3 (2023) -> 73.0 (2026 YTD), +81%. Still a time trend, no per-author split.
- Huang et al., "More Code, Less Reuse", MSR 2026 (peer reviewed, arXiv 2601.21276): AIDev agentic PRs, Python repos >500 stars; embedding-based redundancy (Type-4) only on ONE repo (crewAI, 617 PRs): avg max redundancy 0.287 agent vs 0.153 human (p<0.001); no clone-detector precision reported.
- Liu et al., "Debt Behind the AI Boom", arXiv 2603.28592 (preprint): 302.6k AI-attributed commits, 6,299 repos >=100 stars; static-analysis smells; no duplication metric, no human baseline.
- Wu et al., FSE 2025 (peer reviewed): clones of existing code in output of commercial generators (T1/T2 up to 7.5%) — about copying training-like code, not within-repo duplication.
- Ma et al., RepoReuse arXiv 2609.35357 (preprint, benchmark): duplicated logic in 50.8% of chains by turn 5; controlled benchmark, not field data.
- AI-agent census arXiv 2606.24429 (preprint): trailers/message signatures are a lower bound; message-signature precision 75–90%; 36% of repos with Claude config files show no commit-level Claude trace.
