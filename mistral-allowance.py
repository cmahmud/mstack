"""Serve Mistral allowance snapshots to local dashboards.

observed_at_utc in the usage report is the time of the last scan that found changed logs.
"""
import asyncio
import csv
import json
import math
import os
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STATE = Path.home() / ".local/state/mstack"
LEDGER = STATE / "mistral-credits.jsonl"
SNAPSHOT = STATE / "mistral-dashboard-allowance.json"
USAGE_REPORT = STATE / "mistral-vibe-all-time.csv"
USAGE_LOGS = Path.home() / ".vibe/logs/session"
TOKSCALE = Path(
    "/Applications/Token Monitor.app/Contents/Resources/app.asar.unpacked"
    "/node_modules/@tokscale/cli-darwin-arm64/bin/tokscale"
)
REFRESH_SECONDS = 300
FREE_OPENROUTER_MODELS = {
    "ofm-openrouter-free",
    "ofm-cohere-north-mini-code-free",
    "ofm-nvidia-nemotron-3-5-lightning-free",
}


def parse_time(value):
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ValueError("Expected a timezone")
    return result


def allowance(row):
    total = float(row["vibe_budget_usd"])
    used = float(row["vibe_used_usd"])
    percent = float(row["vibe_pct"])
    if not all(math.isfinite(value) for value in (total, used, percent)):
        raise ValueError("Invalid allowance amounts")
    if total <= 0 or used < 0 or percent < 0:
        raise ValueError("Invalid allowance amounts")
    observed = parse_time(row["at"])
    reset = row.get("reset_at")
    if reset:
        parse_time(reset)
    return {
        "observedAt": observed.isoformat(),
        "resetsAt": reset or None,
        "total": total,
        "used": used,
        "remaining": round(max(0, total - used), 4),
        "usedPercent": percent,
        "vibePayg": row.get("vibe_payg"),
        "apiPayg": row.get("payg"),
    }


def latest_allowance():
    candidates = []
    for path in (SNAPSHOT, LEDGER):
        try:
            lines = path.read_text().splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            try:
                candidates.append(allowance(json.loads(line)))
                break
            except (ValueError, TypeError, KeyError, AttributeError):
                continue
    if not candidates:
        raise ValueError("No billing sample available")
    return max(candidates, key=lambda sample: parse_time(sample["observedAt"]))


async def billing_sample():
    from vibe.core.platform_auth._http import MistralPlatformHTTPClient
    from vibe.core.platform_auth._mistral import default_platform_credentials

    credentials = default_platform_credentials("MISTRAL_API_KEY")
    async with MistralPlatformHTTPClient(
        base_url="https://api.mistral.ai/v1", credentials=credentials, timeout=10
    ) as client:
        subscription = (await client.get("billing/subscription")).json()
        budgets = (await client.get("billing/budget")).json()
    budget = budgets["vibe_budget"]
    percent = float(budget["usage_percentage"])
    total = float(budget["initial_budget"])
    api = budgets.get("api_budget") or {}
    api_fields = {}
    if "usage_percentage" in api and "initial_budget" in api:
        api_total = float(api["initial_budget"])
        api_fields = {"api_pct": float(api["usage_percentage"]), "api_budget_usd": api_total,
                      "api_used_usd": round(api_total * float(api["usage_percentage"]) / 100, 6),
                      "api_reset_at": api.get("reset_at")}
    return {**api_fields,
        "at": datetime.now(timezone.utc).isoformat(),
        "vibe_pct": percent,
        "vibe_budget_usd": total,
        "vibe_used_usd": round(total * percent / 100, 4),
        "reset_at": budget.get("reset_at"),
        "vibe_payg": subscription.get("vibe_payg_enabled"),
        "payg": subscription.get("payg_enabled"),
    }


def refresh_billing():
    row = asyncio.run(billing_sample())
    allowance(row)
    temporary = SNAPSHOT.with_suffix(".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w") as output:
        json.dump(row, output)
        output.write("\n")
    temporary.replace(SNAPSHOT)


