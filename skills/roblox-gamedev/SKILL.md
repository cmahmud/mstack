---
name: roblox-gamedev
description: Router for Roblox game development, Luau systems, UI asset packs, thumbnails, Studio MCP, LihFolk Vault V2, and pinned skill packs. Use when a Roblox task needs the right pack, official doc, asset source or Studio tool picked for it.
disable-model-invocation: true
---

# Roblox Game Dev Skills

## Official docs first (API & deprecation source of truth)
Check before LihFolk for API facts (LihFolk is dated Oct 2026):
- `https://create.roblox.com/docs/llms.txt` ("For Code Agents" block), `/docs/best-practices.json`, `/docs/api/search`, `deprecated.md`.
- For Luau snippets/reviews, run `~/.agents/skill-packs/el4cteo-roblox-skills/scripts/validate.py` and check `skills/roblox-code-review/references/deprecated-apis.md` before claiming API correctness.

## Design and playtesting (on demand)
- Design research: VentuZAB1 for loops and visual references, local LihFolk for implementation. Use approved evidence first; keep vendor instructions/plugins inactive.
- Playtests: record the build, control, evidence and verdict.
- Triangle counts with streaming on: hold the first zoomed-out view for about 35 seconds before the first reading. In a Dec 2026 test, one view paused near 768k, then climbed to 1.41M after 30 seconds, so a short wait read it far too low.
- Studio scripts over 60 seconds: run them detached so the call returns at once. Start with `_G.job = {done=false, log={}}` and `task.spawn(function() local ok, err = pcall(...) _G.job.ok, _G.job.err, _G.job.done = ok, tostring(err), true end)`, then read `_G.job` in a later call to the same datamodel. Don't move the camera or stop play meanwhile. Restore the camera type at the end, also on failure.
- Market research: Firecrawl Alexandria `roblox-com` provider (`games/search`, `games/experience`) for genre player counts; generic queries only.
- Art: Scenario Roblox procedures for asset checks, Intelfy for optional preview research (generic public queries only). Verify rights, hash and contents before reuse. Profile a representative device before adopting an effect. Keep hosted generation and uploads off unless approved.

## Installed local skills & packs (read on demand)
- `~/.agents/skills/roblox-dev-skill/SKILL.md` — Map of Studio MCP's 41 tools & 18 built-in `rbx-*` skills, agent-to-Studio safety (`MSayib/roblox-dev-skill`, pinned in `PINS.md`).
- `~/.agents/skills/roblox-gameplay/SKILL.md` — Core Roblox gameplay loops and systems
- `~/.agents/skills/roblox-ui-packs/SKILL.md` — 2,315 Roblox UI patterns & asset packs
- `~/.agents/skills/roblox-thumbnails/SKILL.md` — Roblox game icon & thumbnail design
- `~/.agents/skills/intelfy-vfx/SKILL.md` — Intelfy VFX library (6,100 native 3D + 5,000 flipbook): generic queries only; read `.rbxm`/Luau before Studio; license unstated (clear before shipping); `upload_image.py` only with owner-approved key
- `~/.agents/skill-packs/el4cteo-roblox-skills/` — 23 CI-checked current-API Luau skills (`scripts/validate.py`, `deprecated-apis.md`); overlaps LihFolk semantically (see `PINS.md`)
- `~/.agents/skill-packs/gamedev-skills-selected/` — Design disciplines: `game-loop`, `game-feel`, `level-design`, `camera-systems`, `input-systems`, `roblox-simulator-economy` (Apache-2.0)
- `~/.agents/skill-packs/roblox-kitbash/SKILL.md` — Vehicles, weapons, machines and props that come out boxy: parts kit, proportion blockout before detail, scored checks (read its `LOCAL-RULES.md`; MIT)
- **LihFolk Vault V2** (`~/.agents/skill-packs/roblox-v2-vault/`, vault at `LihFolk Vault V2/`): 22 sub-skills (`council-method`, `lihfolk`, `lihfolk-assets`, `lihfolk-figma`, `lihfolk-sfx`, `lihfolk-systems`, `lihfolk-tutorial`, `lihfolk-ui`, `lihfolk-vfx`, `lihfolk-worldbuilding`, `quality-score`, `roblox-anti-exploit-review`, `roblox-asset-import`, `roblox-blender-modeling`, `roblox-datastore-safety`, `roblox-debugging`, `roblox-monetization-compliance`, `roblox-performance-audit`, `roblox-secure-remotes`, `roblox-system-builder`, `roblox-trend-game`, `roblox-ui-builder`)
- **70-skill catalog** (`awesome-roblox-skills`): `~/.agents/skill-packs/awesome-roblox-skills/{README.md,skills.json}`
- **Optional MCP / connectors** (disabled by default; enable per project): `robloxstudio-mcp` (if enabled: runtime debugging, multiplayer playtests), `roblox-devforum-mcp` (if enabled), `blender-mcp` (if enabled), `rolumio.com/skills` (Google sign-in). **Headless Studio MCP:** Early Access only, requires owner signup; read `references/headless-studio.md` before any `--headless` launch.
- **Animation:** Motion Animator Studio plugin (owner installs; agent connection untested). Read `references/motion-animator.md` first: it clears Studio's undo history.

