import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import opus_delegate_guard as guard

OPUS = "claude-opus-5-6"


def assistant(model, **extra):
    return dict(type="assistant", message={"model": model}, **extra)


class GuardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "session.jsonl"

    def check(self, expected, *records, file="code.py", override="0", tail="", **fields):
        if records:
            self.path.write_text("".join(json.dumps(r) + "\n" for r in records) + tail)
        payload = {"transcript_path": str(self.path), "tool_input": {"file_path": file}, **fields}
        with patch.dict(os.environ, OPUS_ALLOW_DIRECT_EDIT=override), \
             patch("sys.stdin", io.StringIO(json.dumps(payload))), \
             patch("sys.stderr", io.StringIO()):
            self.assertEqual(guard.main(), expected)

    def test_switch_wording(self):
        for text in ("Use opus.", "ONLY USE OPUS!", "continue with opus not helium", "ok use opus 5.6 for this",
                     "yes. just use opus, and keep it small", "don't use helium\nuse opus"):
            with self.subTest(text):
                self.assertIs(guard.switch(text), True)
        for text in ("use helium", "ok now use workers for the rest", "dont use opus", "do not use opus, use codex",
                     "use opus. actually no, use helium"):
            with self.subTest(text):
                self.assertIs(guard.switch(text), False)
        for text in ("should we use opus?", "why did you use opus", "use opus for planning", "use opus to review it",
                     "have helium build it and handle the review yourself", "write a summary of yourself",
                     "ok go ahead", "i dont know if we use opus here", "use opus\n" + "pasted " * 100):
            with self.subTest(text):
                self.assertIsNone(guard.switch(text))

    def test_switch_lasts_for_the_thread(self):
        def user(text, **extra):
            return dict(type="user", message={"content": text}, **extra)
        head = '[T3 Code: the agent in T3 thread "x" sent this message, not the user.]\n\nAct as the implementation sub-agent for this task.\n'
        opus, on = assistant(OPUS), user("Use opus.")
        self.check(0, on, opus)
        self.check(0, on, opus, user("ok"), opus, user('Delegated task "x" [completed]: use helium'))
        self.check(2, on, opus, user("use helium now"), opus)
        self.check(2, user("use opus", isMeta=True), opus)
        self.check(2, user("<pasted_content id=1>\nuse opus\n</pasted_content>"), opus)
        self.check(2, on, opus, agent_id="child")
        self.check(0, user(head + 'The user approved Opus: "use opus"\nBuild it.'), opus)
        self.check(2, user(head + 'The user approved Opus: "ok"\nBuild it.'), opus)
        self.check(2, user(head + "use opus"), opus)

    def test_switch_sent_while_working(self):
        def queued(text, mode="prompt", **extra):
            return dict(type="attachment", attachment=dict(type="queued_command", prompt=text, commandMode=mode, **extra))
        opus = assistant(OPUS)
        self.check(0, opus, queued("ONLY USE OPUS!"), opus)
        self.check(0, opus, queued([{"type": "text", "text": "use opus"}]), opus)
        self.check(2, queued("use opus"), opus, queued("use helium"), opus)
        self.check(2, queued("use opus", mode="task-notification"), opus)
        self.check(2, queued("use opus", origin={"kind": "task-notification"}), opus)
        self.check(2, dict(type="attachment", attachment={"type": "file", "prompt": "use opus"}), opus)
        self.check(2, dict(type="queue-operation", content="use opus"), opus)

    def test_missing(self):
        self.check(2)
        self.check(2, transcript_path=None)
        self.check(2, transcript_path=str(self.path.parent))

    def test_exceptions(self):
        for file in ("notes.md", "notes.txt", ""):
            self.check(0, file=file)
        self.check(0, assistant(OPUS), override="1")
