> **Work in progress.** This setup changes constantly. Expect breaking updates.

# mstack

mstack routes coding tasks across Claude, Codex, Gemini, Mistral and free OpenCode models in T3 Code.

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
- `hooks/long_render_guard.py` sends long Blender MCP renders to the background. To turn it on, copy the file first, then add it to `~/.claude/settings.json` as a `PreToolUse` command hook with the matcher `mcp__blender-mcp__render`.
- `hooks/opus_delegate_guard.py` stops Opus from editing code directly, so work goes to cheaper models. Type "use opus" in a thread to allow it there, and "use helium" or "use workers" to turn it off again. Turn the hook on the same way, with the matcher `Edit|Write|NotebookEdit`.
- `python3 quota/quota_policy.py --help` lists the router options, and `leases` shows open and stale leases.
- On zsh, add `setopt no_nomatch` to `~/.zshenv` so a file pattern with no match reaches the command instead of stopping it.
- Ask for a new game map to start [the map builder](skills/gamedev/references/map-builder.md): interview, moodboard, concept art, blueprint, playable grey box, finished areas and a critic, with your OK at each stage.
- Say "polish mode" to start [a long, picky visual pass](skills/gamedev/references/polish-mode.md) on work that matters. It stops after an hour unless you set another limit.
- [`Prompts/`](Prompts/README.md) holds ten ready-to-paste prompts from Theo for improving a codebase.
- `skill-groups.py` sorts skills behind five front doors (gamedev, design, research, coding, marketing) so agents see only the area they need; `--apply` turns it on, `--check` verifies, `--show NAME` brings one back; rerun `--apply` after updating a skill.
- **Codex 0.176 or later hides skill descriptions by default**, so it sees only skill names and may miss the right front door. To show them again, add this to `~/.codex/config.toml` (and to each extra Codex home), then start a new thread:

  ```toml
  [features]
  omit_skill_descriptions = false

  # Only if descriptions are still cut short. The default is 2% of the context window, the maximum 10000.
  [skills]
  max_context_tokens = 8000
  ```

  This makes each new thread's prompt longer. Check the result with `codex debug prompt-input x`.
- Run `tools/install-openai-skills.sh` with Python 3 and Codex’s bundled skill installer to add Game Studio (browser-game planning only), Playwright, Jupyter Notebook, Define Goal, Security Best Practices, Security Threat Model, CLI Creator, Playwright Interactive and Security Ownership Map. It also installs Plugin Eval and GitHub from the Codex openai-curated marketplace for the active profile. The script downloads pinned skill versions into `~/.agents/skills`, preserves existing installs and links the Playwright and notebook helpers into the active Codex profile.
- Playwright Interactive uses the persistent Node REPL. The installer requires npm and installs Playwright 1.64.1 and headless Chromium separately from project dependencies. It adapts only the pinned original skill and preserves custom versions.

## Stack evaluation

Install the pinned Plugin Eval CLI, then audit every installed skill, plugin and always-loaded rule file:

```sh
bash tools/install-openai-skills.sh
bash tools/stack-eval.sh
```

`stack-eval.sh` uses only static `plugin-eval analyze` and `compare` (no paid benchmarks). It writes per-target JSON, `summary.json` and `summary.md` to `~/.local/share/mstack/stack-eval/<UTC timestamp>/`, points `latest` at the newest run, and diffs scores against the previous run. Set `OUT` to write elsewhere.

## Live stack benchmark

Run live `plugin-eval benchmark` configs sequentially on staged dereferenced copies (never the real skill folders) and prepare grading packets:

```sh
bash tools/stack-bench.sh --dry-run
bash tools/stack-bench.sh --only grilling
bash tools/stack-bench.sh --resume ~/.local/share/mstack/stack-bench/runs/latest
```

Configs are read at runtime from `$BENCH/configs/*.json` (default `BENCH=$HOME/.local/share/mstack/stack-bench`), using `CODEX_HOME_SOURCE` (default `$HOME/.codex`). Results go to `$BENCH/runs/<UTC timestamp>/` (`results.md`, `results.json`, `raw/`, `analyze/`, `grade/`), with a `latest` symlink. On rate/usage limits or login loss, it writes `STOPPED` with the exact resume command and exits.

## Updating

Keep literal substitutions in `~/.config/mstack-export/private.json` outside Git. Start with [the example](tools/private.example.json).
Run `python3 tools/export.py --source ~/.config/t3-pstack --skills ~/.claude/skills --out .` from this checkout. These are the defaults.
Use only trusted sources since the exporter runs their tests. It stages files, scans for leaks and runs the suites before replacing generated files.
Review the diff before publishing. If an anchor changes, update the matching edit in `tools/edits.json` after checking the source.
To export only one file or directory, pass `--only` with an exact public path or a directory prefix ending in `/`, for example `python3 tools/export.py --only skills/gamedev/references/`. `--only` can be repeated to select several paths. This still applies the leak scan and safe-destination checks, and runs any selected `*_tests.py` files.
Run `python3 tools/check_public.py` before publishing; it scans every committed file for private literals and leak patterns.

## Works well with

These are separate downloads.

- Emil Kowalski's [design engineering](https://aiforui.dev/skills/emil-design-eng) and AI for UI's [Apple design](https://aiforui.dev/skills/apple-design)
- [Matt Pocock's skills](https://github.com/mattpocock/skills) for grilling, docs, setup, handoff and domain modeling
- Paul Bakaus's [Impeccable](https://github.com/pbakaus/impeccable) and Google's Gemini frontend design
- [Intelfy's Roblox packs](https://github.com/Intelfy-Co/virality-skills) for gameplay, thumbnails and UI, plus separate downloads for `roblox-animations` (NAAG Studio) and `roblox-dev-skill` (Studio MCP and Luau reference)
- [Bob](https://github.com/Bndrwe/bob) (tested at v1.3) and [Sculta](https://github.com/wrong-nebula/sculta) (0.5.0, formerly forma-3d) for quick 3D props from code
- [Firecrawl](https://www.firecrawl.dev) for the `social-scraping` skill, which collects public posts from Instagram, TikTok, Reddit and X; needs your own account and its MCP server, and lookups use credits
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) and `ffmpeg` (`brew install yt-dlp ffmpeg jq`) so agents can read captions and see frames from YouTube videos
- [game-assets](https://github.com/Rare-Works/game-assets) (0.68.0) for finding free game art with licenses checked; runs through `uvx`, so only [uv](https://docs.astral.sh/uv/) is needed
- NVIDIA's [nano-code2video](https://github.com/NVlabs/nanolize/tree/main/nano-code2video) for videos made with code; copy its `skill/` folder to `~/.agents/skill-packs/nano-code2video/` and install `ffmpeg`
- [Blueprint Bin](https://blueprintbin.com) for looking up how open-source games build a system; nothing to install
- T3's pstack and the poteto plugin, available separately from their maintainers
- [last30days](https://github.com/mvanhorn/last30days-skill) (tested at v5.1.2) and Corey Haines's [marketing skills](https://github.com/coreyhaines31/marketingskills); copy launch, social, community-marketing, video and product-marketing into `~/.agents/skill-packs/marketing-skills-selected/`

## License

[MIT](LICENSE), © 2026 mstack contributors.
