#!/bin/bash
# Live-benchmark every local skill with `plugin-eval benchmark` and prepare grading packets.
# Never benchmarks real skill directories: stages dereferenced copies under $BENCH/targets/.
set -euo pipefail

pe=${PLUGIN_EVAL_BIN:-}
if [[ -z "$pe" ]]; then pe=$(command -v plugin-eval || true); fi
if [[ -z "$pe" && -x "$HOME/.local/bin/plugin-eval" ]]; then pe="$HOME/.local/bin/plugin-eval"; fi
if [[ -z "$pe" || ! -x "$pe" ]]; then
  echo "stack-bench: plugin-eval not found (run tools/install-openai-skills.sh)" >&2
  exit 1
fi

export PLUGIN_EVAL_BIN="$pe"
export BENCH="${BENCH:-$HOME/.local/share/mstack/stack-bench}"
export CODEX_HOME_SOURCE="${CODEX_HOME_SOURCE:-$HOME/.codex}"
export PLUGIN_EVAL_CODEX_HOME_SOURCE="$CODEX_HOME_SOURCE"

exec python3 - "$@" <<'PY'
import argparse
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
BENCH = os.path.normpath(os.path.expanduser(os.environ["BENCH"]))
PE = os.environ["PLUGIN_EVAL_BIN"]
CODEX_HOME_SOURCE = os.path.normpath(os.path.expanduser(os.environ["CODEX_HOME_SOURCE"]))
CONFIGS_DIR = os.path.join(BENCH, "configs")
RUNS_DIR = os.path.join(BENCH, "runs")
TARGETS_DIR = os.path.join(BENCH, "targets")
TIMEOUT_SEC = int(os.environ.get("STACK_BENCH_TIMEOUT_SEC", "900"))
if TIMEOUT_SEC <= 0:
    sys.exit("STACK_BENCH_TIMEOUT_SEC must be positive")

RATE_LIMIT_RE = re.compile(
    r"(usage[_\s-]?limit|rate[_\s-]?limit|too many requests|\b429\b|quota exceeded|hit your .*limit)",
    re.IGNORECASE,
)


def expand(p):
    return os.path.normpath(os.path.expanduser(p.strip().strip("`")))


def short(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + os.sep) else p


