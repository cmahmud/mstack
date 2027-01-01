"""Quota-aware premium delegation policy. Stdlib only, no direct credential access.

Data (read-only):
  - Token Monitor limits-history.sqlite. It stores percent USED per stream (its UI shows percent REMAINING).
    Stream ids are opaque hashes, so labels.json names each one. A label counts only while it passes the
    identity checks in check_identity().
  - Codex rollouts in ~/.codex (rate_limits): cross-checks the Codex streams.
  - Codex limits, refreshed via app-server for route/status when stale or missing.
  - Mistral ledger written by mistral-burn/status.py: pay-as-you-go flag and budget.
State: ~/.local/state/mstack/premium-leases.json, locked with flock, shared by every orchestrator.

Usage:
  python3 quota_policy.py status
  python3 quota_policy.py route <kind> <low|high> [--units N] [--implementer TARGET] [--mistral-free N] [--astra] [--astra-low] [--lease]
        [--escalate] [--owns "a.py,b.py;dir/;task:key"]   (one group per Luna worker; required when the plan leases Luna)
  python3 quota_policy.py release <lease-id>... [--outcome ok|fail] [--retries N]   (Luna runs are logged to TELEMETRY)
  python3 quota_policy.py renew <lease-id>...   (Luna worker confirmed still running; clears stale)
kinds: architecture critical implementation ui debug review exploration docs test
  critical = high-risk logic (calculations, data integrity, security) that needs a premium implementer when quota allows.
  --astra-low = gpt-6.3-astra low, on demand only (never automatic): low-complexity implementation/debug/exploration/review
        only, one lease at a time (an expired one holds stale like Luna until renew/release), verified ok/surplus Codex only,
        --implementer required for review (never the same model, any effort); anything else or --astra conflicts queue.
  --escalate = move every dispatched target one approved effort step up (never outside the roster); Astra targets stay
        unchanged (explicit experiments). Use only when insufficient reasoning caused the failure.
"""
import fcntl, glob, json, math, os, sqlite3, subprocess, sys, time, uuid
from contextlib import contextmanager
from pathlib import Path

H = Path.home()
HERE = Path(__file__).resolve().parent
TM_DB = H / "Library/Application Support/Token Monitor/limits-history.sqlite"
LEDGER = H / ".local/state/mstack/mistral-credits.jsonl"
OPENCODE = H / ".local/state/mstack/opencode-free.json"
LEASES = H / ".local/state/mstack/premium-leases.json"
STATUS_PY = H / ".config/mstack/mistral-burn/status.py"
WINDOW_S = {"5h": 5 * 3600, "7d": 7 * 86400}

# Pools share one allowance: every model behind a pool draws from the same windows.
POOLS = {
	"claude": ("claudeAgent/",),
	"codex": ("codex/",),
	"gemini": ("antigravity/gemini-",),
	"ag_claude_gpt": ("antigravity/claude-", "antigravity/gpt-"),  # excluded from automatic routing
}
EXCLUDED_POOLS = {"ag_claude_gpt"}

# Reserves (percentage points of the window, approved 2026-12-05) and the floor kept for essential work
# (an independent review plus active tasks) when the reserve shrinks near a verified reset.
RESERVE = {"claude": {"5h": 15, "7d": 20}, "codex": {"5h": 15, "7d": 15}, "gemini": {"5h": 15, "7d": 15}}
FLOOR = {"claude": {"5h": 6, "7d": 2}, "codex": {"5h": 3, "7d": 1}, "gemini": {"5h": 5, "7d": 2}}
TAPER_S = {"5h": 60 * 60, "7d": 24 * 3600}   # reserve shrinks linearly to the floor over the last TAPER before reset
STALE_S = {"5h": 15 * 60, "7d": 60 * 60}
HARD_STOP = 90           # percent used: no automatic routing to the pool at or above this
EXPIRES_SOON_S = {"5h": 90 * 60, "7d": 24 * 3600}
SURPLUS_EXPIRING = {"5h": 30, "7d": 35}  # headroom above the reserve that would expire unused
UNDER_PACE = {"5h": 20, "7d": 15}        # used this far below an even pace through the window counts as surplus
OTHER_WINDOW_MIN = 10
# Forecast (P3, 2026-12-12): expected demand until reset, from the window's own recent burn. Insufficient history
# (younger window, inactive window, too few points) falls back to FALLBACK_DEMAND or the last-hour burn: conservative.
FORECAST_MIN_HISTORY_S = {"5h": 30 * 60, "7d": 6 * 3600}
DEMAND_FLOOR = {"5h": 4.0, "7d": 0.2}     # pp/h assumed even when the recent burn is lower (essential background work)
FALLBACK_DEMAND = {"5h": 8.0, "7d": 100 / 168}  # pp/h when history is insufficient: weekly even pace; 5 h twice the floor
SPARE_MIN_7D = 3.0                         # weekly pp forecast to expire unused before proactive (surplus) work starts
PER_POOL_CAP, GLOBAL_PREMIUM_CAP = 3, 3
CODEX_WORKER_CAP = 2  # Codex workers at once; Luna has its own cap
LEASE_TTL_S = 2 * 3600
MISTRAL_CAP = 6           # status.py's global slot cap; an untrustworthy probe means the pool is full
# Luna efficient-worker pool: its own concurrency cap, separate from the premium cap, still charged to Codex quota.
LUNA_STAGES = (2, 4, 8)                  # ramp; luna_stage() promotes only on recorded production evidence
CODEX_REVIEW_KEEP = {"5h": 4.0, "7d": 1.2}  # protected Codex review capacity: extra headroom above the reserve
LUNA_PROMOTE_RUNS, LUNA_PROMOTE_OK = 10, 9   # runs at full stage concurrency, and how many must succeed
# All children on this machine (premium + Luna leases, stale ones included, + live/reserved Mistral workers).
# 24 GB host; provisional until run telemetry (memory pressure, Codex RSS) supports another value. Memory pressure
# warn halves it, critical stops every new child, reviews included.
TOTAL_WORKER_CAP = 12
CALIBRATION_MAX_LAG_S = 300   # quota readings must be this close to a run's start and end to count as a cost sample
TELEMETRY = H / ".local/state/mstack/luna-telemetry.jsonl"
# Estimated cost of one premium task in pp. codex/gpt-6.2-sol: ~1 pp of the 5 h window per benchmark run. Others are
# conservative estimates until real readings calibrate them.
COST = {
	"claudeAgent/claude-opus-5-5": {"5h": 6.0, "7d": 1.0},
	"claudeAgent/claude-opus-5-6": {"5h": 6.0, "7d": 1.0},  # bounded fresh-session specialist only
	"claudeAgent/claude-sonnet-5-6": {"5h": 3.0, "7d": 0.5},
	"claudeAgent/claude-sonnet-5-5": {"5h": 3.0, "7d": 0.5},
	"claudeAgent/claude-haiku-5-5": {"5h": 1.0, "7d": 0.15},  # estimate (~1/3 Sonnet) until readings calibrate it
	"codex/gpt-6.2-sol": {"5h": 1.0, "7d": 0.3},   # legacy: off the roster, existing leases stay charged
	"codex/gpt-6.2-astra": {"5h": 2.0, "7d": 0.6},  # legacy: off the roster, existing leases stay charged
	# Provisional: set equal to Sol (conservative, and keeps Codex slot math unchanged); not derived from API
	# pricing. Refine from ordinary Codex 5 h/7 d readings around Luna leases.
	"codex/gpt-6-luna": {"5h": 1.0, "7d": 0.3},
	"antigravity/gemini-4-neon": {"5h": 3.0, "7d": 0.5},
	"antigravity/gemini-4-hydrogen": {"5h": 2.0, "7d": 0.3},  # estimate until readings calibrate it
	"antigravity/gemini-helium": {"5h": 2.0, "7d": 0.3},  # conservative estimate until readings calibrate it
}
# gpt-6.3-astra costs differ per reasoning effort (one model, three costs), so it is not in COST; cost_of()
# resolves it for the admission gate and leases. serviceTier stays default, never priority.
ASTRA_COST = {"low": {"5h": 3.0, "7d": 0.9}, "medium": {"5h": 4.0, "7d": 1.2}, "high": {"5h": 6.0, "7d": 1.8}}

# Approved routing roster: every target the router dispatches names exactly one effort from APPROVED for its
# model. gpt-6.2-sol, gpt-6.2-astra, opus/sonnet effort=high, astra 6.3 high and Gemini Carbon are removed from
# automatic routing (plans, fallbacks, reviewer, shadow reviewer); legacy leases are still charged and reported.
T = {
	"sonnet": "claudeAgent/claude-sonnet-5-6 effort=medium",
	"opus": "claudeAgent/claude-opus-5-5 effort=medium",
	"opus_56": "claudeAgent/claude-opus-5-6 effort=medium",
	"astra_low": "codex/gpt-6.3-astra reasoningEffort=low serviceTier=default",
	"astra_medium": "codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default",
	"neon_low": "antigravity/gemini-4-neon thought_level=low",
	"neon": "antigravity/gemini-4-neon thought_level=medium",
	"helium_low": "antigravity/gemini-helium thought_level=low",
	"helium": "antigravity/gemini-helium thought_level=medium",
	"hydrogen_low": "antigravity/gemini-4-hydrogen thought_level=low",
	"hydrogen": "antigravity/gemini-4-hydrogen thought_level=medium",
	"glm_low": "acpRegistry_mistral_vibe/zai-glm-5-3 thinking=low",
	"glm_high": "acpRegistry_mistral_vibe/zai-glm-5-3 thinking=high",
	"glm_max": "acpRegistry_mistral_vibe/zai-glm-5-3 thinking=max",  # --escalate only, never automatic
	"ds_off": "acpRegistry_mistral_vibe/deepseek-v4-1-flash-1017 thinking=off",
	"ds_low": "acpRegistry_mistral_vibe/deepseek-v4-1-flash-1017 thinking=low",
	"ds_high": "acpRegistry_mistral_vibe/deepseek-v4-1-flash-1017 thinking=high",
	"ds_max": "acpRegistry_mistral_vibe/deepseek-v4-1-flash-1017 thinking=max",  # --escalate only, never automatic
	"oc_ds_low": "opencode/deepseek-v4.1-flash-free variant=low",
	"oc_ds_high": "opencode/deepseek-v4.1-flash-free variant=high",
}
APPROVED = {  # model -> allowed efforts, ascending; --escalate moves one step up inside this roster
	"claudeAgent/claude-opus-5-5": ("medium",),
	"claudeAgent/claude-opus-5-6": ("medium",),
	"claudeAgent/claude-sonnet-5-6": ("medium",),
	"codex/gpt-6.3-astra": ("low", "medium"),
	"antigravity/gemini-4-neon": ("low", "medium"),
	"antigravity/gemini-helium": ("low", "medium"),
	"antigravity/gemini-4-hydrogen": ("low", "medium"),
	"acpRegistry_mistral_vibe/zai-glm-5-3": ("low", "high", "max"),
	"acpRegistry_mistral_vibe/deepseek-v4-1-flash-1017": ("off", "low", "high", "max"),
	"opencode/deepseek-v4.1-flash-free": ("low", "high"),
}
REVIEW_SCOPE = ("Review for material correctness, security, regressions and the approved acceptance checks only. "
	"PASS with no findings is a valid outcome. Do not invent problems, propose refactors, add code, or enforce "
	"style preferences. Each finding states user impact, likelihood, reproduction and which acceptance check it "
	"violates.")
