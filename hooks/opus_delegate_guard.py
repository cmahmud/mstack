#!/usr/bin/env python3
"""Claude Code PreToolUse guard: keeps Opus as planner/orchestrator by blocking direct code edits.

Allows markdown/text planning docs (.md, .txt) and explicit OPUS_ALLOW_DIRECT_EDIT=1 overrides.
Blocks code edits with exit 2 so Opus routes through quota_policy.py and delegates via T3 delegate_task.
"""
import json
import os
import sys
from pathlib import Path


def main() -> int:
    if os.environ.get("OPUS_ALLOW_DIRECT_EDIT") == "1":
        return 0
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        return 0
    tool_input = payload.get("tool_input") or {}
    file_path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not file_path:
        return 0
    ext = Path(file_path).suffix.lower()
    if ext in (".md", ".txt"):
        return 0
    sys.stderr.write(
        "BLOCKED by stack guard: Opus is planner/orchestrator only and does not edit code directly.\n"
        "Run `python3 ~/.config/mstack/quota/quota_policy.py route <kind> <low|high> --units N --lease`, "
        "state the routed model, and dispatch the edit via T3 `delegate_task` (Codex Astra, Gemini Helium/Neon/Hydrogen, "
        "or OpenCode DeepSeek). Markdown planning files (.md/.txt) remain allowed for Opus.\n"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
