"""Offline tests for the Astra tiers of the router (route(..., astra_low=True)).

Interface: base/quota_policy.py (route, T, QUEUE, lease_plan, model_of) and base/scenarios.py (fixtures). The
fixtures are mirrored here because base/scenarios.py runs its own suite at import time.

Contract under test:
  T["astra_low" | "astra_medium"] -> codex/gpt-6.3-astra, reasoningEffort low/medium, serviceTier=default (never
    priority, never credits). The high tier is off the approved roster; ASTRA_COST["high"] stays for legacy leases.
  Lease cost per worker: 3/0.9 and 4/1.2 pp of the 5 h and weekly windows (legacy high: 6/1.8, still charged).
  Only low-complexity implementation, exploration, debug and review use it. Review requires --implementer and may
  never match the implementer's base model, in the plan, the reviewer or the shadow_reviewer.

Offline and side-effect free: fixtures only. No Token Monitor read, no lease file, no network, no product repository.
Run: python3 astra_tests.py   (exit 1 on any failure)
"""
import json, subprocess, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

NOW = 1_800_000_000.0
ASTRA = "codex/gpt-6.3-astra"
TIERS = {"astra_low": ("low", {"5h": 3.0, "7d": 0.9}),
	"astra_medium": ("medium", {"5h": 4.0, "7d": 1.2})}
LEGACY_HIGH = {"5h": 6.0, "7d": 1.8}


# ---------- fixtures (same shape as base/scenarios.py) ----------

def w(pool, win, used, reset_min, age_min=2, verified=True, rate=None):
	return {"pool": pool, "window": win, "used": used, "resets_at": NOW + reset_min * 60, "observed_at": NOW - age_min * 60,
		"verified": verified, "why_unverified": [] if verified else ["label not confirmed"], "rate": rate}


def data(*ws, payg=False, left=130.0, leases=()):
	pools = {}
	for x in ws:
		pools.setdefault(x["pool"], {})[x["window"]] = x
	return {"now": NOW, "pools": pools, "mistral": {"left_usd": left, "observed_at": NOW, "payg": payg}, "leases": list(leases)}


def dd(*ws, stage=2, mem=1, mistral_busy=0, **kw):
	d = data(*ws, **kw)
	d.update(luna_stage=stage, mem_level=mem, mistral_busy=mistral_busy)
	return d


CL = [w("claude", "5h", 50, 150), w("claude", "7d", 60, 3 * 1440)]
CX = [w("codex", "5h", 50, 150), w("codex", "7d", 60, 3 * 1440)]
CX_SURPLUS = [w("codex", "5h", 10, 60), w("codex", "7d", 15, 3 * 1440)]
GM_BLOCKED = [w("gemini", "5h", 10, 150), w("gemini", "7d", 97, 4 * 1440)]
UNV = [w(p, win, 50 if win == "5h" else 60, 150, verified=False) for p in ("claude", "codex", "gemini") for win in ("5h", "7d")]
B = lambda p: [w(p, "5h", 95, 60), w(p, "7d", 95, 3 * 1440)]
OFF = dict(payg=True)  # Mistral unavailable: no GLM/DeepSeek worker can hide an Astra decision
def LOW(stale=False):
	"""A real Astra-Low lease from qp.lease_plan, active or expired into qp.mark_stale's stale state."""
	l = qp.lease_plan([(qp.T["astra_low"], 1)])[0]
	if stale:
		l["expires"] -= qp.LEASE_TTL_S + 1
	return qp.mark_stale([l], time.time())


# ---------- harness ----------

results = []


def case(name, call, check):
	try:
		r = call()
		ok = bool(check(r))
	except Exception as e:  # an unimplemented router reports a failure line, not a traceback
		ok, r = False, f"{type(e).__name__}: {e}"
	results.append(ok)
	show = {k: r[k] for k in ("plan", "reviewer", "shadow_reviewer") if k in r} if isinstance(r, dict) and "plan" in r else r
	print("PASS" if ok else "FAIL", name, "->", show)


def units(r):
	return sum(n for _, n in r["plan"])


def astra_hits(r):
	"""Every Astra target an output names: the plan, the reviewer and the shadow reviewer."""
	hits = [t for t, _ in r["plan"] if ASTRA in t]
	return hits + [v for v in (r.get("reviewer"), r.get("shadow_reviewer")) if isinstance(v, str) and ASTRA in v]


def impl_models(implementer):
	return {qp.model_of(t) for t in implementer.split(",") if t}


