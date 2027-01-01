"""Roster tests for the staged quota router: every automatic dispatch names an approved model with exactly
one allowed effort; adaptive reviewer selection; --escalate; the protected Codex review keep; legacy leases.

Offline and side-effect free: fixtures only (same shape as scenarios.py), stdlib only. No Token Monitor
read, no lease or telemetry file, no network. Run: python3 roster_tests.py   (exit 1 on any failure)
"""
import sys
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

NOW = 1_800_000_000.0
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


# ---------- fixtures (same shape as scenarios.py) ----------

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


STATE_WS = {"surplus": lambda p: [w(p, "5h", 10, 60), w(p, "7d", 15, 3 * 1440)],
	"ok": lambda p: [w(p, "5h", 50, 150), w(p, "7d", 60, 3 * 1440)],
	"unknown": lambda p: [w(p, "5h", 10, 60, age_min=200), w(p, "7d", 15, 3 * 1440)],
	"blocked": lambda p: [w(p, "5h", 95, 60), w(p, "7d", 95, 3 * 1440)]}
MISTRAL = {"ok": (False, 6), "payg": (True, 6), "probe": (False, 0)}  # probe: failed Mistral capacity probe -> free 0
CL, CX, GM = STATE_WS["ok"]("claude"), STATE_WS["ok"]("codex"), STATE_WS["ok"]("gemini")
CL_SURPLUS, CX_SURPLUS, GM_SURPLUS = STATE_WS["surplus"]("claude"), STATE_WS["surplus"]("codex"), STATE_WS["surplus"]("gemini")
CX_BLOCKED, GM_BLOCKED = STATE_WS["blocked"]("codex"), STATE_WS["blocked"]("gemini")
CX_KEEP = [w("codex", "5h", 80.5, 150), w("codex", "7d", 60, 3 * 1440)]  # headroom 4.5 pp: just above reserve + keep
OFF = dict(payg=True)
FULL = [{"id": str(i), "pool": "claude", "target": qp.T["opus"], "cost": {"5h": 1, "7d": 1}, "expires": 9e9} for i in range(3)]
KINDS = ("architecture", "critical", "implementation", "ui", "debug", "review", "exploration", "docs", "test")


# ---------- roster checks ----------

def effort_tokens(t):
	return [p for p in t.split() if "=" in p and p.split("=", 1)[0] in qp.EFFORT_KEYS]


def approved_target(t):
	"""In APPROVED, exactly one effort option, that effort allowed, and no removed target ever named."""
	if t in (qp.QUEUE, "ask the user"):
		return True
	m = qp.model_of(t)
	if m not in qp.APPROVED or len(effort_tokens(t)) != 1:
		return False
	e = qp.effort_of(t)
	if e not in qp.APPROVED[m]:
		return False
	return ("gpt-6.2" not in t and "carbon" not in t.lower()
		and not (m in ("claudeAgent/claude-opus-5-5", "claudeAgent/claude-opus-5-6", "claudeAgent/claude-sonnet-5-5") and e == "high")
		and not (m == "codex/gpt-6.3-astra" and e == "high"))


def routed_targets(r):
	"""Every target a route result names: plan, reviewer, shadow reviewer."""
	out = [t for t, _ in r["plan"]]
	out += [v for v in (r.get("reviewer"),) if isinstance(v, str)]
	sh = r.get("shadow_reviewer")
	if isinstance(sh, dict):
		out.append(sh["target"])
	return out


# ---------- a) exhaustive: every dispatch is inside the approved roster ----------

def exhaustive():
	checked, bad = 0, []
	for cs in STATE_WS:
		for xs in STATE_WS:
			for gs in STATE_WS:
				ws = STATE_WS[cs]("claude") + STATE_WS[xs]("codex") + STATE_WS[gs]("gemini")
				for mname, (payg, free) in MISTRAL.items():
					d = dd(*ws, payg=payg)
					for kind in KINDS:
						for cx in ("low", "high"):
							for esc in (False, True):
								for flag in (None, "astra", "astra_low"):
									impl = qp.T["glm_low"] if (flag == "astra_low" and kind == "review") else ""
									r = qp.route(kind, cx, d, units=2, implementer=impl, mistral_free=free,
										astra=flag == "astra", astra_low=flag == "astra_low", escalate=esc)
									for t in routed_targets(r):
										checked += 1
										if not approved_target(t) and len(bad) < 5:
											bad.append((kind, cx, esc, flag, cs, xs, gs, mname, t))
	return checked, bad


