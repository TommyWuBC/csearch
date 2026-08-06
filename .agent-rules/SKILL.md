---
name: agent-relay
description: Maintain session continuity across coding agents (Claude Code, Codex, Cursor, etc.) that don't share memory with each other. Use this at the START of any coding session on a project that has a HANDOFF.md file (read it before doing anything else) and at the END of any session/pass where you made changes (update HANDOFF.md and append to DEVLOG.md before finishing). Especially important when the user mentions switching between different AI tools/subscriptions on the same project, resuming work, or asks "what's the status" / "where did we leave off." Applies to any project, not just one specific codebase.
---

# Agent Relay

For projects worked on by multiple different agents (Claude Code today, Codex
tomorrow, Cursor the day after) across sessions that share no memory with each
other. Two files carry context across that gap. They serve different readers and
must not be merged:

```
HANDOFF.md   Current state only. Overwritten every session. Written for the NEXT
             AGENT, whichever tool it is. Terse, technical, no narrative.
DEVLOG.md    Full history. Append-only, never edited or deleted. Written for the
             HUMAN. Readable in five minutes to answer "how's this going."
```

If a project doesn't have these files yet, create both at the project root the
first time this skill triggers.

## HANDOFF.md — read this first, every session, no exceptions

Before doing any work on a project that has this file, read it completely. Do not
start implementing based on the user's prompt alone — the prompt tells you what
they want *now*, HANDOFF.md tells you what's actually true about the project's
state, which may differ from what the user remembers (they're switching between
three tools; they will not always remember exactly what the last one did).

**Format — overwrite the entire file each time, do not append:**

```markdown
# Handoff — <project name>

Last updated: <date> by <agent/tool that made this update>

## Current state
<2-4 sentences: what's built, what's not, what's in progress right now.>

## Last action taken
<What the previous agent actually did this session — ticket completed, files
changed, tests run. Be specific: "Implemented T6, all M1 acceptance tests 3-6
pass" not "made progress on search.">

## Next action
<The single next concrete thing to do. Reference a ticket number if the project
uses AGENTS.md-style tickets. If genuinely ambiguous, say what decision needs to
be made, not just "continue.">

## Open blockers
<Anything that stopped work or needs a human decision. "None" if clean.>

## Gotchas
<Things that will waste the next agent's time if not flagged: non-obvious
environment quirks, a fix that looks right but isn't, a dependency that behaves
differently on this machine than expected. Only load-bearing information —
this section rots fast if it becomes a dumping ground, so prune entries that no
longer apply instead of letting them accumulate.>

## Do not
<Explicit guardrails: things tried and reverted, approaches ruled out and why,
anything in the project's own AGENTS.md/CLAUDE.md worth re-emphasizing because a
prior agent almost violated it.>
```

Keep this file short enough to read in under a minute. If "Current state" is
ballooning, that's a sign it belongs in the project's own architecture doc
instead, not here.

## DEVLOG.md — append at the end of every session, never edit past entries

**Format — append a new entry, oldest at top or bottom is fine as long as it's
consistent within the file:**

```markdown
## <date> — <agent/tool> — <one-line summary>

<2-5 sentences in plain prose: what got done, why, and any decisions made along
the way that a human skimming this in a month would want to know. This is not
a commit log — commit messages already exist for that. This is "what happened
and why" for someone who wasn't watching.>
```

Rules:
- Never delete or rewrite a past entry. If something described in an old entry
  turned out to be wrong, add a new entry noting the correction — the history of
  being wrong is itself useful information (it's what stops the same mistake from
  happening twice).
- One entry per session/pass, not one per file changed. If a session touched five
  files to do one coherent thing, that's one entry.
- Skip entries that would just restate HANDOFF.md's "Last action taken" verbatim
  — DEVLOG.md is for the parts a human cares about that a terse handoff wouldn't
  capture (reasoning, tradeoffs, surprises), not a duplicate log.

## End-of-session checklist

Before ending any session where you changed something:

1. Overwrite `HANDOFF.md` completely with the current state.
2. Append one entry to `DEVLOG.md`.
3. If the project has its own planning doc (e.g. `AGENTS.md`, `TICKETS.md`),
   make sure `HANDOFF.md`'s "Next action" points at a real, existing ticket or
   task there — don't invent a next step that contradicts the project's own
   backlog.

## Cross-tool installation note

Skill directory conventions differ by tool (Claude Code and increasingly Codex
look for `SKILL.md`-style folders; Cursor uses its own rules format). If a tool
doesn't natively discover this file, the fallback is to paste this file's body
directly into that tool's project-level instructions/rules file, or simply
reference "read HANDOFF.md before starting, update both files before finishing"
in the project's own AGENTS.md so every agent sees the instruction regardless of
whether it recognizes the skill format.
