# Why csearch indexed slowly, and the fix (2026-11-25)

Sources: `semble.md` (Semble's pipeline, read from source), `others.md` (ColGrep, grepai, ck, claude-context,
cocoindex-code, osgrep), `speed.py` (M5 throughput), accuracy from `experiments/2026-11-accuracy/evaluate.py`.

**Why Semble takes about 1 s.** Its model is a 16M-parameter lookup table: each token maps to a stored vector, and a
chunk's vector is their average, about 36 µs per chunk with no neural network pass. It also re-embeds only changed
files (81 ms after one edit) and skips junk. Every other tool runs a 17–137M model truncated to 256–512 tokens;
csearch ran a 600M model in fp32 over everything.

**Where csearch's time went.**
- *Test, example and generated files:* 31–92% of all chunks (fastify 92%). Not embedding them costs zero accuracy
  on dev and held-out, because ranking down-weights them ×0.3 anyway; they stay in keyword search.
- *20-line slices of long functions:* umami had 13.8k of them. They add 0 points on held-out top-5 and +2 on dev.
- *fp32 instead of fp16:* fp16 gives identical vectors and runs 1.7× faster (8.4 → 14.1 chunks/s).

**Do smaller models keep the accuracy? No.** The edge over Semble comes from Qwen3 itself.

| Model (fp16, implementation code only) | Held-out top-5 / top-1 | Dev top-5 | Semble set top-5 | umami index (M5) |
|---|---|---|---|---|
| Semble (static model + ranking rules) | 59% / 31% | 31% | (its own benchmark) | ~1 s |
| granite-small-r2 (47M) | 58% / 36% | 77% | 93% | 22 s |
| granite-r2 (149M) | 61% / 31% | 67% | 94% | 62 s |
| **Qwen3-Embedding-0.6B** | **76% / 44%** (78% / 49% at full length, fp32) | 73% | 94% | **3.6 min** (was ~35–45 min) |

**Recommended index recipe.** Qwen3 in fp16 at full length (1024), implementation code only, no slices; tests stay
in keyword search. umami ≈ 4 min cold; fastify ≈ 40 s. Then:
1. **Incremental re-indexing:** re-embed only changed files, as Semble does. Seconds after an edit.
2. **Instant first run:** keyword search plus path ranking works the moment indexing starts (held-out top-5 51%),
   and the Qwen3 index fills in in the background. No surveyed tool ships this.

**Caveat.** These speeds need an Apple Silicon or NVIDIA GPU. On a CPU-only laptop Qwen3 is likely several times
slower (not measured).