checked, bad = exhaustive()
case(f"exhaustive: all {checked} dispatched targets (kinds x complexity x escalate x astra x pools x mistral) are approved",
	lambda: (checked, bad), lambda r: r[0] > 10000 and r[1] == [])
case("every T value names an approved model with exactly one allowed effort",
	lambda: list(qp.T.values()), lambda ts: all(approved_target(t) for t in ts))

# ---------- b) adaptive reviewer ----------

case("independence: an Astra implementer (any effort) excludes Astra reviewers; an Opus implementer excludes Opus",
	lambda: [qp.route("review", "high", data(*CL, *CX, *GM), implementer=i)
		for i in (qp.T["astra_low"], qp.T["astra_medium"], qp.T["opus"])],
	lambda rs: [qp.model_of(rs[i]["plan"][0][0]) for i in range(3)]
		== ["antigravity/gemini-4-neon", "antigravity/gemini-4-neon", "codex/gpt-6.3-astra"])
case("blocked pools fall through: Codex blocked -> Neon; every pool blocked -> ask the user",
	lambda: [qp.route("review", "high", data(*CL, *CX_BLOCKED, *GM), implementer=qp.T["glm_low"]),
		qp.route("review", "high", data(*STATE_WS["blocked"]("claude"), *CX_BLOCKED, *GM_BLOCKED), implementer=qp.T["glm_low"])],
	lambda rs: rs[0]["plan"] == [(qp.T["neon"], 1)] and rs[1]["plan"] == [("ask the user", 1)]
		and any("no independent reviewer" in x for x in rs[1]["why"]))
case("a surplus pool is preferred: Gemini surplus -> Neon reviews before Astra medium, Opus and Sonnet",
	lambda: qp.route("review", "high", data(*CL, *CX, *GM_SURPLUS), implementer=qp.T["glm_low"]),
	lambda r: r["plan"] == [(qp.T["neon"], 1)])
CX81 = [w("codex", "5h", 81, 150), w("codex", "7d", 60, 3 * 1440)]  # Luna quota 0: headroom at reserve + keep
case("Luna reviewer is skipped when Luna has no room; Helium reviews instead",
	lambda: qp.route("review", "low", data(*CL, *CX81, *GM), implementer=qp.T["glm_low"]),
	lambda r: r["plan"] == [(qp.T["helium"], 1)] and "codex/gpt-6-luna" not in [qp.model_of(t) for t, _ in r["plan"]])
case("premium cap full: the review queues with the premium-lease note",
	lambda: qp.route("review", "high", data(*CL_SURPLUS, *CX_SURPLUS, *GM, leases=FULL), implementer=qp.T["glm_low"]),
	lambda r: r["plan"][0][0] == qp.QUEUE and any("premium leases are taken" in x for x in r["why"]))
case("the review route carries its PASS scope and the provisional-order flag",
	lambda: qp.route("review", "low", data(*CL, *CX_SURPLUS, *GM), implementer=qp.T["glm_low"]),
	lambda r: r.get("review_scope") == qp.REVIEW_SCOPE and "PASS with no findings" in r.get("review_scope", "")
		and r.get("review_order_provisional") is True)
case("the shadow reviewer is the runner-up: never the implementer's or the chosen reviewer's model",
	lambda: qp.route("review", "low", data(*CL, *CX_SURPLUS, *GM), implementer=qp.T["glm_low"]),
	lambda r: isinstance(r.get("shadow_reviewer"), dict)
		and qp.model_of(r["shadow_reviewer"]["target"]) not in
		{"acpRegistry_mistral_vibe/zai-glm-5-3", qp.model_of(r["plan"][0][0])})

# ---------- c) escalation ----------

