import json
import subprocess
import sys
import unittest
from pathlib import Path

GUARD = Path(__file__).with_name("long_render_guard.py")
TOOL = "mcp__blender-mcp__render"


def raw(text):
    return subprocess.run([sys.executable, "-B", str(GUARD)], input=text, text=True, capture_output=True)


def run(args, tool=TOOL, **extra):
    return raw(json.dumps({"tool_name": tool, "tool_input": args, **extra}))


class LongRenderTests(unittest.TestCase):
    def test_blocks_long_renders(self):
        for args in ({"cameras": ["Cam_*"]}, {"action": "run", "frames": [0, 90, 1]}, {"samples": 48}):
            result = run(args)
            self.assertEqual(result.returncode, 2, args)
            for word in ("render_slot.py acquire", 'device: "GPU"', 'action: "start"', "release"):
                self.assertIn(word, result.stderr)

    def test_allows_short_and_background(self):
        for args in ({"output": "x.png"}, {"samples": 24}, {"cameras": []}, {"cameras": ["Cam_1"]}, {"frames": [1]},
                     {"action": "start", "cameras": ["*"], "samples": 128},
                     {"action": "status", "job_id": "j"}, {"action": "configure", "samples": 128}):
            self.assertEqual(run(args).returncode, 0, args)

    def test_skips_subagents_and_other_tools(self):
        self.assertEqual(run({"samples": 64}, agent_id="a1").returncode, 0)
        self.assertEqual(run({"command": "sleep 300"}, tool="Bash").returncode, 0)

    def test_bad_input_is_allowed(self):
        for text in ("", "[]", "null", "{", json.dumps({"tool_name": TOOL, "tool_input": []}),
                     json.dumps({"tool_name": TOOL, "tool_input": {"samples": "64"}})):
            self.assertEqual(raw(text).returncode, 0, text)


if __name__ == "__main__":
    unittest.main()
