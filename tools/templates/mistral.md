# Mistral allowance

Keep pay-as-you-go disabled for Vibe and API usage. Use the allowances reported by your plan.
The scripts assume a signed-in Mistral Vibe installation. Run from the checkout.

1. Run `mistral-allowance.py` with Vibe's Python interpreter to refresh the local billing snapshot every five minutes. It serves localhost port 47861. The optional usage report expects Token Monitor on Apple Silicon.
2. Before each batch, run `~/.local/share/uv/tools/mistral-vibe/bin/python -I mistral-burn/status.py` for current billing and active slots. Stop on STOP or unknown billing.
3. Run `python3 -I mistral-burn/mistral_pace.py --reserve 1` for one worker. Respect lower limits and queues. Only use `--override` with explicit approval. It cannot lift STOP or the six-worker cap.
4. Release the reservation with `python3 -I mistral-burn/status.py --release <id>`. Reservations last 60 seconds. Count live workers across projects, including Pi workers outside Vibe. Queue Pi when the count is uncertain.

Use Flash for bounded tasks and GLM for complex ones when pacing allows. Keep each worker on one task and require an acceptance check.
Set a custom reserve in a private `pace.json`, for example `{"reserve_usd": 5}`.

The optional watchdog resets Vibe's active model to GLM when idle. Inspect it before use.
To enable rule sync, add this block once in `~/.vibe/AGENTS.md`, then run `python3 -I sync-vibe-rules.py`.

```html
<!-- BEGIN mstack worker (copy of ~/.config/mstack/AGENTS.worker.md) -->
<!-- END mstack worker -->
```

### API-only allowance

For API-only work pass `--api-only` to the billing check using Vibe’s Python. A current dashboard snapshot with an unexpired API period, both PAYG switches off and more than $0.50 left under the $15 cap is required. Keep pacing and global concurrency checks. This verdict does not authorize Vibe usage.
