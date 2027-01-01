---
name: meditate
description: Audit and prune rules, memory files, skills, and project notes for bloat, contradictions, and stale entries. Outputs a numbered proposal list for user approval (proposal-only). Triggers: "meditate", "audit rules", "prune memory", "prune skills", "clean up rules".
disable-model-invocation: true
---

# Meditate (Proposal-Only)

Audit rules, memory, and skills to keep context lean and high-signal. **Never edit or delete rule, memory, or skill files without explicit user approval.**

**Quality bar:** A rule or note earns its place ONLY if:
1. An agent would **reliably get this wrong** without it, **AND**
2. It comes up **often** or getting it wrong causes **real damage / wasted work**.

Everything else is noise. A lean, sharp rule set outperforms a bloated one.

## Process

### 1. Build single-file snapshots

Bundle markdown files so the auditor reads one file instead of dozens:

```bash
sh ~/.agents/skills/meditate/scripts/snapshot.sh ~/.agents/skills /tmp/skills-snapshot.md
sh ~/.agents/skills/meditate/scripts/snapshot.sh ~/.claude/projects/<project-slug>/memory /tmp/memory-snapshot.md
```

(Replace `<project-slug>` with the current project's folder under `~/.claude/projects/`, and also snapshot any project `brain/` or `docs/` folder if relevant.)

### 2. Run a read-only cross-model auditor

Route a read-only worker via `quota_policy.py route exploration low --units 1 --lease` (prefer Codex or Gemini, not the model that wrote the rules). Hand it:
- The snapshot file path(s) and `~/.config/mstack/AGENTS.global.md`
- The checklist in `~/.agents/skills/meditate/references/audit-checklist.md`

### 3. Present a numbered proposal table

Summarize the auditor's findings into a numbered list for the user:
- **Delete:** stale, finished, or low-value entries
- **Merge / condense:** redundant or verbose rules
- **Replace with code:** prose rules that can be enforced by a lint rule, hook, or test instead
- **Resolve conflict:** contradictory instructions across `AGENTS.global.md`, memory, and skills

Wait for the user to reply with the numbers to apply (or "all") before making any edits.