# ---------- tiers ----------

case("two approved tiers of one Codex model, effort by tier, serviceTier=default; the high tier is legacy accounting only",
	lambda: [(k, qp.T[k]) for k in TIERS],
	lambda rows: all(qp.model_of(t) == ASTRA and f"reasoningEffort={TIERS[k][0]}" in t and "serviceTier=default" in t
		and "priority" not in t and "credits" not in t for k, t in rows)
		and "astra_high" not in qp.T and qp.ASTRA_COST["high"] == LEGACY_HIGH)
case("lease cost per worker is 3/0.9 and 4/1.2 pp on the Codex pool; a legacy high lease is still charged 6/1.8",
	lambda: [(k, qp.lease_plan([(qp.T[k], 1)])[0]) for k in TIERS]
		+ [qp.cost_of("codex/gpt-6.3-astra reasoningEffort=high serviceTier=default")],
	lambda ls: all(l["cost"] == TIERS[k][1] and l["pool"] == "codex" for k, l in ls[:2]) and ls[2] == LEGACY_HIGH)
case("Mistral off: bulk low work uses OpenCode DeepSeek 1214 Free first; low debug uses Astra Low",
	lambda: [qp.route(k, "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, **OFF)) for k in ("implementation", "exploration", "test", "debug")],
	lambda rs: [r["plan"] for r in rs] == [[(qp.T["oc_ds_low"], 1)]] * 3 + [[(qp.T["astra_low"], 1)]])

# ---------- selection ----------

case("astra_low takes low-complexity implementation, exploration and debug",
	lambda: [qp.route(k, "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, **OFF), astra_low=True) for k in ("implementation", "exploration", "debug")],
	lambda rs: all(r["plan"] == [(qp.T["astra_low"], 1)] for r in rs))
case("docs, test, ui, critical and every high-complexity kind dispatch no Astra worker (a suggested reviewer may be Astra medium)",
	lambda: [qp.route(k, c, dd(*CL, *CX_SURPLUS, *GM_BLOCKED, **OFF), astra_low=True) for k, c in
		(("docs", "low"), ("test", "low"), ("ui", "low"), ("critical", "low"), ("architecture", "low"),
			("implementation", "high"), ("debug", "high"), ("exploration", "high"))],
	lambda rs: all(not any(ASTRA in t for t, _ in r["plan"]) for r in rs)
		and all((not isinstance(v, str)) or ASTRA not in v or v in (qp.T["astra_low"], qp.T["astra_medium"])
			for r in rs for v in (r.get("reviewer"), r.get("shadow_reviewer"))))
case("one Astra worker, the rest of the batch queues",
	lambda: qp.route("implementation", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, **OFF), units=4, astra_low=True),
	lambda r: r["plan"] == [(qp.T["astra_low"], 1), (qp.QUEUE, 3)])

# ---------- admission ----------

case("unknown Codex quota: no Astra worker, the unit takes a non-Astra path",
	lambda: qp.route("implementation", "low", data(*UNV, payg=True, left=0), astra_low=True),
	lambda r: not astra_hits(r) and units(r) == 1)
case("pools at the 90% hard stop: Astra is never routed, both units queue",
	lambda: qp.route("implementation", "low", data(*B("claude"), *B("codex"), *B("gemini"), payg=True, left=0), units=2, astra_low=True),
	lambda r: not astra_hits(r) and units(r) == 2 and all(t in (qp.QUEUE, "ask the user") for t, _ in r["plan"]))
case("critical memory pressure: no Astra worker and no child at all, reviews included",
	lambda: [qp.route("implementation", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, mem=4, **OFF), astra_low=True),
		qp.route("review", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, mem=4, **OFF), implementer=qp.T["glm_low"], astra_low=True)],
	lambda rs: all(r["plan"] == [(qp.QUEUE, 1)] for r in rs))
ACTIVE, EXPIRED = LOW(), LOW(stale=True)
case("one active Astra-Low lease holds the Low cap: astra_low waits",
	lambda: qp.route("implementation", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, stage=2, leases=ACTIVE, **OFF), astra_low=True),
	lambda r: not ACTIVE[0].get("stale") and not astra_hits(r) and units(r) == 1)
case("one expired Astra-Low lease turns stale and still holds: astra_low waits until reconciled",
	lambda: qp.route("implementation", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, stage=2, leases=EXPIRED, **OFF), astra_low=True),
	lambda r: EXPIRED[0].get("stale") and not astra_hits(r) and units(r) == 1)
