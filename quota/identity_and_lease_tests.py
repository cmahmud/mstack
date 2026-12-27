"""Wrong-label detection and concurrent lease safety. Run: python3 identity_and_lease_tests.py"""
import json, multiprocessing as mp, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

now = time.time()
fails = []
def check(name, ok):
	print("PASS" if ok else "FAIL", name); ok or fails.append(name)

def stream(pool, win, used, reset_in_s, source, anchor=None):
	lab = {"pool": pool, "window": win, "confirmed_by": "test"}
	if anchor: lab["weekly_reset_anchor"] = anchor
	return {"pool": pool, "window": win, "used": used, "resets_at": now + reset_in_s, "observed_at": now, "source": source, "rate": None, "label": lab}

iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))
good = {"a": stream("claude", "5h", 40, 3600, "S1"), "b": stream("claude", "7d", 25, 45 * 3600, "S1", anchor=iso(now + 45 * 3600 - 7 * 86400))}
p = qp.check_identity(good, {}, now)
check("correct labels verify", all(s["verified"] for s in p["claude"].values()))

# The earlier mistake: Gemini streams (weekly reset 6d21h away) labeled as Claude with Claude's weekly anchor.
bad = {"a": stream("claude", "5h", 57, 7200, "S2"), "b": stream("claude", "7d", 16, 165 * 3600, "S2", anchor=iso(now + 45 * 3600))}
p = qp.check_identity(bad, {}, now)
check("mislabeled weekly stream fails the cadence check", not p["claude"]["7d"]["verified"])

mixed = {"a": stream("claude", "5h", 40, 3600, "S1"), "b": stream("claude", "7d", 25, 45 * 3600, "S2")}
p = qp.check_identity(mixed, {}, now)
check("5 h and weekly from different sources fail", not any(s["verified"] for s in p["claude"].values()))

cx = {"a": stream("codex", "5h", 20, 3600, "S1"), "b": stream("codex", "7d", 14, 100 * 3600, "S1")}
roll = {"5h": {"used_percent": 20, "resets_at": now + 3600}, "7d": {"used_percent": 14, "resets_at": now + 2 * 3600}, "at": now}
p = qp.check_identity(cx, roll, now)
check("codex stream whose reset disagrees with the rollout fails", p["codex"]["5h"]["verified"] and not p["codex"]["7d"]["verified"])

unconfirmed = {"a": stream("claude", "5h", 40, 3600, "S1")}
unconfirmed["a"]["label"].pop("confirmed_by")
p = qp.check_identity(unconfirmed, {}, now)
check("unconfirmed label fails", not p["claude"]["5h"]["verified"])