case("escalation moves one approved step up (neon low->medium, helium low->medium; blocked Gemini low UI queues)",
	lambda: [(qp.route("ui", "low", data(*CL, *CX, *GM_SURPLUS)),
			qp.route("ui", "low", data(*CL, *CX, *GM_SURPLUS), escalate=True)),
		(qp.route("exploration", "low", data(*CL, *CX_BLOCKED, *GM_SURPLUS, payg=True)),
			qp.route("exploration", "low", data(*CL, *CX_BLOCKED, *GM_SURPLUS, payg=True), escalate=True)),
		(qp.route("ui", "low", data(*CL, *CX, *GM_BLOCKED)),
			qp.route("ui", "low", data(*CL, *CX, *GM_BLOCKED), escalate=True))],
	lambda rs: [r[0]["plan"][0][0] for r in rs] == [qp.T["helium_low"], qp.T["oc_ds_low"], qp.QUEUE]
		and [r[1]["plan"][0][0] for r in rs] == [qp.T["helium"], qp.T["oc_ds_high"], qp.QUEUE]
		and all(approved_target(t) for r in rs[:2] for t, _ in r[1]["plan"]))
case("escalation moves one approved step up (glm low->high, glm high->max, deepseek off->low; no Haiku/Luna)",
	lambda: [(qp.route("docs", "low", data(*CL_SURPLUS, *CX, *GM), units=3, escalate=True)),
		(qp.route("implementation", "high", data(*CL, *CX, *GM), escalate=True)),
		(qp.route("exploration", "high", data(*CL, *CX, *GM), units=2, escalate=True))],
	lambda rs: rs[0]["plan"] == [(qp.T["glm_high"], 3)]
		and rs[1]["plan"] == [(qp.T["glm_max"], 1)]
		and rs[2]["plan"] == [(qp.T["ds_low"], 2)])
case("a target already at the approved maximum stays unchanged, with a why note (Opus, Neon)",
	lambda: [qp.route("architecture", "high", data(*CL, *CX, *GM), escalate=True),
		qp.route("ui", "high", data(*CL, *CX, *GM), escalate=True)],
	lambda rs: rs[0]["plan"] == [(qp.T["opus"], 1)] and rs[1]["plan"] == [(qp.T["helium"], 1)]
		and all(any("already at the approved maximum effort; pick another model explicitly" in x for x in r["why"]) for r in rs)
		and all(any("--escalate: use only when insufficient reasoning" in x for x in r["why"]) for r in rs))
case("Astra targets never escalate: --astra keeps Astra medium under --escalate",
	lambda: qp.route("debug", "high", data(*CL, *CX_SURPLUS, *GM), astra=True, escalate=True),
	lambda r: r["plan"] == [(qp.T["astra_medium"], 1)]
		and not any("already at the approved maximum" in x for x in r["why"]))

# ---------- d) the protected Codex review keep ----------

DK = dd(*CL, *CX_KEEP, *GM)


def keep_gates():
	st = {p: qp.pool_state(p, DK) for p in ("claude", "codex", "gemini")}
	g = lambda plan, kind: qp.admission_gate(plan, kind, DK, st)[0]
	return [g([("codex/gpt-6-luna reasoningEffort=medium", 1)], "implementation"), g([(qp.T["astra_low"], 1)], "implementation"),
		g([(qp.T["astra_medium"], 1)], "implementation"), g([(qp.T["astra_medium"], 1)], "review")]


case("review keep: Luna, Astra Low and an Astra-medium worker are refused just above reserve+keep; an Astra medium review is admitted",
	lambda: keep_gates(),
	lambda gs: gs[0] == [(qp.QUEUE, 1)] and gs[1] == [(qp.QUEUE, 1)] and gs[2] == [(qp.QUEUE, 1)]
		and gs[3] == [(qp.T["astra_medium"], 1)])
case("review keep: an explicit Astra Low review is refused just above reserve+keep (finding R1-1)",
	lambda: qp.route("review", "low", dd(*CL, *CX_KEEP, *GM), implementer=qp.T["glm_high"], astra_low=True),
	lambda r: all(t != qp.T["astra_low"] for t, _ in r["plan"]))
case("review keep at route level: --astra and --astra-low queue, no Luna is funded, the review routes Astra medium",
	lambda: (qp.route("debug", "high", DK, astra=True), qp.route("implementation", "low", DK, astra_low=True),
		qp.route("implementation", "low", DK), qp.route("review", "high", DK, implementer=qp.T["glm_high"])),
	lambda rs: all(t == qp.QUEUE for t, _ in rs[0]["plan"]) and all(t == qp.QUEUE for t, _ in rs[1]["plan"])
		and all(qp.model_of(t) != "codex/gpt-6-luna" for t, _ in rs[2]["plan"])
		and rs[3]["plan"] == [(qp.T["neon"], 1)])