def parse_index_md():
    mapping = {}
    for candidate in (os.path.join(CONFIGS_DIR, "INDEX.md"), os.path.join(BENCH, "INDEX.md")):
        if not os.path.isfile(candidate):
            continue
        with open(candidate, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s.startswith("|") or s.startswith("|---") or s.startswith("| Skill "):
                    continue
                parts = [c.strip() for c in s.strip("|").split("|")]
                if len(parts) >= 2 and parts[0] and parts[1]:
                    name = parts[0].strip("` ")
                    src = expand(parts[1])
                    if src and os.path.isdir(src):
                        mapping[name] = src
        if mapping:
            break
    return mapping


def resolve_skill_dir(name, index_map):
    if name in index_map and os.path.isdir(index_map[name]):
        return index_map[name]

    # Explicit mappings for split skill-creator configs
    if name == "skill-creator-claude":
        matches = sorted(glob.glob(os.path.join(HOME, ".claude/skills/synced/*/skill-creator")))
        for m in matches:
            if os.path.isdir(m):
                return m
    if name == "skill-creator-codex":
        m = os.path.join(HOME, ".codex/skills/.system/skill-creator")
        if os.path.isdir(m):
            return m

    candidates = [
        os.path.join(HOME, ".agents/skills", name),
        os.path.join(HOME, ".claude/skills", name),
        os.path.join(HOME, ".codex/skills/.system", name),
    ]
    for c in candidates:
        if os.path.isdir(c):
            return c

    synced_matches = sorted(glob.glob(os.path.join(HOME, ".claude/skills/synced/*", name)))
    for m in synced_matches:
        if os.path.isdir(m):
            return m

    return None


def list_configs(only_set=None):
    if not os.path.isdir(CONFIGS_DIR):
        print(f"stack-bench: configs dir not found: {CONFIGS_DIR}", file=sys.stderr)
        sys.exit(1)
    names = []
    for fn in sorted(os.listdir(CONFIGS_DIR)):
        if not fn.endswith(".json"):
            continue
        name = fn[:-5]
        if only_set is not None and name not in only_set:
            continue
        names.append(name)
    return names


def check_codex_login():
    env = os.environ.copy()
    env["CODEX_HOME"] = CODEX_HOME_SOURCE
    try:
        proc = subprocess.run(
            ["codex", "login", "status"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        return proc.returncode == 0 and "Logged in" in out, out.strip()
    except Exception as e:
        return False, str(e)


def kill_tree(proc):
    # Snapshot ancestry before killing parents. A new session escapes killpg.
    children = {}
    for row in subprocess.check_output(["ps", "-ax", "-o", "pid=,ppid="], text=True).splitlines():
        pid, parent = map(int, row.split())
        children.setdefault(parent, []).append(pid)
    tree = [proc.pid]
    for pid in tree:
        tree.extend(children.get(pid, []))
    for pid in reversed(tree):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


def run_with_timeout(cmd, env, timeout_sec, stdout_path=None, stderr_path=None):
    stdout_f = open(stdout_path, "w", encoding="utf-8", errors="replace") if stdout_path else subprocess.PIPE
    stderr_f = open(stderr_path, "w", encoding="utf-8", errors="replace") if stderr_path else subprocess.PIPE
    timed_out = False
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            env=env,
            stdout=stdout_f,
            stderr=stderr_f,
            text=True,
            start_new_session=True,
        )
        deadline = time.time() + timeout_sec
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                timed_out = True
                kill_tree(proc)
                break
            try:
                proc.communicate(timeout=min(remaining, 0.5))
                timed_out = time.time() > deadline
                break
            except subprocess.TimeoutExpired:
                continue
        rc = proc.returncode if not timed_out else 124
        return rc, timed_out
    finally:
        if stdout_path and stdout_f is not None:
            stdout_f.close()
        if stderr_path and stderr_f is not None:
            stderr_f.close()


def check_logs_for_limit(raw_dir):
    if not os.path.isdir(raw_dir):
        return None
    for dp, _, fns in os.walk(raw_dir):
        for fn in fns:
            if fn not in ("codex.stderr.log", "codex.stdout.jsonl"):
                continue
            path = os.path.join(dp, fn)
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        if fn == "codex.stdout.jsonl":
                            raw = line.strip()
                            if not raw:
                                continue
                            try:
                                ev = json.loads(raw)
                            except ValueError:
                                continue
                            if not isinstance(ev, dict):
                                continue
                            ev_type = ev.get("type")
                            if isinstance(ev_type, str) and ev_type.startswith("item."):
                                continue
                            if ev_type not in ("error", "turn.failed") and not isinstance(ev.get("error"), dict):
                                continue
                            if RATE_LIMIT_RE.search(raw):
                                snippet = raw[:240]
                                return f"{os.path.relpath(path, raw_dir)}: {snippet}"
                        else:
                            if "Reading additional input from stdin" in line:
                                continue
                            if RATE_LIMIT_RE.search(line):
                                snippet = line.strip()[:240]
                                return f"{os.path.relpath(path, raw_dir)}: {snippet}"
            except OSError:
                continue
    return None


def find_scenario_dir(raw_dir, scenario_id, idx):
    if not os.path.isdir(raw_dir):
        return None
    exact = os.path.join(raw_dir, f"{idx:02d}-{scenario_id}")
    if os.path.isdir(exact):
        return exact
    for entry in sorted(os.listdir(raw_dir)):
        full = os.path.join(raw_dir, entry)
        if os.path.isdir(full) and entry.endswith(f"-{scenario_id}"):
            return full
    return None


def extract_generated_files(scenario_dir):
    if not scenario_dir:
        return []
    files_info = []
    # Check if plugin-eval preserved a workspace directory
    for ws_name in ("workspace", "workdir"):
        ws = os.path.join(scenario_dir, ws_name)
        if os.path.isdir(ws):
            for dp, dns, fns in os.walk(ws):
                dns[:] = sorted(d for d in dns if d not in (".git", ".plugin-eval", "node_modules"))
                for fn in sorted(fns):
                    fp = os.path.join(dp, fn)
                    rel = os.path.relpath(fp, ws)
                    try:
                        with open(fp, "r", encoding="utf-8", errors="replace") as f:
                            lines = [f.readline() for _ in range(150)]
                        content = "".join(lines).rstrip("\n")
                    except OSError:
                        content = "(unreadable)"
                    files_info.append((rel, content))
            if files_info:
                return files_info

    # Fallback: parse file paths from codex.stdout.jsonl `file_change` items
    stdout_path = os.path.join(scenario_dir, "codex.stdout.jsonl")
    seen_paths = []
    if os.path.isfile(stdout_path):
        try:
            with open(stdout_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "file_change" not in line:
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    item = obj.get("item") if isinstance(obj, dict) else None
                    if not isinstance(item, dict) or item.get("type") != "file_change":
                        continue
                    changes = item.get("changes") or []
                    for ch in changes:
                        if isinstance(ch, dict):
                            p = ch.get("path")
                            if p and p not in seen_paths:
                                seen_paths.append(p)
        except OSError:
            pass
    for p in seen_paths:
        content = "(workspace not preserved; file path recorded from codex.stdout.jsonl)"
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8", errors="replace") as f:
                    lines = [f.readline() for _ in range(150)]
                content = "".join(lines).rstrip("\n")
            except OSError:
                pass
        files_info.append((p, content))
    return files_info


def write_grading_packets(run_dir, config_name, skill_name, cfg, raw_dir, bench_json):
    grade_dir = os.path.join(run_dir, "grade")
    os.makedirs(grade_dir, exist_ok=True)
    scenarios_cfg = cfg.get("scenarios") or []
    scenarios_by_id = {s.get("id"): s for s in scenarios_cfg if isinstance(s, dict)}
    run_scenarios = (bench_json or {}).get("scenarios") or []
    order = [s.get("id") for s in run_scenarios if isinstance(s, dict) and s.get("id")]
    if not order:
        order = [s.get("id") for s in scenarios_cfg if isinstance(s, dict) and s.get("id")]

    for idx, sid in enumerate(order, start=1):
        scfg = scenarios_by_id.get(sid, {})
        user_input = scfg.get("userInput", "")
        checklist = scfg.get("successChecklist") or []
        sdir = find_scenario_dir(raw_dir, sid, idx)
        final_msg = ""
        if sdir:
            fm_path = os.path.join(sdir, "final-message.txt")
            if os.path.isfile(fm_path):
                with open(fm_path, "r", encoding="utf-8", errors="replace") as f:
                    final_msg = f.read().strip()
        gen_files = extract_generated_files(sdir)

        out_path = os.path.join(grade_dir, f"{config_name}__{sid}.md")
        lines = [
            f"# Grading packet: `{config_name}` / `{sid}`",
            "",
            f"- **Skill:** `{skill_name}`",
            f"- **Config:** `{config_name}`",
            f"- **Scenario:** `{sid}`",
            "",
            "## User input",
            "",
            user_input or "(empty)",
            "",
            "## Success checklist",
            "",
        ]
        if checklist:
            for i, item in enumerate(checklist, start=1):
                lines.append(f"{i}. {item}")
        else:
            lines.append("1. (none)")
        lines.extend([
            "",
            "## Final message",
            "",
            final_msg if final_msg else "(none)",
            "",
            "## Generated files",
            "",
        ])
        if gen_files:
            for rel, content in gen_files:
                lines.append(f"### `{rel}`")
                lines.append("")
                lines.append("```")
                lines.append(content)
                lines.append("```")
                lines.append("")
        else:
            lines.append("none")
            lines.append("")

        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))


def extract_static_score_grade(analyze_path):
    if not os.path.isfile(analyze_path):
        return None, None
    try:
        with open(analyze_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None, None
    score = data.get("score")
    grade = data.get("grade")
    if score is None and isinstance(data.get("summary"), dict):
        score = data["summary"].get("score")
        grade = data["summary"].get("grade")
    if score is None and isinstance(data.get("quality"), dict):
        score = data["quality"].get("score")
        grade = data["quality"].get("grade")
    if score is None and isinstance(data.get("report"), dict):
        score = data["report"].get("score")
        grade = data["report"].get("grade")
    return score, grade


def load_record_from_run(run_dir, config_name, *, resume=False):
    raw_dir = os.path.join(run_dir, "raw", config_name)
    bench_path = os.path.join(raw_dir, "benchmark-run.json")
    analyze_path = os.path.join(run_dir, "analyze", f"{config_name}.json")
    if not os.path.isfile(bench_path):
        return None
    try:
        with open(bench_path, "r", encoding="utf-8") as f:
            bj = json.load(f)
    except Exception:
        return None

    summary = bj.get("summary") or {}
    scenarios = bj.get("scenarios") or []
    completed = summary.get("completedScenarios", 0) or 0
    failed = summary.get("failedScenarios", 0) or 0
    if resume:
        cfg_path = os.path.join(CONFIGS_DIR, config_name + ".json")
        if os.path.isfile(cfg_path):
            with open(cfg_path, encoding="utf-8") as f:
                expected = json.load(f).get("scenarios") or []
            if {sc["id"] for sc in expected} != {sc.get("id") for sc in scenarios}:
                return None
        if (not scenarios
                or any(sc.get("exitCode") != 0 or sc.get("signal") is not None
                       or (sc.get("telemetry") or {}).get("finalStatus") == "failed"
                       for sc in scenarios)
                or sum(sc.get("durationMs") or 0 for sc in scenarios) > TIMEOUT_SEC * 1000):
            return None
    avg_in = summary.get("averageInputTokens") or 0
    avg_out = summary.get("averageOutputTokens") or 0
    avg_tot = summary.get("averageTotalTokens") or 0

    total_in = 0
    total_cached = 0
    total_dur_ms = 0
    for sc in scenarios:
        if not isinstance(sc, dict):
            continue
        total_dur_ms += sc.get("durationMs") or 0
        usage = sc.get("usage") or {}
        raw_usage = usage.get("raw") or {}
        total_in += raw_usage.get("input_tokens") or usage.get("inputTokens") or 0
        total_cached += raw_usage.get("cached_input_tokens") or 0

    cached_pct = (100.0 * total_cached / total_in) if total_in > 0 else 0.0
    static_score, static_grade = extract_static_score_grade(analyze_path)
    return {
        "config": config_name,
        "status": "ok" if failed == 0 and completed > 0 else ("partial" if completed > 0 else "failed"),
        "completed": completed,
        "failed": failed,
        "avgInputTokens": avg_in,
        "cachedPct": round(cached_pct, 1),
        "avgOutputTokens": avg_out,
        "avgTotalTokens": avg_tot,
        "durationMs": total_dur_ms,
        "staticScore": static_score,
        "staticGrade": static_grade,
        "totalTokens": sum(((sc.get("usage") or {}).get("totalTokens") or 0) for sc in scenarios if isinstance(sc, dict))
        or int(avg_tot * max(completed + failed, 1)),
    }


def write_results(run_dir, all_records, failures, stop_reason, wall_sec):
    sorted_recs = sorted(all_records, key=lambda r: r.get("avgTotalTokens") or 0, reverse=True)
    total_runs = len(sorted_recs)
    total_scenarios = sum((r.get("completed", 0) + r.get("failed", 0)) for r in sorted_recs)
    total_completed = sum(r.get("completed", 0) for r in sorted_recs)
    total_failed = sum(r.get("failed", 0) for r in sorted_recs)
    total_tokens = sum(r.get("totalTokens", 0) for r in sorted_recs)

    payload = {
        "runDir": run_dir,
        "updatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stopReason": stop_reason,
        "totals": {
            "configs": total_runs,
            "scenarios": total_scenarios,
            "completedScenarios": total_completed,
            "failedScenarios": total_failed,
            "totalTokens": total_tokens,
            "wallSec": round(wall_sec, 1),
        },
        "failures": failures,
        "results": sorted_recs,
    }
    with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")

    md = [
        "# Stack benchmark results",
        "",
        f"- **Run:** `{short(run_dir)}`",
        f"- **Configs:** {total_runs} | **Scenarios:** {total_completed}/{total_scenarios} completed ({total_failed} failed)",
        f"- **Total tokens:** {total_tokens:,}",
        f"- **Wall time:** {wall_sec:.1f}s",
        "",
    ]
    if stop_reason:
        md.extend([f"**STOPPED:** {stop_reason}", ""])

    md.extend([
        "| Config | Done/Fail | Avg input | Cached % | Avg output | Avg total | Duration | Static score/grade |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ])
    for r in sorted_recs:
        dur_s = (r.get("durationMs") or 0) / 1000.0
        sc = r.get("staticScore")
        gr = r.get("staticGrade")
        static_col = f"{sc} ({gr})" if sc is not None and gr else (str(sc) if sc is not None else (str(gr) if gr else "—"))
        md.append(
            f"| {r['config']} | {r.get('completed', 0)}/{r.get('failed', 0)} "
            f"| {r.get('avgInputTokens', 0):,.0f} | {r.get('cachedPct', 0):.1f}% "
            f"| {r.get('avgOutputTokens', 0):,.0f} | {r.get('avgTotalTokens', 0):,.0f} "
            f"| {dur_s:.1f}s | {static_col} |"
        )
    md.append("")
    if failures:
        md.extend(["## Failures", ""])
        for fail in failures:
            md.append(f"- `{fail['config']}`: {fail['reason']}")
        md.append("")

    with open(os.path.join(run_dir, "results.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def update_latest_symlink(run_dir):
    os.makedirs(RUNS_DIR, exist_ok=True)
    latest = os.path.join(RUNS_DIR, "latest")
    tmp = latest + ".tmp"
    try:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        os.symlink(run_dir, tmp)
        os.replace(tmp, latest)
    except OSError:
        pass


def write_stopped(run_dir, reason, resume_cmd):
    text = f"reason: {reason}\nresume: {resume_cmd}\ntime: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
    with open(os.path.join(run_dir, "STOPPED"), "w", encoding="utf-8") as f:
        f.write(text)


def main():
    parser = argparse.ArgumentParser(description="Live-benchmark local skills with plugin-eval.")
    parser.add_argument("--only", help="Comma-separated config names to run.")
    parser.add_argument("--resume", help="Existing run directory to resume into.")
    parser.add_argument("--limit", type=int, help="Maximum number of configs to run this invocation.")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan and run nothing.")
    args = parser.parse_args()

    only_set = None
    if args.only:
        only_set = {x.strip() for x in args.only.split(",") if x.strip()}

    index_map = parse_index_md()
    config_names = list_configs(only_set)

    if args.dry_run:
        unresolved = 0
        count = 0
        for name in config_names:
            if args.limit is not None and count >= args.limit:
                break
            src = resolve_skill_dir(name, index_map)
            if src:
                print(f"{name}\t{short(src)}")
            else:
                print(f"{name}\tUNRESOLVED")
                unresolved += 1
            count += 1
        print(f"Total: {count} configs ({unresolved} unresolved)")
        return

    if shutil.which("caffeinate"):
        # -w ties the assertion to this Python process, including abnormal exits.
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])

    if args.resume:
        run_dir = os.path.normpath(os.path.expanduser(args.resume))
    else:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir = os.path.join(RUNS_DIR, ts)
    os.makedirs(os.path.join(run_dir, "raw"), exist_ok=True)
    os.makedirs(os.path.join(run_dir, "analyze"), exist_ok=True)
    os.makedirs(os.path.join(run_dir, "grade"), exist_ok=True)
    os.makedirs(TARGETS_DIR, exist_ok=True)
    update_latest_symlink(run_dir)

    resume_cmd = f"tools/stack-bench.sh --resume {run_dir}"
    if args.only:
        resume_cmd += f" --only {args.only}"

    # Collect any already-completed configs in run_dir
    records_by_cfg = {}
    for entry in sorted(os.listdir(os.path.join(run_dir, "raw"))):
        rec = load_record_from_run(run_dir, entry, resume=True)
        if rec is not None:
            records_by_cfg[entry] = rec

    failures = []
    stop_reason = None
    t_start = time.time()
    executed = 0

    for name in config_names:
        if name in records_by_cfg:
            print(f"SKIP {name} (already completed in {short(run_dir)})")
            continue
        if args.limit is not None and executed >= args.limit:
            break

        # Check codex login status before first config and every 5 executed configs
        if executed % 5 == 0:
            ok, msg = check_codex_login()
            if not ok:
                stop_reason = f"codex login status check failed: {msg}"
                write_stopped(run_dir, stop_reason, resume_cmd)
                print(f"STOP: {stop_reason}", file=sys.stderr)
                break

        src = resolve_skill_dir(name, index_map)
        if not src:
            reason = "could not resolve skill source dir"
            failures.append({"config": name, "reason": reason})
            print(f"FAIL {name}: {reason}", file=sys.stderr)
            executed += 1
            continue

        cfg_path = os.path.join(CONFIGS_DIR, f"{name}.json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)

        skill_basename = os.path.basename(os.path.normpath(src))
        staged = os.path.join(TARGETS_DIR, name, skill_basename)
        os.makedirs(os.path.dirname(staged), exist_ok=True)
        print(f"RUN {name} ({short(src)} -> {short(staged)})")

        # Stage dereferenced copy so plugin-eval never writes into real skill dirs
        rsync_res = subprocess.run(
            ["rsync", "-aL", "--delete", f"{src}/", f"{staged}/"],
            capture_output=True,
            text=True,
        )
        if rsync_res.returncode != 0:
            reason = f"rsync failed: {rsync_res.stderr.strip()}"
            failures.append({"config": name, "reason": reason})
            print(f"FAIL {name}: {reason}", file=sys.stderr)
            executed += 1
            continue

        # Clear any stale .plugin-eval/runs inside staged dir
        staged_runs_dir = os.path.join(staged, ".plugin-eval", "runs")
        if os.path.isdir(staged_runs_dir):
            shutil.rmtree(staged_runs_dir, ignore_errors=True)

        env = os.environ.copy()
        env["PLUGIN_EVAL_CODEX_HOME_SOURCE"] = CODEX_HOME_SOURCE

        bench_stdout_log = os.path.join(run_dir, "raw", f"{name}.benchmark.stdout.log")
        bench_stderr_log = os.path.join(run_dir, "raw", f"{name}.benchmark.stderr.log")
        rc, timed_out = run_with_timeout(
            [PE, "benchmark", staged, "--config", cfg_path, "--format", "json"],
            env=env,
            timeout_sec=TIMEOUT_SEC,
            stdout_path=bench_stdout_log,
            stderr_path=bench_stderr_log,
        )

        raw_dest = os.path.join(run_dir, "raw", name)
        produced = False
        if os.path.isdir(staged_runs_dir):
            run_ids = sorted(
                d for d in os.listdir(staged_runs_dir)
                if os.path.isdir(os.path.join(staged_runs_dir, d))
            )
            if run_ids:
                src_run = os.path.join(staged_runs_dir, run_ids[-1])
                if os.path.exists(raw_dest):
                    shutil.rmtree(raw_dest)
                shutil.move(src_run, raw_dest)
                produced = True

        # Check logs for usage/rate limit before continuing
        limit_hit = check_logs_for_limit(raw_dest) if produced else None
        if not limit_hit and os.path.isfile(bench_stderr_log):
            with open(bench_stderr_log, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "Reading additional input from stdin" in line:
                        continue
                    s = line.strip()
                    if s.startswith("{"):
                        try:
                            ev = json.loads(s)
                            if isinstance(ev, dict) and isinstance(ev.get("type"), str) and ev["type"].startswith("item."):
                                continue
                        except ValueError:
                            pass
                    if RATE_LIMIT_RE.search(line):
                        limit_hit = f"{os.path.basename(bench_stderr_log)}: rate/usage limit detected"
                        break

        if timed_out:
            failures.append({"config": name, "reason": f"timeout after {TIMEOUT_SEC}s"})
            print(f"FAIL {name}: timeout after {TIMEOUT_SEC}s", file=sys.stderr)
        elif not produced:
            failures.append({"config": name, "reason": f"benchmark exit {rc}; no .plugin-eval/runs produced"})
            print(f"FAIL {name}: exit {rc}; no run dir produced", file=sys.stderr)

        if produced:
            # Run static analyze with observed usage if present
            usage_path = os.path.join(raw_dest, "observed-usage.jsonl")
            analyze_out = os.path.join(run_dir, "analyze", f"{name}.json")
            analyze_cmd = [PE, "analyze", staged, "--format", "json"]
            if os.path.isfile(usage_path):
                analyze_cmd.extend(["--observed-usage", usage_path])
            analyze_res = subprocess.run(analyze_cmd, env=env, capture_output=True, text=True, timeout=180)
            if analyze_res.returncode == 0 and analyze_res.stdout.strip():
                with open(analyze_out, "w", encoding="utf-8") as f:
                    f.write(analyze_res.stdout)

            # Write grading packets
            bench_path = os.path.join(raw_dest, "benchmark-run.json")
            bench_json = None
            if os.path.isfile(bench_path):
                try:
                    with open(bench_path, "r", encoding="utf-8") as f:
                        bench_json = json.load(f)
                except Exception:
                    bench_json = None
            write_grading_packets(run_dir, name, skill_basename, cfg, raw_dest, bench_json)

            rec = load_record_from_run(run_dir, name)
            if rec is not None:
                records_by_cfg[name] = rec
                print(
                    f"DONE {name}: {rec['completed']} ok / {rec['failed']} fail, "
                    f"avg {rec['avgTotalTokens']:,.0f} tok ({rec['cachedPct']:.1f}% cached)"
                )

        executed += 1
        if limit_hit:
            stop_reason = f"usage/rate limit hit on {name}: {limit_hit}"
            write_stopped(run_dir, stop_reason, resume_cmd)
            print(f"STOP: {stop_reason}", file=sys.stderr)
            break

    wall_sec = time.time() - t_start
    write_results(run_dir, list(records_by_cfg.values()), failures, stop_reason, wall_sec)
    print(f"Results written to {short(os.path.join(run_dir, 'results.md'))}")
    if stop_reason:
        sys.exit(2)


if __name__ == "__main__":
    main()
PY
