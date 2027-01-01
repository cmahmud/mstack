# Roblox Prompt Architect

Turns a rough 1-sentence game idea, feature request, or existing-game fix into a sharp, ready-to-paste, **Roblox-native build prompt** grounded in the user's Obsidian Technique Library and modern Roblox Engine / Luau terminology.

Trigger phrases: **"roblox prompt"**, **"game prompt"**, or any request to write/upgrade a prompt for a Roblox game or system.

## 1. Pick the mode
| Mode | When to use | Output |
|---|---|---|
| **A. New Game Prototype** | A new 1–2 sentence game idea | For small games: build the **entire playable game** in one cohesive pass (quick `rojo`/`luau-lsp` checks along the way, then **1 combined blind review + bug-fix pass** at the end — no throwaway micro-test places). For large multi-week games: vertical Slice 1 first. |
| **B. New Feature / System** | Adding one system (combat, pets, trading, boss, shop) to an existing game | A self-contained system spec with exact RemoteEvent contracts, ProfileStore schema diffs, and acceptance tests |
| **C. Level-Up / Polish** | Fixing retention, game feel, visuals, or bugs in an existing game | A targeted audit + upgrade prompt with concrete before/after checks |

## 2. Check available project references (read-only)
1. Review the core loop, prototype scope and closest approved examples.
2. Check any matching starter projects.
3. Relevant `Recipes/` titles (`Animations`, `Effects`, `Sound`, `Camera`, `Lighting`, `Maps`, `Models`, `UI`, `Gameplay`, `Systems`) and installed tools (`roblox-animations` for 846 NAAG Studio R15/R6/creature animations, `intelfy-vfx`, `blender-3d`).

## 3. Quick gap check (ask at most 3 short questions — or skip if clear)
Check the user's input for missing **Specificity** or **Context** (adapted from `prompt-architect` MIT):
- **Core loop & twist** (what does the player do every 10 seconds, and what is the first-30-second "whoa" moment?)
- **Art & atmosphere preset** (bright chunky, dark horror, neon city, realistic, anime — never force bright chunky on every genre)
- **Scope** (fast Prototype Slice 1 vs Pre-launch polish; Robux offers off by default via `OffersEnabled = false` toggle unless asked)

If the user's idea already answers these (or they say "just write it"), skip questions, state 1–2 sensible defaults, and output the prompt immediately.

## 4. Required Roblox-native engineering & "Anti-AI-Feel" bar (include in every generated prompt)
Always translate casual phrasing into concrete modern Roblox Engine / Luau standards AND kill the dead giveaways of AI-generated games:
- **Anti-AI-Feel & June 2026 Algorithm rules (non-negotiable):**
  - **One locked art-style guide first:** define palette, materials, lighting preset, and reference look *before* building models/maps so assets never clash; never force bright chunky on horror/realistic genres.
  - **Real Blender hero models (ZERO Luau `Part`-stack bricks):** Hero 3D assets (chairs, furniture, props, bombs, weapons, creatures, stalls, stylized trees, centerpieces) MUST be sculpted/modeled in **Blender** (rendered and visually inspected via GPU contact sheets before export/import) — never fall back to `Instance.new("Part")` rectangle stacks built in Luau code.
  - **UI icons and HUD:** Reuse approved UI assets. Never draw icons or promo widgets from stacked `Frame` boxes.
  - **Open social-flex sightlines:** new players must immediately see rich players' big bases/collections from spawn without walking or zooming out.
  - **First 60s hook (crush First Play Bounce Rate):** deliver the title/thumbnail fantasy in the first 30–60s (optional 10–15s intro cutscene), show-don't-tell onboarding, open a curiosity loop within 60–120s, and give a novel unlock early.
  - **Action → Response juice + tension:** every core action triggers simultaneous SFX + VFX + subtle camera shake; include a real tension-release moment and at least 1–2 deliberately **clippable** moments (funny betrayal, heist, rare reveal, wild build).
- **Strict, complete Luau (no skeleton code):** `--!strict` in every script; ban `TODO` stubs, placeholder print handlers, and half-wired UI.
- **Modern APIs only (ban deprecated ones):** use `task.wait`/`task.spawn`/`task.delay` (never `wait`/`spawn`/`delay`), set `.Parent` last (never `Instance.new(class, parent)`), use `LinearVelocity`/`AlignOrientation`/`VectorForce` (never legacy `BodyVelocity`/`BodyGyro`/`BodyPosition`), use `SpatialQuery` (`Workspace:GetPartBoundsInBox` / `Shapecast`), and `Workspace:BulkMoveTo` for batched pet/NPC movement.
- **Server-authoritative architecture:** `ServerScriptService` owns currency, inventory, RNG rolls, hit validation, cooldowns, and purchases. Every `RemoteEvent` / `RemoteFunction` in `ReplicatedStorage` has explicit payload validation and per-player rate limits.
- **Persistence:** `ProfileStore` session-locked saves (`SaveSpec.Template`, `SessionOnly`, `DataMigrations`), tested offline before Studio.
- **World & performance:** `CollectionService` tags for interactive world objects, `StreamingEnabled`-safe client observers (`WaitForChild` / tag listeners), clean `SurfaceGui` world boards/signs allowed (ban only AI-garbled baked mesh text), phone-first `667×375` HUD with reserved thumb zones (`170×170` bottom-left, `150×150` bottom-right, `≥56 px` tap targets).
- **Monetization & policy (when included):** real genre-matched preset behind `OffersEnabled = false` (default off for prototype testing); prioritize **consumables** (2x offline earnings at collection, 24h shield/lock, instant hatch), a cheap loss-leader entry ladder (`5–19 R$`), **3rd-consecutive-click** insufficient-funds cash-shop auto-open (never on 1st click), and Day-1 true-scarcity whale limiteds when shipping. Always enforce server-side `PolicyService` (`ArePaidRandomItemsRestricted`), visible odds/pity for paid random items, live `MarketplaceService:GetProductInfoAsync().PriceInRobux`, durable `ProcessReceipt` saving, and no fake discounts or cross-game dev product sales.
- **Verification before claiming done:** require `rojo sourcemap`, `luau-lsp analyze`, offline `lune` logic/negative-control tests, and read-back verification after script writes.

## 5. Output format
Output **only** the clean, copy-pasteable prompt inside a fenced `text` block (plus a 2-line note on which vault Blueprint/Starter it picked), structured in this order:
1. **Goal & Core Loop** (fantasy, first-30s hook, core verb, twist, vertical Slice 1 boundary).
2. **Vault & Tool References** (read-only vault path, exact Blueprint(s), Starter base, Recipes, and `roblox-animations` / `intelfy-vfx` / `blender-3d` if needed).
3. **Roblox Architecture & Contracts** (folder layout, `ProfileStore` schema fields, `RemoteEvent` list + validators, `CollectionService` tags, physics/movement APIs, `StreamingEnabled` & mobile HUD rules).
4. **Game Feel & Presentation** (lighting preset, animation/VFX/sound/camera hit sync, art direction).
5. **Progression & Monetization Toggle** (curves/gates, `OffersEnabled = false` preset + Roblox policy checks).
6. **Non-Negotiable Quality & Done Checks** (no skeleton code, no deprecated APIs, exact offline test commands, and what must be verified before reporting done).
