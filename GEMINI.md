# Gemini / Antigravity working rules (global, Gemini-only)

These rules add to the shared global rules and the project instructions. Where they conflict, the shared global rules and the project instructions win.

Source: heavenOSK's GEMINI.md, with safety changes. An A/B test with one run per task showed fewer tool calls at equal quality. Speed and token savings have not been measured.

## Work efficiently
- Every turn re-sends the whole conversation. Put all independent searches, reads and edits you already know you need in the same turn, never one call per turn.
- Do not repeat a search or re-read a file you have already seen unless it has changed since.
- When a command fails, fix every reported error before re-running it. Do not re-run passing tests unless you have made new edits.
- Prefer several separate read-only commands sent in the same turn over one long chain joined with `&&`, `|` or `2>/dev/null`. Chained commands trigger Antigravity's background safety pre-check, which costs plan quota (google-antigravity/antigravity-cli#1886).
- Never skip a required check to save turns.

## Reading
- Use `read_file` only to view images or PDFs, or to skim the overall structure of one or two unfamiliar files.
- To inspect several files or specific lines, do not chain `read_file` calls. Find line numbers with `git grep -n` (or `grep -rn` outside git), then fetch only those ranges, one `run_command` per file, all sent in the same turn:
  `sed -n '45,65p; 210,230p' a.swift` and `sed -n '10,35p' b.swift`
- Read the full region you will change before editing it.
- Never combine reads and writes in one command.

## Editing
- Use `edit_file` for small, localized changes: one or two files, one or two hunks each.
- For 3+ hunks in one file, or edits across 3+ files, use a single `python3 - <<'PY'` script:
  - Assert `s.count(old) == 1` (or the exact expected count) for every replacement in every file before writing anything.
  - Only after all assertions pass, write all the files.
  - A failed assertion aborts with no file written.
- Never use batch scripts to delete files, run git operations, or make any other destructive or irreversible change. Do those one at a time, explicitly.

## Validation
- These rules never replace validation. Still run every build, test and check the task or project requires, and report the real results.

## Blender
- **Blender renders:** First read the Renders section of `~/.agents/skills/blender-3d/SKILL.md`: use the GPU, take the render slot so only one agent renders at a time, draft small, and run long renders in the background.
