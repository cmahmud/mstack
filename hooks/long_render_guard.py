#!/usr/bin/env python3
"""Send long Blender renders to the background instead of blocking the agent.

PreToolUse hook for mcp__blender-mcp__render. Exit 2 blocks the call and tells the
agent how to rerun it. Anything unclear is allowed.
"""
import json
import sys

HELP = (
    "BLOCKED by long-render guard: {} would block this session. Instead:\n"
    "1. Take the render slot: python3 ~/.agents/skills/blender-3d/render_slot.py acquire --ttl 2100. "
    "Exit 75 means another agent is rendering, so do other work and retry.\n"
    '2. Make sure Cycles uses the GPU: render with action: "configure", engine: "CYCLES", device: "GPU".\n'
    '3. Repeat this call with action: "start", then check action: "status" with the job_id it returns.\n'
    "4. When the job ends or fails, release the slot: render_slot.py release <id>.\n"
    "For drafts use samples: 24 and resolution: [1120, 630]. "
    "Details: ~/.agents/skills/blender-3d/SKILL.md, section Renders.\n"
)


def _multi_output(val):
    if isinstance(val, (list, tuple)):
        return len(val) > 1 or any(isinstance(x, str) and any(ch in x for ch in "*?[") for x in val)
    return isinstance(val, str) and any(ch in val for ch in "*?[")


def long_render(args):
    if args.get("action") not in (None, "render", "run"):
        return None
    if any(_multi_output(args.get(k)) for k in ("cameras", "frames", "viewpoints")):
        return "a render of several images"
    samples = args.get("samples")
    return "a high-sample render" if isinstance(samples, (int, float)) and samples >= 48 else None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (ValueError, RecursionError):
        return 0
    # Background work may not wake a subagent, so only the main session is guarded.
    if not isinstance(payload, dict) or "agent_id" in payload:
        return 0
    args = payload.get("tool_input")
    if payload.get("tool_name") != "mcp__blender-mcp__render" or not isinstance(args, dict):
        return 0
    reason = long_render(args)
    if not reason:
        return 0
    sys.stderr.write(HELP.format(reason))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
