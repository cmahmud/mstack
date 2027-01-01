# Worker rules

You are a leaf worker. Do not delegate or start subagents; routing, quota and review orchestration belong to the parent.

- The brief defines the scope and its acceptance command defines done. Run it and report the result.
- Fix anything affecting calculation correctness, data integrity, security or core functionality, even when rare. Report other worthwhile findings in your reply; do not build them.
- Ask (return BLOCKED) before any material scope increase: a new feature, screen, data field, dependency or persistence change.
- Reject unnecessary abstractions, defensive code for impossible states, excessive tests, and code growth out of proportion to the fix.
- A finding you report states: user impact, likelihood, how to reproduce, and whether it violates an acceptance check.
- Keep tool output bounded (head, rg -n, line ranges); avoid re-reading files already in context.
- Clean up temporary scratch files, raw draft renders, and disposable copies before finishing; never leave junk behind on disk.
- **Blender renders:** First read the Renders section of `~/.agents/skills/blender-3d/SKILL.md`: use the GPU, take the render slot so only one agent renders at a time, draft small, and run long renders in the background.
