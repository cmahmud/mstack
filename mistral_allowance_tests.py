"""Tests for the usage fingerprint skip in mistral-allowance.py."""
import importlib.util
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent


def load_module():
	spec = importlib.util.spec_from_file_location("mistral_allowance", HERE / "mistral-allowance.py")
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


class RefreshTests(unittest.TestCase):
	def setUp(self):
		self.mod = load_module()
		self.tmp = tempfile.TemporaryDirectory()
		self.addCleanup(self.tmp.cleanup)
		base = Path(self.tmp.name)
		self.logs = base / "logs"
		(self.logs / "sub").mkdir(parents=True)
		(self.logs / "sub" / "session.json").write_text("one")
		self.tool = base / "tokscale"
		self.tool.write_text("bin")
		self.report = base / "report.csv"
		self.report.write_text("report")

	def run_cycles(self, cycles, on_billing=None, scan_raises=None):
		mod = self.mod
		stop = threading.Event()
		counts = {"billing": 0, "usage": 0}
		def billing():
			counts["billing"] += 1
			if on_billing:
				on_billing(counts["billing"])
			if counts["billing"] >= cycles:
				stop.set()
		def usage():
			counts["usage"] += 1
			if scan_raises and counts["usage"] in scan_raises:
				raise RuntimeError("scan failed")
			self.report.write_text("fresh")
		with patch.object(mod, "STATE", Path(self.tmp.name) / "state"), \
				patch.object(mod, "USAGE_REPORT", self.report), \
				patch.object(mod, "USAGE_LOGS", self.logs), \
				patch.object(mod, "TOKSCALE", self.tool), \
				patch.object(mod, "REFRESH_SECONDS", 0), \
				patch.object(mod, "refresh_billing", billing), \
				patch.object(mod, "refresh_usage", usage):
			mod.refresh(stop)
		return counts

	def test_unchanged_logs_second_cycle_does_not_scan(self):
		counts = self.run_cycles(3)
		self.assertEqual(counts, {"billing": 3, "usage": 1})

	def test_appended_log_scans_again(self):
		log = self.logs / "sub" / "session.json"
		def on_billing(n):
			if n == 2:
				log.write_text("one and two")
		counts = self.run_cycles(3, on_billing)
		self.assertEqual(counts["usage"], 2)

	def test_deleted_report_scans_again(self):
		def on_billing(n):
			if n == 2:
				self.report.unlink()
		counts = self.run_cycles(3, on_billing)
		self.assertEqual(counts["usage"], 2)

	def test_failed_scan_is_retried(self):
		counts = self.run_cycles(4, scan_raises={1})
		# cycle 1 fails, cycle 2 retries and succeeds, cycles 3-4 skip
		self.assertEqual(counts["usage"], 2)

	def test_billing_runs_every_cycle(self):
		counts = self.run_cycles(4)
		self.assertEqual(counts["billing"], 4)

	def test_fingerprint_tracks_files(self):
		mod = self.mod
		with patch.object(mod, "USAGE_LOGS", self.logs), patch.object(mod, "TOKSCALE", self.tool):
			before = mod.usage_fingerprint()
			self.assertEqual(before[0], 1)
			self.assertEqual(before[1], 3)
			self.assertEqual(before[3], self.tool.stat().st_mtime_ns)
			(self.logs / "second.json").write_text("more")
			after = mod.usage_fingerprint()
			self.assertEqual(after[0], 2)
			self.assertEqual(after[1], 7)
			self.assertNotEqual(before, after)


if __name__ == "__main__":
	unittest.main()
