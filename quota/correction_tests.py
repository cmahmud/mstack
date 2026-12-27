"""Regression tests for the 2026-12-12 corrections: P1 identity/inactive windows, P2 overflow, P3 forecast, P7 arguments.
Run: python3 correction_tests.py (exit 1 on any failure). Offline, deterministic."""
import copy, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quota_policy import check_identity, pool_state, route, admission_gate, effective_reserve, demand_rate, T, QUEUE, \
	WINDOW_S, model_of

import quota_policy as qp
qp.TEMPORARY_CAP = None

NOW = 1_800_000_000.0
H5, D7 = WINDOW_S["5h"], WINDOW_S["7d"]
results = []


def check(name, ok):
	results.append(bool(ok))
	print("PASS" if ok else "FAIL", name)


# ---------- P1: identity ----------
def stream(pool, win, used, resets_at, source="src", account="acct", anchor=None, confirmed=True):
	lab = {"pool": pool, "window": win, "confirmed_by": "test" if confirmed else None}
	if anchor:
		lab["weekly_reset_anchor"] = anchor
	return {"pool": pool, "window": win, "used": used, "resets_at": resets_at, "observed_at": NOW, "source": source,
		"account": account, "rate": None, "label": lab}


def iso(t):
	from datetime import datetime, timezone
	return datetime.fromtimestamp(t, timezone.utc).isoformat()


ANCHOR_T = NOW + 3 * 86400            # confirmed weekly cadence
ANCHOR = iso(ANCHOR_T)


def ident(streams, codex=None):
	return check_identity(copy.deepcopy(streams), codex or {}, NOW)


# Claude: 5h inactive with a blank reset, weekly active on its cadence -> both verified, 5h planned as a full window.
p = ident({"a": stream("claude", "5h", 0, None), "b": stream("claude", "7d", 40, ANCHOR_T, anchor=ANCHOR)})["claude"]
check("P1 Claude inactive 5h (blank reset) corroborated by verified weekly", p["5h"]["verified"] and p["5h"]["inactive"]
	and p["7d"]["verified"] and p["5h"]["resets_at"] == NOW + H5)

# Codex: 5h sliding reset (inactive), weekly active and confirmed by a current Codex log -> verified.
live7 = {"resets_at": NOW + 2 * 86400, "used_percent": 20}
cx = {"5h": {"resets_at": NOW - 600, "used_percent": 70}, "7d": live7, "at": NOW - 3600}
p = ident({"a": stream("codex", "5h", 0, NOW + H5), "b": stream("codex", "7d", 20, NOW + 2 * 86400, anchor=ANCHOR)}, cx)["codex"]
check("P1 Codex sliding 5h inactive + weekly confirmed by current log (moved reset accepted)",
	p["5h"]["verified"] and p["7d"]["verified"])
check("P1 expired Codex 5h log is not compared with the new window", "reset differs from the Codex rollout" not in p["5h"]["why_unverified"])

# Weekly reset moved off the cadence with no current Codex log: stays unverified.
p = ident({"a": stream("codex", "5h", 10, NOW + 3600), "b": stream("codex", "7d", 20, NOW + 2 * 86400, anchor=ANCHOR)})["codex"]
check("P1 moved weekly reset without a confirming log stays unverified",
	not p["7d"]["verified"] and "weekly reset no longer on the confirmed weekly cadence" in p["7d"]["why_unverified"])

# Moved reset with a current log that disagrees on usage: unverified.
cx_bad = {"7d": {"resets_at": NOW + 2 * 86400, "used_percent": 60}, "at": NOW - 60}
p = ident({"a": stream("codex", "5h", 10, NOW + 3600), "b": stream("codex", "7d", 20, NOW + 2 * 86400, anchor=ANCHOR)}, cx_bad)["codex"]
check("P1 moved weekly reset with a disagreeing log stays unverified", not p["7d"]["verified"])

# Provider-side reset: Token Monitor shows idle weekly while a current Codex log still shows it active -> contradiction.
cx_live = {"5h": {"resets_at": NOW - 60, "used_percent": 74}, "7d": {"resets_at": NOW + 6 * 86400, "used_percent": 16}, "at": NOW - 4 * 3600}
p = ident({"a": stream("codex", "5h", 0, NOW + H5), "b": stream("codex", "7d", 0, NOW + D7, anchor=ANCHOR)}, cx_live)["codex"]
check("P1 current log contradicting an idle reading keeps the pool unverified", not p["7d"]["verified"]
	and any("current Codex log shows this window active" in x for x in p["7d"]["why_unverified"]))