# ---------- e) legacy leases stay charged ----------

SOL_LEASE = {"id": "legacy", "pool": "codex", "target": "codex/gpt-6.2-sol reasoningEffort=medium",
	"cost": {"5h": 1.0, "7d": 0.3}, "expires": 9e9}
D85 = [w("codex", "5h", 85, 150), w("codex", "7d", 60, 3 * 1440)]


def legacy():
	without = qp.route("review", "high", data(*CL, *D85, *GM), implementer=qp.T["glm_high"])["plan"]
	withl = qp.route("review", "high", data(*CL, *D85, *GM, leases=[SOL_LEASE]), implementer=qp.T["glm_high"])["plan"]
	st = {p: qp.pool_state(p, data(*CL, *D85, *GM, leases=[SOL_LEASE])) for p in ("claude", "codex", "gemini")}
	gate = qp.admission_gate([(qp.T["astra_medium"], 1)], "review", data(*CL, *D85, *GM, leases=[SOL_LEASE]), st)[0]
	return without, withl, gate


case("legacy: an active codex/gpt-6.2-sol lease is still charged to Codex and pushes the reviewer off Codex",
	lambda: legacy(),
	lambda r: r[0] == [(qp.T["neon"], 1)] and r[1] == [(qp.T["neon"], 1)] and r[2] == [(qp.QUEUE, 1)])
case("legacy accounting: Sol and Astra 6.2 COST entries and ASTRA_COST['high'] survive for existing leases",
	lambda: (qp.COST["codex/gpt-6.2-sol"], qp.COST["codex/gpt-6.2-astra"], qp.ASTRA_COST["high"],
		qp.cost_of("codex/gpt-6.2-sol reasoningEffort=medium"),
		qp.cost_of("codex/gpt-6.3-astra reasoningEffort=high serviceTier=default")),
	lambda r: r[0] == {"5h": 1.0, "7d": 0.3} and r[1] == {"5h": 2.0, "7d": 0.6}
		and r[2] == {"5h": 6.0, "7d": 1.8} and r[3] == r[0] and r[4] == r[2])

# ---------- Opus only plans: it is never a worker or reviewer ----------

def opus_sweep():
	bad = []
	for cs in STATE_WS:
		for xs in STATE_WS:
			for gs in STATE_WS:
				ws = STATE_WS[cs]("claude") + STATE_WS[xs]("codex") + STATE_WS[gs]("gemini")
				for mname, (payg, free) in MISTRAL.items():
					d = dd(*ws, payg=payg)
					for kind in KINDS:
						if kind == "architecture":  # the planning thread itself
							continue
						for cx in ("low", "high"):
							for esc in (False, True):
								for flag in (None, "astra", "astra_low"):
									impl = qp.T["glm_low"] if (flag == "astra_low" and kind == "review") else ""
									r = qp.route(kind, cx, d, units=2, implementer=impl, mistral_free=free,
										astra=flag == "astra", astra_low=flag == "astra_low", escalate=esc)
									allow_56 = (kind == "critical" and cx == "high" and cs == "surplus" and not esc and flag is None)
									bad += [(kind, cx, esc, flag, cs, xs, gs, mname, t) for t in routed_targets(r)
										if "claude-opus" in t and not (allow_56 and t == qp.T["opus_56"] and t in dict(r["plan"]))][:1]
	return bad


case("Opus discipline: only architecture (5.5) or surplus critical-high specialist (5.6, never reviewer)",
	lambda: opus_sweep()[:5], lambda r: r == [])
case("architecture still routes to Opus (this thread)",
	lambda: qp.route("architecture", "high", dd(*CL_SURPLUS, *CX, *GM)), lambda r: r["plan"] == [(qp.T["opus"], 1)])


def temporary(kind="ui", level="high", state="surplus", active=0, units=1, **flags):
	lease = {"pool": "claude", "target": qp.T["sonnet"], "cost": qp.cost_of(qp.T["sonnet"])}
	return qp.route(kind, level, dd(*STATE_WS[state]("claude"), *CX_SURPLUS, leases=[lease] * active), units, **flags)