QUEUE = "queue (wait for a free slot)"


def model_of(target):
	return target.split()[0] if target else ""


EFFORT_KEYS = ("effort", "reasoningEffort", "thought_level", "thinking", "variant")


def effort_of(target):
	"""The effort/thinking value a target carries (an approved target carries exactly one such option)."""
	for p in target.split():
		if "=" in p and p.split("=", 1)[0] in EFFORT_KEYS:
			return p.split("=", 1)[1]
	return ""


def with_effort(target, effort):
	"""Same target with its effort option replaced (the model and any serviceTier are kept)."""
	parts = target.split()
	for i, p in enumerate(parts):
		if "=" in p and p.split("=", 1)[0] in EFFORT_KEYS:
			parts[i] = p.split("=", 1)[0] + "=" + effort
	return " ".join(parts)


def escalate_target(t, why):
	"""--escalate: one effort step up inside APPROVED for the target's model. Astra Low/Medium are explicit
	experiments and never move; a target already at its model's approved maximum stays and says why."""
	m = model_of(t)
	if m not in APPROVED or m == "codex/gpt-6.3-astra":
		return t
	effs = APPROVED[m]
	e = effort_of(t)
	i = effs.index(e) if e in effs else len(effs) - 1
	if i + 1 >= len(effs):
		why.append(f"{t}: already at the approved maximum effort; pick another model explicitly")
		return t
	up = with_effort(t, effs[i + 1])
	why.append(f"--escalate: {t} -> {up}")
	return up


def pool_of(target):
	return next((p for p, prefixes in POOLS.items() if model_of(target).startswith(prefixes)), None)


def cost_of(target):
	"""Cost of one task in pp. gpt-6.3-astra is keyed by reasoning effort, so it needs the whole target."""
	m = model_of(target)
	if m == "codex/gpt-6.3-astra":
		e = next((p.split("=", 1)[1] for p in target.split() if p.startswith("reasoningEffort=")), "high")
		return ASTRA_COST[e]
	return COST.get(m, {"5h": 4.0, "7d": 1.0})


DOT_MODEL = "acpRegistry_dot/gpt-6.3-astra"
DOT_EVENTS_PER_HOUR = 2
DOT_MAX_WORKERS = 6


def dot_lane_config_path():
	env = os.environ.get("DOT_LANE_CONFIG")
	return Path(env) if env else HERE / "dot_lane.json"


def dot_base_dir():
	env = os.environ.get("DOT_BASE")
	return Path(env) if env else H / ".local/share/dot-acp-offline/supervised"


def dot_enabled():
	try:
		d = json.loads(dot_lane_config_path().read_text())
	except Exception:
		return False
	return isinstance(d, dict) and d.get("enabled") is True


def dot_workers(target):
	if model_of(target) != DOT_MODEL:
		return 0
	return next((int(p.split("=", 1)[1]) for p in target.split() if p.startswith("workerCount=") and p.split("=", 1)[1].isdigit()), 0)


def lease_workers(lease):
	return lease.get("workers", 1)


def is_efficient(lease):
	return lease.get("class") == "efficient"


def _signed_grant_id(path):
	try:
		s = json.loads(path.read_text())
	except Exception:
		return None
	if not isinstance(s, dict):
		return None
	if isinstance(s.get("grantId"), str):
		return s["grantId"]
	pl = s.get("payload")
	if isinstance(pl, str):
		try:
			pl = json.loads(pl)
		except Exception:
			pl = None
	return pl.get("grantId") if isinstance(pl, dict) and isinstance(pl.get("grantId"), str) else None


def dot_status(now, units=None):
	enabled = dot_enabled()
	base = dot_base_dir()
	events_used, batch_counts = 0, {}
	if base.is_dir():
		for d in base.glob("DA-*"):
			if not d.is_dir():
				continue
			gid = _signed_grant_id(d / "signed.json")
			if gid:
				batch_counts[gid] = batch_counts.get(gid, 0) + 1
			for f in d.glob("*.claim"):
				try:
					if f.is_file() and now - f.stat().st_mtime <= 3600:
						events_used += 1
				except OSError:
					pass
	events_left = max(0, DOT_EVENTS_PER_HOUR - events_used)
	grants_dir = base / "grants"
	now_ms = now * 1000
	grant_id, batches_left, max_workers, why, fallback = None, 0, 0, "no active Dot grant", None
	if grants_dir.is_dir():
		for gp in sorted(grants_dir.glob("*.json")):
			stem = gp.stem
			if (grants_dir / f"{stem}.revoked").exists():
				why = f"Dot grant {stem} is revoked"; continue
			if not (grants_dir / f"{stem}.coordinator.pem").exists():
				why = f"Dot grant {stem} is missing coordinator.pem"; continue
			try:
				g = json.loads(gp.read_text())
				p_raw = g.get("payload") if isinstance(g, dict) else None
				payload = json.loads(p_raw) if isinstance(p_raw, str) else None
			except Exception:
				continue
			if not isinstance(payload, dict):
				continue
			nb, na = payload.get("notBeforeMs"), payload.get("notAfterMs")
			if not (isinstance(nb, (int, float)) and isinstance(na, (int, float)) and nb <= now_ms <= na):
				why = f"Dot grant {stem} is outside notBeforeMs..notAfterMs"; continue
			gid = payload.get("grantId")
			if gid != stem:  # payload id must match the file name that carries the revocation marker
				why = f"Dot grant {stem} has a mismatched grantId"; continue
			mw, mb = payload.get("maxWorkers"), payload.get("maxBatches")
			if not (isinstance(mw, int) and isinstance(mb, int)):
				continue
			bleft = max(0, mb - batch_counts.get(gid, 0))
			if bleft <= 0:
				why = f"Dot grant {gid} has 0/{mb} batches left"
				fallback = fallback or (gid, 0, mw)
				continue
			if units is not None and units > mw:
				why = f"units ({units}) exceeds Dot grant {gid} maxWorkers ({mw})"
				fallback = fallback or (gid, bleft, mw)
				continue
			grant_id, batches_left, max_workers, why = gid, bleft, mw, None
			break
	if grant_id is None and units is None and fallback is not None:
		grant_id, batches_left, max_workers = fallback
	return {"enabled": enabled, "grant_id": grant_id, "batches_left": batches_left,
		"max_workers": max_workers, "events_left": events_left, "grant_why": why}


def _parse_owns(owns):
	if not owns:
		return []
	if isinstance(owns, str):
		return [[_norm(x.strip()) for x in g.split(",") if x.strip()] for g in owns.split(";") if g.strip()]
	return [[_norm(x.strip()) if isinstance(x, str) else x for x in g] for g in owns]


# ---------- readers ----------

def _iso(s):
	from datetime import datetime
	return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


TEMPORARY_CAP = HERE / "temporary_premium_cap.json"


def _temporary_limits(now):
	default = (GLOBAL_PREMIUM_CAP, 1, None, CODEX_WORKER_CAP)
	if TEMPORARY_CAP is None:
		return default
	try:
		cfg = json.loads(TEMPORARY_CAP.read_text())
		cap, expires = cfg["cap"], cfg["expires"]
		if type(cap) is not int or not GLOBAL_PREMIUM_CAP <= cap <= 8:
			return default
		if not isinstance(expires, str) or not expires.endswith("Z") or "T" not in expires or not 0 < _iso(expires) - now <= WINDOW_S["7d"]:
			return default
		slots = cfg.get("gemini_slots")
		ccap = cfg.get("codex_cap")
		ccap = ccap if type(ccap) is int and CODEX_WORKER_CAP <= ccap <= 4 else CODEX_WORKER_CAP
		return (cap, slots if type(slots) is int and 1 <= slots <= 3 else 1, expires, ccap)
	except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
		return default


def premium_cap(now):
	return _temporary_limits(now)[0]


def _slope(pts):
	pts = sorted(pts)
	if len(pts) < 2 or pts[-1][0] - pts[0][0] < 600:
		return None
	return round((pts[-1][1] - pts[0][1]) / ((pts[-1][0] - pts[0][0]) / 3600), 2)


def read_codex_rollout(now):
	best, files = None, []
	for f in glob.glob(str(H / ".codex/sessions/*/*/*/*.jsonl")) + glob.glob(str(H / ".codex/archived_sessions/*.jsonl")):
		try:
			files.append((os.path.getmtime(f), f))
		except FileNotFoundError:  # archived or deleted since the glob
			continue
	for mtime, f in sorted(files, reverse=True):
		# Newest first: a file last written before the best event (60 s margin) cannot hold a newer one.
		if mtime < now - 8 * 86400 or (best and mtime < best[0] - 60):
			break
		for line in open(f, errors="ignore"):
			if '"rate_limits"' in line:
				e = json.loads(line)
				rl = (e.get("payload") or {}).get("rate_limits")
				if rl and rl.get("limit_id") in (None, "codex"):
					at = _iso(e["timestamp"])
					if best is None or at > best[0]:
						best = (at, rl)
	if not best:
		return {}
	at, rl = best
	return {"5h": rl.get("primary") or {}, "7d": rl.get("secondary") or {}, "at": at,
		"paid_credits": bool((rl.get("credits") or {}).get("has_credits"))}


def read_streams(labels):
	if not TM_DB.exists():
		return {}
	db = sqlite3.connect(f"file:{TM_DB}?mode=ro", uri=True)
	out = {}
	for prefix, lab in labels.items():
		row = db.execute("select id, source, account from streams where id like ?", (prefix + "%",)).fetchone()
		if not row:
			continue
		runs = db.execute("select until, value, reset from runs where stream = ? order by until desc limit 30", (row[0],)).fetchall()
		if not runs:
			continue
		until, value, reset = runs[0]
		pts = [(u / 1000, v) for u, v, r in runs if (r == reset or (r and reset and abs(r - reset) <= 600000)) and u / 1000 >= until / 1000 - 3600]
		# Burn over the last 24 h of this same window (same reset): the forecast's demand estimate.
		day = db.execute("select until, value from runs where stream = ? and abs(reset - ?) <= 600000 and until >= ? order by until",
			(row[0], reset, until - 86400 * 1000)).fetchall() if reset else []  # reset jitters by ms between polls
		span = (day[-1][0] - day[0][0]) / 1000 if len(day) >= 2 else 0
		out[prefix] = {"pool": lab["pool"], "window": lab["window"], "used": float(value), "resets_at": reset / 1000 if reset else None,
			"observed_at": until / 1000, "source": row[1], "account": row[2], "rate": _slope(pts), "label": lab,
			"rate_long": round((day[-1][1] - day[0][1]) / (span / 3600), 3) if span > 0 else None, "history_s": span}
	return out


