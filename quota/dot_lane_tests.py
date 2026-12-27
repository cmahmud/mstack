"""ChatGPT Dot lane tests. Run: python3 -B dot_lane_tests.py"""
import contextlib, io, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import quota_policy as qp
qp.TEMPORARY_CAP = None

now = time.time()
total, fails = 0, []


def check(name, ok):
	global total
	total += 1
	print("PASS" if ok else "FAIL", name)
	if not ok:
		fails.append(name)


def ws(pool, u=40):
	return {
		"5h": {"pool": pool, "window": "5h", "used": u, "resets_at": now + 9000, "observed_at": now, "verified": True, "rate": None, "why_unverified": []},
		"7d": {"pool": pool, "window": "7d", "used": 60, "resets_at": now + 3 * 86400, "observed_at": now, "verified": True, "rate": None, "why_unverified": []},
	}


def mk_data(leases=(), mem=1, mistral_busy=0):
	return {
		"now": now,
		"pools": {"claude": ws("claude"), "codex": ws("codex"), "gemini": ws("gemini")},
		"mistral": {"left_usd": 50.0, "payg": False, "observed_at": now},
		"leases": list(leases),
		"mem_level": mem,
		"luna_stage": 4,
		"mistral_busy": mistral_busy,
	}


def mk_grant(base: Path, gid="grant-1", max_workers=8, max_batches=3, nb_off=-600, na_off=3600, revoked=False, pem=True):
	gdir = base / "grants"
	gdir.mkdir(parents=True, exist_ok=True)
	payload = {"grantId": gid, "notBeforeMs": (now + nb_off) * 1000, "notAfterMs": (now + na_off) * 1000, "maxWorkers": max_workers, "maxBatches": max_batches}
	(gdir / f"{gid}.json").write_text(json.dumps({"payload": json.dumps(payload)}))
	if pem:
		(gdir / f"{gid}.coordinator.pem").write_text("PUBLIC-TEST-PLACEHOLDER\n")
	if revoked:
		(gdir / f"{gid}.revoked").write_text("revoked\n")


def mk_batch(base: Path, name, gid=None, claim_age_s=None):
	bdir = base / name
	bdir.mkdir(parents=True, exist_ok=True)
	if gid is not None:
		(bdir / "signed.json").write_text(json.dumps({"grantId": gid}))
	if claim_age_s is not None:
		cf = bdir / "batch.claim"
		cf.write_text("1")
		t = now - claim_age_s
		os.utime(cf, (t, t))


tmp = Path(tempfile.mkdtemp())
cfg = tmp / "dot_lane.json"
base = tmp / "supervised"
base.mkdir()
os.environ["DOT_LANE_CONFIG"] = str(cfg)
os.environ["DOT_BASE"] = str(base)

# 1. Disabled by default (missing config, false, invalid JSON) -> identical to baseline, no Dot why line.
owns2 = [["/r/a.py"], ["/r/b.py"]]
r_missing = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
cfg.write_text(json.dumps({"enabled": False}))
r_false = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
cfg.write_text("{bad json")
r_bad = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
baseline = qp.route("implementation", "low", mk_data(), units=2)
check("disabled default (missing/false/invalid) matches normal routing with no Dot why line",
	r_missing == baseline and r_false == baseline and r_bad == baseline
	and not any("Dot" in w for w in r_missing["why"]))

# Enable lane and create active grant.
cfg.write_text(json.dumps({"enabled": True}))
mk_grant(base, gid="g-alpha", max_workers=8, max_batches=3)
mk_batch(base, "DA-001", gid="g-alpha", claim_age_s=120)  # 1 batch used, 1 recent claim -> 2 batches left, 1 event left

# 2. Enabled + eligible plan for implementation, debug, test.
r_imp = qp.route("implementation", "high", mk_data(), units=3, owns=[["/r/a.py"], ["/r/b.py"], ["/r/c.py"]])
r_dbg = qp.route("debug", "low", mk_data(), units=2, owns=owns2)
r_tst = qp.route("test", "low", mk_data(), units=2, owns=owns2)
check("enabled + eligible routes Dot batch with ultra default and grant/batches/events in why",
	r_imp["plan"] == [("acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=3", 1)]
	and r_dbg["plan"] == [("acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=2", 1)]
	and r_tst["plan"] == [("acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=2", 1)]
	and any("g-alpha" in w and "2 batch(es) left" in w and "1 event(s) left" in w for w in r_imp["why"]))

# 3. --dot-persistent selects workerReasoning=persistent.
r_pers = qp.route("implementation", "high", mk_data(), units=2, owns=owns2, dot_persistent=True)
check("--dot-persistent selects workerReasoning=persistent",
	r_pers["plan"] == [("acpRegistry_dot/gpt-6.3-astra workerReasoning=persistent workerCount=2", 1)])

# 4. --no-dot opts out and leaves normal routing unchanged.
r_nodot = qp.route("implementation", "low", mk_data(), units=2, owns=owns2, no_dot=True)
check("--no-dot opts out to normal routing with why note",
	r_nodot["plan"] == baseline["plan"] and any("--no-dot" in w for w in r_nodot["why"]))

