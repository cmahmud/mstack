"""Mistral credit-burn status: Vibe budget, spend rate, throughput, global slot guard & safe model reset.

Usage:
	# Full billing + throughput check (requires Vibe's Python):
	~/.local/share/uv/tools/mistral-vibe/bin/python -I ~/.config/mstack/mistral-burn/status.py [--hours 1]
	# Offline global 6-worker slot check / atomic reservation (any python3):
	python3 ~/.config/mstack/mistral-burn/status.py --available
	python3 ~/.config/mstack/mistral-burn/status.py --reserve <N>
	python3 ~/.config/mstack/mistral-burn/status.py --release <ID>
	python3 ~/.config/mstack/mistral-burn/status.py --reset-model

Never prints credentials. Verdict REDUCE means: drop to 3 concurrent Mistral workers (or 1 on a usage limit).
Limitations of --reserve: uses flock + 60 s TTL reservations combined with live running Vibe sessions;
cannot strictly enforce if a coordinator skips --reserve or delays launch >60 s after reserving.
"""
import subprocess
import asyncio, fcntl, glob, json, os, re, statistics, sys, time, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOURS = float(sys.argv[sys.argv.index("--hours") + 1]) if "--hours" in sys.argv else 1.0
LOG = Path.home() / ".local/state/mstack/mistral-credits.jsonl"
SLOTS_FILE = Path.home() / ".local/state/mstack/mistral-slots.json"
VIBE_CFG = Path.home() / ".vibe/config.toml"
SESSIONS = Path.home() / ".vibe/logs/session/unified"
NOW = datetime.now(timezone.utc)
GLOBAL_CAP = 6


def running_sessions():
	n = 0
	for summary in glob.glob(str(SESSIONS / "*/listing-summary.json")):
		try:
			s = json.load(open(summary)).get("entry", {}).get("session", {})
			if s.get("status", {}).get("type") == "running":
				n += 1
		except Exception:
			continue
	return n + vibe_cli_processes()


def vibe_cli_processes():
	"""Count Vibe CLI runs (headless or interactive, any VIBE_HOME, any flags): their sessions may live
	outside ~/.vibe/logs. Matches the process name (`vibe`, `vibe-*`), so wrapper shells and the T3-bundled
	`vibe-acp` servers (counted via their ~/.vibe session records) are excluded. A run is a client process
	(`vibe`/`vibe-rs`) whose parent is not itself a client, plus any `vibe-app-server` whose parent is not a client
	(an orphaned or detached server); a client's own `vibe-app-server` child is part of its run. `vibe-background`
	is a maintenance helper and never counts. May double-count a CLI run under the default home, which fails safe.
	If `ps` fails or its output cannot be parsed, report the cap so nothing new launches."""
	try:
		out = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=5, check=True).stdout
		procs = []
		for line in out.splitlines():
			if line.strip():
				pid, ppid, comm = line.split(None, 2)
				procs.append((int(pid), int(ppid), os.path.basename(comm.strip())))
	except Exception:
		return GLOBAL_CAP
	helpers = {"vibe-acp", "vibe-app-server", "vibe-background"}
	clients = {pid for pid, _, n in procs if n == "vibe" or (n.startswith("vibe-") and n not in helpers)}
	runs = sum(1 for pid, ppid, _ in procs if pid in clients and ppid not in clients)
	return runs + sum(1 for _, ppid, n in procs if n == "vibe-app-server" and ppid not in clients)


def manage_slots(want=0, release_id=None, cap=GLOBAL_CAP, ttl=60.0):
	SLOTS_FILE.parent.mkdir(parents=True, exist_ok=True)
	now = time.time()
	# Lock a separate file and replace the ledger atomically: a process that dies mid-write leaves the old ledger.
	with open(SLOTS_FILE.with_suffix(".lock"), "a") as lk:
		fcntl.flock(lk, fcntl.LOCK_EX)
		raw = SLOTS_FILE.read_text().strip() if SLOTS_FILE.exists() else ""
		try:
			recs = [r for r in json.loads(raw or "[]") if r.get("exp", 0) > now]
		except Exception:
			recs = []
		if release_id:
			recs = [r for r in recs if r.get("id") != release_id]
		live = running_sessions()
		reserved = sum(r.get("n", 0) for r in recs)
		in_use = live + reserved
		granted = min(want, max(0, cap - in_use)) if want > 0 else 0
		res_id = None
		if granted > 0:
			res_id = uuid.uuid4().hex[:8]
			recs.append({"id": res_id, "n": granted, "exp": now + ttl})
		tmp = SLOTS_FILE.with_suffix(".tmp")
		tmp.write_text(json.dumps(recs))
		os.replace(tmp, SLOTS_FILE)
		return {"live": live, "reserved": reserved, "in_use": in_use, "cap": cap,
			"granted": granted, "available": max(0, cap - in_use - granted), "reservation_id": res_id}