def is_inactive(s):
	"""A window that has not started: nothing used and the reset either blank (Claude) or sliding with each poll to
	observation + window length (Codex, Gemini). Windows start on first use, so this is normal, not invalid."""
	return s["used"] == 0 and (not s["resets_at"] or abs(s["resets_at"] - s["observed_at"] - WINDOW_S[s["window"]]) <= 600)


def check_identity(streams, codex, now):
	"""Mark each stream verified or not. A wrong label must fail one of these checks.
	Identity rests on: a user-confirmed label, the same Token Monitor source and account for both windows, and an
	active window that matches its independent evidence (Codex: the latest Codex log for a window that has not ended;
	otherwise the confirmed weekly reset cadence). An inactive window is verified only when the pool's other window
	is active and verified (100% available is not proof of identity) and no current Codex log shows it active. A
	Codex log whose window already ended describes a finished window and is not compared. A Codex weekly reset
	may move (windows start on first use; provider-side resets) only when a current Codex log confirms the new reset
	and usage. Inactive windows are planned as a full window starting now."""
	live = {w: r for w in ("5h", "7d") if (r := codex.get(w)) and (r.get("resets_at") or 0) > now}
	by_pool = {}
	for s in streams.values():
		by_pool.setdefault(s["pool"], {})[s["window"]] = s
	for pool, ws in by_pool.items():
		for s in ws.values():
			s["inactive"] = is_inactive(s)
		for win, s in ws.items():
			why = []
			if not s["label"].get("confirmed_by"):
				why.append("label not confirmed")
			if win == "7d" and not s["label"].get("weekly_reset_anchor"):
				why.append("weekly label has no confirmed reset anchor")  # identity needs independent evidence
			if not (0 <= s["used"] <= 100):
				why.append("value out of range")
			if not s["inactive"] and (not s["resets_at"] or not (now < s["resets_at"] <= now + WINDOW_S[win] + 600)):
				why.append("reset not inside one window")
			if len({x["source"] for x in ws.values()}) != 1:
				why.append("5 h and weekly streams come from different sources")
			if len({x.get("account") for x in ws.values()}) != 1:
				why.append("5 h and weekly streams come from different accounts")
			r = live.get(win) if pool == "codex" else None
			agrees = bool(r) and not s["inactive"] and abs((r.get("resets_at") or 0) - (s["resets_at"] or 0)) <= 600 \
				and abs(r.get("used_percent", -99) - s["used"]) <= 5
			anchor = s["label"].get("weekly_reset_anchor")
			# Independent identity evidence beyond label and source: a current Codex log that agrees, or an active
			# weekly reset on the confirmed cadence. Only a window with it may corroborate an inactive sibling.
			s["evidence"] = agrees
			if win == "7d" and anchor and s["resets_at"] and not s["inactive"] and not agrees:
				drift = (s["resets_at"] - _iso(anchor)) % WINDOW_S["7d"]
				if min(drift, WINDOW_S["7d"] - drift) > 20 * 60:
					why.append("weekly reset no longer on the confirmed weekly cadence")
				else:
					s["evidence"] = True
			if r and s["inactive"] and r.get("used_percent", 0) > 0:
				why.append("a current Codex log shows this window active (provider reset or new window not yet confirmed by use)")
			elif r and not s["inactive"]:
				if abs((r.get("resets_at") or 0) - (s["resets_at"] or 0)) > 600:
					why.append("reset differs from the Codex rollout")
				elif codex["at"] >= s["observed_at"] - 900 and abs(r.get("used_percent", -99) - s["used"]) > 5:
					why.append("usage differs from a recent Codex rollout")
			s["verified"], s["why_unverified"] = not why, why
			s["paid_credits"] = pool == "codex" and codex.get("paid_credits", False)
		for win, s in ws.items():
			if s["inactive"] and s["verified"] and not any(x["verified"] and not x["inactive"] and x.get("evidence") for w2, x in ws.items() if w2 != win):
				s["verified"] = False
				s["why_unverified"].append("inactive and not corroborated by an active window with independent identity evidence "
					"(confirmed weekly cadence or a current Codex log): initializes on the next eligible task")
			if s["inactive"]:
				s["raw_resets_at"], s["resets_at"] = s["resets_at"], now + WINDOW_S[win]
	return by_pool


def read_mistral():
	if not LEDGER.exists():
		return None
	last = json.loads(LEDGER.read_text().strip().splitlines()[-1])
	return {"left_usd": last["vibe_budget_usd"] - last["vibe_used_usd"], "observed_at": _iso(last["at"]),
		"payg": bool(last.get("vibe_payg") or last.get("payg"))}


def mistral_slots():
	"""(free Mistral slots, Mistral workers live or reserved) from status.py --available, which prints
	'live=N reserved=N in_use=N/cap granted=N available=N' and exits 0 only while slots remain. Any failure -
	timeout, nonzero exit, malformed or inconsistent output - means zero free and a full pool."""
	try:
		p = subprocess.run([sys.executable, str(STATUS_PY), "--available"], capture_output=True, text=True, timeout=20)
		if p.returncode != 0:
			raise ValueError(f"probe exited {p.returncode}")
		kv = dict(x.split("=", 1) for x in p.stdout.split() if "=" in x)
		live, reserved, granted = int(kv["live"]), int(kv["reserved"]), int(kv["granted"])
		busy, cap = (int(x) for x in kv["in_use"].split("/"))
		free = int(kv["available"])
		if busy != live + reserved or granted or free != max(0, cap - busy):
			raise ValueError("inconsistent probe output")
		return free, busy
	except Exception:
		return 0, MISTRAL_CAP


def codex_sessions_since(t):
	"""Codex rollout files written since t: a solo Luna run writes exactly one."""
	return sum(os.path.getmtime(f) >= t for f in glob.glob(str(H / ".codex/sessions/*/*/*/*.jsonl")))


def mem_level():
	"""macOS memory pressure: 1 normal, 2 warn, 4 critical. Unknown counts as warn (conservative)."""
	try:
		return int(subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"], capture_output=True, text=True, timeout=5).stdout)
	except Exception:
		return 2


def codex_rss_mb():
	try:
		out = subprocess.run(["ps", "-axo", "rss=,comm="], capture_output=True, text=True, timeout=5).stdout
		return round(sum(int(l.split(None, 1)[0]) for l in out.splitlines() if "codex" in l.lower()) / 1024)
	except Exception:
		return None


def read_telemetry():
	try:
		return [json.loads(l) for l in TELEMETRY.read_text().splitlines() if l.strip()]
	except Exception:
		return []


def log_telemetry(rec):
	TELEMETRY.parent.mkdir(parents=True, exist_ok=True)
	with open(TELEMETRY, "a") as f:
		f.write(json.dumps(rec) + "\n")


def luna_stage(recs):
	"""Ramp 2 -> 4 -> 8. Promote after LUNA_PROMOTE_RUNS recorded runs at the current stage's full concurrency with
	LUNA_PROMOTE_OK successes and no memory warning; step back one stage if the last 10 runs fall below 80% success."""
	recs = [r for r in recs if r.get("outcome") in ("ok", "fail")]
	ok = lambda r: r.get("outcome") == "ok"
	i = 0
	while i < len(LUNA_STAGES) - 1:
		at = [r for r in recs if r.get("conc", 0) >= LUNA_STAGES[i]][-LUNA_PROMOTE_RUNS:]
		if len(at) < LUNA_PROMOTE_RUNS or sum(map(ok, at)) < LUNA_PROMOTE_OK or any(max(r.get("mem", 1), r.get("mem_end", 1)) >= 2 for r in at):
			break
		i += 1
	last = recs[-10:]
	if len(last) == 10 and sum(map(ok, last)) < 8:
		i = max(0, i - 1)
	return LUNA_STAGES[i]


def codex_cap(now):
	return _temporary_limits(now)[3]


def codex_workers(leases):
	"""Active Codex leases. Luna is not counted."""
	return sum(str(l.get("pool", "")).startswith("codex") and not is_efficient(l) for l in leases)


import select
from datetime import datetime
REFRESH_TIMEOUT = 4.0
LOOKBACK_S = 8 * 86400
WINDOW_MIN = {"5h": 300, "7d": 10080}


def _ts(s):
	return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _events(home, now):
	out = []
	for f in glob.glob(str(home / "sessions/*/*/*/*.jsonl")) + glob.glob(str(home / "archived_sessions/*.jsonl")):
		try:
			if os.path.getmtime(f) < now - LOOKBACK_S:
				continue
			for line in open(f, errors="ignore"):
				if '"rate_limits"' not in line:
					continue
				e = json.loads(line)
				rl = (e.get("payload") or {}).get("rate_limits")
				if rl and rl.get("limit_id") in (None, "codex") and rl.get("primary") and rl.get("secondary"):
					out.append((_ts(e["timestamp"]), rl))
		except (OSError, ValueError, KeyError):
			continue
	return sorted(out, key=lambda x: x[0])


def _burn(pts):
	"""pp/h between the first and last point, None with fewer than two points or no elapsed time."""
	if len(pts) < 2 or pts[-1][0] <= pts[0][0]:
		return None
	return round((pts[-1][1] - pts[0][1]) / ((pts[-1][0] - pts[0][0]) / 3600), 3)


def _live_limits(home):
	"""One stdio exchange with a shared deadline. Never inherit API-key overrides."""
	deadline = time.monotonic() + REFRESH_TIMEOUT
	env = {k: os.environ[k] for k in ("HOME", "PATH", "TMPDIR", "LANG") if k in os.environ}
	env["CODEX_HOME"] = str(home)
	with subprocess.Popen(["codex", "app-server", "--listen", "stdio://"], env=env, cwd=home,
			stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
		buf = b""
		def send(msg):
			proc.stdin.write(json.dumps(msg).encode() + b"\n")
			proc.stdin.flush()

		def reply(request_id):
			nonlocal buf
			while True:
				left = deadline - time.monotonic()
				if left <= 0 or len(buf) > 1024 * 1024:
					raise TimeoutError
				if b"\n" not in buf:
					if not select.select([proc.stdout], [], [], left)[0]:
						raise TimeoutError
					chunk = os.read(proc.stdout.fileno(), 65536)
					if not chunk:
						raise EOFError
					buf += chunk
					continue
				line, buf = buf.split(b"\n", 1)
				msg = json.loads(line)
				if msg.get("id") == request_id:
					if "error" in msg or not isinstance(msg.get("result"), dict):
						raise ValueError("app-server RPC failed")
					return msg["result"]

		try:
			send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "quota_policy", "version": "1"}}})
			reply(1)
			send({"method": "initialized"})
			send({"id": 2, "method": "account/rateLimits/read", "params": {}})
			result = reply(2)
		finally:
			proc.kill()  # Popen context waits and closes both pipes, including on timeout
	rl = result["rateLimits"]
	if rl.get("limitId") != "codex":
		raise ValueError("unexpected quota bucket")
	out = {"limit_id": "codex", "credits": {"has_credits": (rl.get("credits") or {}).get("hasCredits")}}
	for key in ("primary", "secondary"):
		r = rl[key]
		if any(type(r[k]) not in (int, float) for k in ("usedPercent", "windowDurationMins", "resetsAt")):
			raise ValueError("invalid quota window")
		out[key] = {"used_percent": r["usedPercent"], "window_minutes": r["windowDurationMins"], "resets_at": r["resetsAt"]}
	return out