# 5. Each ineligibility reason leaves normal routing unchanged and adds one why line.
for k in ("architecture", "critical", "review", "ui", "exploration", "docs"):
	rk = qp.route(k, "high" if k in ("architecture", "critical") else "low", mk_data(), units=2, owns=owns2)
	bk = qp.route(k, "high" if k in ("architecture", "critical") else "low", mk_data(), units=2, owns=owns2, no_dot=True)
	check(f"kind {k} is ineligible for Dot and keeps normal plan",
		rk["plan"] == bk["plan"] and any("Dot ineligible:" in w for w in rk["why"]))

r_u1 = qp.route("implementation", "low", mk_data(), units=1, owns=[["/r/a.py"]])
check("units < 2 is ineligible for Dot",
	r_u1["plan"] == qp.route("implementation", "low", mk_data(), units=1, no_dot=True)["plan"]
	and any("units (1) < 2" in w for w in r_u1["why"]))

r_bad_owns = qp.route("implementation", "low", mk_data(), units=2, owns=[["/r/a.py"]])
r_overlap = qp.route("implementation", "low", mk_data(), units=2, owns=[["/r/a.py"], ["/r/a.py"]])
check("missing or overlapping --owns is ineligible for Dot",
	r_bad_owns["plan"] == baseline["plan"] and any("--owns must provide 2" in w for w in r_bad_owns["why"])
	and r_overlap["plan"] == baseline["plan"] and any("overlaps" in w for w in r_overlap["why"]))

# Grant checks: maxWorkers, revoked, missing pem, expired, batches exhausted.
r_mw = qp.route("implementation", "low", mk_data(), units=9, owns=[[f"/r/f{i}.py"] for i in range(9)])
check("units > maxWorkers is ineligible for Dot",
	r_mw["plan"] == qp.route("implementation", "low", mk_data(), units=9, no_dot=True)["plan"]
	and any("maxWorkers" in w for w in r_mw["why"]))

base_rev = tmp / "base_rev"
mk_grant(base_rev, gid="g-rev", revoked=True)
os.environ["DOT_BASE"] = str(base_rev)
r_rev = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
check("revoked grant is ineligible", r_rev["plan"] == baseline["plan"] and any("revoked" in w for w in r_rev["why"]))

base_nopem = tmp / "base_nopem"
mk_grant(base_nopem, gid="g-nopem", pem=False)
os.environ["DOT_BASE"] = str(base_nopem)
r_nopem = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
check("missing coordinator.pem is ineligible", r_nopem["plan"] == baseline["plan"] and any("coordinator.pem" in w for w in r_nopem["why"]))

base_exp = tmp / "base_exp"
mk_grant(base_exp, gid="g-exp", nb_off=-7200, na_off=-60)
os.environ["DOT_BASE"] = str(base_exp)
r_exp = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
check("expired grant is ineligible", r_exp["plan"] == baseline["plan"] and any("notBeforeMs..notAfterMs" in w for w in r_exp["why"]))

base_full = tmp / "base_full"
mk_grant(base_full, gid="g-full", max_batches=1)
mk_batch(base_full, "DA-001", gid="g-full", claim_age_s=7200)
os.environ["DOT_BASE"] = str(base_full)
r_full = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
check("exhausted grant batches is ineligible", r_full["plan"] == baseline["plan"] and any("0/1 batches left" in w for w in r_full["why"]))

# Event availability: 2 recent claims block; old claims (>3600s) do not block.
base_ev = tmp / "base_ev"
mk_grant(base_ev, gid="g-ev", max_batches=5)
mk_batch(base_ev, "DA-001", gid="g-ev", claim_age_s=100)
mk_batch(base_ev, "DA-002", gid="g-ev", claim_age_s=200)
mk_batch(base_ev, "DA-003", gid=None, claim_age_s=4000)
os.environ["DOT_BASE"] = str(base_ev)
r_ev = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
check("2 recent .claim files block Dot", r_ev["plan"] == baseline["plan"] and any("0/2 Dot events left" in w for w in r_ev["why"]))

# Restore main base for remaining tests.
os.environ["DOT_BASE"] = str(base)

# 6. N cap at 6 with overflow routed normally.
owns8 = [[f"/r/u{i}.py"] for i in range(8)]
r_over = qp.route("implementation", "low", mk_data(), units=8, owns=owns8)
check("N cap at 6 with 2 overflow units routed normally",
	len(r_over["plan"]) == 2
	and r_over["plan"][0] == ("acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=6", 1)
	and r_over["plan"][1] == ("acpRegistry_mistral_vibe/zai-glm-5-3 thinking=low", 2))

