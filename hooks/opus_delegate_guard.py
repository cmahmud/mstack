#!/usr/bin/env python3
"""Claude Code PreToolUse guard: keeps Opus as planner by blocking direct code edits.

The user can type "use opus" in a thread to allow them there. "use helium", "use workers"
and similar turn that off. Planning docs (.md, .txt) and OPUS_ALLOW_DIRECT_EDIT=1 are always allowed.
"""
import json
import os
import re
import sys
from pathlib import Path


def reverse_lines(stream):
    """Read backwards in blocks, joining oversized records only once."""
    offset = stream.seek(0, os.SEEK_END)
    fragments = []
    while offset:
        size = min(offset, 65536)
        offset -= size
        stream.seek(offset)
        lines = stream.read(size).split(b"\n")
        if len(lines) > 1:
            fragments.append(lines.pop())
            yield b"".join(reversed(fragments))
            fragments.clear()
            yield from reversed(lines[1:])
        fragments.append(lines[0])
    yield b"".join(reversed(fragments))


def latest_model(path):
    if not isinstance(path, str) or not path:
        return None
    try:
        with open(path, "rb") as stream:
            for index, line in enumerate(reverse_lines(stream)):
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except (ValueError, RecursionError):
                    if index == 0:  # Unfinished final record.
                        continue
                    return None
                if not isinstance(entry, dict):
                    return None
                if entry.get("type") != "assistant" or entry.get("isSidechain"):
                    continue
                message = entry.get("message")
                if not isinstance(message, dict):
                    return None
                model = message.get("model")
                if model != "<synthetic>" and not entry.get("isSynthetic"):
                    return model
    except (OSError, ValueError):
        return None


# One fixed phrase, alone at the start of a sentence. Any other wording leaves the switch as it was.
ON = re.compile(
    r"(?:(?:ok|okay|yes|please|just|only|now|and|then|so|go ahead and) )*(?:use|continue with|switch to) opus"
    r"(?: 5\.\d+)?(?: (?:only|instead|here|now|please|directly|medium|on medium|not \w+|for (?:this|it|all of (?:this|it)|everything|the code|coding|the build)))*", re.I)
OFF = re.compile(
    r"\b(?:use|continue with|switch to|back to) (?:the |a |some )?(?:helium|neon|hydrogen|gemini|codex|astra|sonnet|deepseek|mistral|vibe|workers?)\b"
    r"|\b(?:don['\u2019]?t|do not|stop|never|not) (?:use|using) opus\b", re.I)
PASTED = re.compile(r"<(pasted_content|system-reminder|t3_context)\b.*?</\1>", re.S)
AUTOMATED = ("[T3 Code:", "Delegated task ", "<", "This session is being continued", "[Request interrupted", "[SYSTEM")
BRIEF = re.compile(r'\A\[T3 Code: the agent in T3 thread .*?^The user approved Opus: "([^"\n]+)"', re.S | re.M)


def switch(text):
    """True or False when the text turns direct Opus edits on or off, otherwise None."""
    state = None
    if len(text) > 600:  # Long messages are mostly pasted material.
        return None
    for part in re.findall(r"[^.!?,;\n]+(?:\.\d[^.!?,;\n]*)?[.!?,;\n]*", text):
        words = part.strip().rstrip(".!,;")
        if "?" in part:
            continue
        if OFF.search(words):
            state = False
        elif ON.fullmatch(" ".join(words.split())):
            state = True
    return state


def user_text(entry):
    """Typed text of a user message; empty for tool results, hook text and other entries."""
    if entry.get("isMeta") or entry.get("isSidechain"):
        return ""
    if entry.get("type") == "user":
        content = (entry.get("message") or {}).get("content")
    elif entry.get("type") == "attachment":  # Sent while the agent was working.
        queued = entry.get("attachment") or {}
        if queued.get("type") != "queued_command" or queued.get("commandMode") != "prompt" or queued.get("origin"):
            return ""
        content = queued.get("prompt")
    else:
        return ""
    if isinstance(content, list):
        content = " ".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return PASTED.sub("", content).strip() if isinstance(content, str) else ""


def user_chose_opus(path):
    """The latest "use opus" or "use helium" in this thread, or in the approval a worker's brief quotes."""
    try:
        with open(path, "rb") as stream:
            for line in reverse_lines(stream):
                if not (b'"user"' in line or b'"queued_command"' in line) or not re.search(rb"opus|use |switch to|back to|continue with", line, re.I):
                    continue
                try:
                    text = user_text(json.loads(line))
                except (ValueError, RecursionError, AttributeError):
                    continue
                brief = BRIEF.match(text)
                state = switch(brief[1]) if brief else None if text.startswith(AUTOMATED) else switch(text)
                if state is not None:
                    return state
    except (OSError, TypeError):
        pass
    return False


def is_delegated_specialist(path):
    """True when this transcript is a T3-delegated child task (bounded specialist), not a main user chat."""
    try:
        with open(path, "rb") as stream:
            for line in stream:
                if not (b'"user"' in line or b'"queued_command"' in line):
                    continue
                try:
                    text = user_text(json.loads(line))
                except (ValueError, RecursionError, AttributeError):
                    continue
                if text:
                    return text.startswith(("Delegated task ", "[T3 Code:"))
    except (OSError, TypeError):
        pass
    return False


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
    model = latest_model(payload.get("transcript_path"))
    if model == "claude-opus-5-6" and is_delegated_specialist(payload.get("transcript_path")):
        return 0
    if "agent_id" not in payload and user_chose_opus(payload.get("transcript_path")):
        return 0
    sys.stderr.write(
        "BLOCKED by stack guard: Opus is planner-only and does not edit code unless the user types \"use opus\" "
        "in this thread. Run `python3 ~/.config/mstack/quota/quota_policy.py route <kind> <low|high> --units N --lease`, "
        "state the routed model, and dispatch the edit via T3 `delegate_task`. "
        "Do not write the file through the shell instead. .md and .txt remain allowed.\n"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
