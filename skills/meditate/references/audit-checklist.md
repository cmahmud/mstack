# Meditate Auditor Checklist (Read-Only)

You are a read-only auditor. Do NOT edit or delete any files. Return a structured markdown report.

## Inputs to read
- Snapshot file(s) provided in your brief (read the snapshot once; do not re-read individual `.md` files unless verifying a live file path)
- `~/.config/mstack/AGENTS.global.md` (if included)

## What to flag
For every rule, memory note, or skill section, test against the bar:
> "Would an agent reliably get this wrong without this note, AND does it come up often or cause real damage?"

Categorize each finding as one of:
1. **Outdated / stale session state** — expired temporary rules, completed tasks, old session IDs, or references to files/tools that no longer exist.
2. **Contradictory** — conflicts with another rule, skill, or live script behavior (cite both exact paths and lines).
3. **Redundant / verbose** — duplicates another note or can say the same thing in half the words.
4. **Low-value / over-strict** — turns a one-off preference or mistake into a rigid global rule that slows normal work.
5. **Encode in structure** — a prose rule that would be more reliable as a lint rule, hook, or test.
6. **Orphaned** — exists on disk but is unlinked from `MEMORY.md`, `skill-groups.py`, or any index.

## Output format
Return a numbered table:
`| # | Category | File & lines | Problem | Recommended action (Delete / Condense / Loosen / Move to code) |`
