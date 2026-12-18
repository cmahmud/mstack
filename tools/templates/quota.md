# Quota router

Token Monitor on macOS records percent used. Its dashboard may show percent remaining.
Use this read-only query to find stream IDs locally. Keep the output private.

```sh
sqlite3 -readonly "$HOME/Library/Application Support/Token Monitor/limits-history.sqlite" \
  'select stream, value, reset, max(until) from runs group by stream;'
cp quota/labels.json.example quota/labels.json
```

Match readings and reset times to the provider dashboard. Replace each example key with the full stream ID.
Use a pair per pool (`claude`, `codex`, `gemini`). Set `confirmed_by` to a short note after checking both windows.
Set `weekly_reset_anchor` to the confirmed weekly reset in ISO 8601 UTC. Both streams must share a source and account.
Missing or unverifiable readings limit concurrency. The CLI can refresh Codex through its local app server.

## Dispatch

Run from the checkout. Replace placeholders before executing.

```sh
python3 -I quota/quota_policy.py route implementation low --units 1 --lease
python3 -I quota/quota_policy.py release <lease-id> --outcome ok
python3 -I quota/quota_policy.py route review high --implementer <model-id> --lease
```

Dispatch only the returned target and effort. Respect queues. Release each lease after completion, using
`--outcome fail` for failures. Pass all implementing model IDs separated by commas for review.
State lives in `~/.local/state/mstack`. All coordinators must share it.

Dot is disabled by default. Set `DOT_BASE` to the supervised grants directory for a configured installation.
Use `observe.py --schema` for the optional measurement format. Keep actual run logs private.

## Offline checks

```sh
for f in quota/*_tests.py quota/scenarios.py; do python3 -I "$f" || exit 1; done
```