def reset_vibe_default_model():
	"""Atomically restore active_model='zai-glm-5-3' ONLY when 0 Vibe sessions are running or reserved."""
	busy = manage_slots()["in_use"]
	if busy > 0:
		return False, f"skipped reset ({busy} active or reserved Vibe session(s))"
	if not VIBE_CFG.exists():
		return False, "config.toml not found"
	t = VIBE_CFG.read_text()
	n = re.sub(r'^active_model = .*', 'active_model = "zai-glm-5-3"', t, count=1, flags=re.M)
	if n == t:
		return True, 'active_model already "zai-glm-5-3"'
	tmp = VIBE_CFG.with_suffix(".toml.tmp")
	tmp.write_text(n)
	os.chmod(tmp, 0o600)
	os.replace(tmp, VIBE_CFG)
	return True, 'reset active_model to "zai-glm-5-3"'


# Offline fast paths (runnable with any python3, zero API calls)
if "--reset-model" in sys.argv:
	ok, msg = reset_vibe_default_model()
	print(msg)
	sys.exit(0)
if "--release" in sys.argv:
	rid = sys.argv[sys.argv.index("--release") + 1]
	info = manage_slots(release_id=rid)
	print(f"released={rid} live={info['live']} reserved={info['reserved']} available={info['available']}/{info['cap']}")
	sys.exit(0)
if "--available" in sys.argv or "--reserve" in sys.argv:
	want = int(sys.argv[sys.argv.index("--reserve") + 1]) if "--reserve" in sys.argv else 0
	cap = min(int(sys.argv[sys.argv.index("--cap") + 1]), GLOBAL_CAP) if "--cap" in sys.argv else GLOBAL_CAP
	info = manage_slots(want=want, cap=cap)
	print(f"live={info['live']} reserved={info['reserved']} in_use={info['in_use']}/{info['cap']} granted={info['granted']} available={info['available']}" +
		(f" id={info['reservation_id']}" if info["reservation_id"] else ""))
	sys.exit(0 if (info["granted"] > 0 if want > 0 else info["in_use"] < info["cap"]) else 3)

async def budget():
	from vibe.core.platform_auth._http import MistralPlatformHTTPClient
	from vibe.core.platform_auth._mistral import default_platform_credentials
	creds = default_platform_credentials("MISTRAL_API_KEY")
	async with MistralPlatformHTTPClient(base_url="https://api.mistral.ai/v1", credentials=creds, timeout=10) as c:
		sub = (await c.get("billing/subscription")).json()
		bud = (await c.get("billing/budget")).json()
	return sub, bud


def ts(s):
	return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def sessions(since):
	rows = []
	for meta in glob.glob(str(SESSIONS / "*/meta.json")):
		m = json.load(open(meta))
		start, end = ts(m.get("start_time")), ts(m.get("end_time"))
		if not start or start < since:
			continue
		r = {"start": start, "end": end or NOW, "model": (m.get("config") or {}).get("model_name"), "out": 0, "inp": 0, "req": 0, "limited": 0}
		for j in glob.glob(str(Path(meta).parent / "journal/*.jsonl")):
			for line in open(j):
				res = (json.loads(line).get("payload") or {}).get("result") or {}
				if res.get("type") == "completion_succeeded" and isinstance(res.get("result"), dict):
					u = res["result"].get("usage") or {}
					r["req"] += 1; r["out"] += u.get("output_tokens", 0); r["inp"] += u.get("input_tokens", 0)
				elif res.get("type") == "completion_failed":
					err = res.get("error") or {}
					status = (err.get("details") or {}).get("httpStatus")
					if status == 429 or "rate" in str(err.get("code")) or "usage_limit" in str(err.get("code")) or "billing" in str(err.get("code")):
						r["limited"] += 1
		ls_path = Path(meta).parent / "listing-summary.json"
		if ls_path.exists():
			ls = json.load(open(ls_path)).get("entry", {}).get("session", {})
			c_ms, u_ms = ls.get("createdAt"), ls.get("updatedAt")
			if c_ms and u_ms and u_ms >= c_ms:
				r["secs"] = max((u_ms - c_ms) / 1000.0, 1)
			else:
				r["secs"] = max((r["end"] - r["start"]).total_seconds(), 1)
		else:
			r["secs"] = max((r["end"] - r["start"]).total_seconds(), 1)
		rows.append(r)
	return rows


def peak_concurrency(rows):
	events = sorted([(r["start"], 1) for r in rows] + [(r["end"], -1) for r in rows])
	cur = peak = 0
	for _, d in events:
		cur += d; peak = max(peak, cur)
	return peak


def api_available(snapshot, now):
	try:
		at = datetime.fromisoformat(snapshot["at"])
		reset = datetime.fromisoformat(snapshot["api_reset_at"].replace("Z", "+00:00"))
		return (snapshot["payg"] is False and snapshot["vibe_payg"] is False
			and timedelta(0) <= now - at <= timedelta(minutes=20) and at <= now < reset
			and 0 <= snapshot["api_used_usd"] < min(15, snapshot["api_budget_usd"]) - 0.50)
	except (ValueError, TypeError, KeyError, AttributeError):
		return False