def refresh_codex(home, now):
	ev = _events(home, now)
	ev.append((now, _live_limits(home)))
	at, rl = ev[-1]
	out = {}
	for win, key in (("5h", "primary"), ("7d", "secondary")):
		r = rl[key]
		reset, used = r.get("resets_at"), r.get("used_percent")
		why = []
		if rl.get("limit_id") not in (None, "codex"):
			why.append("not the codex limit")
		if r.get("window_minutes") != WINDOW_MIN[win]:
			why.append(f"window length {r.get('window_minutes')} min is not {WINDOW_MIN[win]}")
		if not isinstance(used, (int, float)) or not (0 <= used <= 100):
			why.append("value out of range")
		if not isinstance(reset, (int, float)):
			why.append("no reset time")
		elif not (now < reset <= now + WINDOW_S[win] + 600):
			why.append("reset not inside one window")
		if now - at > STALE_S[win]:
			why.append(f"reading is {(now - at) / 60:.0f} min old")
		inactive = bool(not why and used == 0 and abs(reset - at - WINDOW_S[win]) <= 600)
		series = [(t, e[key]["used_percent"]) for t, e in ev
			if isinstance(reset, (int, float)) and abs((e[key].get("resets_at") or 0) - reset) <= 600 and t >= at - 86400]
		recent = [p for p in series if p[0] >= at - 3600]
		span = series[-1][0] - series[0][0] if len(series) >= 2 else 0
		out[win] = {"pool": "codex", "window": win, "used": float(used) if isinstance(used, (int, float)) else 0.0,
			"resets_at": float(reset) if isinstance(reset, (int, float)) else None, "observed_at": at,
			"source": "app-server:codex", "rate": _burn(recent), "rate_long": _burn(series), "history_s": span,
			"inactive": inactive, "verified": not why, "why_unverified": why,
			"paid_credits": bool((rl.get("credits") or {}).get("has_credits"))}
	for win, w in out.items():
		if w["inactive"]:
			w["raw_resets_at"], w["resets_at"] = w["resets_at"], now + WINDOW_S[win]
	return out


def gather(now=None, labels=None, *, refresh=False):
	refresh = refresh and now is None and labels is None
	now = now or time.time()
	if labels is None:
		path = HERE / "labels.json"
		labels = json.loads(path.read_text()) if path.exists() else {}
	codex = read_codex_rollout(now)
	pools = check_identity(read_streams(labels), codex, now)
	if refresh and any(
		w not in pools.get("codex", {}) or not pools["codex"][w].get("verified", True)
		or now - pools["codex"][w].get("observed_at", 0) > STALE_S[w]
		for w in ("5h", "7d")
	):
		try:  # primary CLI refresh: replace only after both independently validated windows pass
			primary = refresh_codex(H / ".codex", now)
			if set(primary) == {"5h", "7d"} and all(w.get("verified") and w.get("source") == "app-server:codex" for w in primary.values()):
				pools["codex"] = primary
		except Exception:
			pass
	d = {"now": now, "pools": pools, "mistral": read_mistral(), "leases": [],
		"mem_level": mem_level(), "luna_stage": luna_stage(read_telemetry())}
	return d


# ---------- leases (cross-orchestrator) ----------

def mark_stale(leases, now):
	"""Expired premium leases drop. An expired Luna, Astra-Low, or Dot lease cannot be proven dead (the router has no
	link to its worker), so it turns stale and keeps its files (Luna/Dot) or quota charge and premium slot until a
	coordinator reconciles it with `release <id> --outcome ok|fail` or, if the worker still runs, `renew <id>`."""
	keep = []
	for l in leases:
		if l["expires"] > now:
			keep.append(l)
		elif is_efficient(l) or l.get("target", "") == T["astra_low"] or l.get("pool") == "dot":
			l["stale"] = True
			keep.append(l)
	return keep


def mark_codex_overlap(active, new):
	"""Flag Luna runs whose quota delta is contaminated by another router-known Codex lease (Sol, Astra, Luna)."""
	pool = "codex"
	new_cx = [l for l in new if l["pool"] == pool]
	if not new_cx:
		return
	busy = any(l["pool"] == pool for l in active) or len(new_cx) > 1
	for l in active + new_cx:
		if l["pool"] == pool and is_efficient(l) and (l in active or busy):
			l.setdefault("meta", {})["contaminated"] = True

def opencode_expiry(now):
	try:
		until = json.loads(OPENCODE.read_text())["exhausted_until"]
		if type(until) in (int, float) and until > now and math.isfinite(until):
			return time.strftime("%Y-%m-%d %H:%M:%S %Z", time.localtime(until))
	except (OSError, ValueError, TypeError, KeyError, OverflowError):
		pass
	return None


def set_opencode_marker(args):
	clear = args == ["--clear"]
	until = time.time() + 4 * 3600
	if args and not clear:
		if len(args) != 2 or args[0] != "--hours":
			usage_error("opencode-exhausted takes --hours N or --clear")
		try:
			hours = float(args[1])
			until = time.time() + hours * 3600
			if not hours > 0 or not math.isfinite(until):
				raise ValueError
			time.localtime(until)
		except (ValueError, OverflowError, OSError):
			usage_error("--hours needs a positive duration within the local time range")
	OPENCODE.parent.mkdir(parents=True, exist_ok=True)
	with open(str(OPENCODE) + ".lock", "a") as lf:
		fcntl.flock(lf, fcntl.LOCK_EX)
		if clear:
			OPENCODE.unlink(missing_ok=True)
		else:
			tmp = Path(str(OPENCODE) + ".tmp")
			tmp.write_text(json.dumps({"exhausted_until": until}))
			os.replace(tmp, OPENCODE)


ANTSEED_AUTO = "auto"


def antseed_pick(requested, models, offered):
	"""Model for an Antseed public route and whether it has a live eligible offer. 'auto' picks the first
	allowlisted model, in MODELS order, present in offered; a pinned model is checked as given. Returns
	(None, False) when 'auto' finds no offered model."""
	if requested == ANTSEED_AUTO:
		return next(((m, True) for m in models if offered.get(m)), (None, False))
	return requested, bool(offered.get(requested))


@contextmanager
def lease_lock():
	LEASES.parent.mkdir(parents=True, exist_ok=True)
	with open(str(LEASES) + ".lock", "a") as lf:
		fcntl.flock(lf, fcntl.LOCK_EX)
		try:
			leases = json.loads(LEASES.read_text()) if LEASES.exists() else []
			leases = mark_stale(leases, time.time())
			box = {"leases": leases}
			yield box
			tmp = str(LEASES) + ".tmp"
			Path(tmp).write_text(json.dumps(box["leases"], indent=1))
			os.replace(tmp, LEASES)
		finally:
			fcntl.flock(lf, fcntl.LOCK_UN)


# ---------- policy ----------

def effective_reserve(pool, win, ttr, demand=None):
	"""Fixed reserve tapering to the floor near reset. With a reliable demand forecast it shrinks further to the demand
	expected before reset (never below the floor): capacity unlikely to be needed is not held back."""
	base, floor = RESERVE[pool][win], FLOOR[pool][win]
	r = max(floor, base * min(1.0, max(0.0, ttr) / TAPER_S[win]))
	return r if demand is None else min(r, max(floor, demand * max(0.0, ttr) / 3600))


def demand_rate(w, win):
	"""Forecast pp/h until reset: the higher of the last-hour and last-24 h burn of this window (bursts and sudden
	increases count), never below DEMAND_FLOOR. None when history is insufficient (caller stays conservative)."""
	if w.get("inactive") or (w.get("history_s") or 0) < FORECAST_MIN_HISTORY_S[win] or w.get("rate_long") is None:
		return None
	return max(w.get("rate") or 0.0, w["rate_long"], DEMAND_FLOOR[win])


def pool_state(pool, data):
	now = data["now"]
	ws = data["pools"].get(pool, {})
	if pool in EXCLUDED_POOLS:
		return {"state": "excluded", "slots": 0, "notes": ["excluded from automatic routing"]}
	if set(ws) != {"5h", "7d"}:
		return {"state": "unknown", "slots": 1, "notes": ["missing 5 h or weekly reading"]}
	for win, w in ws.items():
		if not w.get("verified", True):
			return {"state": "unknown", "slots": 1, "identity": "inactive" if w.get("inactive") else "unverified",
				"notes": [f"{win}: " + ", ".join(w["why_unverified"])]}
		if now - w["observed_at"] > STALE_S[win]:
			return {"state": "unknown", "slots": 1, "notes": [f"{win} reading is {(now - w['observed_at']) / 60:.0f} min old"]}
	notes = []
	if any(w.get("paid_credits") for w in ws.values()):
		notes.append("paid credits exist on this account; the 90% hard stop keeps routing inside the plan")
	charged = [l for l in data["leases"] if l["pool"] == pool]
	leased = [l for l in charged if not is_efficient(l)]  # premium slots; efficient leases still count as quota
	committed = {win: sum(l["cost"][win] for l in charged) for win in ws}
	used = {win: w["used"] + committed[win] for win, w in ws.items()}
	if any(u >= HARD_STOP for u in used.values()):
		return {"state": "blocked", "slots": 0, "notes": notes + ["at or above 90% used, counting active leases"], "used": used}
	ttr = {win: w["resets_at"] - now for win, w in ws.items()}
	demand = {win: demand_rate(w, win) for win, w in ws.items()}
	reserve = {win: effective_reserve(pool, win, ttr[win], demand[win]) for win in ws}
	head = {win: 100 - used[win] - reserve[win] for win in ws}
	# Forecast: pp that would still be unused at reset after expected demand, keeping the 90% stop, the floor and (Codex)
	# the protected review capacity. The weekly window is the binding one: unused 5 h quota is not waste while the
	# weekly allowance cannot absorb it, so surplus needs weekly spare plus 5 h room for the work now.
	protect = {win: FLOOR[pool][win] + (CODEX_REVIEW_KEEP[win] if pool == "codex" else 0) for win in ws}
	fc = {win: demand[win] if demand[win] is not None else max(ws[win].get("rate") or 0.0, FALLBACK_DEMAND[win]) for win in ws}
	spare = {win: round(HARD_STOP - used[win] - protect[win] - fc[win] * max(0, ttr[win]) / 3600, 1) for win in ws}
	cheapest = min((c for m, c in COST.items() if pool_of(m) == pool), key=lambda c: c["5h"])
	reasons = []
	if spare["7d"] >= max(SPARE_MIN_7D, 3 * cheapest["7d"]) and head["5h"] >= 1.5 * cheapest["5h"] and spare["5h"] >= cheapest["5h"]:
		reasons.append(f"7d: {spare['7d']:.0f} pp forecast unused at reset in {ttr['7d'] / 3600:.0f} h"
			+ (" (demand from recent burn)" if demand["7d"] is not None else " (even-pace demand: little history)"))
	base = {"used": used, "headroom": head, "reserve": reserve, "ttr": ttr, "leased": len(leased), "spare": spare, "demand": demand}
	if any(w.get("inactive") for w in ws.values()):
		notes.append("inactive window(s) start on first use: " + ", ".join(win for win, w in ws.items() if w.get("inactive")))
	if not reasons:
		limit = _temporary_limits(now)[1] if pool == "gemini" else 1
		return {**base, "state": "ok", "slots": max(0, limit - len(leased)), "notes": notes}
	fit = min(head["5h"] / cheapest["5h"], spare["7d"] / cheapest["7d"])
	slots = max(0, min(PER_POOL_CAP, math.floor(fit / 1.5)) - len(leased))
	return {**base, "state": "surplus", "slots": slots, "notes": notes + reasons}


