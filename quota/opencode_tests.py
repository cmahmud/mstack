"""Offline OpenCode routing checks. Run with python3 opencode_tests.py."""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

NOW = 1_800_000_000
results = []


def case(name, ok):
	results.append(ok)
	print("PASS" if ok else "FAIL", name)


def route(kind="implementation", complexity="low", units=1, eligible=True):
	gemini = {win: dict(pool="gemini", window=win, used=50, resets_at=NOW + minutes * 60,
		observed_at=NOW - 120, verified=True, why_unverified=[], rate=None)
		for win, minutes in (("5h", 150), ("7d", 4320))}
	data = dict(now=NOW, pools={"gemini": gemini} if eligible else {}, leases=[], mem_level=1,
		mistral_busy=0, mistral=dict(left_usd=0, observed_at=NOW, payg=False))
	return qp.route(kind, complexity, data, units=units)


def command(*args):
	with patch.object(sys, "argv", ["quota_policy.py", "opencode-exhausted", *args]):
		qp.main()


with tempfile.TemporaryDirectory() as directory, patch.object(qp, "OPENCODE", Path(directory) / "opencode-free.json"), patch.object(qp.time, "time", return_value=NOW):
	low = [(qp.T["oc_ds_low"], 1)]
	case("absent", route()["plan"] == low)
	case("high available", route("exploration", "high")["plan"] == [(qp.T["oc_ds_high"], 1)])
	command()
	case("default duration", json.loads(qp.OPENCODE.read_text()) == {"exhausted_until": NOW + 14400})
	r = route(units=3)
	case("active", r["plan"] == [(qp.T["helium_low"], 1), (qp.QUEUE, 2)])
	case("reason", any("opencode-free.json" in line and "until" in line for line in r["why"]))
	case("no capacity", route(eligible=False)["plan"] == [(qp.QUEUE, 1)])
	case("high active", route("exploration", "high", 2)["plan"] == [(qp.T["helium"], 1), (qp.QUEUE, 1)])
	command("--clear")
	case("clear", not qp.OPENCODE.exists())
	command("--hours", "0.5")
	case("custom duration", qp.opencode_expiry(NOW + 1799) and not qp.opencode_expiry(NOW + 1800))
	qp.OPENCODE.write_text(json.dumps({"exhausted_until": NOW - 1}))
	case("expired", route()["plan"] == low)
	qp.OPENCODE.write_text("{")
	case("corrupt", route()["plan"] == low)

print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if all(results) else 1)
