#!/usr/bin/env python3
"""Pace the monthly Mistral Vibe allowance instead of burning it. Stdlib only; no network.

Allowance data comes from the authoritative snapshot that mistral-allowance.py refreshes
every 5 minutes (mistral-dashboard-allowance.json). The status.py ledger (mistral-credits.jsonl) only supplies the
24-hour baseline and can only make the verdict stricter (higher spend, pay-as-you-go on). No snapshot, a snapshot
older than 20 minutes, or a billing cycle whose reset time has passed or is unknown means STALE.

  pace = (left - reserve) / days_to_reset
  STOP      payg on (or unknown) for Vibe or API in any sample from the last 24 h -> no Mistral work
  STALE     snapshot > 20 min old, missing, or cycle expired -> user-directed or critical work only, 1 worker
  RESERVE   left <= reserve                               -> user-directed or critical work only, 1 worker
  CONSERVE  24 h spend > 1.5 x pace                       -> DeepSeek Flash for bounded work, GLM for complex, 2 workers
  NORMAL    otherwise                                     -> GLM 5.3 low default, DeepSeek Flash for bounded work
  SURPLUS   <= 3 days to reset and recent spend would leave part unused -> GLM high allowed

The worker cap is global (live Vibe sessions plus unexpired reservations count against it). With --reserve N the
script reserves through status.py with cap = min(6, state cap), atomically under status.py's lock, so the most
restrictive of pacing and the global cap wins. --user-directed lets user-requested work run in STALE and RESERVE
(1 worker). --override is for an explicit user authorization only: it lifts pacing, never the 6-worker cap or STOP.
The reserve is --reserve-usd, else "reserve_usd" in pace.json next to this script, else 10% of the budget (min $5).
"""
import argparse, json, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE_DIR = Path.home() / ".local/state/mstack"
LEDGER = STATE_DIR / "mistral-credits.jsonl"
SNAPSHOT = STATE_DIR / "mistral-dashboard-allowance.json"
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "pace.json"
STATUS = HERE / "status.py"
GLOBAL_CAP = 6
STALE_AFTER = timedelta(minutes=20)
ROUTES = {
    "STOP": "none",
    "STALE": "user-directed only: deepseek flash low if bounded, else glm low",
    "RESERVE": "user-directed only: deepseek flash low if bounded, else glm low",
    "CONSERVE": "deepseek flash low for bounded <60k work; glm low for complex or Swift multi-file; glm high on escalation",
    "NORMAL": "glm low by default (glm high for testgen, complex debug, multi-file); deepseek flash for bounded work",
    "SURPLUS": "glm high allowed; deepseek flash for bounded work",
}
CAPS = {"STOP": 0, "STALE": 1, "RESERVE": 1, "CONSERVE": 2, "NORMAL": GLOBAL_CAP, "SURPLUS": GLOBAL_CAP}


def verdict(left, budget, days_left, spent_24h, reserve=None, age=timedelta(0), payg=False):
    reserve = max(5.0, 0.10 * budget) if reserve is None else reserve
    spendable = max(0.0, left - reserve)
    pace = spendable / max(days_left, 0.25)
    if payg:
        state = "STOP"
    elif age > STALE_AFTER:
        state = "STALE"
    elif left <= reserve:
        state = "RESERVE"
    elif days_left <= 3 and spendable > 1.5 * spent_24h * max(days_left, 1):
        state = "SURPLUS"
    elif spent_24h > 1.5 * pace:
        state = "CONSERVE"
    else:
        state = "NORMAL"
    return {"state": state, "daily_pace_usd": round(pace, 2), "spent_24h_usd": round(spent_24h, 2),
            "reserve_usd": round(reserve, 2), "left_usd": round(left, 2), "days_left": round(days_left, 1),
            "sample_age_min": round(age.total_seconds() / 60, 1), "route": ROUTES[state], "max_workers": CAPS[state]}


def _rows(path):
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return []
    rows = []
    for line in lines:
        try:
            r = json.loads(line)
            r["_at"] = datetime.fromisoformat(r["at"])
            float(r["vibe_used_usd"]), float(r["vibe_budget_usd"])
            rows.append(r)
        except (ValueError, KeyError, TypeError):
            continue
    return rows


def ledger_payg(now, ledger=None):
    """True when any ledger row from the last 24 h reports pay-as-you-go on (or unknown). Used when the snapshot is
    missing: a missing snapshot must never hide a recorded STOP."""
    led = [r for r in _rows(ledger or LEDGER) if now - timedelta(hours=24) <= r["_at"] <= now + timedelta(minutes=5)]
    return any(r.get("vibe_payg") is not False or r.get("payg") is not False for r in led)


