---
name: blender-3d
description: Router for 3D modeling, Blender scenes, materials, animation, game-engine export (Unity/Unreal/Godot), and fast headless GLB generation via Sculta or Bob. Loads only the matching sub-skill from the 95-skill Blender pack on demand. Use when the task is making, editing, rendering, animating or exporting a 3D model or scene.
disable-model-invocation: true
---

# Blender & 3D Asset Skills

Full 95-skill pack installed at `~/.agents/skill-packs/blender-skills/<skill>/SKILL.md`.

## How to use
1. For end-to-end 3D pipelines (modeling -> materials -> optimization -> export), read `~/.agents/skill-packs/blender-skills/blender-director/SKILL.md` first.
2. For focused tasks, read only the matching sub-skill's `SKILL.md` from `~/.agents/skill-packs/blender-skills/` (do not load all skills).
3. For quick headless/programmatic `.glb` 3D assets without opening Blender, use Sculta (the new name of forma-3d; the `forma-3d` package is deprecated): `npx -y sculta-3d@0.5.0 eval --strict --out model.glb script.sculta`.
4. **Bob** (`github.com/Bndrwe/bob`, MIT; v1.3 tested 2026-12-24 on Apple Silicon, where upstream calls the native build experimental): agent-first modeler for quick low-poly props, kits and preview renders. Separate install: download a pinned release, check it against `SHA256SUMS`, and don't pipe the upstream installer, which always takes the latest. Check `command -v bob` first, then run `bob spec`. Use `unwrap()` so parts carry UVs. **For Roblox export FBX** with the separate `bob-fbx` binary: `bob-fbx eval --strict --scene --out x.fbx x.pipe` (without `--scene`, multi-part models lose parts). In a crate test the FBX reached Blender watertight with hinge pivot, UVs and colours intact, while Blender showed the GLB with split edges. Procedural materials (wood grain and so on) do not export, only the flat colour; bake or paint textures in Blender if needed. Attach trim to the part it moves with (lid trim on the lid). Roblox Studio import is still untested. Pick: Sculta for parametric/CAD shapes and STEP files; Bob for simple props; Blender for rigs, textures and final hero meshes.
5. **Cycles renders on the CPU unless told otherwise.** On a machine with a supported GPU, set the scene device to GPU before the first render in every new Blender session or file, then read the setting back. With the Blender MCP, use its render `configure` action with `device: GPU`; in a script, set `scene.cycles.device = "GPU"`. The first GPU render after a Blender or macOS update can spend a few minutes compiling shaders: let it finish, don't restart it or switch to CPU.

## Asset spec (put in every game-asset brief)
- **Scale and axes:** real size in target units, origin, forward and up axes.
- **Budget:** max triangles, texture size and material count. For Roblox, check the current import limits in the official docs first; mobile sets the budget.
- **Maps:** PBR base color, normal, roughness, metallic. Put scratches and engravings in the maps, not the geometry.
- **Parts:** separate named objects for anything that moves, correct pivots, empties for attachment points.
- **Output:** `.glb` or `.fbx` plus the `.blend`, and side and three-quarter renders beside the reference. Render, compare, fix the worst mismatch.
- **Roblox lighting:** use Lighting, Atmosphere and `SurfaceAppearance`. Custom renderer features (SSGI, parallax occlusion, virtual texturing) are not available.

## One render at a time
Parallel renders share one GPU, so they finish no sooner and each holds its own memory. Before a Cycles render, take the machine-wide slot:

1. `python3 ~/.agents/skills/blender-3d/render_slot.py acquire` prints an id. Exit 75 means another agent is rendering: do other work, then try again.
2. Render. Group the cameras you need into one call. Send calls that don't need the images before the render, not queued behind it.
3. `python3 ~/.agents/skills/blender-3d/render_slot.py release <id>`, also when the render fails.

The slot expires after 15 minutes. For a longer job, pass `--ttl SECONDS`. Modeling, exports and viewport previews don't need it.

## Available sub-skills (95)
analog-found-footage-horror, animation, anime-style, apocalypse-worlds, archviz, asset-optimization, biome-worlds, blender-director, blender-modeler, body-horror-style, brutalist-mood, camera-cinematography, cartoon-style, character-archetypes, character-artist, chibi-style, cloth-sim, collision-proxy, comic-book-style, compositing, cosmic-eldritch-horror, cozy-wholesome-mood, creature-artist, dark-gritty-mood, dream-surreal-mood, dream-weirdcore-style, environment-artist, export-pipeline, fantasy-worlds, folk-horror-style, frutiger-aero-style, genre-action-combat, genre-card-party-idle, genre-metroidvania-roguelike, genre-narrative-vn, genre-open-world-sandbox, genre-puzzle-platformer, genre-racing-sports, genre-rpg, genre-shooter, genre-soulslike, genre-stealth, genre-strategy-sim, genre-survival, geometry-nodes, godot-export, hair-groom, hand-painted-style, hard-surface, hd-2d-style, historical-worlds, horror-style, indie-horror-aesthetics, isometric-style, lighting, liminal-space-style, lod-pipeline, lookdev, lowpoly-style, manga-style, mascot-puppet-horror, materials, meshy-3d, minimalist-style, neon-retrofuturism, noir-style, painterly-style, physics-sim, pixel-art-style, procedural-modeling, prop-artist, psx-horror-style, qa-review, realistic-style, rendering, retopology, retro-16bit-style, retro-8bit-style, rigging, scene-assembly, sci-fi-punk-worlds, sculpting, set-dressing, stop-motion-craft-style, stylized-style, texture-workflow, unity-export, unreal-export, uv-workflow, vector-style, vegetation-artist, vehicle-artist, vfx-fx, visual-console-eras, voxel-style