def admission_gate(plan, kind, data, st):
	"""Final gate on every premium child the plan admits. Both windows, counting active leases and this
	batch's real model cost, must stay under the 90% hard stop and above the applicable reserve: the full
	reserve for ordinary work, the floor for reviews (the reserve exists to fund them), and the reserve plus
	CODEX_REVIEW_KEEP for every Codex worker - Luna (any effort) and Astra Low keep that margin even as a
	review - so only a non-Luna, non-Astra-Low Codex reviewer may spend the protected review capacity.
	At most one premium worker may run on unknown-quota pools, active leases included. Refused workers
	queue; no unit is dropped."""
	now, charged, unknown = data["now"], {}, 0
	for l in data["leases"]:
		if l["pool"] not in POOLS or l["pool"] in EXCLUDED_POOLS:
			continue
		charged.setdefault(l["pool"], {"5h": 0.0, "7d": 0.0})
		for win in ("5h", "7d"):
			charged[l["pool"]][win] += l["cost"][win]
		if not is_efficient(l) and st.get(l["pool"], {}).get("state") == "unknown":
			unknown += 1
	out, why = [], []
	for t, n in plan:
		pool = pool_of(t)
		if t in (QUEUE, "ask the user") or pool not in POOLS or pool in EXCLUDED_POOLS:
			out.append((t, n))
			continue
		charged.setdefault(pool, {"5h": 0.0, "7d": 0.0})
		cost = cost_of(t)
		state = st.get(pool, {}).get("state", "unknown")
		take = 0
		for _ in range(n):
			if state == "unknown":
				if unknown >= 1:
					break
			elif state == "blocked":
				break
			else:
				stop = False
				for win, w in data["pools"].get(pool, {}).items():
					used = w["used"] + charged[pool][win] + cost[win]
					keeps = pool == "codex" and (model_of(t) == "codex/gpt-6-luna" or t == T["astra_low"])
					margin = FLOOR[pool][win] if kind == "review" and not keeps else effective_reserve(pool, win, w["resets_at"] - now,
						st.get(pool, {}).get("demand", {}).get(win))
					if pool == "codex" and (kind != "review" or keeps):
						margin += CODEX_REVIEW_KEEP[win]  # Luna and Astra Low: full reserve + keep, even as reviewers
					if used >= HARD_STOP or used + margin > 100:
						stop = True
				if stop:
					break
			take += 1
			for win in ("5h", "7d"):
				charged[pool][win] += cost[win]
			unknown += state == "unknown"
		if take:
			out.append((t, take))
		if take < n:
			out.append((QUEUE, n - take))
			why.append(f"an unknown-quota premium worker is already running: {model_of(t)} waits" if state == "unknown"
				else f"{pool} would pass the 90% hard stop or the applicable reserve: {n - take} {model_of(t)} worker(s) wait")
	return out, why


