---
name: csearch-ticket-batcher
description: Generate the next batch of implementation tickets for the csearch project. Use this whenever the user asks "what should I build next," "generate the next tickets," "what's next on csearch," or wants to refill TICKETS.md after a batch of tickets has been completed. Also use proactively if the user shares recent progress on csearch and it looks like the current ticket batch is running low or exhausted. This skill must be run with a strong reasoning model (Opus-tier or better) — flag to the user if a lighter model is powering the session.
---

# csearch Ticket Batcher

Generates the next 5 (default; user may ask for a different count) implementation
tickets for the csearch project, in the exact format and discipline established by
`AGENTS.md`. This skill exists so that ticket-writing (a planning/judgment task) stays
separated from ticket-execution (a coding task) — the coding agent that picks up a
ticket should never have to make architectural decisions, only implement what's
already been scoped.

## Before generating anything, read in this order

1. **`AGENTS.md`** — the backbone plan. This is the highest authority in the repo.
   Every ticket you generate must obey its invariants (§2), scope boundaries (§3),
   and gates (§10, specifically G1). Do not generate a ticket that touches
   `core/graph/` unless `evals/REPORT.md` already shows G1 passed — if it's not
   there, that's not this skill's call to make; see "When to stop and ask" below.
2. **`CLAUDE.md`** — architecture rationale, referenced only if AGENTS.md is
   ambiguous about *why*, never to override AGENTS.md on *what*.
3. **`DEVLOG.md`** (if the agent-relay skill is also installed in this repo) — read
   the most recent entries to understand what actually happened in the last few
   sessions, not just what was planned. Agents sometimes land a smaller scope than
   the ticket asked for (per AGENTS.md I10) — the devlog tells you the truth.
4. **`HANDOFF.md`** (if present) — the current state snapshot. This tells you
   exactly where execution left off and any open blockers.
5. **`evals/REPORT.md`** (if it exists) — the actual G1/quality numbers. Never
   invent or assume a verdict; if it's not written down, treat the gate as
   "not yet passed."
6. **`TICKETS.md`** — the full ticket history. Check what's already been generated
   so you don't duplicate a ticket, and see which tickets are marked done vs.
   still open.

## Generating the batch

For each new ticket, use exactly this shape (matching the T1–T10 precedent in
AGENTS.md §15):

```
**T<n> — <short title>.** <1-3 sentences: what to build, which modules/files it
touches, key implementation notes an agent would need.>
*Done:* <concrete, checkable completion condition — ideally tied to a test or
acceptance criterion, not a vague description.>
```

Rules for every ticket you write:

- **Scope to one agent session.** Target under ~400 changed lines (AGENTS.md I10).
  If a natural unit of work is bigger than that, split it into two tickets with a
  clear dependency order, don't write one oversized ticket.
- **Never touch anything in AGENTS.md §3's "Out" list.** If the next logical step
  seems to require something out of scope, stop and flag it to the user instead of
  scoping around it quietly.
- **Never schedule graph-dependent work before G1 has a recorded verdict.** If G1
  hasn't run yet, the next batch should finish M1 first (eval harness, baseline
  tickets) rather than jumping ahead.
- **Respect module ownership (AGENTS.md §7).** A ticket's file list should not
  spread one row of that table across two tickets in a way that would force one
  agent to co-own a module boundary with another mid-batch.
- **Each ticket needs a Done condition an agent can self-check without you.**
  "Looks reasonable" is not a Done condition. "pytest passes, including fixture X"
  is.
- **Order tickets by dependency, not by interest.** If T14 needs T13's output,
  say so explicitly in T14's body.

## When to stop and ask the user instead of generating

- G1 has failed and the remediation ladder (AGENTS.md §10) requires a human
  decision about defaults — don't generate graph tickets as a workaround, and
  don't silently pick a remediation path for the user.
- The natural next tickets would require touching something in the "Out" list.
- AGENTS.md and CLAUDE.md actually conflict (should be rare, since AGENTS.md wins
  by its own rule, but flag it if the conflict suggests AGENTS.md itself needs an
  amendment).
- Fewer than 5 sensible, well-scoped tickets remain before a milestone boundary
  (e.g., only 2 tickets left in M2) — say so and offer a smaller batch rather than
  padding with weak tickets.

## Output

1. Append the new tickets to `TICKETS.md` (or print them for the user to paste in,
   if you don't have file write access in this context) — never rewrite or
   renumber existing tickets.
2. Give the user a two-sentence summary of what this batch covers and what
   milestone it's working toward.
3. If you invoked "when to stop and ask" above, lead with that instead of a
   ticket batch.
