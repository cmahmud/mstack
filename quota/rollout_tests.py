"""read_codex_rollout reads newest files first and stops early, with the same answer as a full scan.

Offline: temp files only. Run: python3 rollout_tests.py
"""
import builtins, json, os, random, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

NOW = 1_800_000_000.0


class RolloutTests(unittest.TestCase):
	def setUp(self):
		tmp = tempfile.TemporaryDirectory()
		self.addCleanup(tmp.cleanup)
		self.home = Path(tmp.name)
		self.dir = self.home / ".codex/sessions/2027/01/01"
		self.dir.mkdir(parents=True)
		p = patch.object(qp, "H", self.home)
		p.start()
		self.addCleanup(p.stop)

	def rollout(self, name, mtime, events=()):
		"""events: (timestamp, used_percent) pairs."""
		f = self.dir / f"{name}.jsonl"
		rows = ['{"type":"message"}']
		for at, used in events:
			rows.append(json.dumps({"timestamp": datetime.fromtimestamp(at, timezone.utc).isoformat(),
				"payload": {"rate_limits": {"limit_id": "codex", "primary": {"used_percent": used}, "secondary": {}}}}))
		f.write_text("\n".join(rows) + "\n")
		os.utime(f, (mtime, mtime))
		return str(f)

	def read(self):
		opened, real = [], builtins.open
		def spy(f, *a, **k):
			opened.append(str(f))
			return real(f, *a, **k)
		with patch.object(builtins, "open", spy):
			out = qp.read_codex_rollout(NOW)
		return out, [f for f in opened if f.endswith(".jsonl")]

	def test_stops_after_newest(self):
		self.rollout("old", NOW - 3600, [(NOW - 3600, 10)])
		new = self.rollout("new", NOW - 5, [(NOW - 50, 20), (NOW - 10, 30)])
		out, opened = self.read()
		self.assertEqual(out["5h"]["used_percent"], 30)
		self.assertEqual(opened, [new])

	def test_falls_through_when_newest_has_no_reading(self):
		self.rollout("new", NOW - 5)
		self.rollout("old", NOW - 3600, [(NOW - 3600, 10)])
		self.assertEqual(self.read()[0]["5h"]["used_percent"], 10)

	def test_later_event_in_older_file_wins(self):
		self.rollout("new", NOW - 5, [(NOW - 5000, 10)])
		self.rollout("old", NOW - 3600, [(NOW - 3600, 40)])
		self.assertEqual(self.read()[0]["5h"]["used_percent"], 40)

	def test_margin_file_is_still_read(self):
		self.rollout("new", NOW - 5, [(NOW - 10, 10)])
		near = self.rollout("near", NOW - 40, [(NOW - 40, 20)])
		self.assertIn(near, self.read()[1])

	def test_ignores_files_past_eight_days(self):
		self.rollout("ancient", NOW - 9 * 86400, [(NOW - 9 * 86400, 10)])
		self.assertEqual(self.read(), ({}, []))

	def test_matches_full_scan(self):
		rng = random.Random(7)
		for trial in range(20):
			for f in self.dir.glob("*.jsonl"):
				f.unlink()
			events = []
			for i in range(30):
				mtime = NOW - rng.uniform(0, 7 * 86400)
				ev = [(mtime - rng.uniform(0, 90000), rng.random()) for _ in range(rng.randint(0, 3))]
				events += ev
				self.rollout(f"r{i}", mtime, ev)
			self.assertEqual(self.read()[0]["5h"]["used_percent"], max(events)[1], trial)


if __name__ == "__main__":
	unittest.main()