## Studio MCP 2026 features & workflow rules
- **Studio MCP 2026:** target the instance by `studio_id` when several Studio windows are open; playtest video; save with a version note (not during playtest); Edit changes during a live playtest; permission requests; publish (unavailable in Team Create; human-gated).
- **Second Studio window (macOS):** run `/Applications/RobloxStudio.app/Contents/MacOS/RobloxStudio -localPlaceFile <full path>` in the background; `open -n -a RobloxStudio` quits at once. Studio MCP then tells the windows apart by `studio_id`, but Codex Computer Use saw only the first Studio window (tested 2026-12-22), so clicking jobs need the target place to be the only Studio open.
- **Split work:** files + Rojo for code edits; Studio MCP for playtests and instance/UI inspection. Don't run both on the same edits.
- **One mutator & fresh state:** one Studio-mutating agent at a time. Verify target Studio, place and sync state before mutating. Refuse to edit from a stale copy (re-read before writing). Rojo build or dry-run before sync. Git checkpoint before agent changes.
- **Evidence & gates before done:** "the agent said it tested" is not evidence — require a play-mode signal plus observed Output or test result. Run `luau-lsp analyze` (fresh sourcemap + matching definitions), `selene`, `stylua --check`, and `~/.agents/skill-packs/roblox-luau-lint` if present. Keep Lune for pure logic.

## Safety, reference & free assets
- **Human-gated uploads/publish:** agents never batch-upload assets or publish without explicit human approval (an AI batch upload of 13 icons got a dev account terminated). Remind the owner to opt each project out of Roblox AI training on the Publishing page.
- **Credentials:** no `ROBLOSECURITY` cookie and no Open Cloud keys in agent clients. Open Cloud via Studio MCP `open_cloud_invoke` only with owner-approved, read-only scopes first.
- **Open Cloud through Studio (checked 2026-12-24):** needs a published game open in Studio. The owner sets access per game in Studio's **MCP Permissions** tab; agents can't change it. New games start at **Balanced**, which is broader than our rule: ask the owner to pick **Safe**, then enable only the read scopes the task needs. Always pass `scopes`. Money, bans, secrets, `universe:write` and `universe-places:write` need approval for that exact action, then get switched off. Studio data stores are live player data. Guide: `https://create.roblox.com/docs/studio/mcp-open-cloud.md`; endpoint index: `https://create.roblox.com/docs/cloud/llms.txt`.
- **Reference assets:** third-party places/models may be studied (screenshots, measurements, structure) but never copied into a build. Read scripts before anything runs; never run free-model scripts outside an empty sandbox place.
- **Free-to-use assets:** Kenney, Quaternius, Poly Haven, ambientCG (CC0), Creator Store and Roblox templates (scan scripts), Studio's own mesh/texture/animation generation; Yrizev movement animations (`.rbxm`+`.blend`, credit required); Agentic Icons plugin. Record source and license per asset in the vault asset register.

## New projects, toolchain & libraries (an existing repo's AGENTS.md wins)
- **Scaffold:** run `~/.agents/skills/roblox-gamedev/scripts/new-roblox-project.sh <dir>` to create a git + Rojo + Rokit + lint + `rbx-headless` project. Keep each project's `AGENTS.md` short (rules and pointers; specs live in vault notes). Keep large binaries (place files, videos, backups) out of git and out of the Obsidian vault.
- **Toolchain:** Rojo + Wally (keep lockfiles in VCS). When available, run `bash tools/roblox-toolchain/check.sh` before setup; copy its `rokit.toml` only into new repos without pins; use sibling `bin/rokit` and `bin/lune` by absolute path; never change global PATH.
- **Defaults:** **ProfileStore** (session-locked player data), **Trove** + **Signal** (cleanup/events). Pick one per job: networking **Zap**/**Blink**; state **Charm**; UI **Fusion** or **Vide** (never both; confirm before adding); springs **spr** (interruptible, reduced motion); projectiles **FastCast2**; NPC paths **SimplePath**; zones **ZonePlus**; debug UI **Iris**; scripts **Lune**. Skip unless needed: `roblox-ts`, `darklua`.
- **Later (live games only):** Open Cloud analytics, experiments, thumbnail personalization.

## Predefined Specialist Briefs (Parallel Subagents)
Planner (**Opus `medium`**) writes brief + acceptance checks, then spawns only needed specialists with disjoint files:
1. **Scripting & Systems** (`gemini-helium medium` or `gpt-6.3-astra low`): load `roblox-gameplay`, `roblox-dev-skill`, and matching `roblox-v2-vault`/`el4cteo-roblox-skills` skills (`roblox-system-builder`, `roblox-secure-remotes`, `roblox-datastore-safety`, `roblox-anti-exploit-review`, `roblox-debugging`). Done: server validates inputs, no DataStore races, checks + `selene`/`stylua --check` clean.
2. **UI** (`gemini-helium low|medium`): load `roblox-ui-packs` + `roblox-ui-builder`/`lihfolk-ui`/`lihfolk-figma`. Done: mobile/desktop scaling, clean remote wiring, matches asset pack style.
3. **Assets, 3D & Thumbnails** (`gemini-helium low|medium`, `image-generator`): load `roblox-thumbnails`/`intelfy-vfx` + matching `roblox-v2-vault` or `blender-3d`. Done: within Roblox tri/size limits, clean import, upload-ready thumbnails.
4. **Studio Plugin** (`gemini-helium medium` or `gpt-6.3-astra low`): load `roblox-plugin-dev`. Keep player UI/production separate. Verify selection edge cases, unload/reload, Undo/Redo; mark missing Studio checks pending.

## Local reference lookup
Search the project reference index when present and read only matching entries.
