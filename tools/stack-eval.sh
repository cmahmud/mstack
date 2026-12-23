#!/bin/bash
# Audit the quality and static token cost of every installed skill and plugin.
# Runs only `plugin-eval analyze` and `plugin-eval compare` (no paid benchmarks).
set -euo pipefail
pe=${PLUGIN_EVAL_BIN:-}
if [[ -z "$pe" ]]; then pe=$(command -v plugin-eval || true); fi
if [[ -z "$pe" && -x "$HOME/.local/bin/plugin-eval" ]]; then pe="$HOME/.local/bin/plugin-eval"; fi
if [[ -z "$pe" || ! -x "$pe" ]]; then
  echo "stack-eval: plugin-eval not found (run tools/install-openai-skills.sh)" >&2
  exit 1
fi
export PLUGIN_EVAL_BIN="$pe"
export STACK_EVAL_OUT="${OUT:-$HOME/.local/share/mstack/stack-eval}"
exec python3 - <<'PY'
import concurrent.futures
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
OUT = os.path.normpath(os.path.expanduser(os.environ["STACK_EVAL_OUT"]))
PE = os.environ["PLUGIN_EVAL_BIN"]

SKILL_ROOTS = ["~/.claude/skills", "~/.agents/skills", "~/.codex/skills"]
PLUGIN_CACHE_ROOTS = ["~/.claude/plugins/cache"]
RULE_FILES = [
    "~/.claude/CLAUDE.md",
    "~/.codex/AGENTS.md",
    "~/.gemini/GEMINI.md",
    "~/.config/t3-pstack/AGENTS.global.md",
]


def expand(p):
    return os.path.normpath(os.path.expanduser(p))


def short(p):
    return "~" + p[len(HOME):] if p == HOME or p.startswith(HOME + os.sep) else p


