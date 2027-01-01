# __PROJECT_NAME__

## Layout
- `src/server/` -> `ServerScriptService`
- `src/client/` -> `StarterPlayer.StarterPlayerScripts`
- `src/shared/` -> `ReplicatedStorage`
- `tests/` -> `rbx-headless` logic tests + negative control
- `scripts/check.sh` -> build, sourcemap, lint, format, typecheck, tests

## Commands
- Verify: `bash scripts/check.sh`
- Build: `rojo build default.project.json -o build/place.rbxlx`
- Test: `rbx-headless --empty --plain --jobs 2 --heap-mib 128 --timeout 15 tests/pass.test.luau`

## Rules
- Use files + Rojo for code; use Studio MCP for playtests and visual checks.
- Keep one Studio writer at a time.
- Done requires real command/test evidence, not prose.
- Never upload assets or publish places without explicit owner approval.
- Opt out of AI training for project code and assets.
- Keep specs and design decisions in the Obsidian vault: `<VAULT_NOTE_PATH>`.
- Keep large binaries and media (`*.rbxl`, `*.rbxlx`, `*.mp4`, `*.mov`) out of git.
