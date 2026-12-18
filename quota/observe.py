#!/usr/bin/env python3
"""Rank4 observer: summarize completed worker tasks from stdin JSON lines.

Reads newline-delimited records: either bare JSON objects or transcript-style
lines beginning with 'R4 ' followed by JSON. Emits one row per completed
worker task (including retries) and an aggregate summary. Stdlib only,
no persistent writes, no model calls.

Usage:
  cat events.jsonl | python3 observe.py
  python3 observe.py --json events.jsonl        # emit rows+summary as JSON
  python3 observe.py --schema                   # print schema example
"""
import argparse
import json
import sys

# Fields reported per task row. Keys are accepted input aliases.
ROW_FIELDS = {
    "clean": ["clean"], "shadow_reviewer": ["shadow_reviewer"],
    "task_id": ["task_id", "taskId"],
    "model": ["model"],
    "effort": ["effort"],
    "kind": ["kind"],
    "complexity": ["complexity"],
    "accepted": ["accepted"],
    "first_pass": ["first_pass", "firstPass"],
    "retries": ["retries"],
    "seconds": ["seconds"],
    "reasoning_tokens": ["reasoning_tokens", "reasoningTokens"],
    "projected_pp_5h": ["projected_pp_5h", "projectedPp5h"],
    "actual_pp_5h": ["actual_pp_5h", "actualPp5h"],
    "projected_pp_7d": ["projected_pp_7d", "projectedPp7d"],
    "actual_pp_7d": ["actual_pp_7d", "actualPp7d"],
    "failure_category": ["failure_category", "failureCategory"],
    "escalation": ["escalation"],
    "review_outcome": ["review_outcome", "reviewOutcome"],
    "reviewer": ["reviewer"],
    "shadow": ["shadow"],
    "delay": ["delay"],
    "concurrency": ["concurrency"],
    "parent_task_id": ["parent_task_id", "parentTaskId"],
}

REQUIRED = ("task_id", "model", "kind", "accepted", "first_pass", "retries", "seconds")


def _pick(rec):
    row = {}
    for field, aliases in ROW_FIELDS.items():
        val = None
        for a in aliases:
            if rec.get(a) is not None:
                val = rec[a]
                break
        row[field] = val
    return row


def _valid(row):
    if row["task_id"] is None:
        return False
    # A task is "completed" only if accepted or failed with a terminal outcome.
    if type(row["accepted"]) is not bool or type(row["first_pass"]) is not bool:
        return False
    return all(row[k] is not None for k in ("model", "kind", "first_pass", "retries", "seconds"))


def parse_line(line):
    line = line.strip()
    if not line:
        return None
    if line.startswith("R4 "):
        line = line[3:]
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        return None
    return rec if isinstance(rec, dict) else None


def _clean_pp(row):
    """pp counts only when clean: verified, single-worker, no overlap/reset."""
    if not (row["clean"] is True and row["concurrency"] == 1
            and not row["shadow"] and row["escalation"] is False):
        row["actual_pp_5h"] = row["actual_pp_7d"] = None
    return row


def observe(records):
    latest = {}
    for rec in records:
        row = _pick(rec)
        if not _valid(row):
            continue
        latest[row["task_id"]] = _clean_pp(row)
    return list(latest.values())