def run(cmd, timeout=180):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def walk_guarded(root, prune):
    """Yield (dirpath, filenames); follows symlinks once per real directory."""
    seen_real = set()
    for dp, dns, fns in os.walk(root, topdown=True, followlinks=True):
        real = os.path.realpath(dp)
        if real in seen_real:
            dns[:] = []
            continue
        seen_real.add(real)
        rel = os.path.relpath(dp, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        keep = []
        for d in sorted(dns):
            if prune(dp, d, depth, root):
                continue
            keep.append(d)
        dns[:] = keep
        yield dp, fns, dns


def discover_skills():
    targets = []
    seen_real = set()
    for root_spec in SKILL_ROOTS:
        root = expand(root_spec)
        if not os.path.isdir(root):
            continue

        def prune(dp, d, depth, root=root):
            if d.startswith("."):
                # Keep Codex's built-in .system skills at the top of the root.
                return not (depth == 0 and d == ".system")
            return False

        for dp, fns, dns in walk_guarded(root, prune):
            if "SKILL.md" in fns:
                real = os.path.realpath(dp)
                dns[:] = []
                if real in seen_real:
                    continue
                seen_real.add(real)
                targets.append({
                    "kind": "skill",
                    "name": os.path.basename(dp),
                    "path": dp,
                    "source": short(root),
                })
    return targets


def discover_plugins():
    candidates = []
    seen_real = set()
    for root_spec in PLUGIN_CACHE_ROOTS:
        root = expand(root_spec)
        if not os.path.isdir(root):
            continue
        # Only immediate cache/<marketplace>/ subtrees.
        for market in sorted(os.listdir(root)):
            mpath = os.path.join(root, market)
            if market.startswith(".") or not os.path.isdir(mpath):
                continue
            for dp, fns, dns in walk_guarded(mpath, lambda dp, d, depth, r: d.startswith(".")):
                manifest = None
                for dirname in (".codex-plugin", ".claude-plugin"):
                    p = os.path.join(dp, dirname, "plugin.json")
                    if os.path.isfile(p):
                        manifest = p
                        break
                if not manifest:
                    continue
                real = os.path.realpath(dp)
                if real in seen_real:
                    dns[:] = []
                    continue
                seen_real.add(real)
                dns[:] = []
                data = {}
                try:
                    with open(manifest, encoding="utf-8") as f:
                        data = json.load(f)
                except Exception:
                    pass
                name = data.get("name") or os.path.basename(os.path.dirname(dp)) or os.path.basename(dp)
                candidates.append({
                    "kind": "plugin",
                    "name": name,
                    "version": str(data.get("version") or os.path.basename(dp)),
                    "path": dp,
                    "source": short(mpath),
                    "sort_key": (data.get("version") or os.path.basename(dp), os.path.getmtime(manifest)),
                })
    # Deduplicate multiple cached versions of the same plugin: keep the newest.
    chosen = {}
    skipped = []
    for c in candidates:
        key = c["name"]
        if key not in chosen or c["sort_key"] > chosen[key]["sort_key"]:
            if key in chosen:
                skipped.append(chosen[key])
            chosen[key] = c
        else:
            skipped.append(c)
    out = []
    for c in chosen.values():
        c = dict(c)
        c.pop("sort_key", None)
        out.append(c)
    skipped.sort(key=lambda c: (c["name"], c["path"]))
    return out, skipped


def slug_for(t):
    h = hashlib.sha1(os.path.realpath(t["path"]).encode()).hexdigest()[:8]
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", t["name"]).strip("-") or "target"
    return f"{t['kind']}--{safe}--{h}"


def token_val(b, key):
    v = b.get(key)
    if isinstance(v, dict):
        v = v.get("value")
    try:
        return int(v or 0)
    except Exception:
        return 0


def analyze(t):
    cmd = [PE, "analyze", t["path"], "--format", "json"]
    try:
        res = run(cmd)
        if res.returncode != 0:
            raise RuntimeError((res.stderr or res.stdout or f"exit {res.returncode}").strip()[:500])
        data = json.loads(res.stdout)
        s = data.get("summary") or {}
        b = data.get("budgets") or {}
        cc = s.get("checkCounts") or {}
        trigger = token_val(b, "trigger_cost_tokens")
        invoke = token_val(b, "invoke_cost_tokens")
        deferred = token_val(b, "deferred_cost_tokens")
        total = token_val(b, "total_tokens") or (trigger + invoke + deferred)
        return {
            "ok": True,
            "raw": data,
            "record": {
                "file": f"targets/{t['slug']}.json",
                "trigger_tokens": trigger,
                "invoke_tokens": invoke,
                "deferred_tokens": deferred,
                "total_tokens": total,
                "active_tokens": trigger + invoke,
            },
        }
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def compare(prev_json, cur_json):
    res = run([PE, "compare", prev_json, cur_json, "--format", "json"])
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout or f"exit {res.returncode}").strip()[:300])
    return json.loads(res.stdout)


