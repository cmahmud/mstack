"""Tests for render_slot.py. Run with python3 -B render_slot_tests.py."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "render_slot.py"


class RenderSlotTests(unittest.TestCase):
	def setUp(self):
		self.tmp = tempfile.TemporaryDirectory()
		self.addCleanup(self.tmp.cleanup)
		self.state = Path(self.tmp.name) / "state" / "render-slot.json"
		self.env = {**os.environ, "RENDER_SLOT_FILE": str(self.state)}

	def run_slot(self, *args):
		return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], env=self.env,
			capture_output=True, text=True)

	def test_concurrent_acquire_one_winner(self):
		procs = [subprocess.Popen([sys.executable, "-B", str(SCRIPT), "acquire", "--wait", "0"],
			env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(2)]
		outs = []
		for p in procs:
			out, err = p.communicate(timeout=5)
			outs.append((p.returncode, out, err))
		codes = sorted(code for code, _, _ in outs)
		self.assertEqual(codes, [0, 75])
		holder = json.loads(self.state.read_text())
		winners = [out.strip() for code, out, _ in outs if code == 0]
		self.assertEqual(winners, [holder["id"]])
		busy = [err for code, _, err in outs if code == 75][0]
		self.assertIn("busy", busy.lower())

	def test_wrong_release_does_not_free(self):
		r = self.run_slot("acquire", "--wait", "0")
		self.assertEqual(r.returncode, 0)
		ident = r.stdout.strip()
		self.assertRegex(ident, r"^[0-9a-f]{8}$")
		self.assertEqual(self.run_slot("release", "00000000").returncode, 0)
		st = self.run_slot("status")
		self.assertIn("held", st.stdout)
		self.assertNotIn(ident, st.stdout)
		self.assertEqual(json.loads(self.state.read_text())["id"], ident)
		self.assertEqual(self.run_slot("release", ident).returncode, 0)
		self.assertEqual(self.run_slot("status").stdout.strip(), "free")

	def test_expired_slot_can_be_taken(self):
		r = self.run_slot("acquire", "--wait", "0", "--ttl", "0")
		self.assertEqual(r.returncode, 0)
		old = r.stdout.strip()
		r2 = self.run_slot("acquire", "--wait", "0", "--ttl", "60")
		self.assertEqual(r2.returncode, 0)
		new = r2.stdout.strip()
		self.assertNotEqual(old, new)
		self.assertEqual(self.run_slot("status").stdout.strip().startswith("held"), True)
		# old holder cannot release the new holder
		self.assertEqual(self.run_slot("release", old).returncode, 0)
		self.assertEqual(json.loads(self.state.read_text())["id"], new)

	def test_corrupt_and_missing_count_as_free(self):
		self.state.parent.mkdir(parents=True, exist_ok=True)
		self.state.write_text("{not json")
		self.assertEqual(self.run_slot("status").stdout.strip(), "free")
		self.assertEqual(self.run_slot("acquire", "--wait", "0").returncode, 0)
		self.state.unlink()
		self.assertEqual(self.run_slot("status").stdout.strip(), "free")
		self.assertEqual(self.run_slot("acquire", "--wait", "0").returncode, 0)

	def test_waiting_acquire_succeeds_after_release(self):
		first = self.run_slot("acquire", "--wait", "0", "--ttl", "60")
		self.assertEqual(first.returncode, 0)
		holder = first.stdout.strip()
		waiter = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "acquire", "--wait", "8"],
			env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
		time.sleep(0.5)
		self.assertIsNone(waiter.poll())
		self.assertEqual(self.run_slot("release", holder).returncode, 0)
		out, err = waiter.communicate(timeout=8)
		self.assertEqual(waiter.returncode, 0, err)
		self.assertEqual(out.strip(), json.loads(self.state.read_text())["id"])

	def test_bad_arguments_nonzero(self):
		self.assertNotEqual(self.run_slot().returncode, 0)
		self.assertNotEqual(self.run_slot("bogus").returncode, 0)
		self.assertNotEqual(self.run_slot("release").returncode, 0)


if __name__ == "__main__":
	unittest.main()