def summarize(rows):
    rows = [r for r in rows if not r["shadow"]]
    n = len(rows)
    accepted = [r for r in rows if r["accepted"] is True]
    parents = {r["parent_task_id"] or r["task_id"] for r in rows}
    from collections import Counter, defaultdict
    failures = defaultdict(set)
    groups = defaultdict(list)
    for r in rows:
        if r["failure_category"]:
            failures[(r["kind"], r["failure_category"])].add(r["parent_task_id"] or r["task_id"])
        groups[(r["model"], r["effort"], r["kind"], r["complexity"])].append(r)

    def metrics(batch):
        wins = sum(r["accepted"] for r in batch)
        out = {"n": len(batch), "accepted": wins,
               "first_pass_rate": sum(r["accepted"] and r["first_pass"] for r in batch)/len(batch)}
        for key in ("seconds", "retries", "reasoning_tokens", "delay", "actual_pp_5h", "actual_pp_7d"):
            vals = [r[key] for r in batch if r[key] is not None]
            out[key+"_samples"] = len(vals)
            out[key+"_per_accepted"] = sum(vals)/wins if wins and len(vals)==len(batch) else None
        for w in ("5h", "7d"):
            pairs = [(r["actual_pp_"+w], r["projected_pp_"+w]) for r in batch]
            errors = [abs(a-b) for a,b in pairs if a is not None and b is not None]
            out[w+"_paired"] = len(errors)
            out[w+"_mean_absolute_error_pp"] = sum(errors)/len(errors) if errors else None
        return out

    def avg(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 2) if vals else None
    return {
        "tasks": n,
        "distinct_parent_tasks": len(parents),
        "accepted": len(accepted),
        "first_pass_rate": round(
            sum(1 for r in rows if r["accepted"] and r["first_pass"]) / n, 3
        ) if n else None,
        "avg_seconds_accepted": avg([r["seconds"] for r in accepted]),
        "recurrences": [{"kind": k, "category": c, "parents": len(ids)}
                        for (k,c),ids in failures.items() if len(ids) >= 2],
        "review_outcomes": dict(Counter(r["review_outcome"] for r in rows if r["review_outcome"])),
        "shadow_comparisons": [{"actual": r["reviewer"], "shadow": r["shadow_reviewer"]}
                             for r in rows if r["reviewer"] and r["shadow_reviewer"]],
        "escalations": sum(r["escalation"] is True for r in rows),
        "groups": [
            {"model": k[0], "effort": k[1], "kind": k[2], "complexity": k[3], **metrics(v)}
            for k, v in sorted(groups.items(), key=lambda kv: repr(kv[0]))
        ],
        "totals_per_accepted_including_failed": {
            "seconds": round(sum(r["seconds"] or 0 for r in rows) / len(accepted), 2) if accepted else None,
            "retries": round(sum(r["retries"] or 0 for r in rows) / len(accepted), 2) if accepted else None,
        },
        "missing_fields": sorted(
            f for f in ROW_FIELDS
            if any(r[f] is None for r in rows)
        ),
        "thresholds_informational": {
            "clean_tasks": sum(
                1 for r in rows if r["actual_pp_5h"] is not None
            ),
            "comparable_groups": len(groups),
            "tasks": n,
            "note": "10 clean / 20 comparable / 25 tasks are advisory only",
        },
    }


SCHEMA_EXAMPLE = {
    "task_id": "r4-opaque-0001", "clean": True, "shadow_reviewer": "alternative",
    "model": "model-x",
    "effort": "high",
    "kind": "feature",
    "complexity": "medium",
    "accepted": True,
    "first_pass": False,
    "retries": 1,
    "seconds": 840,
    "reasoning_tokens": 1200,
    "projected_pp_5h": 1.5,
    "actual_pp_5h": 1.6,
    "projected_pp_7d": 1.4,
    "actual_pp_7d": 1.5,
    "failure_category": None,
    "escalation": False,
    "review_outcome": "verified",
    "reviewer": "actual",
    "shadow": False,
    "delay": 12,
    "concurrency": 1,
    "parent_task_id": "parent-007",
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("infile", nargs="?", help="JSONL file; default stdin")
    ap.add_argument("--json", action="store_true", help="emit JSON only")
    ap.add_argument("--schema", action="store_true", help="print schema example")
    args = ap.parse_args()

    if args.schema:
        print(json.dumps(SCHEMA_EXAMPLE, indent=2))
        return

    stream = open(args.infile) if args.infile else sys.stdin
    try:
        records = [r for r in map(parse_line, stream) if r is not None]
    finally:
        if stream is not sys.stdin:
            stream.close()

    rows = observe(records)
    summary = summarize(rows)
    if args.json:
        print(json.dumps({"rows": rows, "summary": summary}, indent=2))
        return
    for r in rows:
        print("R4 " + json.dumps(r, separators=(",", ":")))
    print("R4 SUMMARY " + json.dumps(summary, separators=(",", ":")))


if __name__ == "__main__":
    main()