def main():
    started = time.time()
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(started))
    dest = os.path.join(OUT, ts)
    n = 1
    while os.path.exists(dest):
        dest = os.path.join(OUT, f"{ts}-{n}")
        n += 1
    latest = os.path.join(OUT, "latest")
    prev_dir = os.path.realpath(latest) if os.path.islink(latest) and os.path.isdir(os.path.realpath(latest)) else None

    os.makedirs(os.path.join(dest, "targets"), exist_ok=True)
    os.makedirs(os.path.join(dest, "compares"), exist_ok=True)

    target_count = 0
    skills = discover_skills()
    plugins, skipped_plugins = discover_plugins()
    targets = skills + plugins
    for t in targets:
        t["slug"] = slug_for(t)

    results = []
    errors = []
    prev_targets_dir = os.path.join(prev_dir, "targets") if prev_dir else None

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futures = {ex.submit(analyze, t): t for t in targets}
        for fut in concurrent.futures.as_completed(futures):
            t = futures[fut]
            r = fut.result()
            if not r["ok"]:
                errors.append({"kind": t["kind"], "name": t["name"], "path": t["path"], "error": r["error"]})
                continue
            raw = r["raw"]
            rec = r["record"]
            with open(os.path.join(dest, rec["file"]), "w", encoding="utf-8") as f:
                json.dump(raw, f, indent=2)
            s = raw.get("summary") or {}
            cc = s.get("checkCounts") or {}
            results.append({
                "kind": t["kind"],
                "name": t["name"],
                "path": t["path"],
                "source": t["source"],
                "slug": t["slug"],
                "score": s.get("score"),
                "grade": s.get("grade"),
                "risk": s.get("riskLevel"),
                "fail": int(cc.get("fail") or 0),
                "warn": int(cc.get("warn") or 0),
                "pass": int(cc.get("pass") or 0),
                "fixFirst": s.get("fixFirst") or [],
                **{k: rec[k] for k in ("file", "trigger_tokens", "invoke_tokens", "deferred_tokens", "total_tokens", "active_tokens")},
                "previousFile": (f"../{os.path.basename(prev_dir)}/{rec['file']}" if prev_dir else None),
            })

    results.sort(key=lambda r: (r["score"] if r["score"] is not None else 999, r["name"].lower()))

    # Changes since the previous run.
    changes = []
    if prev_dir:
        for r in results:
            prev_slug_file = os.path.join(prev_targets_dir, f"{r['slug']}.json")
            cur_file = os.path.join(dest, r["file"])
            if not os.path.isfile(prev_slug_file):
                changes.append({"name": r["name"], "kind": r["kind"], "path": r["path"], "status": "new"})
                continue
            try:
                cmp = compare(prev_slug_file, cur_file)
                with open(os.path.join(dest, "compares", f"{r['slug']}.json"), "w", encoding="utf-8") as f:
                    json.dump(cmp, f, indent=2)
                changes.append({
                    "name": r["name"],
                    "kind": r["kind"],
                    "path": r["path"],
                    "status": "compared",
                    "compareFile": f"compares/{r['slug']}.json",
                    "scoreDelta": cmp.get("scoreDelta"),
                    "gradeBefore": cmp.get("gradeBefore"),
                    "gradeAfter": cmp.get("gradeAfter"),
                    "budgetDelta": cmp.get("budgetDelta"),
                    "resolvedFailures": cmp.get("resolvedFailures") or [],
                    "newFailures": cmp.get("newFailures") or [],
                })
            except Exception as e:
                errors.append({"kind": r["kind"], "name": r["name"], "path": r["path"], "error": f"compare: {e}"})

    # Always-loaded rule files.
    rules = []
    unique_real = {}
    for spec in RULE_FILES:
        p = expand(spec)
        entry = {"file": spec, "path": p}
        if not os.path.isfile(p):
            entry.update({"missing": True, "bytes": 0, "chars": 0, "tokens": 0})
        else:
            try:
                with open(p, "rb") as f:
                    raw_bytes = f.read()
                text = raw_bytes.decode("utf-8", errors="replace")
                entry.update({
                    "bytes": len(raw_bytes),
                    "chars": len(text),
                    "tokens": round(len(text) / 4),
                    "resolved": os.path.realpath(p),
                })
                if entry["resolved"] != p:
                    entry["symlink"] = True
                rp = entry["resolved"]
                if rp not in unique_real:
                    unique_real[rp] = {"bytes": len(raw_bytes), "tokens": round(len(text) / 4)}
            except Exception as e:
                entry.update({"error": str(e), "bytes": 0, "chars": 0, "tokens": 0})
                errors.append({"kind": "rule", "name": spec, "path": p, "error": str(e)})
        rules.append(entry)
    rules_total = {
        "bytes": sum(r["bytes"] for r in rules),
        "tokens": sum(r["tokens"] for r in rules),
    }
    rules_unique_total = {
        "files": len(unique_real),
        "bytes": sum(v["bytes"] for v in unique_real.values()),
        "tokens": sum(v["tokens"] for v in unique_real.values()),
    }

    summary = {
        "schemaVersion": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "durationSeconds": round(time.time() - started, 1),
        "tool": {"name": "plugin-eval", "bin": PE, "method": "estimated-static"},
        "runDir": dest,
        "tokenEstimate": "chars/4 of the file text",
        "counts": {
            "targets": len(results),
            "skills": sum(1 for r in results if r["kind"] == "skill"),
            "plugins": sum(1 for r in results if r["kind"] == "plugin"),
            "errors": len(errors),
            "skippedDuplicatePlugins": len(skipped_plugins),
        },
        "targets": results,
        "alwaysLoaded": {"files": rules, "total": rules_total, "uniqueTotal": rules_unique_total},
        "skippedDuplicatePlugins": [{"name": p["name"], "version": p.get("version"), "path": p["path"]} for p in skipped_plugins],
        "previousRun": prev_dir,
        "changes": changes,
        "errors": errors,
    }
    with open(os.path.join(dest, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Markdown report.
    L = []
    L.append(f"# Stack evaluation — {summary['generatedAt']}")
    L.append("")
    L.append(f"- Targets analyzed: **{len(results)}** ({summary['counts']['skills']} skills, {summary['counts']['plugins']} plugins)")
    L.append(f"- Errors: **{len(errors)}**")
    L.append(f"- Scores and token budgets come from `plugin-eval analyze` (static estimates). Active tokens = trigger + invoke; deferred supporting files are excluded from that column.")
    L.append(f"- Always-loaded rule tokens are estimated as characters / 4.")
    if prev_dir:
        L.append(f"- Previous run: `{short(prev_dir)}`")
    L.append("")
    L.append("## Targets (sorted by score, lowest first)")
    L.append("")
    L.append("| Name | Kind | Source dir | Score | Grade | Fail | Warn | Active tokens |")
    L.append("|---|---|---|---:|---|---:|---:|---:|")
    for r in results:
        L.append(f"| {r['name']} | {r['kind']} | `{r['source']}` | {r['score']} | {r['grade']} | {r['fail']} | {r['warn']} | {r['active_tokens']} |")
    L.append("")
    by_weight = sorted(results, key=lambda r: (-r["active_tokens"], r["name"].lower()))
    L.append("## Heaviest token cost (top 10)")
    L.append("")
    L.append("| # | Name | Kind | Active (trigger+invoke) | Trigger | Invoke | Deferred | Total |")
    L.append("|---:|---|---|---:|---:|---:|---:|---:|")
    for i, r in enumerate(by_weight[:10], 1):
        L.append(f"| {i} | {r['name']} | {r['kind']} | {r['active_tokens']} | {r['trigger_tokens']} | {r['invoke_tokens']} | {r['deferred_tokens']} | {r['total_tokens']} |")
    L.append("")
    L.append("## Always-loaded rule files")
    L.append("")
    L.append("| File | Bytes | Est. tokens (chars/4) | Notes |")
    L.append("|---|---:|---:|---|")
    for r in rules:
        if r.get("missing"):
            note = "missing"
        elif r.get("symlink"):
            note = f"symlink -> `{short(r['resolved'])}`"
        else:
            note = ""
        L.append(f"| `{r['file']}` | {r['bytes']} | {r['tokens']} | {note} |")
    L.append(f"| **Total (all {len(rules)} paths)** | **{rules_total['bytes']}** | **{rules_total['tokens']}** | |")
    if rules_unique_total["files"] != len(rules):
        L.append(f"| **Unique files ({rules_unique_total['files']})** | **{rules_unique_total['bytes']}** | **{rules_unique_total['tokens']}** | duplicates counted once |")
    L.append("")
    L.append("## Top fix-first items")
    L.append("")
    agg = {}
    for r in results:
        for item in r.get("fixFirst") or []:
            key = (item.get("id") or "", item.get("message") or "")
            a = agg.setdefault(key, {
                "message": item.get("message") or item.get("id") or "issue",
                "severity": item.get("severity"),
                "category": item.get("category"),
                "count": 0,
                "penalty": 0,
                "remediation": (item.get("remediation") or [""])[0],
                "targets": [],
            })
            a["count"] += 1
            try:
                a["penalty"] += float(item.get("penalty") or 0)
            except Exception:
                pass
            if len(a["targets"]) < 5:
                a["targets"].append(r["name"])
    top = sorted(agg.values(), key=lambda a: (-a["count"], -a["penalty"], a["message"]))[:10]
    if not top:
        L.append("No fix-first findings.")
    else:
        L.append("| # | Issue | Targets | Total penalty | Fix | Example targets |")
        L.append("|---:|---|---:|---:|---|---|")
        for i, a in enumerate(top, 1):
            msg = a["message"].replace("|", "\\|")
            fix = a["remediation"].replace("|", "\\|")
            ex = ", ".join(a["targets"])
            L.append(f"| {i} | {msg} | {a['count']} | {a['penalty']:g} | {fix} | {ex} |")
    L.append("")

    L.append("## Changes since last run")
    L.append("")
    if not prev_dir:
        L.append("No previous run found; this is the baseline.")
    else:
        compared = [c for c in changes if c.get("status") == "compared"]
        new = [c for c in changes if c.get("status") == "new"]
        L.append(f"Compared {len(compared)} targets against `{short(prev_dir)}` ({len(new)} new, {len(errors)} errors).")
        L.append("")
        changed = [
            c for c in compared
            if (c.get("scoreDelta") or 0) != 0
            or c.get("gradeBefore") != c.get("gradeAfter")
            or c.get("resolvedFailures")
            or c.get("newFailures")
            or any((v or 0) != 0 for v in (c.get("budgetDelta") or {}).values())
        ]
        if new:
            L.append("New since last run: " + ", ".join(f"{c['name']} ({c['kind']})" for c in new))
            L.append("")
        if not changed:
            L.append("No score, grade, budget or failure changes in compared targets.")
        else:
            L.append("| Name | Kind | Score Δ | Grade | Budget Δ (trigger / invoke / deferred) | New failures | Resolved failures |")
            L.append("|---|---|---:|---|---|---|---|")
            for c in sorted(changed, key=lambda c: (c.get("scoreDelta") or 0, c["name"].lower())):
                bd = c.get("budgetDelta") or {}
                bds = f"{bd.get('trigger_cost_tokens', 0):+d} / {bd.get('invoke_cost_tokens', 0):+d} / {bd.get('deferred_cost_tokens', 0):+d}"
                nf = ", ".join(c.get("newFailures") or []) or "—"
                rf = ", ".join(c.get("resolvedFailures") or []) or "—"
                sd = c.get("scoreDelta") or 0
                L.append(f"| {c['name']} | {c['kind']} | {sd:+d} | {c.get('gradeBefore')} → {c.get('gradeAfter')} | {bds} | {nf} | {rf} |")
    L.append("")

    if skipped_plugins:
        L.append("## Skipped duplicate plugin versions")
        L.append("")
        for p in skipped_plugins:
            L.append(f"- {p['name']} {p.get('version') or ''} — `{short(p['path'])}`")
        L.append("")

    L.append("## Errors")
    L.append("")
    if not errors:
        L.append("None.")
    else:
        for e in errors:
            L.append(f"- {e['kind']} `{e['name']}` ({short(e['path'])}): {e['error']}")
    L.append("")

    with open(os.path.join(dest, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")

    # Atomically point `latest` at this run.
    tmp_link = os.path.join(OUT, f".latest-{os.getpid()}")
    if os.path.islink(tmp_link) or os.path.exists(tmp_link):
        os.remove(tmp_link)
    os.symlink(os.path.basename(dest), tmp_link)
    os.replace(tmp_link, latest)

    print(f"stack-eval: {len(results)} targets, {len(errors)} errors — {os.path.join(dest, 'summary.md')}")


main()
PY
