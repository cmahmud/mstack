> **Work in progress.** This setup changes constantly. Expect breaking updates.

# mstack

Mahmud's stack routes coding tasks across Claude, Codex, Gemini, Mistral and free OpenCode models in T3 Code.

It's for students and anyone trying to make a coding budget last.

## How it works

- Opus breaks the job into tasks with a clear test for each.
- The router checks live usage, reset times and work already running.
- It picks the cheapest eligible model for each task while keeping quota for reviews.
- T3 starts the worker after reserving capacity and releases it when the worker finishes.
- A different model checks the result against the agreed tests.

## Why it's built this way

- Opus only plans so routine work leaves room for hard decisions.
- Live quota shows which subscriptions can take work before their next reset.
- Leases stop concurrent sessions from spending the same capacity twice.
- A different reviewer can catch assumptions the implementer missed.
- Findings need impact, likelihood, reproduction steps and a failed check so fixes stay focused.
- One model stays with each task to keep its prompt cache warm.
- Free and overflow models handle bulk work to save scarce slots.

## Quick setup

1. Start on macOS with Python 3.11+, T3 Code and one signed-in account per provider you use. Disable pay-as-you-go.
2. Place this checkout at `~/.config/mstack`. Check the model names in `models.md` against T3.
3. Follow the [quota guide](quota/README.md) to map Token Monitor readings. For Mistral, follow the [allowance guide](mistral-burn/RULES.md).
4. Run these commands from the checkout. The second previews a decision without launching a worker.

```sh
python3 -I quota/quota_policy.py status
python3 -I quota/quota_policy.py route implementation low --units 1
```

5. Add [the coordinator rules](AGENTS.global.md) to T3's instructions. Give workers [the worker rules](AGENTS.worker.md). The scripts advise T3 and track capacity. T3 handles dispatch.

## Repo layout

- `quota/` holds the router, usage reports and offline tests.
- `mistral-burn/` and `mistral-allowance.py` track spending and worker slots.
- `AGENTS.*.md`, `models.md` and `sync-vibe-rules.py` define roles and sync worker instructions.
- `playbooks/` and `skills/` hold optional workflows.

## Updating

Keep literal substitutions in `~/.config/mstack-export/private.json` outside Git. Start with [the example](tools/private.example.json).
Run `python3 tools/export.py --source ~/.config/t3-pstack --skills ~/.claude/skills --out .` from this checkout. These are the defaults.
Use only trusted sources since the exporter runs their tests. It stages files, scans for leaks and runs the suites before replacing generated files.
Review the diff before publishing. If an anchor changes, update the matching edit in `tools/edits.json` after checking the source.

## Works well with

These are separate downloads.

- Emil Kowalski's [design engineering](https://aiforui.dev/skills/emil-design-eng) and AI for UI's [Apple design](https://aiforui.dev/skills/apple-design)
- [Matt Pocock's skills](https://github.com/mattpocock/skills) for grilling, docs, setup, handoff and domain modeling
- Paul Bakaus's [Impeccable](https://github.com/pbakaus/impeccable) and Google's Gemini frontend design
- [Intelfy's Roblox packs](https://github.com/Intelfy-Co/virality-skills) for gameplay, thumbnails and UI, plus Roblox gamedev
- T3's pstack and the poteto plugin, available separately from their maintainers

## License

[MIT](LICENSE), © 2026 Mahmud Chowdhury.