def main():
	sub, bud = asyncio.run(budget())
	vb = bud["vibe_budget"]
	used = vb["initial_budget"] * vb["usage_percentage"] / 100
	reading = {"at": NOW.isoformat(), "vibe_pct": vb["usage_percentage"], "vibe_used_usd": round(used, 4), "vibe_budget_usd": vb["initial_budget"], "reset_at": vb.get("reset_at"), "vibe_payg": sub.get("vibe_payg_enabled"), "payg": sub.get("payg_enabled")}
	LOG.parent.mkdir(parents=True, exist_ok=True)
	history = [json.loads(l) for l in open(LOG)] if LOG.exists() else []
	with open(LOG, "a") as f:
		f.write(json.dumps(reading) + "\n")

	window = sessions(NOW - timedelta(hours=HOURS))
	baseline = [r for r in sessions(NOW - timedelta(hours=24)) if r["start"] < NOW - timedelta(hours=HOURS)]
	tps = lambda rs: statistics.median([r["out"] / r["secs"] for r in rs if r["out"]]) if any(r["out"] for r in rs) else None
	hour_ago = [h for h in history if ts(h["at"]) <= NOW - timedelta(hours=HOURS)]
	rate = (used - hour_ago[-1]["vibe_used_usd"]) / HOURS if hour_ago else None
	limited = sum(r["limited"] for r in window)
	t_now, t_base = tps(window), tps(baseline)
	slot_info = manage_slots(want=0)
	_, reset_msg = reset_vibe_default_model()

	print(f"Vibe budget: ${used:.2f} of ${vb['initial_budget']:.0f} used, ${vb['initial_budget'] - used:.2f} left, resets {vb.get('reset_at')}")
	print(f"Pay-as-you-go: vibe={sub.get('vibe_payg_enabled')} api={sub.get('payg_enabled')} (both must be False)")
	print(f"Global slots: live={slot_info['live']} reserved={slot_info['reserved']} available={slot_info['available']}/{GLOBAL_CAP} | model: {reset_msg}")
	print(f"Spend rate, last {HOURS:g} h: " + (f"${rate:.2f}/h" if rate is not None else "unavailable (no reading that old)"))
	print(f"Last {HOURS:g} h: {len(window)} Vibe sessions, {sum(r['req'] for r in window)} requests, {sum(r['inp'] for r in window)} input and {sum(r['out'] for r in window)} output tokens, peak concurrency {peak_concurrency(window)}")
	print("Median output tokens per second per session: now " + (f"{t_now:.1f}" if t_now else "n/a") + ", prior 24 h " + (f"{t_base:.1f}" if t_base else "n/a"))
	print(f"Rate-limit or usage-limit failures in window: {limited}")
	api_only = "--api-only" in sys.argv
	if api_only:
		try:
			snapshot = json.loads(LOG.with_name("mistral-dashboard-allowance.json").read_text())
		except (OSError, ValueError):
			snapshot = None
	if sub.get("vibe_payg_enabled") is not False or sub.get("payg_enabled") is not False:
		verdict = "STOP: pay-as-you-go is on. Stop Mistral work and tell the user."
	elif api_only and not api_available(snapshot, NOW):
		verdict = "STOP: API balance unverified, stale or below reserve."
	elif limited:
		verdict = "REDUCE: limits hit. Drop to 1 Mistral worker until a window passes with no failures."
	elif t_now and t_base and t_now < 0.5 * t_base:
		verdict = "REDUCE: throughput below half of baseline. Drop to 3 Mistral workers."
	elif api_only:
		verdict = "OK: API allowance only. Vibe remains independently gated. Check pacing and global slots."
	elif vb["initial_budget"] - used < 2:
		verdict = "STOP: budget nearly spent. Stop Mistral work."
	else:
		verdict = f"OK: up to {GLOBAL_CAP} Mistral workers globally ({slot_info['available']} slots currently available)."
	print("Verdict:", verdict)
	try:  # premium pools from the quota policy (read-only; never blocks the Mistral check)
		sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quota"))
		import quota_policy as qp
		qd = qp.gather(refresh=True)
		qd["leases"] = json.loads(qp.LEASES.read_text()) if qp.LEASES.exists() else []
		qd["leases"] = [l for l in qd["leases"] if l["expires"] > time.time()]
		for p in ("claude", "codex", "gemini"):
			s = qp.pool_state(p, qd)
			used = s.get("used") or {}
			usage = ", ".join(f"{w} {u:.0f}% used/{100 - u:.0f}% left" for w, u in used.items())
			print(f"Premium {p}: {s['state']}, slots {s['slots']}" + (f" ({usage})" if usage else "") + ("; " + "; ".join(s["notes"]) if s["notes"] else ""))
	except Exception as e:
		print(f"Premium quota: unavailable ({type(e).__name__}); route premium work conservatively")


if __name__ == "__main__":
	main()