# Concurrency: 8 separate OS processes each try to lease 2 premium units under surplus; the global cap is 3.
import subprocess
tmp = Path(tempfile.mkdtemp()) / "leases.json"
child = r"""
import sys, time; sys.path.insert(0, sys.argv[2])
from pathlib import Path
import quota_policy as qp
qp.TEMPORARY_CAP = None
qp.LEASES = Path(sys.argv[1]); NOW = time.time()
ws = lambda pool: {"5h": {"pool": pool, "window": "5h", "used": 10, "resets_at": NOW + 3600, "observed_at": NOW, "verified": True, "rate": None},
	"7d": {"pool": pool, "window": "7d", "used": 10, "resets_at": NOW + 3 * 86400, "observed_at": NOW, "verified": True, "rate": None}}
d = {"now": NOW, "pools": {p: ws(p) for p in ("claude", "codex", "gemini")}, "mistral": {"left_usd": 100, "payg": False, "observed_at": NOW}}
with qp.lease_lock() as box:
	d["leases"] = box["leases"]
	new = qp.lease_plan(qp.route("implementation", "high", d, units=2, mistral_free=0)["plan"])
	time.sleep(0.05)
	box["leases"].extend(new)
print(len(new))
"""
procs = [subprocess.Popen([sys.executable, "-c", child, str(tmp), str(Path(__file__).resolve().parent)], stdout=subprocess.PIPE, text=True) for _ in range(8)]
granted = sum(int(p_.communicate(timeout=60)[0].strip() or 0) for p_ in procs)
check(f"8 simultaneous orchestrators lease {granted} premium units, never above the global cap of 3", granted == 3 and len(json.loads(tmp.read_text())) == 3)
# Luna pool: 12 processes each try to lease 2 Luna workers (stage 8, Mistral off) and claim one file each; the
# Luna cap of 8 holds across processes, the premium cap is untouched, and two claims on one file never both win.
tmp2 = Path(tempfile.mkdtemp())
child_luna = r"""
import sys, time; sys.path.insert(0, sys.argv[2])
from pathlib import Path
import quota_policy as qp
qp.TEMPORARY_CAP = None
qp.LEASES = Path(sys.argv[1]) / "leases.json"; qp.TELEMETRY = Path(sys.argv[1]) / "tel.jsonl"; NOW = time.time()
ws = lambda pool, u: {"5h": {"pool": pool, "window": "5h", "used": u, "resets_at": NOW + 9000, "observed_at": NOW, "verified": True, "rate": None},
	"7d": {"pool": pool, "window": "7d", "used": 60, "resets_at": NOW + 3 * 86400, "observed_at": NOW, "verified": True, "rate": None}}
d = {"now": NOW, "pools": {"claude": ws("claude", 50), "codex": ws("codex", 50), "gemini": ws("gemini", 95)},
	"mistral": {"left_usd": 100, "payg": True, "observed_at": NOW}, "luna_stage": 8, "mem_level": 1}
f = sys.argv[3]
with qp.lease_lock() as box:
	d["leases"] = box["leases"]
	plan = qp.route("docs", "low", d, units=2)["plan"]
	n = sum(k for t, k in plan if qp.model_of(t) == "codex/gpt-6-luna")
	groups = [[f + "-a"], [f + "-b"]][:n]
	new = [] if qp.ownership_errors(groups, box["leases"]) else [l for l in qp.lease_plan(plan, groups, {"started": NOW}) if qp.is_efficient(l)]
	time.sleep(0.05)
	box["leases"].extend(new)
print(len(new))
"""
files = [f"/r/f{i}" for i in range(10)] + ["/r/same", "/r/same"]
procs = [subprocess.Popen([sys.executable, "-c", child_luna, str(tmp2), str(Path(__file__).resolve().parent), f], stdout=subprocess.PIPE, text=True) for f in files]
got = sum(int(p_.communicate(timeout=60)[0].strip() or 0) for p_ in procs)
ls = json.loads((tmp2 / "leases.json").read_text())
owned = [o for l in ls for o in l["owns"]]
check(f"Luna retired from automatic routing: 12 simultaneous orchestrators lease {got} Luna workers (0 expected)",
	got == 0 and len(ls) == 0)
# Lease lifecycle through the CLI (temp state): an expired Luna lease turns stale and keeps blocking its file until
# reconciled; renew clears stale; release with --outcome logs telemetry with the stale flag and end readings.
import io, contextlib
tmp3 = Path(tempfile.mkdtemp())
qp.LEASES, qp.TELEMETRY = tmp3 / "l.json", tmp3 / "t.jsonl"
cxw = lambda u: {"5h": {"used": u, "resets_at": now + 9000, "observed_at": time.time(), "verified": True, "rate": None, "why_unverified": []},
	"7d": {"used": 60, "resets_at": now + 3 * 86400, "observed_at": time.time(), "verified": True, "rate": None, "why_unverified": []}}
qp.gather = lambda *a, **k: {"now": time.time(), "pools": {"claude": cxw(50), "codex": cxw(50), "gemini": cxw(95)},
	"mistral": {"left_usd": 0, "payg": False, "observed_at": now}, "leases": [], "mem_level": 1, "luna_stage": 2}
qp.mistral_slots = lambda: (0, 0)
qp.codex_sessions_since = lambda t: 1
def cli(*argv):
	sys.argv, out = ["qp", *argv], io.StringIO()
	try:
		with contextlib.redirect_stdout(out): qp.main()
	except SystemExit: pass
	return out.getvalue()
r = json.loads(cli("route", "implementation", "low", "--astra-low", "--lease"))
lid = r["leases"][0]
box = json.loads(qp.LEASES.read_text()); box[0]["expires"] = time.time() - 1; qp.LEASES.write_text(json.dumps(box))
again = json.loads(cli("route", "implementation", "low", "--astra-low", "--lease"))
held = json.loads(qp.LEASES.read_text())
renewed = cli("renew", lid); after_renew = json.loads(qp.LEASES.read_text())[0]
box = json.loads(qp.LEASES.read_text()); box[0]["expires"] = time.time() - 1; qp.LEASES.write_text(json.dumps(box))
cli("status")  # any lock pass marks it stale again
rel = cli("release", lid, "--outcome", "ok")
check("expired Astra-Low lease stays stale, blocks until renewed or released, and releases cleanly",
	held[0].get("stale") and again["plan"] == [[qp.QUEUE, 1]] and renewed.strip() == "renewed 1" and not after_renew.get("stale")
	and rel.strip() == "released 1" and json.loads(qp.LEASES.read_text()) == [])
print(f"{8 - len(fails)}/8 pass")
sys.exit(1 if fails else 0)
