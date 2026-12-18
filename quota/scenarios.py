"""Simulated quota scenarios for quota_policy. Run: python3 scenarios.py (exit 1 on any failure)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quota_policy import route, pool_state, effective_reserve, T, QUEUE, lease_plan, luna_stage, ownership_errors, luna_calibration, is_efficient, mark_stale, mark_codex_overlap, model_of

NOW = 1_800_000_000.0


def w(pool, win, used, reset_min, age_min=2, verified=True, rate=None):
	return {"pool": pool, "window": win, "used": used, "resets_at": NOW + reset_min * 60, "observed_at": NOW - age_min * 60,
		"verified": verified, "why_unverified": [] if verified else ["label not confirmed"], "rate": rate}


def data(*ws, payg=False, left=130.0, leases=()):
	pools = {}
	for x in ws:
		pools.setdefault(x["pool"], {})[x["window"]] = x
	return {"now": NOW, "pools": pools, "mistral": {"left_usd": left, "observed_at": NOW, "payg": payg}, "leases": list(leases)}


# Steady state: mid-window, on pace, nothing expiring.
CL = [w("claude", "5h", 50, 150), w("claude", "7d", 60, 3 * 1440)]
CX = [w("codex", "5h", 50, 150), w("codex", "7d", 60, 3 * 1440)]
GM = [w("gemini", "5h", 50, 150), w("gemini", "7d", 60, 3 * 1440)]
CL_SURPLUS = [w("claude", "5h", 20, 45), w("claude", "7d", 30, 3 * 1440)]
CX_SURPLUS = [w("codex", "5h", 10, 60), w("codex", "7d", 15, 3 * 1440)]
GM_SURPLUS = [w("gemini", "5h", 10, 60), w("gemini", "7d", 15, 3 * 1440)]
GM_BLOCKED = [w("gemini", "5h", 10, 150), w("gemini", "7d", 97, 4 * 1440)]
CX_BLOCKED = [w("codex", "5h", 95, 60), w("codex", "7d", 60, 3 * 1440)]
results = []


def case(name, d, call, check):
	r = call(d)
	ok = bool(check(r))
	results.append(ok)
	show = {k: r[k] for k in ("plan", "reviewer", "states") if k in r} if isinstance(r, dict) and "plan" in r else r
	print("PASS" if ok else "FAIL", name, "->", show)


case("steady state: benchmark routing, no proactive premium", data(*CL, *CX, *GM),
	lambda d: route("implementation", "high", d, units=3),
	lambda r: r["plan"] == [(T["glm_high"], 3)] and r["reviewer"] == T["astra_medium"])
case("Claude surplus: Opus is planner-only, high impl stays on GLM 5.3 and Astra reviews", data(*CL_SURPLUS, *CX, *GM),
	lambda d: route("implementation", "high", d, units=1, mistral_free=6),
	lambda r: r["plan"] == [(T["glm_high"], 1)] and r["reviewer"] == T["astra_medium"])
case("Gemini surplus, 8 units: Helium high takes surplus slots, rest on GLM 5.3", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("implementation", "high", d, units=8, mistral_free=6),
	lambda r: r["plan"][0][0] == T["helium_high"] and r["plan"][1] == (T["glm_high"], 8 - r["plan"][0][1]))
case("Codex surplus, critical logic: Astra medium implements, Neon reviews", data(*CL, *CX_SURPLUS, *GM),
	lambda d: route("critical", "high", d),
	lambda r: r["plan"][0][0] == T["astra_medium"] and r["reviewer"] == T["neon"])
case("Claude surplus, critical logic: Opus is planner-only, GLM 5.3 implements and Astra reviews", data(*CL_SURPLUS, *CX, *GM),
	lambda d: route("critical", "high", d),
	lambda r: r["plan"] == [(T["glm_high"], 1)] and r["reviewer"] == T["astra_medium"])
case("no surplus, critical logic: GLM 5.3 high plus mandatory review", data(*CL, *CX, *GM),
	lambda d: route("critical", "high", d),
	lambda r: r["plan"] == [(T["glm_high"], 1)] and r["reviewer"] == T["astra_medium"])
case("mixed Sonnet + Astra medium plan: reviewer is Neon (implemented nothing)", data(*CL, *CX, *GM),
	lambda d: route("review", "high", d, implementer="claudeAgent/claude-sonnet-5-5 effort=medium," + T["astra_medium"]),
	lambda r: r["plan"] == [(T["neon"], 1)])
case("Opus and Neon both implemented: Astra medium reviews", data(*CL, *CX, *GM),
	lambda d: route("review", "high", d, implementer=T["opus"] + "," + T["neon"]),
	lambda r: r["plan"][0][0] == T["astra_medium"])
case("Codex at 92%: reviews move off Codex (Neon)", data(*CL, w("codex", "5h", 92, 60), w("codex", "7d", 30, 3000), *GM),
	lambda d: route("review", "high", d, implementer=T["glm_high"]),
	lambda r: r["plan"] == [(T["neon"], 1)])
case("stale Claude reading: unknown, 1 slot, no proactive Sonnet", data(w("claude", "5h", 5, 30, age_min=120), w("claude", "7d", 5, 3000), *CX, *GM),
	lambda d: route("implementation", "high", d, units=2),
	lambda r: r["states"]["claude"] == "unknown" and all(not t.startswith("claudeAgent") for t, n in r["plan"]))
case("unconfirmed label: unknown", data(w("claude", "5h", 5, 30, verified=False), w("claude", "7d", 5, 3000, verified=False), *CX, *GM),
	lambda d: pool_state("claude", d)["state"], lambda s: s == "unknown")
case("5 h surplus but weekly nearly spent: no surplus", data(w("claude", "5h", 10, 30), w("claude", "7d", 75, 3000), *CX, *GM),
	lambda d: pool_state("claude", d)["state"], lambda s: s == "ok")
case("burn rate that would reach the reserve cancels surplus", data(w("claude", "5h", 20, 80, rate=60), w("claude", "7d", 30, 3000), *CX, *GM),
	lambda d: pool_state("claude", d)["state"], lambda s: s == "ok")
case("weekly under pace: surplus without an imminent reset", data(*CL, w("codex", "5h", 30, 200), w("codex", "7d", 20, 2 * 1440), *GM),
	lambda d: pool_state("codex", d)["state"], lambda s: s == "surplus")
case("reserve tapers to the floor near a verified reset", None,
	lambda d: (effective_reserve("claude", "5h", 3 * 3600), effective_reserve("claude", "5h", 30 * 60), effective_reserve("claude", "5h", 60)),
	lambda r: r[0] == 15 and r[1] == 7.5 and r[2] == 6)
case("shared pool: Opus and Sonnet leases both draw on Claude", data(*CL_SURPLUS, *CX, *GM,
		leases=[{"pool": "claude", "cost": {"5h": 6, "7d": 1}, "expires": NOW + 999}] * 2),
	lambda d: pool_state("claude", d)["slots"], lambda s: s <= 1)
case("other orchestrator's leases fill the global cap: no new premium", data(*CL_SURPLUS, *CX_SURPLUS, *GM,
		leases=[{"pool": "codex", "cost": {"5h": 1, "7d": 0.3}, "expires": NOW + 999}] * 3),
	lambda d: route("implementation", "high", d, units=2),
	lambda r: all(not t.startswith(("claudeAgent", "codex")) for t, n in r["plan"]))
case("leases push a pool over the hard stop", data(*CL, w("codex", "5h", 85, 60), w("codex", "7d", 30, 3000), *GM,
		leases=[{"pool": "codex", "cost": {"5h": 6, "7d": 1}, "expires": NOW + 999}]),
	lambda d: pool_state("codex", d)["state"], lambda s: s == "blocked")
case("Astra only on demand", data(*CL, *CX_SURPLUS, *GM),
	lambda d: (route("debug", "high", d), route("debug", "high", d, astra=True)),
	lambda r: all(not t.startswith("codex/gpt-6.2-astra") for t, n in r[0]["plan"]) and r[1]["plan"] == [(T["astra_medium"], 1)])
case("Astra requested with unknown Codex quota: queues instead of dispatching Opus as a worker", data(*CL, w("codex", "5h", 10, 60, age_min=200), w("codex", "7d", 15, 3000), *GM),
	lambda d: route("debug", "high", d, astra=True), lambda r: r["plan"] == [(QUEUE, 1)])
case("Gemini blocked: low UI queues instead of spending Claude (Sonnet retired)", data(*CL, *CX, w("gemini", "5h", 95, 60), w("gemini", "7d", 30, 3000)),
	lambda d: route("ui", "low", d), lambda r: r["plan"] == [(QUEUE, 1)])
case("Antigravity Claude/GPT never routed", data(*CL_SURPLUS, *CX_SURPLUS, *GM),
	lambda d: [route(k, c, d, units=4) for k in ("implementation", "ui", "debug", "critical", "review") for c in ("low", "high")],
	lambda rs: all(not t.startswith(("antigravity/claude-", "antigravity/gpt-")) for r in rs for t, n in r["plan"]))
case("exploration, docs and tests never premium, even with surplus", data(*CL_SURPLUS, *CX_SURPLUS, *GM),
	lambda d: [route(k, "high", d, units=3) for k in ("exploration", "docs", "test")],
	lambda rs: all(t.startswith("acpRegistry") for r in rs for t, n in r["plan"]))
case("Mistral pay-as-you-go on, Codex blocked: STOP, Helium low (1) + OpenCode DeepSeek 1214 Free (3)", data(*CL, *CX_BLOCKED, *GM, payg=True),
	lambda d: route("exploration", "low", d, units=4),
	lambda r: r["plan"] == [(T["helium_low"], 1), (T["oc_ds_low"], 3)] and any("STOP" in x for x in r["why"]))
case("Mistral pay-as-you-go on, Codex and Gemini blocked: OpenCode DeepSeek 1214 Free takes bulk overflow (Opus protected)", data(*CL, *CX_BLOCKED, *GM_BLOCKED, payg=True),
	lambda d: route("exploration", "low", d, units=4),
	lambda r: r["plan"] == [(T["oc_ds_low"], 4)] and any("STOP" in x for x in r["why"]))
case("architecture always Opus", data(*CL_SURPLUS, *CX_SURPLUS, *GM),
	lambda d: route("architecture", "high", d), lambda r: r["plan"] == [(T["opus"], 1)])
case("lease_plan records only premium units", None,
	lambda d: lease_plan([(T["opus"], 2), (T["glm_high"], 4), (QUEUE, 1)]),
	lambda ls: len(ls) == 2 and all(l["pool"] == "claude" for l in ls))

case("review waits when the global premium lease cap is full (dispatch review #4)",
	data(*CL_SURPLUS, *CX_SURPLUS, *GM, leases=[{"id": str(i), "pool": "claude", "target": T["opus"], "cost": {"5h": 1, "7d": 1}, "expires": 9e9} for i in range(3)]),
	lambda d: route("review", "high", d, implementer=T["glm_high"]), lambda r: r["plan"][0][0] == QUEUE)
FULL = [{"id": str(i), "pool": "claude", "target": T["opus"], "cost": {"5h": 1, "7d": 1}, "expires": 9e9} for i in range(3)]
case("global premium cap full: low docs skips premium fallback and uses OpenCode DeepSeek 1214 Free",
	data(*CL_SURPLUS, *CX_BLOCKED, *GM, leases=FULL, payg=True),
	lambda d: route("docs", "low", d), lambda r: r["plan"] == [(T["oc_ds_low"], 1)])
case("high-complexity debug default (Astra medium) queues when the cap is full",
	data(*CL_SURPLUS, *CX_SURPLUS, *GM, leases=FULL),
	lambda d: route("debug", "high", d), lambda r: all(t == QUEUE for t, _ in r["plan"]))
# Hydrogen: eligible efficient worker when Gemini quota allows (user decision 2026-12-08); Neon keeps UI.
case("Gemini surplus: low implementation goes to Hydrogen low first, rest Mistral", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("implementation", "low", d, units=4),
	lambda r: r["plan"][0][0] == T["helium_low"] and r["plan"][-1][0] == T["glm_low"] and sum(n for _, n in r["plan"]) == 4)
case("Gemini surplus: bounded test work goes to Hydrogen low first", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("test", "low", d, units=2),
	lambda r: r["plan"][0][0] == T["helium_low"])
case("Gemini ok (not surplus): low implementation stays on Mistral", data(*CL, *CX, *GM),
	lambda d: route("implementation", "low", d),
	lambda r: r["plan"] == [(T["glm_low"], 1)])
case("Gemini blocked: Hydrogen never chosen", data(*CL, *CX, *GM_BLOCKED, payg=True),
	lambda d: [route(k, "low", d) for k in ("implementation", "test", "docs", "exploration", "debug")],
	lambda rs: all(T["helium"] not in [t for t, _ in r["plan"]] and T["helium_low"] not in [t for t, _ in r["plan"]] for r in rs))
case("Gemini surplus: high implementation does not go to Hydrogen", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("implementation", "high", d),
	lambda r: all(t not in [t2 for t2, _ in r["plan"]] for t in (T["helium"], T["helium_low"])) and r["reviewer"] is not None)
case("Gemini surplus: UI keeps Neon low", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("ui", "low", d),
	lambda r: r["plan"] == [(T["neon_low"], 1)])
case("Gemini surplus but global premium cap full: Hydrogen waits, Mistral works", data(*CL, *CX, *GM_SURPLUS, leases=FULL),
	lambda d: route("implementation", "low", d),
	lambda r: all(t not in [t2 for t2, _ in r["plan"]] for t in (T["helium"], T["helium_low"])) and r["plan"][0][0] == T["glm_low"])
case("Gemini surplus: low debug goes to Hydrogen low first", data(*CL, *CX, *GM_SURPLUS),
	lambda d: route("debug", "low", d),
	lambda r: r["plan"][0][0] == T["helium_low"])
# Haiku: lightweight worker in the Claude pool (user decision 2026-12-08). Claude is the scarcest pool, so
# Hydrogen is preferred, Haiku takes at most one unit of surplus, and Opus/Sonnet roles are unchanged.
CL_BLOCKED = [w("claude", "5h", 95, 60), w("claude", "7d", 60, 3 * 1440)]
case("Claude surplus, Gemini ok: Haiku retired, low docs stays on Mistral", data(*CL_SURPLUS, *CX, *GM),
	lambda d: route("docs", "low", d, units=3),
	lambda r: r["plan"] == [(T["glm_low"], 3)])
case("Claude available (surplus), Gemini surplus: Hydrogen low preferred over Haiku", data(*CL_SURPLUS, *CX, *GM_SURPLUS),
	lambda d: route("exploration", "low", d, units=2),
	lambda r: r["plan"][0] == (T["helium_low"], 1) and "claudeAgent/claude-haiku-5-5" not in [model_of(t) for t, _ in r["plan"]])
case("Claude surplus: Haiku retired, bounded low implementation stays on Mistral", data(*CL_SURPLUS, *CX, *GM),
	lambda d: route("implementation", "low", d),
	lambda r: r["plan"] == [(T["glm_low"], 1)])
case("Claude surplus: Haiku never takes high-complexity, debug, critical or UI work", data(*CL_SURPLUS, *CX, *GM),
	lambda d: [route("implementation", "high", d), route("debug", "low", d), route("critical", "high", d), route("ui", "low", d), route("exploration", "high", d)],
	lambda rs: all("claudeAgent/claude-haiku-5-5" not in [model_of(t) for t, _ in r["plan"]] for r in rs))
case("Claude constrained (ok, not surplus), Mistral available: no Haiku", data(*CL, *CX, *GM),
	lambda d: [route(k, "low", d) for k in ("exploration", "docs", "test", "implementation")],
	lambda rs: all("claudeAgent/claude-haiku-5-5" not in [model_of(t) for t, _ in r["plan"]] for r in rs))
case("Claude constrained, Mistral off, Codex and Gemini blocked: low impl uses OpenCode Free, high impl queues", data(*CL, *CX_BLOCKED, *GM_BLOCKED, payg=True),
	lambda d: (route("implementation", "low", d), route("implementation", "high", d)),
	lambda rs: rs[0]["plan"] == [(T["oc_ds_low"], 1)] and rs[1]["plan"] == [(QUEUE, 1)])
case("Claude exhausted: Haiku never chosen", data(*CL_BLOCKED, *CX, *GM_BLOCKED, payg=True),
	lambda d: [route(k, "low", d) for k in ("exploration", "docs", "test", "implementation")],
	lambda rs: all("claudeAgent/claude-haiku-5-5" not in [model_of(t) for t, _ in r["plan"]] for r in rs))
case("Claude surplus but global premium cap full: Haiku waits, Mistral works", data(*CL_SURPLUS, *CX, *GM, leases=FULL),
	lambda d: route("docs", "low", d, units=2),
	lambda r: "claudeAgent/claude-haiku-5-5" not in [model_of(t) for t, _ in r["plan"]] and r["plan"][0][0].startswith("acpRegistry"))
case("architecture still Opus with Claude surplus", data(*CL_SURPLUS, *CX, *GM),
	lambda d: route("architecture", "low", d), lambda r: r["plan"] == [(T["opus"], 1)])
# Luna pool (codex/gpt-6-luna; medium for automatic low-complexity work, high only via --escalate, 2026-12-08):
# efficient workers with their own cap (ramp 2/4/8), separate from the premium cap but charged to Codex quota;
# OK and SURPLUS states; Codex headroom above the reserve plus CODEX_REVIEW_KEEP stays for Codex reviews; Luna
# replaces unavailable Mistral and takes Mistral overflow.
LIGHT = ("exploration", "docs", "test", "implementation")
L = lambda n, start=0: [{"id": f"l{i}", "pool": "codex", "class": "efficient", "target": "codex/gpt-6-luna reasoningEffort=high", "cost": {"5h": 1.0, "7d": 0.3},
	"expires": 9e9, "owns": [f"/x/{i}"]} for i in range(start, start + n)]


def dd(*ws, stage=2, mem=1, mistral_busy=0, **kw):
	d = data(*ws, **kw)
	d.update(luna_stage=stage, mem_level=mem, mistral_busy=mistral_busy)
	return d


luna_n = lambda r: sum(n for t, n in r["plan"] if model_of(t) == "codex/gpt-6-luna")
OFF = dict(payg=True)  # Mistral unavailable (stands in for the Education allowance ending)
case("Codex ok, Gemini blocked, Mistral off -> Astra Low (1) + OpenCode DeepSeek 1214 Free (5)", dd(*CL, *CX, *GM_BLOCKED, **OFF),
	lambda d: route("implementation", "low", d, units=6), lambda r: r["plan"] == [(T["astra_low"], 1), (T["oc_ds_low"], 5)])
case("Luna at memory limit with Codex quota: work waits rather than spending Claude", dd(*CL, *CX, *GM_BLOCKED, mem=4, **OFF),
	lambda d: route("docs", "low", d, units=2), lambda r: r["plan"] == [(QUEUE, 2)])
case("Luna retired: ramp stages 4 and 8 emit 0 Luna workers", None,
	lambda _: [luna_n(route("implementation", "low", dd(*CL, *CX, *GM_BLOCKED, stage=s, **OFF), units=12)) for s in (4, 8)],
	lambda ns: ns == [0, 0])
case("Luna retired: active legacy Luna leases emit 0 new Luna", None,
	lambda _: [luna_n(route("docs", "low", dd(*CL, *CX, *GM_BLOCKED, stage=8, leases=L(k), **OFF), units=5)) for k in (6, 8)],
	lambda ns: ns == [0, 0])
case("Luna retired: memory warning/critical emit 0 Luna", None,
	lambda _: [luna_n(route("test", "low", dd(*CL, *CX, *GM_BLOCKED, stage=8, mem=m, **OFF), units=8)) for m in (2, 4)],
	lambda ns: ns == [0, 0])
case("Codex ok, Mistral available: Mistral first, rest queues (Luna retired)", dd(*CL, *CX, *GM),
	lambda d: route("implementation", "low", d, units=5, mistral_free=2),
	lambda r: r["plan"] == [(T["glm_low"], 2), (QUEUE, 3)])
case("Codex ok, Mistral has room: no Luna (Mistral allowance still used first)", dd(*CL, *CX, *GM),
	lambda d: [route(k, "low", d, units=3) for k in LIGHT], lambda rs: all(luna_n(r) == 0 for r in rs))
case("Codex surplus: Astra Low takes 1 low doc, rest Mistral", dd(*CL, *CX_SURPLUS, *GM),
	lambda d: route("docs", "low", d, units=3), lambda r: r["plan"] == [(T["astra_low"], 1), (T["glm_low"], 2)])
case("Codex and Gemini surplus: Helium low takes one, rest Mistral (Luna retired)", dd(*CL, *CX_SURPLUS, *GM_SURPLUS),
	lambda d: route("exploration", "low", d, units=3), lambda r: r["plan"] == [(T["helium_low"], 1), (T["ds_off"], 2)])
case("Codex and Claude surplus: Astra Low takes bounded light work on Codex surplus", dd(*CL_SURPLUS, *CX_SURPLUS, *GM),
	lambda d: [route(k, "low", d) for k in LIGHT], lambda rs: all(r["plan"] == [(T["astra_low"], 1)] for r in rs))
case("Luna retired: 0 Luna workers at any Codex headroom", None,
	lambda _: [luna_n(route("docs", "low", dd(*CL, w("codex", "5h", u, 150), w("codex", "7d", 60, 3 * 1440), *GM_BLOCKED, stage=8, **OFF), units=8))
		for u in (80, 81)],
	lambda ns: ns == [0, 0])
case("legacy Luna leases still charge Codex quota", None,
	lambda _: pool_state("codex", dd(*CL, w("codex", "5h", 75, 150), w("codex", "7d", 60, 3 * 1440), *GM_BLOCKED, leases=L(4)))["used"]["5h"],
	lambda u: u == 79.0)
case("review keep protected: at Luna's limit Codex keeps reserve + keep headroom and an Astra medium review still runs", None,
	lambda _: (lambda d: (pool_state("codex", d)["headroom"], route("review", "high", d, implementer="codex/gpt-6-luna reasoningEffort=high")["plan"]))(
		dd(*CL, w("codex", "5h", 81, 150), w("codex", "7d", 60, 3 * 1440), *GM, stage=8)),
	lambda r: r[0]["5h"] >= 4.0 and r[0]["7d"] >= 1.2 and r[1] == [(T["astra_medium"], 1)])
case("full premium cap: OpenCode DeepSeek 1214 Free still takes bounded overflow within aggregate cap", dd(*CL, *CX, *GM_BLOCKED, leases=FULL, **OFF),
	lambda d: route("docs", "low", d, units=2), lambda r: r["plan"] == [(T["oc_ds_low"], 2)])
case("separate caps: legacy Luna leases leave premium room and Codex review capacity untouched", None,
	lambda _: (route("implementation", "high", dd(*CL, *CX, *GM_SURPLUS, stage=8, leases=L(8))),
		pool_state("codex", dd(*CL, *CX_SURPLUS, *GM, leases=L(8)))["slots"], route("critical", "high", dd(*CL, *CX_SURPLUS, *GM, leases=L(8)))),
	lambda r: r[0]["plan"][0][0] == T["helium_high"] and r[1] == 3 and r[2]["plan"][0][0] == T["astra_medium"])
case("Codex unknown or blocked: no Luna", None,
	lambda _: [route("docs", "low", dd(*CL, *cx, *GM_BLOCKED, stage=8, **OFF), units=4) for cx in
		([w("codex", "5h", 10, 60, age_min=200), w("codex", "7d", 15, 3000)], CX_BLOCKED)],
	lambda rs: all(luna_n(r) == 0 for r in rs))
case("Luna never takes high, critical, UI, review, architecture or high debug", dd(*CL, *CX_SURPLUS, *GM, stage=8, **OFF),
	lambda d: [route("implementation", "high", d, units=4), route("exploration", "high", d, units=4), route("debug", "high", d),
		route("critical", "high", d), route("ui", "low", d), route("review", "high", d), route("architecture", "low", d)],
	lambda rs: all(luna_n(r) == 0 and not (r["reviewer"] or "").startswith("codex/gpt-6-luna") for r in rs))
case("low debug: Astra Low fallback when Mistral off and Gemini blocked; --astra gets Astra medium", dd(*CL, *CX, *GM_BLOCKED, **OFF),
	lambda d: (route("debug", "low", d, units=2), route("debug", "low", d, astra=True)),
	lambda r: r[0]["plan"] == [(T["astra_low"], 1), (QUEUE, 1)] and r[1]["plan"] == [(T["astra_medium"], 1)])
R = lambda n, conc, outcome="ok", mem=1: [{"conc": conc, "outcome": outcome, "mem": mem}] * n
case("ramp evidence: 2 -> 4 -> 8 only after 10 runs at full concurrency with >= 9 successes", None,
	lambda _: [luna_stage(x) for x in ([], R(10, 2), R(10, 2) + R(10, 4), R(9, 2), R(8, 2) + R(2, 2, "fail"),
		R(10, 2) + R(10, 4, "unreported"))],
	lambda st: st == [2, 4, 8, 2, 2, 4])
case("ramp holds on memory warnings and steps back on failures (incl. reconciled stale leases)", None,
	lambda _: [luna_stage(x) for x in (R(10, 2, mem=2), R(10, 2) + R(10, 4) + R(7, 8) + R(3, 8, "fail"),
		R(10, 2) + R(10, 4) + R(10, 8) + R(2, 1, "fail"))],
	lambda st: st == [2, 2, 8])
case("ownership: disjoint groups pass; shared file, nested dir, active lease or same task key fail", None,
	lambda _: [ownership_errors(g, ls) for g, ls in (
		([["/r/a.py"], ["/r/b.py"], ["task:audit"]], []),
		([["/r/a.py"], ["/r/a.py"]], []),
		([["/r/src"], ["/r/src/x.py"]], []),
		([["/r/a.py"]], [{"id": "z", "owns": ["/r/a.py"]}]),
		([["task:audit"]], [{"id": "z", "owns": ["task:audit"]}]),
		([[]], []))],
	lambda es: es[0] == [] and all(es[1:]))
case("lease_plan: Luna leases are efficient, own one group each and record concurrency", None,
	lambda _: lease_plan([("codex/gpt-6-luna reasoningEffort=high", 2), (T["opus"], 1), (T["glm_low"], 3)], [["/r/a"], ["/r/b"]], {"started": 1}, active_efficient=3),
	lambda ls: [is_efficient(l) for l in ls] == [True, True, False] and [l["owns"] for l in ls[:2]] == [["/r/a"], ["/r/b"]]
		and [l["meta"]["conc"] for l in ls[:2]] == [4, 5] and ls[0]["cost"] == {"5h": 1.0, "7d": 0.3})
CLEAN = {"outcome": "ok", "conc": 1, "sessions": 1, "started": 1000, "ended": 1600, "cx5h": 10, "cx5h_end": 10.6,
	"cx5h_obs": 900, "cx5h_end_obs": 1500, "cx5h_reset": 5000, "cx5h_end_reset": 5100}
case("calibration counts only clean solo runs; Sol/other Codex activity, resets and stale readings are excluded", None,
	lambda _: [luna_calibration([{**CLEAN, **x}])["samples"] for x in ({}, {"contaminated": True}, {"sessions": 2}, {"sessions": 0},
		{"cx5h_end_reset": 5000 + 5 * 3600}, {"cx5h_end": 9}, {"cx5h_obs": 600}, {"cx5h_end_obs": 1200}, {"conc": 2},
		{"stale": True}, {"outcome": "fail"}, {"cx5h_end_obs": None})],
	lambda n: n == [1] + [0] * 11)
case("calibration median is reported only, COST stays provisional", None,
	lambda _: luna_calibration([CLEAN, {**CLEAN, "cx5h_end": 10.4}, {**CLEAN, "cx5h_end": 11}]),
	lambda c: c == {"samples": 3, "median_5h": 0.6} and __import__("quota_policy").COST["codex/gpt-6-luna"]["5h"] == 1.0)
LUN = lambda i, **k: {"id": i, "pool": "codex", "class": "efficient", "target": "codex/gpt-6-luna reasoningEffort=high", "cost": {"5h": 1.0, "7d": 0.3}, "owns": ["/r/" + i], "meta": {}, **k}
case("overlap: a legacy Codex lease or a second Luna contaminates; Claude activity does not", None,
	lambda _: (lambda a1, n1, a2, n2, a3, n3: (mark_codex_overlap(a1, n1), mark_codex_overlap(a2, n2), mark_codex_overlap(a3, n3),
		[n1[0]["meta"].get("contaminated"), a2[0]["meta"].get("contaminated"), n3[0]["meta"].get("contaminated")])[-1])(
		[{"id": "s", "pool": "codex", "target": "codex/gpt-6.2-sol reasoningEffort=medium"}], [LUN("a")],
		[LUN("b")], [{"id": "s2", "pool": "codex", "target": "codex/gpt-6.2-sol reasoningEffort=medium"}],
		[{"id": "c", "pool": "claude", "target": T["opus"]}], [LUN("d")]),
	lambda r: r == [True, True, None])
case("expired Luna lease turns stale and keeps its files; expired premium lease drops", None,
	lambda _: mark_stale([LUN("old", expires=1), {"id": "p", "pool": "claude", "target": T["opus"], "cost": {}, "expires": 1}, LUN("live", expires=9e9)], 100),
	lambda ls: [l["id"] for l in ls] == ["old", "live"] and ls[0]["stale"] and not ls[1].get("stale")
		and ownership_errors([["/r/old/x.py"]], ls) != [])
case("stale Luna leases still hold aggregate slots and ask for reconciliation", dd(*CL, *CX, *GM_BLOCKED, stage=2, leases=[LUN("a", expires=9e9, stale=True), LUN("b", expires=9e9, stale=True)], **OFF),
	lambda d: route("docs", "low", d, units=2),
	lambda r: r["plan"] == [(T["astra_low"], 1), (T["oc_ds_low"], 1)] and any("stale Luna lease" in x and "a b" in x for x in r["why"]))
case("aggregate cap: 6 Mistral + 3 premium busy leaves room for 3 OpenCode Free workers, rest queues", dd(*CL, *CX, *GM_BLOCKED, stage=8, leases=FULL, mistral_busy=6, **OFF),
	lambda d: route("implementation", "low", d, units=8), lambda r: r["plan"] == [(T["oc_ds_low"], 3), (QUEUE, 5)])
case("aggregate cap trims Mistral too (10 busy elsewhere -> 2 GLM, rest waits)", dd(*CL, *CX, *GM, mistral_busy=10),
	lambda d: route("implementation", "low", d, units=5), lambda r: r["plan"] == [(T["glm_low"], 2), (QUEUE, 3)])
case("memory warning halves the aggregate cap for every pool (5 busy -> 1 more worker)", dd(*CL, *CX, *GM, mem=2, mistral_busy=5),
	lambda d: route("implementation", "low", d, units=3), lambda r: r["plan"] == [(T["glm_low"], 1), (QUEUE, 2)])
case("critical memory pressure: no new child in any pool, reviews and premium work wait", dd(*CL_SURPLUS, *CX, *GM, mem=4),
	lambda d: (route("review", "high", d, implementer=T["glm_high"]), route("implementation", "high", d)),
	lambda r: r[0]["plan"] == [(QUEUE, 1)] and all(t == QUEUE for t, _ in r[1]["plan"]))
# Admission checks, plus the unknown-Mistral-slot and blocked UI/Astra probes.
# These encode the desired invariants; the baseline fails them (see before.log):
#  P0-1 a pool at/above the 90% hard stop is never routed, fallbacks included (queue instead);
#  P0-2 both Codex windows are re-checked after each allocation (6 Luna of 11 keep reserve + review keep);
#  P0-3 bulk kinds never launch past free Mistral slots and never drop units (launched + queued == requested).
B = lambda p: [w(p, "5h", 95, 60), w(p, "7d", 95, 3 * 1440)]
BLOCKED_ALL = data(*B("claude"), *B("codex"), *B("gemini"), payg=True, left=0.0)
case("audit P0-1: every pool blocked, Mistral off -> no blocked pool spent (docs low uses OpenCode Free; high work queues)", BLOCKED_ALL,
	lambda d: [route(k, c, d) for k, c in (("docs", "low"), ("implementation", "high"), ("debug", "high"), ("critical", "high"))],
	lambda rs: rs[0]["plan"] == [(T["oc_ds_low"], 1)] and all(all(t in (QUEUE, "ask the user") for t, _ in r["plan"]) for r in rs[1:]))
case("audit P0-1 probe: blocked pools -> UI and explicit Astra never route a blocked worker", BLOCKED_ALL,
	lambda d: [route("ui", "low", d), route("ui", "high", d), route("debug", "high", d, astra=True)],
	lambda rs: all(all(t in (QUEUE, "ask the user") for t, _ in r["plan"]) for r in rs))
case("audit P0-2: mixed low debug batch takes 1 Astra Low within reserve+keep, queues rest when Mistral off & Gemini blocked",
	dd(*CL, w("codex", "5h", 75, 150), w("codex", "7d", 15, 1440), *GM_BLOCKED, stage=8, payg=True),
	lambda d: route("debug", "low", d, units=11),
	lambda r: r["plan"] == [(T["astra_low"], 1), (QUEUE, 10)])
case("audit P0-3: high-complexity bulk with mistral_free=0 launches no Mistral worker, all units queue", dd(*CL, *CX, *GM),
	lambda d: route("docs", "high", d, units=4, mistral_free=0),
	lambda r: all(not t.startswith("acpRegistry") for t, _ in r["plan"]) and sum(n for _, n in r["plan"]) == 4)
# Admission audit round 2 (2026-12-11): the 90% hard stop is an admission invariant, per model, in both windows,
# counting active leases plus the proposed model cost, on every premium path incl fallbacks and reviews; an
# unknown pool admits one worker at a time, if that; a failed capacity probe permits no Mistral workers.
NEAR = lambda p, u5, u7: [w(p, "5h", u5, 150), w(p, "7d", u7, 3 * 1440)]
case("admission: 89% in both windows, Mistral off -> no premium path admits across the hard stop (docs low uses OpenCode Free)",
	data(*NEAR("claude", 89, 89), *NEAR("codex", 89, 89), *NEAR("gemini", 89, 89), payg=True, left=0),
	lambda d: [route(k, c, d) for k, c in (("docs", "low"), ("implementation", "high"), ("debug", "high"), ("critical", "high"))]
		+ [route("review", "high", d, implementer=T["glm_high"])],
	lambda rs: rs[0]["plan"] == [(T["oc_ds_low"], 1)] and all(all(t in (QUEUE, "ask the user") for t, _ in r["plan"]) for r in rs[1:]))
case("admission: either window alone binds Gemini (89/86% -> OpenCode Free, never Helium; 82% -> Helium low)", None,
	lambda _: [route("docs", "low", data(*ws, payg=True, left=0)) for ws in
		(NEAR("claude", 89, 50) + NEAR("codex", 89, 89) + NEAR("gemini", 89, 50),
		NEAR("claude", 89, 89) + NEAR("codex", 89, 89) + NEAR("gemini", 50, 89.8),
		NEAR("claude", 86, 86) + NEAR("codex", 86, 86) + NEAR("gemini", 86, 86), NEAR("claude", 82, 82) + NEAR("codex", 89, 89) + NEAR("gemini", 82, 82))],
	lambda rs: all(r["plan"] == [(T["oc_ds_low"], 1)] for r in rs[:3]) and rs[3]["plan"] == [(T["helium_low"], 1)])
case("admission: an active Claude lease counts in both windows; Opus reaching 90% queues",
	data(*NEAR("claude", 88, 88), *B("codex"), *B("gemini"), payg=True, left=0,
		leases=[{"id": "s1", "pool": "claude", "target": T["opus"], "cost": {"5h": 1.5, "7d": 0.2}, "expires": 9e9}]),
	lambda d: route("critical", "high", d, units=2),
	lambda r: all(t == QUEUE for t, _ in r["plan"]) and sum(n for _, n in r["plan"]) == 2)
UNV = [w(p, win, 50 if win == "5h" else 60, 150, verified=False) for p in ("claude", "codex", "gemini") for win in ("5h", "7d")]


def admit_rounds(rounds=3):
	"""Repeated admissions sharing one lease file: every premium worker routed becomes a lease the next round sees."""
	q = __import__("quota_policy")
	d = data(*UNV, payg=True, left=0)
	counts = []
	for i in range(rounds):
		r = route("ui", "low", d, units=2)
		prem = [(t, n) for t, n in r["plan"] if t not in (QUEUE, "ask the user")]
		counts.append(sum(n for _, n in prem))
		for t, n in prem:
			d["leases"] += [{"id": f"u{i}-{j}", "pool": q.pool_of(t), "target": t, "cost": q.COST[q.model_of(t)], "expires": 9e9} for j in range(n)]
	return counts


case("admission: unknown pools admit one worker once; repeated admissions with shared leases queue", None,
	lambda _: admit_rounds(), lambda counts: counts == [1, 0, 0])
def probe(side_effect=None, stdout="available=0 in_use=6/6", returncode=0):
	from types import SimpleNamespace
	from unittest.mock import patch
	q = __import__("quota_policy")
	with patch.object(q.subprocess, "run", side_effect=side_effect, return_value=SimpleNamespace(stdout=stdout, returncode=returncode)):
		return q.mistral_slots()


case("failed or full Mistral probe queues every unit", dd(*CL, *CX, *GM),
	lambda d: [(free, busy, route("test", "high", d, units=4, mistral_free=free)["plan"])
		for free,busy in (probe(side_effect=TimeoutError()), probe(stdout="?"),
			probe(stdout="live=2 reserved=0 in_use=2/6 granted=0 available=4", returncode=1),
			probe(stdout="live=2 reserved=0 in_use=2/6 granted=0 available=5"),
			probe(stdout="live=6 reserved=0 in_use=6/6 granted=0 available=0", returncode=3))],
	lambda r: all(free == 0 and busy >= 6 and plan == [(QUEUE, 4)] for free,busy,plan in r))
case("valid Mistral probe preserves free capacity", None,
	lambda _: probe(stdout="live=2 reserved=1 in_use=3/6 granted=0 available=3"), lambda r: r == (3,3))
print(f"{sum(results)}/{len(results)} scenarios pass")
sys.exit(0 if all(results) else 1)