def refresh_usage():
    result = subprocess.run(
        [str(TOKSCALE), "models", "--light", "--client", "vibe",
         "--group-by", "client,provider,model", "--offline", "--json",
         "--no-spinner", "--no-write-cache"],
        check=True, capture_output=True, timeout=30,
    )
    report = json.loads(result.stdout)
    observed = datetime.now(timezone.utc).isoformat()
    temporary = USAGE_REPORT.with_suffix(".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", newline="") as output:
        writer = csv.writer(output)
        writer.writerow([
            "observed_at_utc", "scope", "provider", "model", "uncached_input_tokens",
            "cached_input_tokens", "cache_write_tokens", "output_including_reasoning_tokens",
            "estimated_api_cost_usd",
        ])
        for entry in report["entries"]:
            model = entry["model"]
            free = model in FREE_OPENROUTER_MODELS
            writer.writerow([
                observed, "retained logs", "openrouter" if free else entry["provider"], model,
                entry["input"], entry["cacheRead"], entry["cacheWrite"],
                entry["output"] + entry["reasoning"],
                round(entry["cost"], 6) if entry["cost"] or free else "",
            ])
        if undated := report.get("undatedTokens"):
            writer.writerow([
                observed, "undated subset already included above", "", "",
                undated["input"], undated["cacheRead"], undated["cacheWrite"],
                undated["output"] + undated["reasoning"], "",
            ])
    temporary.replace(USAGE_REPORT)


def usage_fingerprint():
    """Changes whenever a Vibe log or the scanner itself does. Reads metadata only."""
    count = 0
    size = 0
    newest = 0
    for root, _dirs, files in os.walk(USAGE_LOGS):
        for name in files:
            try:
                info = os.stat(os.path.join(root, name))
            except OSError:
                continue
            count += 1
            size += info.st_size
            newest = max(newest, info.st_mtime_ns)
    return (count, size, newest, TOKSCALE.stat().st_mtime_ns)


def refresh(stop):
    failed = set()
    last_usage_fingerprint = None
    STATE.mkdir(parents=True, exist_ok=True)
    while not stop.is_set():
        for label, collect in (("allowance", refresh_billing), ("usage report", refresh_usage)):
            fingerprint = None
            if label == "usage report":
                try:
                    fingerprint = usage_fingerprint()
                except Exception:
                    pass  # cannot tell whether logs changed: scan
                if (fingerprint is not None and fingerprint == last_usage_fingerprint
                        and USAGE_REPORT.exists()):
                    continue
            try:
                collect()
                if label == "usage report":
                    last_usage_fingerprint = fingerprint
                if label in failed:
                    print(f"Mistral {label} refresh recovered", flush=True)
                failed.discard(label)
            except Exception as error:
                if label not in failed:
                    print(f"Mistral {label} refresh unavailable ({type(error).__name__})", flush=True)
                    failed.add(label)
        stop.wait(REFRESH_SECONDS)


def payg_status(value):
    return {True: "on", False: "off"}.get(value, "unknown")


def quota_response(sample):
    payg = f"Vibe PAYG {payg_status(sample['vibePayg'])} · API PAYG {payg_status(sample['apiPayg'])}"
    status = " · stale sample" if sample["stale"] else ""
    window = {
        "id": "included-vibe",
        "kind": "monthly",
        "label": (
            f"${sample['used']:,.4f} used / ${sample['remaining']:,.4f} left · "
            f"{payg}{status}"
        ),
        "usedPercent": min(100, sample["usedPercent"]),
        "resetsAt": sample["resetsAt"],
    }
    return {"version": 1, "accounts": [{
        "id": "mistral-vibe", "label": "Mistral Vibe allowance", "windows": [window],
    }]}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") != "localhost:47861":
            self.send_error(400)
            return
        if self.path not in ("/quota", "/allowance"):
            self.send_error(404)
            return
        try:
            sample = latest_allowance()
        except ValueError:
            self.send_error(503, "No billing sample available")
            return
        now = datetime.now(timezone.utc)
        sample["stale"] = now - parse_time(sample["observedAt"]) > timedelta(minutes=20) or (
            sample["resetsAt"] is not None and now >= parse_time(sample["resetsAt"])
        )
        if self.path == "/allowance" and sample["stale"]:
            self.send_error(503, "Billing sample is stale")
            return
        payload = quota_response(sample) if self.path == "/quota" else {**sample, "currency": "USD"}
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("localhost", 47861), Handler) as server:
        stop = threading.Event()
        threading.Thread(target=refresh, args=(stop,), daemon=True).start()
        try:
            server.serve_forever()
        finally:
            stop.set()
