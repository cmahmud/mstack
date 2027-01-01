---
name: gamedev
description: Front door for game development and all 3D work. Use when building, scripting, debugging, balancing or shipping a game, for any Roblox, Luau or Roblox Studio task however small, for making, editing, rendering, animating or exporting any 3D model, or when the user asks for a "roblox prompt" / "game prompt" to turn an idea into a Roblox build prompt. Also use when the user says "polish mode". Routes to the one matching skill. Not for ordinary app or stack work.
---

# Game-dev mode

Activates only for game or 3D work. For a 3D model with no game involved, go straight to `blender-3d` and skip the game workflow below. Global rules (quota routing, review, scope, effort caps) still apply unchanged; this adds game-specific routing on top. A game repo's own `AGENTS.md` wins on conflict.

## 1. Route by need (load only the matching skill)
| Need | Load |
|---|---|
| Turn a game idea, feature, or fix into a Roblox-native build prompt ("roblox prompt" / "game prompt") | `~/.agents/skills/gamedev/references/roblox-prompt-architect.md` |
| Any Luau or Roblox Studio question, script, bug or API fact (verified current reference; read before answering from memory) | `~/.agents/skills/roblox-dev-skill/SKILL.md` |
| Roblox Studio editor plugins, toolbar actions, dock widgets | `~/.agents/skills/roblox-plugin-dev/SKILL.md` |
| Roblox code, systems, UI, toolchain, libraries | `~/.agents/skills/roblox-gamedev/SKILL.md` |
| Balancing, progression, pacing | `~/.agents/skills/roblox-gameplay/SKILL.md` |
| Odds, cases, drops, upgrade chances, economy exploits (simulate thousands of runs) | `~/.agents/skills/gamedev/references/random-rewards-check.md` |
| UI packs / HUD / shop | `~/.agents/skills/roblox-ui-packs/SKILL.md` |
| Icons, thumbnails, store art | `~/.agents/skills/roblox-thumbnails/SKILL.md` |
| Ready-made VFX (hits, trails, explosions, ambient loops) | `~/.agents/skills/intelfy-vfx/SKILL.md` — generic queries only; read every downloaded `.rbxm`/Luau before Studio; effect license unstated, so asset clearance before shipping; `upload_image.py` (Open Cloud) only with owner-approved key |
| Ready-made Roblox animations (846 R15/R6 + 21 creatures, NAAG Studio) | `~/.agents/skills/roblox-animations/SKILL.md` — generic queries only; scan downloaded `.rbxm` before Studio; `upload_animation.py` (Open Cloud) only with owner-approved key |
| Design disciplines (game loop, game feel, level design, camera, input, simulator economy) | `~/.agents/skill-packs/gamedev-skills-selected/` (Apache-2.0; load only the matching folder) |
| New Roblox project scaffold (git + Rojo + Rokit + lint + rbx-headless) | `~/.agents/skills/roblox-gamedev/scripts/new-roblox-project.sh <dir>` |
| 3D models, materials, rigs, export | `~/.agents/skills/blender-3d/SKILL.md` (Blender, Sculta, Bob) |
| Free ready-made models, textures, 2D art, icons, sounds, music (licenses checked) | `~/.agents/skills/gamedev/references/free-game-art.md` |
| New map or world, or a full redo (interview, moodboard, concept art, blueprint, grey box, build, critic) | `~/.agents/skills/gamedev/references/map-builder.md` |
| Make a Roblox game look better (lighting, atmosphere, materials, effects) | `~/.agents/skills/gamedev/references/roblox-visual-pass.md` |
| Polish mode, when the user says "polish mode" or "yes" to an offer (long visual pass, one hour by default) | `~/.agents/skills/gamedev/references/polish-mode.md` |
| Opening, tutorial, new players quitting, before paid ads | `~/.agents/skills/gamedev/references/first-10-minutes.md` |
| No agreed art style yet, or comparing 3D looks | `~/.agents/skills/gamedev/references/3d-style-picker.md` |
| Hard system with no Roblox skill for it (how real open-source games do it) | `~/.agents/skills/gamedev/references/blueprintbin.md` |
| Video made with code (Blender, Three.js, shaders) | `~/.agents/skill-packs/nano-code2video/SKILL.md` |
| Browser game planning (not Roblox) | `~/.agents/skills/game-studio/SKILL.md` |
| Launch, social posts, community, trailers | `~/.agents/skills/marketing/SKILL.md` |
| Design decisions, research log, evidence | `~/.agents/skills/obsidian-vault/SKILL.md` |
| Stress-testing a game idea | `grilling` skill |

## 2. Game workflow
1. **Brief first:** planner writes the game brief (core loop, target session length, platform: mobile + desktop) and acceptance checks. For an existing project, read its vault `00 Home.md` and only linked approved decisions.
2. **Split by specialist:** use the Roblox specialist briefs in `roblox-gamedev` (Scripting & Systems / UI / Assets). Spawn only the ones needed; disjoint file ownership.
3. **Prototype small:** one playable loop before content. Logic proven by tests, not by prose.
4. **Verify in the right place:** pure Luau logic → `rbx-headless` / Jest Roblox with a known failing control; rendering, input, replication, persistence → official Roblox Studio only.
5. **Visual critic (visible work only):** add `Make visuals look better.` to the build brief. Then a fresh reviewer that did not build it compares screenshots or renders with the approved reference and lists the worst problems. For anything that moves, it also compares back-to-back frames for flicker and strange motion. If a part still looks off after a few fixes, throw it out and rebuild it. Fix and repeat, two rounds max (shared with the global review cap), then report what is still weak. Use references for quality and genre only; never copy another game's name, characters, art, music, levels or look.
6. **Log to the vault:** decisions, reviews and dated evidence go in the project's Obsidian vault, never in chat only. Research notes stay marked as evidence, not approval.

## 3. Game-specific rules
- Never trust the client: server validates every remote; rate-limit remotes; no DataStore write without session locking (ProfileStore).
- Free/open assets (models, animations, plugins) need: license/credit noted in the vault asset register, a script scan before use (`.rbxm`/`.rbxmx` can carry scripts), and no reliance on Google-Drive-only sources without a local copy.
- No publishing, monetization, uploads, or Open Cloud keys without explicit owner approval.
- Model tiers: same global roster. Helium `low|medium` is the default game worker; Astra `low` for tricky server logic/security; Neon `medium` for independent review of economy/anti-exploit changes.

## 4. New game repo bootstrap (only when starting a new game)
Create a short project `AGENTS.md` with: game brief link, toolchain (`rokit.toml`: rojo, wally, stylua, selene, luau-lsp), done-check commands (`selene src`, `stylua --check src`, tests), vault path, and "no publish/monetize without owner approval". Keep it under ~40 lines; put contracts and history in the vault, not AGENTS.md.