# 7. Aggregate worker cap (memory warning halves 12 -> 6; critical -> 0; existing Dot lease counts its workers).
r_mem2_ok = qp.route("implementation", "low", mk_data(mem=2), units=6, owns=owns8[:6])
r_mem2_full = qp.route("implementation", "low", mk_data(mem=2, mistral_busy=1), units=6, owns=owns8[:6])
r_mem4 = qp.route("implementation", "low", mk_data(mem=4), units=2, owns=owns2)
dot_lease_4 = {"id": "dot12345", "pool": "dot", "target": "acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=4", "workers": 4, "owns": ["/r/x.py"], "expires": now + 3600}
r_with_dot = qp.route("implementation", "low", mk_data(leases=[dot_lease_4], mem=2), units=3, owns=[["/r/a.py"], ["/r/b.py"], ["/r/c.py"]])
check("aggregate cap (mem warn/critical and existing Dot workers) gates Dot",
	r_mem2_ok["plan"] == [("acpRegistry_dot/gpt-6.3-astra workerReasoning=ultra workerCount=6", 1)]
	and any("aggregate worker cap 6" in w for w in r_mem2_full["why"])
	and any("aggregate worker cap 0" in w for w in r_mem4["why"])
	and any("aggregate worker cap 6" in w and "leaves 2 slot(s), needs 3" in w for w in r_with_dot["why"]))

# 8. Lease / release via CLI + status line, without affecting premium or Luna caps.
tmp_state = tmp / "state"
tmp_state.mkdir()
qp.LEASES = tmp_state / "leases.json"
qp.TELEMETRY = tmp_state / "tel.jsonl"
qp.gather = lambda *a, **k: mk_data()
qp.mistral_slots = lambda: (6, 0)


def cli(*argv):
	sys.argv, out = ["qp", *argv], io.StringIO()
	try:
		with contextlib.redirect_stdout(out):
			qp.main()
	except SystemExit:
		pass
	return out.getvalue()


res = json.loads(cli("route", "implementation", "high", "--units", "3", "--owns", "/r/d1.py;/r/d2.py;/r/d3.py", "--lease"))
leases_on_disk = json.loads(qp.LEASES.read_text())
st_out = cli("status")
# While Dot lease is active, global premium cap (3) is untouched: a high critical task can still lease Opus/Sonnet/Astra if surplus,
# and overlapping ownership is blocked.
r_overlap_lease = json.loads(cli("route", "implementation", "low", "--units", "2", "--owns", "/r/d1.py;/r/d4.py"))
rel_out = cli("release", res["leases"][0], "--outcome", "ok")
check("lease/release stores 1 dot-pool lease with 3 workers/owns, status prints Dot line, release cleans up without Luna telemetry",
	len(res["leases"]) == 1
	and len(leases_on_disk) == 1
	and leases_on_disk[0]["pool"] == "dot"
	and leases_on_disk[0]["workers"] == 3
	and len(leases_on_disk[0]["owns"]) == 3
	and "dot: enabled | grant g-alpha | batches left 2 | events left 1/2" in st_out
	and "premium leases active: 0/3" in st_out
	and "all workers: 3 leased + 0 Mistral / cap 12" in st_out
	and any("overlaps lease" in w for w in r_overlap_lease["why"])
	and rel_out.strip() == "released 1"
	and json.loads(qp.LEASES.read_text()) == []
	and not qp.TELEMETRY.exists())

# Review-round regressions: malformed grantId, alias of a revoked grant, reviewer independence from Dot's model.
base2 = Path(tempfile.mkdtemp())
os.environ["DOT_BASE"] = str(base2)
mk_grant(base2, gid="bad")
gp = base2 / "grants" / "bad.json"
pl = json.loads(json.loads(gp.read_text())["payload"]); pl["grantId"] = ["oops"]
gp.write_text(json.dumps({"payload": json.dumps(pl)}))
try:
	ds_bad = qp.dot_status(now, units=2)
	r_bad_grant = qp.route("implementation", "low", mk_data(), units=2, owns=owns2)
	ok_bad = ds_bad["grant_id"] is None and not any(t.startswith(qp.DOT_MODEL) for t, _ in r_bad_grant["plan"])
except Exception:
	ok_bad = False
check("malformed grantId never crashes routing and is never selected", ok_bad)
gp.unlink()
mk_grant(base2, gid="orig", revoked=True)
for ext in (".json", ".coordinator.pem"):
	(base2 / "grants" / ("orig" + ext)).rename(base2 / "grants" / ("alias" + ext))
check("revoked grant renamed to another file is not selected", qp.dot_status(now, units=2)["grant_id"] is None)
for f in (base2 / "grants").iterdir():
	f.unlink()
mk_grant(base2, gid="live")
r_rev = qp.route("implementation", "high", mk_data(), units=2, owns=owns2)
check("Dot (gpt-6.3-astra) work is never reviewed by gpt-6.3-astra",
	any(t.startswith(qp.DOT_MODEL) for t, _ in r_rev["plan"]) and "gpt-6.3-astra" not in (r_rev["reviewer"] or ""))
r_low = qp.route("review", "low", mk_data(), implementer=qp.DOT_MODEL + " workerReasoning=ultra workerCount=2", astra_low=True)
check("explicit Astra-Low review of Dot work queues instead of self-review",
	all(t == qp.QUEUE for t, _ in r_low["plan"]))
os.environ["DOT_BASE"] = str(base)

print(f"{total - len(fails)}/{total} dot lane tests pass")
sys.exit(1 if fails else 0)