# Both windows inactive: 100% available is not proof of identity -> unverified, state unknown (single worker), identity inactive.
p = ident({"a": stream("codex", "5h", 0, NOW + H5), "b": stream("codex", "7d", 0, NOW + D7, anchor=ANCHOR)})
check("P1 both windows inactive: not verified", not p["codex"]["5h"]["verified"] and not p["codex"]["7d"]["verified"])
st = pool_state("codex", {"now": NOW, "pools": p, "leases": []})
check("P1 both inactive -> unknown with one initialization slot, marked inactive", st["state"] == "unknown" and st["slots"] == 1
	and st.get("identity") == "inactive")

# Account and source safeguards.
p = ident({"a": stream("codex", "5h", 10, NOW + 3600, account="A"), "b": stream("codex", "7d", 20, ANCHOR_T, account="B", anchor=ANCHOR)})["codex"]
check("P1 different Token Monitor accounts for 5h and weekly -> unverified", not p["5h"]["verified"] and not p["7d"]["verified"])
p = ident({"a": stream("claude", "5h", 0, None, source="x"), "b": stream("claude", "7d", 40, ANCHOR_T, source="y", anchor=ANCHOR)})["claude"]
check("P1 inactive window never verifies across different sources", not p["5h"]["verified"])
p = ident({"a": stream("claude", "5h", 0, None, confirmed=False), "b": stream("claude", "7d", 40, ANCHOR_T, anchor=ANCHOR)})["claude"]
check("P1 inactive window with an unconfirmed label is unverified", not p["5h"]["verified"])
# Active window with 0% used and a fixed reset is active, not inactive.
p = ident({"a": stream("claude", "5h", 0, NOW + 3 * 3600), "b": stream("claude", "7d", 40, ANCHOR_T, anchor=ANCHOR)})["claude"]
check("P1 0% used with a fixed reset counts as active", not p["5h"]["inactive"] and p["5h"]["verified"])
# Review round 2, A1: a weekly label without a confirmed anchor never verifies (no independent identity evidence).
p = ident({"a": stream("codex", "5h", 20, NOW + 3600, source="gem", account="g"), "b": stream("codex", "7d", 30, NOW + 2 * 86400, source="gem", account="g")})["codex"]
check("P1 weekly label without an anchor and no current log: unverified", not p["7d"]["verified"])


# Review finding A1: another provider's streams labelled as this pool, weekly inactive (blank reset), 5 h active.
# The active 5 h has no independent identity evidence, so it cannot vouch for the inactive weekly.
p = ident({"a": stream("claude", "5h", 35, NOW + 3600, source="gem", account="g"), "b": stream("claude", "7d", 0, None, source="gem", account="g", anchor=ANCHOR)})["claude"]
check("P1 inactive weekly is not corroborated by a 5 h window without independent evidence", not p["7d"]["verified"])
# Codex 5 h confirmed by a current log may corroborate an inactive weekly only with no contradicting weekly log.
cx5 = {"5h": {"resets_at": NOW + 3600, "used_percent": 12}, "at": NOW - 60}
p = ident({"a": stream("codex", "5h", 12, NOW + 3600), "b": stream("codex", "7d", 0, NOW + D7, anchor=ANCHOR)}, cx5)["codex"]
check("P1 Codex 5 h confirmed by a current log corroborates an inactive weekly", p["7d"]["verified"] and p["5h"]["verified"])

# ---------- P3: forecast ----------
def w(pool, win, used, ttr_h, rate=None, rate_long=None, history_h=0.0, inactive=False):
	return {"pool": pool, "window": win, "used": used, "resets_at": NOW + ttr_h * 3600, "observed_at": NOW - 60,
		"verified": True, "why_unverified": [], "rate": rate, "rate_long": rate_long, "history_s": history_h * 3600, "inactive": inactive}


def data(cx5, cx7, cl5=None, cl7=None, gm5=None, gm7=None, mleft=0.0, leases=()):
	return {"now": NOW, "pools": {
		"codex": {"5h": w("codex", "5h", *cx5[:2], **(cx5[2] if len(cx5) > 2 else {})), "7d": w("codex", "7d", *cx7[:2], **(cx7[2] if len(cx7) > 2 else {}))},
		"claude": {"5h": w("claude", "5h", *(cl5 or (50, 2.5))), "7d": w("claude", "7d", *(cl7 or (60, 72)))},
		"gemini": {"5h": w("gemini", "5h", *(gm5 or (10, 2.5))), "7d": w("gemini", "7d", *(gm7 or (97, 72)))}},
		"mistral": {"left_usd": mleft, "observed_at": NOW, "payg": False}, "leases": list(leases), "mem_level": 1, "luna_stage": 8}