case("keep-back holds: 78% used leaves 3 pp above reserve + Codex review keep (routes), 79% leaves 2 pp (waits)",
	lambda: [qp.route("implementation", "low", dd(*CL, w("codex", "5h", u, 150), w("codex", "7d", 60, 3 * 1440), *GM_BLOCKED, **OFF), astra_low=True)
		for u in (78, 79)],
	lambda rs: bool(astra_hits(rs[0])) and not astra_hits(rs[1]))

# ---------- review ----------

REV = lambda impl: qp.route("review", "low", dd(*CL, *CX_SURPLUS, *GM_BLOCKED, **OFF), implementer=impl, astra_low=True)

case("review without --implementer, or with an Astra implementer: no Astra reviewer, any tier",
	lambda: [REV(""), REV(qp.T["astra_low"]), REV(qp.T["astra_low"] + "," + qp.T["glm_low"]), REV(qp.T["astra_medium"])],
	lambda rs: all(not astra_hits(r) for r in rs))
case("independent review: astra_low shadows it, and no Astra output reuses an implementer's base model",
	lambda: [(impl, REV(impl)) for impl in (qp.T["glm_low"], qp.T["glm_low"] + "," + qp.T["helium"])],
	lambda rows: all(astra_hits(r) and all(qp.model_of(v) not in impl_models(impl)
		for v in [r.get("reviewer"), r.get("shadow_reviewer"), *[t for t, _ in r["plan"]]] if isinstance(v, str))
		for impl, r in rows))

# ---------- one Low across independent processes (temporary shared lease file) ----------

CONTEND = r"""
import sys, time; sys.path.insert(0, sys.argv[2])
from pathlib import Path
import quota_policy as qp
qp.TEMPORARY_CAP = None
qp.LEASES = Path(sys.argv[1]); NOW = time.time()
ws = lambda pool, u: {"5h": {"pool": pool, "window": "5h", "used": u, "resets_at": NOW + 3600, "observed_at": NOW, "verified": True, "why_unverified": [], "rate": None},
	"7d": {"pool": pool, "window": "7d", "used": 60, "resets_at": NOW + 3 * 86400, "observed_at": NOW, "verified": True, "why_unverified": [], "rate": None}}
d = {"now": NOW, "pools": {"claude": ws("claude", 50), "codex": ws("codex", 10), "gemini": ws("gemini", 97)},
	"mistral": {"left_usd": 100, "payg": True, "observed_at": NOW}, "luna_stage": 8, "mem_level": 1}
with qp.lease_lock() as box:
	d["leases"] = box["leases"]
	plan = qp.route("implementation", "low", d, astra_low=True)["plan"]
	new = [l for l in qp.lease_plan(plan) if l.get("target") == qp.T["astra_low"]]
	time.sleep(0.05)
	box["leases"].extend(new)
print(len(new))
"""


def contend(leases_path, n):
	procs = [subprocess.Popen([sys.executable, "-c", CONTEND, str(leases_path), str(Path(__file__).resolve().parent)],
		stdout=subprocess.PIPE, text=True) for _ in range(n)]
	granted = sum(int(p_.communicate(timeout=120)[0].strip() or 0) for p_ in procs)
	return granted, json.loads(leases_path.read_text())


SHARED = Path(tempfile.mkdtemp()) / "leases.json"
granted, held = contend(SHARED, 6)
case("6 independent processes contend for a Low under lease_lock: exactly one lease wins",
	lambda: (granted, held),
	lambda g: g[0] == 1 and len(g[1]) == 1 and g[1][0]["target"] == qp.T["astra_low"] and g[1][0]["cost"] == TIERS["astra_low"][1])
for l in held:
	l["expires"] = time.time() - 1
SHARED.write_text(json.dumps(held))
granted, held = contend(SHARED, 3)
case("the expired Low turns stale inside the lock and permits zero further Low workers",
	lambda: (granted, held),
	lambda g: g[0] == 0 and len(g[1]) == 1 and g[1][0].get("stale"))
SHARED.write_text(json.dumps([l for l in held if not l.get("stale")]))  # reconciled, as `release` would
granted, held = contend(SHARED, 3)
case("the stale Low released, the next contender is permitted exactly one",
	lambda: (granted, held),
	lambda g: g[0] == 1 and len(g[1]) == 1 and g[1][0]["target"] == qp.T["astra_low"] and not g[1][0].get("stale"))

print(f"{sum(results)}/{len(results)} astra tests pass")
sys.exit(0 if all(results) else 1)
