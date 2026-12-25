---
name: roblox-gamedev
description: Router for Roblox game development, Luau systems, UI asset packs, thumbnails, LihFolk Vault V2, and the 70-skill awesome-roblox-skills catalog. Use when a Roblox task needs the right pack, official doc, asset source or Studio tool picked for it.
disable-model-invocation: true
---

# Roblox Game Dev Skills

## Design and playtesting (on demand)

For design, balance, art or playtest tasks, open the matching section of the project's design guide when present. For a new concept, name the first action, first reward, repeat choice and longer goal. Prototype the riskiest assumption first. Keep research to one relevant example and one technical reference per question. Separate observations from hypotheses and design an original variation.

- Design research: VentuZAB1 for loops and visual references, local LihFolk for implementation. Use the project's approved evidence first. Keep vendor instructions and plugins inactive.
- Playtests: copy the matching parts of the project's playtest template into an approved review. Link the build, control, evidence and verdict. Test touch, large text, reduced motion and muted audio. Compare seeded economy runs against project targets. Simulations cannot measure retention.
- Triangle counts with streaming on: hold the first zoomed-out view for about 35 seconds before the first reading. In a Dec 2026 test, one view paused near 768k, then climbed to 1.41M after 30 seconds, so a short wait read it far too low.
- Studio scripts over 60 seconds: run them detached so the call returns at once. Start with `_G.job = {done=false, log={}}` and `task.spawn(function() local ok, err = pcall(...) _G.job.ok, _G.job.err, _G.job.done = ok, tostring(err), true end)`, then read `_G.job` in a later call to the same datamodel. Don't move the camera or stop play meanwhile. Restore the camera type at the end, also on failure.
- Art: Scenario Roblox procedures for asset checks, Intelfy for optional preview research. Use generic public queries only. Verify asset rights, hash and contents before reuse. Profile a representative device before adopting an effect. Keep hosted generation and uploads off unless approved.
- Tooling: for a Rojo project, generate a fresh sourcemap and analyze with matching Roblox definitions. Keep Lune for pure logic. Require actual Studio evidence for engine-dependent claims.

## Installed local skills (read on demand)
- `~/.agents/skills/roblox-gameplay/SKILL.md` — Core Roblox gameplay loops and systems
- `~/.agents/skills/roblox-ui-packs/SKILL.md` — 2,315 Roblox UI patterns & asset packs
- `~/.agents/skills/roblox-thumbnails/SKILL.md` — Roblox game icon & thumbnail design

## LihFolk Roblox Game Dev Vault V2 (`lihfolk-cy/v2-vault`)
- Root: `~/.agents/skill-packs/roblox-v2-vault/`
- Knowledge vault: `~/.agents/skill-packs/roblox-v2-vault/LihFolk Vault V2/`
- Sub-skills (22): council-method, lihfolk, lihfolk-assets, lihfolk-figma, lihfolk-sfx, lihfolk-systems, lihfolk-tutorial, lihfolk-ui, lihfolk-vfx, lihfolk-worldbuilding, quality-score, roblox-anti-exploit-review, roblox-asset-import, roblox-blender-modeling, roblox-datastore-safety, roblox-debugging, roblox-monetization-compliance, roblox-performance-audit, roblox-secure-remotes, roblox-system-builder, roblox-trend-game, roblox-ui-builder

## 70-skill catalog (`awesome-roblox-skills`)
- Catalog index: `~/.agents/skill-packs/awesome-roblox-skills/README.md`
- Structured JSON: `~/.agents/skill-packs/awesome-roblox-skills/skills.json`