def route(kind, complexity, data, units=1, implementer="", mistral_free=6, astra=False, astra_low=False, escalate=False,
		owns=None, luna_xhigh=False, no_dot=False, dot_persistent=False, _dot_reserved=0, _skip_dot=False):
	st = {p: pool_state(p, data) for p in ("claude", "codex", "gemini")}
	cap_limit = premium_cap(data["now"])
	global_left = max(0, cap_limit - sum(not is_efficient(l) and l.get("pool") not in ("dot","antseed") for l in data["leases"]))
	mem = data.get("mem_level", 1)
	total = TOTAL_WORKER_CAP if mem < 2 else TOTAL_WORKER_CAP // 2 if mem < 4 else 0
	all_left = max(0, total - sum(lease_workers(l) for l in data["leases"]) - data.get("mistral_busy", 0) - _dot_reserved)
	why, plan = [], []
	codex_limit = codex_cap(data["now"])
	codex_left = max(0, codex_limit - codex_workers(data["leases"]))
	codex_full = f"Codex worker cap {codex_limit} is full"
	if not codex_left and kind != "architecture":
		why.append(f"{codex_full}: no new Codex worker")
	m = data.get("mistral")
	mistral_ok = bool(m) and not m["payg"] and m["left_usd"] > 2
	if m and m["payg"]:
		why.append("STOP Mistral: pay-as-you-go is on")

	def premium(*choices):
		"""First suitable premium target whose pool has surplus slots. Among surplus pools, the one with the most
		weekly capacity forecast to expire unused goes first (stable: the listed quality order breaks ties)."""
		for t in sorted(choices, key=lambda t: -st[pool_of(t)].get("spare", {}).get("7d", 0) if st[pool_of(t)]["state"] == "surplus" else 0):
			s = st[pool_of(t)]
			room = min(global_left, codex_left) if pool_of(t) == "codex" else global_left
			if s["state"] == "surplus" and s["slots"] > 0 and room > 0:
				return t, min(s["slots"], room)
		return None, 0

	# Haiku-sized work: lightweight exploration/log analysis, docs, tests, bounded edits.
	light = complexity == "low" and kind in ("exploration", "docs", "test", "implementation")
	# Luna-sized work: light work plus low-complexity debug (regression analysis).
	eff = complexity == "low" and kind in ("exploration", "docs", "test", "implementation", "debug") and not astra

	def luna_quota(committed=None):
		"""Luna workers Codex can fund: headroom above reserve + CODEX_REVIEW_KEEP in both windows, minus the
		Codex premium cost this plan already took (active leases are already charged to it)."""
		s = st["codex"]
		if s["state"] not in ("ok", "surplus"):
			return 0
		cost = COST["codex/gpt-6-luna"]
		charge = committed or {"5h": 0.0, "7d": 0.0}
		return max(0, min(math.floor((s["headroom"][w] - charge[w] - CODEX_REVIEW_KEEP[w]) / cost[w]) for w in s["headroom"]))

	def luna_room(committed=None):
		"""Luna workers that may start now: luna_quota() limited by the stage cap minus active Luna leases and by
		memory pressure."""
		quota = luna_quota(committed)
		cap = data.get("luna_stage", LUNA_STAGES[0])
		mem = data.get("mem_level", 1)
		cap = 0 if mem >= 4 else min(cap, 2) if mem >= 2 else cap
		return max(0, min(cap - sum(map(is_efficient, data["leases"])), quota))

	def fallback():
		"""Worker when Mistral is unavailable. Verified non-Claude candidates only - Astra 6.3 medium for
		high-complexity work (Codex) and Helium (Gemini) - each needing a verified ok/surplus pool with a free slot
		that the admission gate accepts unchanged (reserve, protected review capacity, 90% stop); among them the
		pool with the most weekly capacity forecast to expire unused goes first, list order on ties. Claude stays
		reserved for Opus planning, so if neither Gemini nor Codex can take it, queue."""
		if global_left <= 0 or mem >= 4:
			return QUEUE
		cands = [T["helium_low"], T["astra_low"]] if complexity == "low" else [T["astra_low"], T["helium"]]
		elig = [t for t in cands if st[pool_of(t)]["state"] in ("ok", "surplus") and st[pool_of(t)]["slots"] > 0
			and (codex_left > 0 or pool_of(t) != "codex") and admission_gate([(t, 1)], kind, data, st)[0] == [(t, 1)]]
		if elig:
			return max(elig, key=lambda t: st[pool_of(t)]["spare"]["7d"])
		return QUEUE

	def overflow(left, oc_target=None):
		if oc_target:
			expiry = opencode_expiry(data["now"])
			if not expiry:
				plan.append((oc_target, left))
				bulk = "high bulk" if oc_target == T["oc_ds_high"] else "bulk"
				why.append(f"Mistral unavailable: OpenCode DeepSeek V4.1 Flash 1214 Free takes {bulk} work first (saves Codex/Gemini)")
				return 0
			why.append(f"{OPENCODE}: OpenCode free exhausted until {expiry}")
		fb = fallback()
		if fb != QUEUE:
			plan.append((fb, 1))
			why.append(f"Mistral unavailable: {model_of(fb)}, one at a time")
			return left - 1
		why.append("Mistral unavailable and Gemini/Codex cannot take overflow: the unit queues")
		return left

	mistral = {"implementation": T["glm_high"] if complexity == "high" else T["glm_low"], "ui": T["glm_high"],
		"debug": T["glm_high"], "critical": T["glm_high"], "exploration": T["ds_off"], "test": T["ds_off"], "docs": T["glm_low"]}
	shadow = None

	gemini_full = st["gemini"]["state"] == "ok" and not st["gemini"]["slots"]

	def review_survivors(exclude):
		"""Adaptive reviewer candidates that survive every check, in dispatch order: candidates whose pool has
		surplus headroom first (opportunity cost), otherwise the fixed list order - Opus is deliberately not
		first. Skips a candidate whose model implemented the work, whose pool is blocked, Luna when it has no
		room, anything the admission gate would not admit unchanged, and premium candidates when the shared
		cap is full (cap_only then means: skipped only because of that cap)."""
		base = [T["astra_low"], T["neon"], T["helium"]] if complexity == "high" \
			else [T["helium"], T["astra_low"], T["neon"]]
		out, cap_only = [], False
		# Compare bare model names: the same model behind another provider (e.g. Dot's gpt-6.3-astra) is not independent.
		bare = {e.split("/")[-1] for e in exclude}
		for c in sorted(base, key=lambda x: st[pool_of(x)]["state"] != "surplus"):
			m = model_of(c)
			if m in exclude or m.split("/")[-1] in bare or st[pool_of(c)]["state"] == "blocked" or (m == "codex/gpt-6-luna" and luna_room() == 0):
				continue
			mat, _ = admission_gate([(c, 1)], "review", data, st)
			if mat != [(c, 1)]:
				continue
			if pool_of(c) == "codex" and m != "codex/gpt-6-luna" and codex_left <= 0:
				cap_only = True
				continue
			if m != "codex/gpt-6-luna" and global_left <= 0:
				cap_only = True
				continue
			out.append(c)
		return out, cap_only

	sonnet = 0
	claude = st["claude"]
	sonnet_reason = None
	if claude["state"] == "surplus":
		sonnet_reason = "Claude surplus"
	elif claude["state"] == "ok" and claude["used"]["7d"] <= 50:
		sonnet_reason = "Claude ok with at least 50% of 7d remaining"
	if (data["now"] < 1799010000 and sonnet_reason
			and (kind in ("ui", "debug") or (kind == "implementation" and complexity == "high"))
			and not (astra or astra_low or escalate or luna_xhigh or dot_persistent or no_dot)):
		target = T["sonnet"]
		active = sum(model_of(l.get("target", "")) == model_of(target) for l in data["leases"])
		codex_first = 0
		if kind != "ui" and st["codex"]["state"] in ("ok", "surplus"):
			cx_slots = data.get("_total_codex_slots", st["codex"]["slots"])
			codex_first = min(units, cx_slots, codex_left, global_left, all_left)
		count = min(max(0, units - codex_first), max(0, 2 - active), st["claude"]["slots"], max(0, global_left - codex_first), max(0, all_left - codex_first))
		if count:
			admitted, _ = admission_gate([(target, count)], kind, data, st)
			sonnet = sum(n for t, n in admitted if t == target)
		if sonnet:
			why.append(f"{sonnet_reason}: Sonnet 5.6 medium expires 2027-01-03 16:00 ET")
			units -= sonnet
			global_left -= sonnet

	dot_plan, dot_left, dot_groups, dot_n = [], 0, [], 0
	if not sonnet and not luna_xhigh and not _skip_dot and dot_enabled():
		dot_groups = _parse_owns(owns)
		ds = dot_status(data["now"], units=units)
		dot_n = min(units, DOT_MAX_WORKERS)
		dot_err = None
		if no_dot:
			dot_err = "Dot opted out (--no-dot)"
		elif astra or astra_low:
			dot_err = "Dot skipped: explicit Astra flag requested"
		elif kind not in ("implementation", "debug", "test"):
			dot_err = f"Dot ineligible: kind '{kind}' is not implementation, debug, or test"
		elif units < 2:
			dot_err = f"Dot ineligible: units ({units}) < 2"
		elif len(dot_groups) != units:
			dot_err = f"Dot ineligible: --owns must provide {units} disjoint group(s) (got {len(dot_groups)})"
		elif ownership_errors(dot_groups, data["leases"]):
			dot_err = f"Dot ineligible: {ownership_errors(dot_groups, data['leases'])[0]}"
		elif ds["grant_id"] is None:
			dot_err = f"Dot ineligible: {ds['grant_why']}"
		elif ds["events_left"] <= 0:
			dot_err = f"Dot ineligible: 0/{DOT_EVENTS_PER_HOUR} Dot events left in the last 3600 s"
		elif all_left < dot_n:
			dot_err = f"Dot ineligible: aggregate worker cap {total} (memory pressure {mem}) leaves {all_left} slot(s), needs {dot_n}"
		if dot_err:
			why.append(dot_err)
		else:
			reasoning = "persistent" if dot_persistent else "ultra"
			dot_plan = [(f"{DOT_MODEL} workerReasoning={reasoning} workerCount={dot_n}", 1)]
			dot_left = units - dot_n
			why.append(f"Dot batch ({dot_n} workers, {reasoning}): grant {ds['grant_id']}, {ds['batches_left']} batch(es) left, {ds['events_left']} event(s) left")
	if luna_xhigh:
		# Explicit research uses the verified configured account.
		count = min(units, luna_room()) if (kind == "exploration"
			and not (astra or astra_low or escalate or dot_persistent)) else 0
		plan = [("codex/gpt-6-luna reasoningEffort=xhigh serviceTier=default", count)] if count else []
		if count < units:
			plan.append((QUEUE, units - count))
	elif sonnet and not units:
		plan = []
	elif dot_plan:
		if dot_left > 0:
			sub = route(kind, complexity, data, units=dot_left, implementer=implementer,
				mistral_free=mistral_free, astra=astra, astra_low=astra_low, escalate=escalate,
				dot_persistent=dot_persistent, owns=dot_groups[dot_n:], _dot_reserved=_dot_reserved + dot_n, _skip_dot=True)
			plan = dot_plan + sub["plan"]
			why += [w for w in sub["why"] if w not in why]
		else:
			plan = dot_plan
	elif astra_low:
		# gpt-6.3-astra low on explicit demand only, never selected automatically. Anything unsupported - high
		# complexity, another kind, a conflict with --astra, review without --implementer or reviewing the same
		# model (any effort), a second Low while a lease (a stale one included) holds, or a Codex pool that is
		# not a verified ok/surplus - queues; no fallback is picked. One Low at a time; the remaining units queue.
		impl_m = {model_of(t) for t in implementer.split(",") if t}
		if astra:
			why.append("--astra-low conflicts with --astra: the unit queues")
			plan = [(QUEUE, units)]
		elif complexity != "low" or kind not in ("implementation", "debug", "exploration", "review"):
			why.append("--astra-low runs low-complexity implementation/debug/exploration/review only: the unit queues")
			plan = [(QUEUE, units)]
		elif kind == "review" and not implementer:
			why.append("--astra-low review needs --implementer: the unit queues")
			plan = [(QUEUE, units)]
		elif kind == "review" and model_of(T["astra_low"]).split("/")[-1] in {m.split("/")[-1] for m in impl_m}:
			why.append("gpt-6.3-astra (any effort) implemented this: no independent Astra-Low review, the unit queues")
			plan = [(QUEUE, units)]
		elif any(l.get("target") == T["astra_low"] for l in data["leases"]):
			why.append("one Astra Low at a time: an active or stale Astra-Low lease already holds it, the unit queues")
			plan = [(QUEUE, units)]
		elif st["codex"]["state"] not in ("ok", "surplus"):
			why.append(f"Astra Low needs a verified ok or surplus Codex pool (now: {st['codex']['state']}): the unit queues")
			plan = [(QUEUE, units)]
		else:
			plan = [(T["astra_low"], 1)] + ([(QUEUE, units - 1)] if units > 1 else [])
			why.append("Astra Low on demand for low-complexity work (never automatic, one at a time)")
	elif kind == "architecture":
		plan = [(T["opus"], 1)]
		why.append("architecture stays with Opus (this thread)")
	elif kind == "review":
		impl = {model_of(t) for t in implementer.split(",") if t}
		# Reserves exist for reviews, so a reviewer is chosen even in an "ok" or "unknown" pool; only blocked
		# pools are skipped. The order is provisional and tracked separately (review_order_provisional).
		survivors, cap_only = review_survivors(impl)
		if survivors:
			target = survivors[0]
			if len(survivors) > 1:
				shadow = survivors[1]
			plan = [(target, 1)]
		elif cap_only:
			# The shared premium cap holds for reviews too: wait for a lease to end when all premium slots are taken.
			why.append(f"{codex_full}: the review waits" if not codex_left and global_left > 0 else
				f"all {cap_limit} premium leases are taken: the review waits")
			plan = [(QUEUE, 1)]
		else:
			why.append("no independent reviewer has quota: ask the user")
			plan = [("ask the user", 1)]
	elif eff:
		# Bounded low-complexity work: OpenCode DeepSeek 1214 Free first when Mistral is out, with
		# Gemini Helium low on surplus; Astra Low handles low debug overflow and explicit requests.
		edt = kind in ("exploration", "docs", "test")
		left = units
		if mistral_ok and mistral_free > 0:
			p, n = premium(T["helium_low"], T["astra_low"])
			if p:
				take = min(left, n, 1 if edt else n)
				plan.append((p, take)); left -= take
				why.append(f"{pool_of(p)} has surplus quota: {model_of(p)} takes bounded work")
			if left:
				take = min(left, mistral_free)
				plan.append((mistral[kind], take)); left -= take
				why.append("high-volume work stays on Mistral")
		else:
			left = overflow(left, T["oc_ds_low"] if edt or kind == "implementation" else None)
		if left:
			plan.append((QUEUE, left))
	elif kind in ("exploration", "docs", "test"):
		p, n = premium(T["helium"])  # high complexity: Helium surplus only
		left = units
		if p:
			take = min(left, n, 1)  # one cheap premium worker at most: leases stay free for reviews and user work
			plan.append((p, take)); left -= take
			why.append(f"{pool_of(p)} has surplus quota: {model_of(p)} takes bounded work")
		if left:
			if mistral_ok and mistral_free > 0:
				take = min(left, mistral_free)  # never request more workers than Mistral can actually take
				plan.append((mistral[kind], take)); left -= take
				why.append("high-volume work stays on Mistral")
			if left and not mistral_ok:
				left = overflow(left, T["oc_ds_high"])
			if left:
				plan.append((QUEUE, left))
	else:
		if astra:
			if st["codex"]["state"] in ("ok", "surplus") and global_left > 0 and codex_left > 0:
				plan = [(T["astra_medium"], 1)]
				why.append("Astra medium on demand for an exceptionally difficult task (not benchmarked)")
			else:
				plan = [(QUEUE, 1)]
				why.append("Astra requested but Codex quota is unknown or blocked: the unit queues (Opus only plans)" if codex_left
					else f"Astra requested but {codex_full}: the unit queues")
		else:
			if kind == "critical":
				p, n = premium(T["astra_low"], T["helium"])  # Opus only plans; Astra Low is the default Codex tier
			elif kind == "debug":
				p, n = premium(T["astra_low"]) if complexity == "high" else (None, 0)
			elif kind == "ui":
				p, n = premium(T["helium"]) if complexity == "high" else (None, 0)
			else:
				p, n = (None, 0) if complexity == "low" else premium(T["astra_low"], T["helium"])
			default = {"ui": (T["helium_low"] if complexity == "low" else T["helium"]) if st["gemini"]["state"] != "blocked" and not gemini_full
					else QUEUE,
				"debug": T["astra_low"] if complexity == "high" and st["codex"]["state"] != "blocked" and codex_left > 0 else T["glm_high"]}.get(kind, mistral[kind])
			if default.startswith("acpRegistry") and not mistral_ok:
				default = fallback()
			left = units
			if (kind == "critical" and complexity == "high" and not escalate
					and st["claude"]["state"] == "surplus" and st["claude"]["slots"] > 0
					and global_left > 0 and all_left > 0
					and not any(model_of(l.get("target", "")) == model_of(T["opus_56"]) for l in data["leases"])):
				admitted, _ = admission_gate([(T["opus_56"], 1)], kind, data, st)
				if admitted:
					plan.append((T["opus_56"], 1)); left -= 1
					why.append("Claude surplus: 1 bounded Opus 5.6 medium specialist for critical high work (blind non-Claude review mandatory)")
			if p and left:
				take = min(left, n)
				plan.append((p, take)); left -= take
				why.append(f"{pool_of(p)} has surplus quota: proactive premium worker")
			if left:
				cap = min(left, mistral_free) if default.startswith("acpRegistry") else 1
				if cap:
					plan.append((default, cap)); left -= cap
			if left:
				plan.append((QUEUE, left))
			if kind == "critical" and not p and default == T["glm_high"]:
				why.append("no premium surplus: GLM 5.3 high implements, independent review is mandatory")
	if sonnet:
		plan.insert(0, (T["sonnet"], sonnet))
		global_left += sonnet
	plan = [(t, n) for t, n in plan if t == QUEUE or pool_of(t) not in EXCLUDED_POOLS]
	stale_l = [l["id"] for l in data["leases"] if l.get("stale") and is_efficient(l)]
	stale_a = [l["id"] for l in data["leases"] if l.get("stale") and l.get("target") == T["astra_low"]]
	if stale_l:
		why.append(f"{len(stale_l)} stale Luna lease(s) hold files and slots: confirm in T3, then release <id> --outcome ok|fail "
			f"(finished) or renew <id> (still running): {' '.join(stale_l)}")
	if stale_a:
		why.append(f"{len(stale_a)} stale Astra-Low lease(s) hold quota and a premium slot: renew <id> (still running) or "
			f"release <id> --outcome ok|fail: {' '.join(stale_a)}")
	if not dot_plan and escalate:
		# One approved effort step up per dispatched target, before the caps and the admission gate re-run
		# (cost is looked up by model, so the gate needs no change).
		why.append("--escalate: use only when insufficient reasoning caused the failure (not tooling, missing "
			"context or wrong instructions)")
		plan = [(escalate_target(t, why) if t not in (QUEUE, "ask the user") else t, n) for t, n in plan]
	if not dot_plan and kind != "architecture":  # architecture is this thread, not a child
		# One cap for every premium path, fallbacks included (a third premium worker), and one aggregate cap for
		# every child on the machine (premium, Luna, Mistral), lowered by memory pressure: the excess queues.
		room, capped = global_left, []
		for t, n in plan:
			if t in (QUEUE, "ask the user"):
				capped.append((t, n)); continue
			prem = model_of(t) != "codex/gpt-6-luna" and pool_of(t) in ("claude", "codex", "gemini")
			codex = prem and pool_of(t) == "codex"
			take = min(n, all_left, room if prem else n, codex_left if codex else n)
			all_left -= take; room -= take if prem else 0; codex_left -= take if codex else 0
			capped += [(t, take)] if take else []
			if n > take:
				capped.append((QUEUE, n - take))
				why.append(f"{codex_full}: {t} waits" if codex and codex_left <= 0 and room > 0 and all_left > 0 else
					f"all {cap_limit} premium leases are taken: {t} waits" if prem and room <= 0 and all_left > 0 else
					f"aggregate worker cap {total} (memory pressure {mem}) reached: {t} waits")
		plan = capped
		plan, gate = admission_gate(plan, kind, data, st)
		why += gate
	reviewer = None
	if kind in ("implementation", "ui", "debug", "critical") and (complexity == "high" or kind == "critical"):
		impls = ",".join(t for t, n in plan if t != QUEUE)
		reviewer = route("review", "high", data, implementer=impls,
			_dot_reserved=_dot_reserved + sum(dot_workers(t) * n for t, n in plan), _skip_dot=True)["plan"][0][0]
	r = {"plan": plan, "reviewer": reviewer, "why": why, "states": {p: s["state"] for p, s in st.items()}}
	if kind == "review":
		r["review_scope"] = REVIEW_SCOPE
		r["review_order_provisional"] = True
	if kind == "review" and plan and plan[0][0] not in (QUEUE, "ask the user"):
		# Shadow reviewer: the runner-up from the same adaptive list, independent of the implementer and of the
		# chosen reviewer's model, admission-checked. Reported only, with its material plan: it takes no lease
		# and changes no dispatch. An Astra Low review picks its shadow from the list the same way.
		if shadow is None:
			extra, _ = review_survivors({model_of(t) for t in implementer.split(",") if t} | {model_of(plan[0][0])})
			shadow = extra[0] if extra else None
		if shadow is not None:
			r["shadow_reviewer"] = {"target": shadow, "plan": [(shadow, 1)]}
	return r


