# Can a small model match the big one if an AI describes every function first? (2026-11-26)

**Answer: it matches the big model, but nothing fully local gets near 80% top-1.** The descriptions add 8–15 points
of top-1 to small models, bringing them level with Qwen3. With an AI pick at search time, a 47M model reaches
83% top-1 and the tiny static model 80%. That needs the AI twice: once per function at index time, once per search.

**Setup.**
- *Descriptions:* Haiku wrote 1–2 plain-English sentences per implementation function without seeing any
  question (`summarize.py`, 30 functions per call). 5,986 functions across the 4 held-out repos took 6 minutes and
  cost $0.98 at API prices.
- *Templates (`embed.py`):* `descimpl` = path, name and description only; `sumimpl` = description plus code;
  `alt=descimpl` = a function scores as the better of its code vector and its description vector. `lexsum=1`
  (`first_stage.py`) adds descriptions to keyword search.
- *Questions:* 59 held-out blind questions (umami, httpie, fastify, apptrack). With 59 questions, differences under
  about 6 points are noise.

**Fully local (no AI at search time), held-out top-1 / top-5:**

| Model | Code only | + descriptions | Index time on umami with descriptions (M5) |
|---|---|---|---|
| Keywords only (no model) | 27% / 51% | 34% / 56% | instant |
| potion-code-16M (static, like Semble) | 32% / 61% | **47% / 69%** | < 1 s |
| granite-small-r2 (47M) | 36% / 58% | **44% / 75%** (46% / 76% with keywords) | ~10–30 s |
| granite-r2 (149M) | 31% / 61% | 42% / 73% | ~25–80 s |
| Qwen3-0.6B (best earlier: 49% / 78%) | 44% / 76% | **58% / 81%** (`sumimpl`) | ~5 min |

**With Haiku picking 5 from the top 30 (≈3.7 s and $0.0035 per search):**

| First stage | Top-30 coverage | Top-1 / top-5 |
|---|---|---|
| Qwen3 (earlier) | 92% | 86% / 90% |
| granite-small + descriptions + keywords | 90% | **83% / 90%** |
| potion-code + descriptions | 85% | **80% / 85%** |

**What this means.**
- For a small, fast local CLI, the descriptions are worth it: the tiny model jumps from Semble's level to the big
  model's. Neither gets near 80% top-1.
- The big model is not needed if an AI picks the final answer. A ~100 MB install does as well as the 1.2 GB one.
- The only local configuration above 80% top-5 is Qwen3 + descriptions (81%). Top-1 stays at 58%.

**Caveats.**
- *Shared phrasing:* Claude-family models wrote both the held-out questions and the descriptions, so they may share
  phrasing. This may flatter the description gains.
- *Tuning on held-out:* the keyword-blend variants (`fuse=rrf w=0.3`) were chosen after seeing held-out results.
  The plain `alt=descimpl` rows were not.
- *Dev set:* dev (52 questions, reused for tuning) shows the same pattern: potion-code 29→48% top-1,
  granite-small 46→56%, Qwen3 56→58%.