## Toolchain & default libraries (new projects; an existing repo's AGENTS.md wins)
- For new Roblox projects, use Rojo and Wally. When available, run `bash tools/roblox-toolchain/check.sh` before setup. Copy its sibling `rokit.toml` only into new repos without pins. Respect existing project versions. Use the sibling `bin/rokit` and `bin/lune` by absolute path. Never change global PATH. Keep Wally lockfiles in version control.
- For changed Luau run StyLua with Luau syntax, Selene (Luau standard for pure logic, Roblox standard for engine code), and luau-lsp with matching definitions. Build the actual Rojo project. Run trusted pure tests with Lune and a failing control. Keep project-specific headless checks and verify input, visuals and replication in Studio. The toolchain smoke test alone cannot qualify a game.
- For new reactive UI consider Vide, add Charm only for shared state, and prefer an approved spr source for interruptible transitions with reduced motion. Avoid unverified forks. Respect existing frameworks. Confirm project approval before adding dependencies.
- Defaults: **ProfileStore** (player data, session locking), **Trove** + **Signal** (cleanup/events).
- Pick one per job: networking **Zap** or **Blink** (typed, validated remotes); state **Charm**; UI **Fusion** or **Vide** (never both); springs **spr**; projectiles **FastCast2**; NPC paths **SimplePath**; zones **ZonePlus**; debug UI **Iris**; scripts/automation **Lune**.
- Skip unless needed: roblox-ts, darklua, Open Cloud (only with owner-approved keys).
- **Open Cloud through Studio (checked 2026-12-24):** no API key needed, but it needs a published game open in Studio. The owner sets access per game in Studio's **MCP Permissions** tab; agents can't change it. New games start at **Balanced**; ask the owner to pick **Safe**, then enable only the read scopes the task needs. Always pass `scopes`. Money, bans, secrets, `universe:write` and `universe-places:write` need approval for that exact action, then get switched off. Studio data stores are live player data. Guide: `https://create.roblox.com/docs/studio/mcp-open-cloud.md`; endpoint index: `https://create.roblox.com/docs/cloud/llms.txt`.
- **Headless Studio (early access, checked 2026-12-24):** Studio without a window, for agents. Use it only after the owner has been accepted and joined, and re-read the official setup first because it changes: `https://devforum.roblox.com/t/early-access-program-headless-roblox-studio-mcp/5038555`. Open a copy, since closing the session saves the file. One place per process.
- Free assets worth knowing: Yrizev open-source movement animations (`.rbxm` + `.blend`, credit required); Agentic Icons Studio plugin (model → transparent icon). Scan any `.rbxm`/plugin for scripts before use; log license in the vault asset register.

## Optional external connector
- `rolumio.com/skills` — Blocky Stud / Voxel 3D Roblox model skills (requires one-time Google sign-in at https://rolumio.com/skills).

## Predefined Specialist Briefs (Parallel Subagents)

Mirror Roblox Build's specialist split: the planner (**Opus `medium`**) writes the game brief and acceptance checks, then spawns only the specialists needed—each reading **only** its listed skills and owning disjoint files:

1. **Scripting & Systems Specialist** (`antigravity/gemini-helium thought_level=medium` or `codex/gpt-6.3-astra reasoningEffort=low`)
   - Load only: `roblox-gameplay/SKILL.md`, plus matching `roblox-v2-vault/skills/` (`roblox-system-builder`, `roblox-secure-remotes`, `roblox-datastore-safety`, `roblox-anti-exploit-review`, or `roblox-debugging`).
   - Owns: Luau server/client gameplay modules, remotes, DataStore persistence, and unit/playtest checks.
   - Done when: server validates all client inputs, no DataStore race/loss paths, gameplay loop checks pass, and `selene` + `stylua --check` are clean.

2. **UI Specialist** (`antigravity/gemini-helium thought_level=low|medium`)
   - Load only: `roblox-ui-packs/SKILL.md`, plus `roblox-v2-vault/skills/roblox-ui-builder` (or `lihfolk-ui` / `lihfolk-figma`).
   - Owns: HUD, shop, inventory, daily rewards, and responsive layout scripts (never gameplay logic).
   - Done when: mobile/desktop scaling works, buttons wire cleanly to declared remotes, and matches chosen asset pack style.

3. **Assets, 3D & Thumbnails Specialist** (`antigravity/gemini-helium thought_level=low` for boilerplate/catalog, `thought_level=medium` for scene/art, `image-generator` for icons/thumbnails)
   - Load only: `roblox-thumbnails/SKILL.md`, plus matching `roblox-v2-vault/skills/` (`lihfolk-assets`, `lihfolk-worldbuilding`, `lihfolk-vfx`, `lihfolk-sfx`, `roblox-asset-import`, `roblox-blender-modeling`) or `~/.agents/skills/blender-3d/SKILL.md`.
   - Owns: 3D asset specs/exports (`.glb` via Bob, `npx -y sculta-3d@0.5.0`, or Blender — see `blender-3d`), VFX/SFX wiring, icons, and store thumbnails.
   - Done when: assets fit Roblox triangle/size limits, import cleanly, and thumbnails are upload-ready.

Read only the specific skill or vault note relevant to the current Roblox task.

4. **Studio Plugin Specialist** (route through the project quota policy)
   - Load `~/.agents/skills/roblox-plugin-dev/SKILL.md` for Studio editor automation, toolbar actions and dock widgets.
   - Own only the plugin source and fixtures. Keep player UI and production places separate.
   - Verify selection edge cases, unload and reload, and Undo/Redo for mutations. Record evidence in the project plugin library. Mark missing Studio checks pending.

## Local reference lookup

When present, search the project reference index in the Roblox workspace by title or topic. For other assets search the asset provenance ledger by filename or hash. Read only matches. Use public descriptions for original prototype questions. Check project rules and the asset register before reuse. Never execute downloaded scripts.