def _norm(o):
	return o if o.startswith("task:") else os.path.abspath(os.path.expanduser(o))


def _overlap(a, b):
	return a == b or a.startswith(b.rstrip("/") + "/") or b.startswith(a.rstrip("/") + "/")


def ownership_errors(groups, leases):
	"""Each Luna worker owns one group (files or directories, or task:<key> for read-only work). A group may not
	overlap another group in the request or any active lease's group: no shared files, no duplicate work."""
	errs, seen = [], [(o, f"lease {l['id']}") for l in leases for o in l.get("owns", [])]
	for g in groups:
		if not g:
			errs.append("empty ownership group")
		for o in g:
			errs += [f"{o} overlaps {who} ({x})" for x, who in seen if _overlap(o, x)]
		seen += [(o, "another worker in this request") for o in g]
	return errs


def lease_plan(plan, owns=(), meta=None, active_efficient=0):
	"""Record premium, Luna, and Dot entries of a plan so other orchestrators see the committed capacity. Luna leases
	are class "efficient": charged to Codex quota, counted against the Luna cap instead of the premium cap. Dot
	leases are in pool "dot" and do not affect Claude/Codex/Gemini or Luna caps."""
	ids, k, owns_i = [], 0, 0
	for t, n in plan:
		if t == QUEUE:
			continue
		if model_of(t) == DOT_MODEL:
			wc = dot_workers(t)
			for _ in range(n):
				batch_owns = [o for g in owns[owns_i:owns_i + wc] for o in g]
				owns_i += wc
				ids.append({"id": uuid.uuid4().hex[:8], "pool": "dot", "target": t, "workers": wc,
					"owns": batch_owns, "expires": time.time() + LEASE_TTL_S})
			continue
		pool = pool_of(t)
		if pool not in ("claude", "codex", "gemini"):
			continue
		cost = cost_of(t)
		for _ in range(n):
			l = {"id": uuid.uuid4().hex[:8], "pool": pool, "target": t, "cost": cost, "expires": time.time() + LEASE_TTL_S}
			if model_of(t) == "codex/gpt-6-luna":
				k += 1
				l.update({"class": "efficient", "owns": list(owns[owns_i]) if owns_i < len(owns) else [],
					"meta": {**(meta or {}), "target": t, "conc": active_efficient + k}})
				owns_i += 1
			ids.append(l)
	return ids


def clean_sample(r):
	"""A run counts as a cost sample only if nothing else could have moved the Codex 5 h reading: it succeeded alone,
	no router-known Codex lease overlapped it, exactly one Codex session was written during it, the window did not
	reset, the reading did not fall, and both readings were taken close to the run's start and end."""
	need = ("cx5h", "cx5h_end", "cx5h_obs", "cx5h_end_obs", "cx5h_reset", "cx5h_end_reset", "started", "ended")
	return (r.get("outcome") == "ok" and r.get("conc") == 1 and not r.get("contaminated") and not r.get("stale")
		and r.get("sessions") == 1 and all(r.get(k) is not None for k in need)
		and abs(r["cx5h_end_reset"] - r["cx5h_reset"]) < 600 and r["cx5h_end"] >= r["cx5h"]
		and r["started"] - r["cx5h_obs"] <= CALIBRATION_MAX_LAG_S and r["ended"] - r["cx5h_end_obs"] <= CALIBRATION_MAX_LAG_S)