NOW = 1799010000
baseline = temporary()
case("expiry inclusive", lambda: baseline, lambda r: qp.T["sonnet"] not in dict(r["plan"]))
excluded = [("implementation", "low")] + [(k, "high") for k in ("review", "architecture", "critical", "docs", "test", "exploration")]
before = [temporary(*args) for args in excluded]
flags = [{"astra": True}, {"astra_low": True}, {"escalate": True}, {"luna_xhigh": True}]
explicit = [temporary(**f) for f in flags]
ordinary = temporary(state="unknown")
NOW -= 1
case("unchanged excluded kinds", lambda: [temporary(*args) for args in excluded], lambda r: r == before)
case("unchanged flags", lambda: [temporary(**f) for f in flags], lambda r: r == explicit)
case("unchanged unknown", lambda: temporary(state="unknown"), lambda r: r == ordinary)


def weekly(*windows, units=1):
	return qp.route("ui", "high", dd(w("claude", "5h", 50, 150), *windows, *CX_SURPLUS), units)


half = w("claude", "7d", 50, 6 * 1440)
case("ok at 50% remaining", lambda: weekly(half), lambda r: r["plan"] == [(qp.T["sonnet"], 1)])
case("ok limited to one slot", lambda: weekly(half, units=3), lambda r: dict(r["plan"]).get(qp.T["sonnet"]) == 1)
for label, windows in [("49.9% remaining", [dict(half, used=50.1)]), ("missing", []),
		("stale", [dict(half, observed_at=0)]), ("unverified", [dict(half, verified=False)])]:
	case(f"no Sonnet with {label} weekly reading", lambda: weekly(*windows),
		lambda r: qp.T["sonnet"] not in dict(r["plan"]))

grant = {"grant_id": "test", "events_left": 10, "batches_left": 1}
with patch.object(qp, "dot_enabled", return_value=True), patch.object(qp, "dot_status", return_value=grant):
	case("persistent Dot overflow", lambda: temporary("debug", units=7, dot_persistent=True,
		owns=";".join(f"task:unit-{i}" for i in range(7))),
		lambda r: "persistent workerCount=6" in r["plan"][0][0] and len(r["plan"]) > 1
		and qp.T["sonnet"] not in dict(r["plan"]))
for kind, level in [("ui", "low"), ("ui", "high")]:
	case(f"before expiry {kind} {level}", lambda: temporary(kind, level),
		lambda r: r["plan"] == [(qp.T["sonnet"], 1)] and r["reviewer"] != qp.T["sonnet"])
for kind, level in [("debug", "low"), ("debug", "high"), ("implementation", "high")]:
	case(f"before expiry {kind} {level} (Codex first, Sonnet when Codex blocked)",
		lambda: qp.route(kind, level, dd(*CL_SURPLUS, *STATE_WS["blocked"]("codex"), *GM)),
		lambda r: r["plan"] == [(qp.T["sonnet"], 1)] and r["reviewer"] != qp.T["sonnet"])
for active in range(3):
	case(f"cap and fallback with {active} active", lambda: temporary(active=active, units=3),
		lambda r: dict(r["plan"]).get(qp.T["sonnet"], 0) == 2 - active and any(t not in (qp.QUEUE, qp.T["sonnet"]) for t, n in r["plan"]))


# A busy Gemini slot does not rule out a Gemini reviewer: the admission gate and caps still apply.
HELIUM = {"id": "h", "pool": "gemini", "target": qp.T["helium"], "cost": {"5h": 1, "7d": 0.1}, "expires": 9e9}
for name, leases, want in (("one active Helium lease picks Neon", [HELIUM], qp.T["neon"]),
		("shared premium cap full still queues", [HELIUM, *FULL[:2]], qp.QUEUE)):
	case(f"high review of Astra work, {name}", lambda: qp.route("review", "high", dd(*CL, *CX, *GM, leases=leases),
		implementer=qp.model_of(qp.T["astra_low"])), lambda r: r["plan"] == [(want, 1)])


print(f"{sum(results)}/{len(results)} roster tests pass")
sys.exit(0 if all(results) else 1)