def samples(now, ledger=None, snapshot=None):
    """Current state from the snapshot; the ledger only adds the 24 h baseline and can only make things stricter.

    Returns None (caller treats it as STALE) when the snapshot is missing or unreadable. Ledger rows newer than the
    snapshot can raise the used amount or report pay-as-you-go on, never lower or clear them."""
    snap = _rows(snapshot or SNAPSHOT)
    if not snap:
        return None
    cur = snap[-1]
    led = [r for r in _rows(ledger or LEDGER) if r["_at"] <= now + timedelta(minutes=5)]
    period = sorted([r for r in led if r.get("reset_at") == cur.get("reset_at")] + [cur], key=lambda r: r["_at"])
    newer = [r for r in period if r["_at"] > cur["_at"]]
    used = max([cur["vibe_used_usd"]] + [r["vibe_used_usd"] for r in newer])
    recent = [r for r in led if r["_at"] >= now - timedelta(hours=24)] + [cur]
    payg = any(r.get("vibe_payg") is not False or r.get("payg") is not False for r in recent)
    try:
        reset = datetime.fromisoformat(cur["reset_at"].replace("Z", "+00:00"))
    except (AttributeError, KeyError, ValueError):
        reset = None
    older = [r for r in period if r["_at"] <= now - timedelta(hours=24)]
    base = older[-1] if older else period[0]  # no day-old sample in this period: extrapolate from the earliest
    hours = (now - base["_at"]).total_seconds() / 3600
    spent = max(0.0, used - base["vibe_used_usd"]) * 24 / max(hours, 6.0)
    expired = reset is None or now >= reset
    return {"left": cur["vibe_budget_usd"] - used, "budget": cur["vibe_budget_usd"],
            "days_left": 0.0 if expired else (reset - now).total_seconds() / 86400, "spent_24h": spent,
            # an expired or unknown billing cycle is treated like a stale sample until the next refresh
            "age": max(now - cur["_at"], STALE_AFTER + timedelta(seconds=1)) if expired else now - cur["_at"],
            "payg": payg,
            "api_left": (cur["api_budget_usd"] - cur["api_used_usd"]) if "api_used_usd" in cur else None}


def record(now):
    """Append the snapshot to the ledger at most hourly, so later runs have a 24 h baseline."""
    snap, led = _rows(SNAPSHOT), _rows(LEDGER)
    if snap and (not led or snap[-1]["_at"] - led[-1]["_at"] > timedelta(hours=1)) and now - snap[-1]["_at"] <= STALE_AFTER:
        r = {k: v for k, v in snap[-1].items() if k != "_at"}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(r) + "\n")


def reserve_slots(want, cap):
    """Reserve through status.py so the lock, TTL and live-session count are shared with every other launcher."""
    if cap <= 0:
        return 3, "granted=0 (state allows no workers)"
    if "--cap" not in STATUS.read_text():  # status.py without --cap would grant up to 6: fail closed
        return 3, "granted=0 (status.py has no --cap support)"
    r = subprocess.run([sys.executable, str(STATUS), "--reserve", str(want), "--cap", str(min(cap, GLOBAL_CAP))],
                       capture_output=True, text=True, timeout=30)
    return r.returncode, (r.stdout or r.stderr).strip()


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--reserve", type=int, metavar="N", help="reserve up to N worker slots under the paced cap")
    a.add_argument("--reserve-usd", type=float)
    a.add_argument("--user-directed", action="store_true", help="work the user asked for: allowed in STALE/RESERVE")
    a.add_argument("--override", action="store_true", help="explicit user authorization: lift pacing (not STOP or the 6 cap)")
    a.add_argument("--now")
    o = a.parse_args(argv)
    now = datetime.fromisoformat(o.now) if o.now else datetime.now(timezone.utc)
    reserve = o.reserve_usd
    if reserve is None and CONFIG.exists():
        reserve = json.loads(CONFIG.read_text()).get("reserve_usd")
    if o.now is None:
        try:
            record(now)
        except OSError:
            pass
    s = samples(now)
    if s is None:
        v = {"state": "STALE", "route": ROUTES["STALE"], "max_workers": CAPS["STALE"], "note": "no allowance sample"}
        if ledger_payg(now):
            v = {"state": "STOP", "route": ROUTES["STOP"], "max_workers": 0, "note": "no allowance sample; ledger reports pay-as-you-go on"}
    else:
        v = verdict(s["left"], s["budget"], s["days_left"], s["spent_24h"], reserve, s["age"], s["payg"])
        if s["api_left"] is not None:
            v["api_left_usd"] = round(s["api_left"], 4)
    cap = v["max_workers"]
    if v["state"] in ("STALE", "RESERVE") and not (o.user_directed or o.override):
        cap = 0
    if o.override and v["state"] != "STOP":
        cap = GLOBAL_CAP
    v["cap_applied"] = cap
    print(json.dumps(v))
    if o.reserve is not None:
        code, out = reserve_slots(o.reserve, cap)
        print(out)
        return code
    return 0


if __name__ == "__main__":
    sys.exit(main())
