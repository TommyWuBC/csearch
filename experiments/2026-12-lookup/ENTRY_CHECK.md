# Does lifting the entry-file penalty transfer?

Generated with `fusion_audit.py entry-report <research .work>`. Historical questions
were used in earlier research. No repository name overlaps the discovery set.
Small includes every snapshot with at most 200 files in its source manifest.
Stress adds only larger snapshots with an answer in a file weighted 0.6.
After memory exhaustion on Next.js, both stress indexes used batches of up to four
with GPU allocation limits. See the research record for settings and checks.
Rows are separate. ldevc repeats ldev with context. ltest has titles only.

| Group | Form | Questions | Repos | Eligible labels | Scored |
|---|---|---:|---:|---:|---:|
| Archive | ldev | 88 | 27 | 0 | 25 |
| Archive | ldevc | 88 | 27 | 0 | 25 |
| Archive | ltest | 89 | 42 | 4 | 14 |

Identical top 40 per leg. Only non-module weights of 0.6 become 1.
Exposed means any such candidate. Changed means the ordered top five changed.
Counts use the first overlapping span. Enclosing means that first hit is a class
strictly containing all matching labels. Partial counts other non-exact class hits.
Pairs show shipped → lifted.

| Group | Form | N | Repos | Exposed | Changed | Cutoff | Hits | Gained | Lost | Repos gained | Repos lost | Enclosing | Partial |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---|---|
| small | ldev | 25 | 8 | 2 | 1 | 1 | 6 → 6 | 0 | 0 | 0 | 0 | 1 → 1 | 0 → 0 |
| small | ldev | 25 | 8 | 2 | 1 | 5 | 17 → 17 | 0 | 0 | 0 | 0 | 4 → 4 | 3 → 3 |
| small | ldevc | 25 | 8 | 1 | 1 | 1 | 11 → 11 | 0 | 0 | 0 | 0 | 0 → 0 | 4 → 4 |
| small | ldevc | 25 | 8 | 1 | 1 | 5 | 18 → 18 | 0 | 0 | 0 | 0 | 2 → 2 | 5 → 5 |
| small | ltest | 12 | 6 | 4 | 2 | 1 | 3 → 4 | 1 | 0 | 1 | 0 | 0 → 1 | 1 → 1 |
| small | ltest | 12 | 6 | 4 | 2 | 5 | 7 → 8 | 1 | 0 | 1 | 0 | 1 → 1 | 1 → 2 |
| stress | ltest | 2 | 2 | 2 | 1 | 1 | 1 → 1 | 0 | 0 | 0 | 0 | 1 → 1 | 0 → 0 |
| stress | ltest | 2 | 2 | 2 | 1 | 5 | 1 → 1 | 0 | 0 | 0 | 0 | 1 → 1 | 0 → 0 |

## All titles with a potentially eligible answer

The last column locates the exact labeled lines in the same lists for inspection.
A dash means no such candidate. These ranks do not change the hit counts.

| Group | Repo | Shipped rank | First match | Lifted rank | First match | Exact span |
|---|---|---:|---|---:|---|---|
| small | kedro-org/kedro | 2 | enclosing class | 1 | enclosing class | 3 → 2 |
| small | socketio/socket.io | 18 | partial class | 5 | partial class | 31 → 13 |
| stress | vercel/next.js | 1 | enclosing class | 1 | enclosing class | 36 → 4 |
| stress | vitejs/vite | – | absent | – | absent | – → – |

Increasing only non-answer scores cannot improve the first answer's rank.
This bounds possible gains in the archive. Additional losses remain unmeasured.