rel = {"history_h": 24}
check("P3 insufficient history: reserve stays the fixed taper", effective_reserve("codex", "7d", 48 * 3600, None) == 15)
check("P3 reliable low demand shrinks the reserve, never below the floor",
	effective_reserve("codex", "7d", 48 * 3600, 0.1) == 4.8 and effective_reserve("codex", "7d", 2 * 3600, 0.1) == 1)
check("P3 inactive periods: idle burn uses the demand floor", demand_rate(w("codex", "7d", 50, 48, rate=0, rate_long=0.0, **rel), "7d") == 0.2)
check("P3 sudden increase: last-hour burn beats the 24 h average", demand_rate(w("codex", "7d", 50, 48, rate=3.0, rate_long=0.4, **rel), "7d") == 3.0)
check("P3 young window: no forecast (conservative)", demand_rate(w("codex", "7d", 50, 48, rate=0.1, rate_long=0.1, history_h=2), "7d") is None)

# Low remaining allowance that still exceeds forecast demand -> surplus.
d = data((10, 4), (80, 12, dict(rate_long=0.2, rate=0.0, **rel)))
check("P3 82%-type low remaining but small demand before a near reset -> surplus", pool_state("codex", d)["state"] == "surplus")
# Same allowance, reset several days away: demand floor x time eats it -> not surplus.
d = data((10, 4), (80, 96, dict(rate_long=0.2, rate=0.0, **rel)))
check("P3 same allowance four days out -> not surplus", pool_state("codex", d)["state"] == "ok")
# Several days out, plenty left and low measured demand -> surplus (no arbitrary percentage kept).
d = data((10, 4), (40, 96, dict(rate_long=0.2, rate=0.0, **rel)))
check("P3 60% left, 96 h out, low measured demand -> surplus", pool_state("codex", d)["state"] == "surplus")
# Bursty: last-hour burn high -> no surplus even though the 24 h average is low.
d = data((10, 4), (60, 24, dict(rate_long=0.2, rate=2.0, **rel)))
check("P3 burst in the last hour cancels surplus", pool_state("codex", d)["state"] == "ok")
# Conflicting windows: weekly spare large but the 5 h window nearly full -> not surplus.
d = data((86, 3), (30, 24, dict(rate_long=0.2, rate=0.0, **rel)))
check("P3 weekly spare but 5 h window nearly full -> not surplus", pool_state("codex", d)["state"] == "ok")
# 5 h mostly unused but the weekly window binds -> not surplus (unused 5 h quota is not waste here).
d = data((5, 1), (86, 48, dict(rate_long=0.3, rate=0.0, **rel)))
check("P3 5 h unused but weekly binding -> not surplus", pool_state("codex", d)["state"] == "ok")
# Active leases are charged before the forecast.
lease = {"id": "x", "pool": "codex", "cost": {"5h": 4.0, "7d": 4.0}, "target": T["astra_medium"]}
d0 = data((10, 4), (80, 12, dict(rate_long=0.2, rate=0.0, **rel)))
d1 = data((10, 4), (80, 12, dict(rate_long=0.2, rate=0.0, **rel)), leases=[lease])
check("P3 active leases reduce forecast spare", round(pool_state("codex", d0)["spare"]["7d"] - pool_state("codex", d1)["spare"]["7d"], 1) == 4.0)

# Review finding A3: reset timestamps jitter by milliseconds between polls; burn must still be measured.
import sqlite3, tempfile, quota_policy as QP
tmp = Path(tempfile.mkdtemp()) / "tm.sqlite"
db = sqlite3.connect(tmp)
db.execute("create table streams (id text primary key, account text, source text)")
db.execute("create table runs (stream text, until integer, value real, reset integer)")
db.execute("insert into streams values ('abc123def456xyz', 'acct', 'src')")
base_reset = int((NOW + 2 * 86400) * 1000)
for i, (age_h, v) in enumerate(((24, 40.0), (12, 44.0), (1, 45.0), (0.5, 50.0), (0, 55.0))):
	db.execute("insert into runs values (?, ?, ?, ?)", ("abc123def456xyz", int((NOW - age_h * 3600) * 1000), v, base_reset + i * 7))
db.commit(); db.close()
old_db, QP.TM_DB = QP.TM_DB, tmp
try:
	r = QP.read_streams({"abc123def456": {"pool": "codex", "window": "7d"}})["abc123def456"]
finally:
	QP.TM_DB = old_db
check("P3 jittered resets: last-hour burst still measured", r["rate"] == 10.0)
check("P3 jittered resets: 24 h window burn measured", r["rate_long"] is not None and r["history_s"] >= 23 * 3600)

