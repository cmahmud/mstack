"""Minimal stdlib tests for rank4/observe.py. Run: python3 observe_tests.py"""
import json
import subprocess
import sys
import tempfile
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OBSERVE = os.path.join(HERE, "observe.py")

RECORDS = [
    {"task_id": "t1", "model": "m1", "effort": "high", "kind": "feature",
     "complexity": "med", "accepted": True, "first_pass": True, "retries": 0,
     "seconds": 100, "clean": True, "escalation": False, "projected_pp_5h": 1.0, "actual_pp_5h": 1.2,
     "review_outcome": "verified", "concurrency": 1, "parent_task_id": "p1"},
    # duplicate of t1 -> deduped
    {"task_id": "t1", "model": "m1", "effort": "high", "kind": "feature",
     "complexity": "med", "accepted": True, "first_pass": True, "retries": 0,
     "seconds": 100},
    # failed task, counted, pp null
    {"task_id": "t2", "model": "m1", "effort": "high", "kind": "bug",
     "complexity": "med", "accepted": False, "first_pass": False, "retries": 2,
     "seconds": 300, "failure_category": "tests", "parent_task_id": "p1"},
    # not completed -> skipped
    {"task_id": "t3", "model": "m1", "kind": "feature", "accepted": None,
     "failure_category": None},
    # second failed bug -> repeated failure flagged
    {"task_id": "t5", "model": "m2", "effort": "low", "kind": "bug",
     "complexity": "low", "accepted": False, "first_pass": False, "retries": 1,
     "seconds": 40, "failure_category": "build", "parent_task_id": "p2"},
    # shadow reviewer -> pp null even though accepted
    {"task_id": "t4", "model": "m2", "effort": "low", "kind": "feature",
     "complexity": "low", "accepted": True, "first_pass": True, "retries": 0,
     "seconds": 50, "actual_pp_5h": 9.9, "shadow": True,
     "review_outcome": "verified", "parent_task_id": "p2"},
]


def run(lines):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
        f.write("\n".join(lines) + "\n")
        path = f.name
    try:
        out = subprocess.run([sys.executable, OBSERVE, "--json", path],
                            capture_output=True, text=True, check=True)
        return json.loads(out.stdout)
    finally:
        os.unlink(path)


def test_rows():
    data = run([json.dumps(RECORDS[1]), "R4 " + json.dumps(RECORDS[0]),
                json.dumps(RECORDS[2]), json.dumps(RECORDS[3]),
                json.dumps(RECORDS[4]), json.dumps(RECORDS[5])])
    rows = data["rows"]
    ids = [r["task_id"] for r in rows]
    assert ids == ["t1", "t2", "t5", "t4"], ids
    t1 = rows[0]
    assert t1["actual_pp_5h"] == 1.2
    t2 = rows[1]
    assert t2["failure_category"] == "tests" and t2["actual_pp_5h"] is None
    t4 = rows[3]
    assert t4["actual_pp_5h"] is None  # shadow -> pp excluded
    return data


def test_summary(data):
    s = data["summary"]
    assert s["tasks"] == 3
    assert s["distinct_parent_tasks"] == 2
    assert s["accepted"] == 1
    assert s["first_pass_rate"] == 0.333
    assert s["recurrences"] == []
    assert len(s["groups"]) == 3
    assert s["totals_per_accepted_including_failed"]["seconds"] == 440.0
    assert "reasoning_tokens" in s["missing_fields"]


def test_schema():
    out = subprocess.run([sys.executable, OBSERVE, "--schema"],
                         capture_output=True, text=True, check=True)
    ex = json.loads(out.stdout)
    assert ex["task_id"] and ex["accepted"] is True and ex["actual_pp_7d"] is not None


if __name__ == "__main__":
    failed = dict(RECORDS[2], seconds=30, retries=0)
    success = dict(failed, accepted=True, seconds=75, retries=1)
    result = run([json.dumps(r) for r in [failed, success, success]])
    assert result["summary"]["accepted"] == 1
    assert result["summary"]["first_pass_rate"] == 0
    assert result["summary"]["totals_per_accepted_including_failed"] == {"seconds":75,"retries":1}
    data = test_rows()
    test_summary(data)
    test_schema()
    print("all tests passed")