def luna_calibration(recs):
	"""Measured Codex 5 h cost of clean Luna runs (see clean_sample). Report only: COST changes by hand."""
	d = sorted(round(r["cx5h_end"] - r["cx5h"], 2) for r in recs if clean_sample(r))
	return {"samples": len(d), "median_5h": d[len(d) // 2] if d else None}


KINDS = ("architecture", "critical", "implementation", "ui", "debug", "review", "exploration", "docs", "test")
ROUTE_FLAGS = {"--antseed-public": str, "--units": int, "--implementer": str, "--mistral-free": int, "--owns": str,
	"--astra": None, "--astra-low": None, "--lease": None, "--escalate": None,
	"--luna-xhigh": None, "--no-dot": None, "--dot-persistent": None}


HELP = """quota_policy.py: quota-aware routing for premium workers.

  status                               quota windows, pool states and worker counts
  leases                               every lease: id, state, age, target (read-only)
  route <kind> <low|high> [options]    pick a worker; prints JSON with plan, reviewer and leases
  release <id>... --outcome ok|fail [--retries N]   when a worker ends, or a stale lease's worker is confirmed dead
  renew <id>...                        only while T3 shows the worker still running
  opencode-exhausted [--hours N | --clear]          after "Free usage limit reached"

kinds: {kinds}
route options:
  --units N            workers wanted (default 1)
  --lease              reserve the slots; without it route only shows the pick
  --implementer M      model that wrote the change, so it is not picked to review it
  --owns "a.py,b/;c"   files per worker, ';' between workers (Luna and Dot need it)
  --escalate           one effort step up, for reasoning failures only
  --astra, --astra-low, --luna-xhigh   ask for that Codex tier
  --mistral-free N     lower the count of free Mistral slots
  --no-dot, --dot-persistent           Dot lane control
  --antseed-public auto|MODEL          public low-complexity work only

Kind and complexity are two words. zsh does not split "$k" when it holds both: write them out or use ${{=k}}.
A lease is stale when it has expired but its worker cannot be proven dead. Release or renew it by hand.
A plan entry starting with "queue" means no worker is free now."""


def print_leases():
	"""Read-only: never rewrites the lease file, so looking at it cannot drop an expired entry."""
	try:
		leases = json.loads(LEASES.read_text())
	except FileNotFoundError:
		leases = []
	now = time.time()
	for l in leases:
		left = (l["expires"] - now) / 60
		started = l.get("meta", {}).get("started")
		kept = bool(mark_stale([dict(l)], now))
		state = f"active, expires in {left:.0f} min" if left > 0 else "STALE: release or renew it" if kept else "expired, dropped at the next route or status"
		print(f"{l['id']}  {state}  age {f'{(now - started) / 60:.0f} min' if started else '?'}  {l.get('target', '?')}"
			+ (f"  owns {', '.join(l['owns'])}" if l.get("owns") else ""))
	if not leases:
		print("no leases")


def usage_error(msg):
	"""Clear usage error (exit 64) instead of a traceback, so a coordinator never gives up on routing silently."""
	print(f"quota_policy: {msg}\nusage: python3 quota_policy.py route <kind> <low|high> [--units N] [--lease] ...\n"
		f"kinds: {' '.join(KINDS)}\nPass kind and complexity as separate words. In zsh a variable holding "
		f"\"implementation low\" is not split: write both words literally, or use ${{=k}}.", file=sys.stderr)
	sys.exit(64)


def check_route_args(args):
	if len(args) < 3:
		if len(args) == 2 and len(args[1].split()) == 2:
			usage_error(f"kind and complexity arrived as one argument ('{args[1]}')")
		usage_error("route needs <kind> and <low|high>")
	if len(args[1].split()) > 1 or len(args[2].split()) > 1:
		usage_error(f"an argument contains spaces ('{args[1]}' '{args[2]}'): kind and complexity must be separate words")
	if args[1] not in KINDS:
		usage_error(f"unknown kind '{args[1]}'")
	if args[2] not in ("low", "high"):
		usage_error(f"complexity must be low or high, not '{args[2]}'")
	i = 3
	while i < len(args):
		f = args[i]
		if f not in ROUTE_FLAGS:
			usage_error(f"unknown option '{f}'")
		if ROUTE_FLAGS[f] is not None:
			if i + 1 >= len(args) or args[i + 1].startswith("--"):
				usage_error(f"{f} needs a value")
			try:
				v = ROUTE_FLAGS[f](args[i + 1])
			except ValueError:
				usage_error(f"{f} needs a whole number, not '{args[i + 1]}'")
			if f == "--units" and v < 1:
				usage_error("--units must be at least 1")
			i += 1
		i += 1


def main():
	args = sys.argv[1:] or ["status"]
	if args[0] == "help" or {"--help", "-h"} & set(args):
		print(HELP.format(kinds=" ".join(KINDS)))
		return
	if args[0] == "leases":
		return print_leases()
	if args[0] == "opencode-exhausted":
		return set_opencode_marker(args[1:])
	if args[0] not in ("status", "route", "release", "renew"):
		usage_error(f"unknown command '{args[0]}' (status, leases, route, release, renew, opencode-exhausted, --help)")
	if args[0] == "route":
		check_route_args(args)
	if args[0] in ("release", "renew") and len(args) < 2:
		usage_error(f"{args[0]} needs at least one lease id")
	if args[0] == "release" and "--outcome" in args and (args.index("--outcome") + 1 >= len(args) or args[args.index("--outcome") + 1] not in ("ok", "fail")):
		usage_error("--outcome must be ok or fail")
	if args[0] == "release":  # every check runs before any lease is removed
		for f in [a for a in args[1:] if a.startswith("-")]:
			if f not in ("--outcome", "--retries"):
				usage_error(f"unknown option '{f}' (release takes --outcome ok|fail and --retries N)")
			if args.count(f) > 1:
				usage_error(f"{f} given more than once")
		if "--retries" in args:
			i = args.index("--retries")
			if i + 1 >= len(args) or not args[i + 1].isdigit():
				usage_error("--retries needs a whole number")
	if args[0] == "release":
		val = lambda k, d: args[args.index(k) + 1] if k in args else d
		flags = {"--outcome", "--retries"}
		ids = [a for i, a in enumerate(args[1:], 1) if a not in flags and args[i - 1] not in flags]
		with lease_lock() as box:
			gone = [l for l in box["leases"] if l["id"] in ids]
			box["leases"] = [l for l in box["leases"] if l["id"] not in ids]
		if any(map(is_efficient, gone)):
			try:
				g = gather()
				cxs = {"codex": g["pools"].get("codex", {}).get("5h", {})}
			except Exception:
				cxs = {}
			now, mem, rss = time.time(), mem_level(), codex_rss_mb()
			for l in filter(is_efficient, gone):
				m = l.get("meta", {})
				cx = cxs.get(l.get("pool"), {})
				log_telemetry({**m, "id": l["id"], "outcome": val("--outcome", "unreported"), "retries": int(val("--retries", 0)),
					"stale": bool(l.get("stale")), "ended": now, "secs": round(now - m.get("started", now)),
					"sessions": codex_sessions_since(m.get("started", now)), "cx5h_end": cx.get("used"),
					"cx5h_end_obs": cx.get("observed_at"), "cx5h_end_reset": cx.get("resets_at"), "mem_end": mem, "rss_end": rss})
		print(f"released {len(gone)}")
		return
	if args[0] == "renew":  # only for a Luna worker confirmed running in T3
		with lease_lock() as box:
			hit = [l for l in box["leases"] if l["id"] in args[1:]]
			for l in hit:
				l["expires"] = time.time() + LEASE_TTL_S
				l.pop("stale", None)
		print(f"renewed {len(hit)}")
		return
	data = gather(refresh=__name__ == "__main__")
	if args[0] == "status":
		expiry = opencode_expiry(data["now"])
		print("opencode free:", f"exhausted until {expiry}" if expiry else "available")
		with lease_lock() as box:
			data["leases"] = box["leases"]
		for pool in ("claude", "codex", "gemini", "ag_claude_gpt"):
			for win in ("5h", "7d"):
				w = data["pools"].get(pool, {}).get(win)
				if not w:
					print(f"{pool:13} {win}: no reading"); continue
				print(f"{pool:13} {win}: used {w['used']:5.1f}% | remaining {100 - w['used']:5.1f}% | resets in {format((w['resets_at'] - data['now']) / 3600, '6.1f') if w['resets_at'] else '     ?'} h"
					f" | age {(data['now'] - w['observed_at']) / 60:3.0f} min | burn {w['rate']} pp/h, window avg {w.get('rate_long')} pp/h"
					+ (" | INACTIVE (starts on first use)" if w.get("inactive") else "") + ("" if w["verified"] else " | UNVERIFIED: " + ", ".join(w["why_unverified"])))
		m = data["mistral"]
		if m:
			print(f"mistral: ${m['left_usd']:.2f} left | payg={m['payg']}")
		eff = [l for l in data["leases"] if is_efficient(l)]
		dot_leases = [l for l in data["leases"] if l.get("pool") == "dot"]
		cap_limit, _, expires, *_ = _temporary_limits(data["now"])
		if expires:
			print(f"temporary premium limit expires: {expires}")
		print(f"premium leases active: {len(data['leases']) - len(eff) - len(dot_leases) - sum(l['pool']=='antseed' for l in data['leases'])}/{cap_limit}")
		recs = read_telemetry()
		cal = luna_calibration(recs)
		print(f"luna leases active: {len(eff)}/{data['luna_stage']} (ramp {'/'.join(map(str, LUNA_STAGES))}) | memory pressure {data['mem_level']}"
			f" | runs recorded {len(recs)} | clean cost samples {cal['samples']}, median {cal['median_5h']} pp 5 h"
			f" (estimate {COST['codex/gpt-6-luna']['5h']}; change COST by hand only on enough clean samples)")
		for l in eff:
			print(f"  {l['id']}{' STALE: reconcile' if l.get('stale') else ''} age {(time.time() - l['meta'].get('started', time.time())) / 60:.0f} min"
				f" owns {', '.join(l.get('owns', []))}")
		free, busy = mistral_slots()
		leased_workers = sum(lease_workers(l) for l in data["leases"])
		print(f"all workers: {leased_workers} leased + {busy} Mistral / cap {TOTAL_WORKER_CAP} (halved on memory warning, 0 on critical)")
		ds = dot_status(data["now"])
		g_str = ds["grant_id"] or (f"none ({ds['grant_why']})" if ds["enabled"] and ds["grant_why"] else "none")
		print(f"dot: {'enabled' if ds['enabled'] else 'disabled'} | grant {g_str} | batches left {ds['batches_left']} | events left {ds['events_left']}/{DOT_EVENTS_PER_HOUR}")
		for pool in ("claude", "codex", "gemini", "ag_claude_gpt"):
			s = pool_state(pool, data)
			print(f"{pool}: {s['state']}{' (' + s['identity'] + ')' if s.get('identity') else ''}, slots {s['slots']}"
				+ (f", forecast spare at reset 5h {s['spare']['5h']} / 7d {s['spare']['7d']} pp" if s.get("spare") else "")
				+ ("; " + "; ".join(s["notes"]) if s["notes"] else ""))
		return
	if args[0] == "route":
		opt = lambda k, d: type(d)(args[args.index(k) + 1]) if k in args else d
		mf = opt("--mistral-free", -1)
		free, data["mistral_busy"] = mistral_slots()
		mf = free if mf < 0 else min(mf, free)  # the CLI override can lower the probe, never inflate it
		if "--antseed-public" in args:
			if args[1:3] not in (["exploration","low"], ["docs","low"]) or any(x in args for x in ("--astra","--astra-low","--luna-xhigh","--escalate","--dot-persistent")):
				usage_error("Antseed supports public low-complexity exploration or docs only")
			sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"antseed"))
			import bridge
			model = opt("--antseed-public","")
			if model != ANTSEED_AUTO and model not in bridge.MODELS: usage_error("model outside Antseed allowlist")
			try:
				offered = bridge.offers(bridge.request("models")["data"])
			except Exception:
				offered = {}
			model, available = antseed_pick(model, bridge.MODELS, offered)
			with lease_lock() as box:
				mem = data.get("mem_level",1)
				cap = 0 if mem >= 4 else TOTAL_WORKER_CAP // 2 if mem >= 2 else TOTAL_WORKER_CAP
				units = opt("--units",1)
				room = cap - sum(lease_workers(l) for l in box["leases"]) - data["mistral_busy"]
				active = sum(l["pool"] == "antseed" for l in box["leases"])
				take = max(0, min(room, units, min(2, mf) - active)) if available else 0
				target = "pi/antseed/" + model if model else None
				plan = ([(target,take)] if take else []) + ([(QUEUE,units-take)] if units>take else [])
				new = []
				if "--lease" in args:
					for _ in range(take):
						l = dict(id=uuid.uuid4().hex[:8],pool="antseed",target=target,expires=time.time()+LEASE_TTL_S)
						box["leases"].append(l)
						new.append(l["id"])
				print(json.dumps(dict(plan=plan,leases=new,available=available)))
			return
		with lease_lock() as box:
			data["leases"] = box["leases"]
			mf = max(0, mf - sum(l["pool"] == "antseed" for l in box["leases"]))
			owns_raw = opt("--owns", "")
			r = route(args[1], args[2], data, units=opt("--units", 1), implementer=opt("--implementer", ""), mistral_free=mf,
				astra="--astra" in args, astra_low="--astra-low" in args, escalate="--escalate" in args,
				owns=owns_raw, luna_xhigh="--luna-xhigh" in args, no_dot="--no-dot" in args, dot_persistent="--dot-persistent" in args)
			if "--lease" in args:
				groups = _parse_owns(owns_raw)
				n_dot = sum(dot_workers(t) * n for t, n in r["plan"])
				n_luna = sum(n for t, n in r["plan"] if model_of(t) == "codex/gpt-6-luna")
				need_owns = n_dot + n_luna
				errs = ([f"pass --owns with {need_owns} ';'-separated groups (files, or task:<key> for read-only work)"]
					if len(groups) < need_owns else ownership_errors(groups[:need_owns], box["leases"])) if need_owns else []
				if errs:
					r["lease_error"] = errs
				else:
					cx = data["pools"].get("codex", {}).get("5h", {})
					meta = {"started": time.time(), "mem": data["mem_level"], "rss": codex_rss_mb(),
						"cx5h": cx.get("used"), "cx5h_obs": cx.get("observed_at"), "cx5h_reset": cx.get("resets_at")}
					new = lease_plan(r["plan"], groups, meta, sum(map(is_efficient, box["leases"])))
					cap = codex_cap(time.time())
					if codex_workers(new) and codex_workers(box["leases"] + new) > cap:  # last check, under the lock
						r["lease_error"] = [f"Codex worker cap {cap}: no lease taken, route again"]
					else:
						mark_codex_overlap(box["leases"], new)
						box["leases"].extend(new)
						r["leases"] = [l["id"] for l in new]
						r["release_with"] = (f"python3 {__file__} release <id> --outcome ok|fail [--retries N] when each worker ends; "
							f"renew <id> only while T3 shows it still running") if new else None
		print(json.dumps(r, indent=1))
		sys.exit(2 if r.get("lease_error") else 0)
	print(__doc__)


if __name__ == "__main__":
	main()
