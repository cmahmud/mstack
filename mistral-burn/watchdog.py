"""Progress watchdog for running Mistral Vibe workers.

Run with any python3, as often as you like (state persists between runs):
	python3 ~/.config/mstack/mistral-burn/watchdog.py [--stall 180]

For each running Vibe session it prints one line and a verdict:
	OK            new distinct tool calls or output within the stall window
	PROVIDER-SLOW a model request has been in flight longer than the window
	TOOL-RUNNING  a tool has been running longer than the window (often fine: check the command)
	LOOPING       requests keep completing but no new distinct tool call in the window,
	              or the last 6 tool calls repeat each other
	STALLED       nothing at all happened in the window
Elapsed time alone is never a verdict: a long session with fresh distinct work is OK.
"""
import glob, hashlib, json, os, re, sys, time
from pathlib import Path

STALL = float(sys.argv[sys.argv.index("--stall") + 1]) if "--stall" in sys.argv else 180.0
SESSIONS = Path.home() / ".vibe/logs/session/unified"
STATE = Path.home() / ".local/state/mstack/watchdog.json"
NOW = time.time()

state = json.loads(STATE.read_text()) if STATE.exists() else {}
rows = []
for summary in glob.glob(str(SESSIONS / "*/listing-summary.json")):
	d = Path(summary).parent
	s = json.loads(Path(summary).read_text())["entry"]["session"]
	if s["status"]["type"] != "running":
		continue
	journals = sorted(glob.glob(str(d / "journal/*.jsonl")))
	events = [json.loads(l) for j in journals for l in open(j)]
	sigs, out, reqs, last = [], 0, 0, None
	for e in events:
		p = e.get("payload") or {}
		if e["type"] == "action_intent":
			last = ("intent", p.get("kind"))
		elif e["type"] == "action_result":
			last = ("result", None)
			r = p.get("result") or {}
			if r.get("type") == "completion_succeeded":
				res = r.get("result") or {}
				reqs += 1
				out += (res.get("usage") or {}).get("output_tokens", 0)
				for part in res.get("parts") or []:
					if part.get("type") == "tool_call":
						sigs.append(hashlib.sha1(f"{part.get('name')}{part.get('arguments_json')}".encode()).hexdigest())
	idle = NOW - max(Path(j).stat().st_mtime for j in journals)
	sid = s["id"]
	prev = state.get(sid, {})
	distinct = len(set(sigs))
	if distinct != prev.get("distinct"):
		prev = {"distinct": distinct, "progress_at": NOW - (idle if "distinct" not in prev else 0)}
	state[sid] = prev
	since_progress = NOW - prev["progress_at"]
	recent = sigs[-6:]
	if last == ("intent", "completion") and idle > STALL:
		verdict = "PROVIDER-SLOW"
	elif last == ("intent", "tool") and idle > STALL:
		verdict = "TOOL-RUNNING"
	elif idle > STALL:
		verdict = "STALLED"
	elif since_progress > STALL or (len(recent) == 6 and len(set(recent)) <= 3):
		verdict = "LOOPING"
	else:
		verdict = "OK"
	model = json.loads((d / "meta.json").read_text()).get("config", {}).get("model_name")
	age = (NOW * 1000 - s["createdAt"]) / 1000
	ctx = (s.get("contextUsage") or {}).get("inputTokens", 0)
	if "deepseek" in str(model):
		ctx_flag = " [ctx>90k-handoff]" if ctx >= 90000 else (" [ctx>75k-assess]" if ctx >= 75000 else (" [ctx>60k-watch]" if ctx >= 60000 else ""))
	else:
		ctx_flag = " [ctx>120k]" if ctx >= 120000 else ""
	rows.append(f"{verdict:13} {sid[:8]} {model} | {s.get('title') or ''} | age {age/60:.1f}m, idle {idle:.0f}s, "
		f"no new distinct work {since_progress:.0f}s | {reqs} requests, {len(sigs)} tool calls ({distinct} distinct), "
		f"{out} output tokens, context {ctx}{ctx_flag}")

STATE.parent.mkdir(parents=True, exist_ok=True)
STATE.write_text(json.dumps({k: v for k, v in state.items() if NOW - v["progress_at"] < 86400}))
if len(rows) > 6:
	print(f"OVER-CAPACITY: {len(rows)} running Vibe sessions exceeds the global 6-worker ceiling")
if rows:
	print("\n".join(rows))
else:
	cfg = Path.home() / ".vibe/config.toml"
	if cfg.exists():
		t = cfg.read_text()
		n = re.sub(r'^active_model = .*', 'active_model = "zai-glm-5-3"', t, count=1, flags=re.M)
		if n != t:
			tmp = cfg.with_suffix(".toml.tmp")
			tmp.write_text(n); os.chmod(tmp, 0o600); os.replace(tmp, cfg)
	print("No running Vibe sessions.")