# ---------- P2: overflow when Mistral is unavailable ----------
OKCX = (75, 48, dict(rate_long=0.3, rate=0.0, **rel))      # verified Codex in "ok": no forecast surplus, admission passes
check("P2 fixture: Codex ok", pool_state("codex", data((10, 4), OKCX))["state"] == "ok")
r = route("implementation", "high", data((10, 4), OKCX), units=3, mistral_free=0)
check("P2 Mistral out, Codex verified ok: Astra 6.3 low before Sonnet", r["plan"][0] == (T["astra_low"], 1)
	and all(not t.startswith("claudeAgent") for t, n in r["plan"]))
check("P2 reviewer is independent of the Astra implementer", r["reviewer"] and model_of(r["reviewer"]) != model_of(T["astra_medium"]))
r = route("implementation", "high", data((10, 4), OKCX, gm5=(10, 2.5), gm7=(85, 6, 0.2, 0.2, 24)), units=1, mistral_free=0)
check("P2 Gemini with more expiring weekly capacity goes before Codex (no rigid Codex preference)", r["plan"][0][0] == T["helium"])
r = route("implementation", "high", data((10, 4), (60, 24, dict(rate_long=0.3, rate=0.0, **rel)), gm5=(10, 2.5), gm7=(20, 72, 0.2, 0.2, 24)), units=1, mistral_free=6, )
check("P2 proactive premium: the surplus pool with more expiring capacity (Gemini/Helium high) goes first", r["plan"][0][0] == T["helium"])
r = route("implementation", "high", data((10, 4), (40, 24, dict(rate_long=0.3, rate=0.0, **rel)), cl5=(20, 2.5, 5.0, 5.0, 2), cl7=(70, 30, 0.3, 0.3, 24)), units=1, mistral_free=6)
check("P2 proactive premium: Codex spare beats a tighter Claude surplus", r["plan"][0][0] == T["astra_low"])
r = route("implementation", "high", data((10, 4), (86, 48)), units=1, mistral_free=0)
check("P2 Codex below reserve + review keep: not Astra, queues rather than spending Claude", r["plan"][0][0] == QUEUE)
d = data((10, 4), OKCX); d["pools"]["codex"]["7d"]["verified"] = False; d["pools"]["codex"]["7d"]["why_unverified"] = ["x"]
r = route("implementation", "high", d, units=1, mistral_free=0)
check("P2 unverified Codex is never the overflow target", r["plan"][0][0] != T["astra_medium"])
r = route("implementation", "low", data((10, 4), (89, 6)), units=2, mistral_free=0)
check("P2 low complexity never takes Astra in the fallback", all(t != T["astra_medium"] for t, n in r["plan"]))
r = route("implementation", "high", data((10, 4), OKCX, mleft=20.0), units=3, mistral_free=6)
check("P2 Mistral available, no surplus anywhere: work stays on GLM 5.3", r["plan"] == [(T["glm_high"], 3)])
full = [{"id": str(i), "pool": "claude", "cost": {"5h": 0, "7d": 0}, "target": T["opus"]} for i in range(3)]
r = route("implementation", "high", data((10, 4), OKCX, leases=full), units=1, mistral_free=0)
check("P2 premium cap full: the Astra unit queues", r["plan"] == [(QUEUE, 1)])
r = route("implementation", "high", data((10, 4), OKCX), units=1, mistral_free=0)
check("P2 dispatched target names an approved explicit effort", r["plan"][0][0].endswith("reasoningEffort=low serviceTier=default"))

# ---------- P7: arguments ----------
QP = str(Path(__file__).with_name("quota_policy.py"))
def rc(*a):
	p = subprocess.run([sys.executable, QP, *a], capture_output=True, text=True)
	return p.returncode, p.stderr
for args, why in ((["route", "implementation low"], "one argument"), (["route"], "needs"), (["route", "implementaton", "low"], "unknown kind"),
		(["route", "implementation", "medium"], "complexity"), (["route", "implementation", "low", "--units", "x"], "whole number"),
		(["route", "implementation", "low", "--units"], "needs a value"), (["route", "implementation", "low", "--bogus"], "unknown option"),
		(["release"], "lease id"), (["release", "abc", "--outcome", "maybe"], "ok or fail"), (["release", "abc", "--retries", "x"], "whole number"),
		(["release", "abc", "--retries"], "whole number"), (["release", "abc", "--outcome", "ok", "--retry", "1"], "unknown option"),
		(["release", "abc", "--outcome", "ok", "--retries", "1", "--retries"], "more than once"), (["nope"], "unknown command")):
	code, err = rc(*args)
	check(f"P7 malformed {' '.join(args)!r} -> usage error 64 ({why})", code == 64 and why in err and "Traceback" not in err)

print(f"{sum(results)}/{len(results)} correction tests pass")
sys.exit(0 if all(results) else 1)
