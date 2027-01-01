---
name: ruminate
description: Mine past Claude Code conversation transcripts for repeated user corrections, recurring preferences, and uncaptured gotchas. Proposal-only; routes workers via quota_policy.py. Triggers: "ruminate", "mine my history", "find repeated corrections".
disable-model-invocation: true
---

# Ruminate (Proposal-Only)

Mine past conversation archives for high-signal patterns that were never captured. **Never auto-edit rules or memory; present numbered proposals and wait for user approval.**

## Process

### 1. Snapshot current rules & memory

Build a snapshot so workers skip anything already captured:

```bash
sh ~/.agents/skills/meditate/scripts/snapshot.sh ~/.claude/projects/<project-slug>/memory /tmp/ruminate-memory.md
```

### 2. Extract and batch conversations

```bash
python3 ~/.agents/skills/ruminate/scripts/extract-conversations.py \
  ~/.claude/projects/<project-slug> /tmp/ruminate-out --batches 4 --from YYYY-MM-DD
```

Use `--from` to bound the date range (e.g., last 7–30 days). Choose `--batches` at ~1 per 15–20 conversations (min 1, max 6).

### 3. Route analysis workers (never hardcode Opus)

Route read-only workers via `quota_policy.py route exploration low --units <N> --lease` (e.g., Codex or Gemini, respecting active concurrency caps).

Give each worker:
- Its batch manifest (`/tmp/ruminate-out/batches/batch_N.txt`)
- The current memory snapshot (`/tmp/ruminate-memory.md`) + `~/.config/mstack/AGENTS.global.md`
- Instructions to extract ONLY **uncaptured** items:
  - **Repeated user corrections** (the user had to say it 2+ times)
  - **Recurring workflow preferences**
  - **Hard-won codebase/tool gotchas**

### 4. Structural enforcement check + user proposal

Before proposing any prose rule or memory note, check whether it can be enforced structurally (a lint rule, hook, or test) instead. Present a numbered list of proposals and wait for user OK before writing anything.
