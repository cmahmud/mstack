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
4. **Bob** (`github.com/Bndrwe/bob`, MIT; v1.3 on Apple Silicon, where upstream calls the native build experimental): agent-first modeler for quick low-poly props, kits and preview renders. Separate install: download a pinned release, check it against `SHA256SUMS`, and don't pipe the upstream installer, which always takes the latest. Check `command -v bob` first, then run `bob spec`. Use `unwrap()` so parts carry UVs. **For Roblox export FBX** with the separate `bob-fbx` binary: `bob-fbx eval --strict --scene --out x.fbx x.pipe` (without `--scene`, multi-part models lose parts). In a crate test the FBX reached Blender watertight with hinge pivot, UVs and colours intact, while Blender showed the GLB with split edges. Procedural materials (wood grain and so on) do not export, only the flat colour; bake or paint textures in Blender if needed. Attach trim to the part it moves with (lid trim on the lid). Roblox Studio import is still untested. Pick: Sculta for parametric/CAD shapes and STEP files; Bob for simple props; Blender for rigs, textures and final hero meshes.
5. **Free models and textures:** read `~/.agents/skills/gamedev/references/free-game-art.md` and run its search before modeling a common prop from scratch. It covers Kenney, Quaternius, Poly Haven, ambientCG and more, and records source and license per asset.

## Renders: GPU, one at a time, small drafts, long jobs in the background
1. **Use the GPU.** Cycles renders on the CPU unless told otherwise. In every new Blender session or file, call `render` with `action: "configure"`, `engine: "CYCLES"`, `device: "GPU"` and read the reply: a warning about the compute device means it will still use the CPU. In a script, also set the Cycles preferences' `compute_device_type` (`METAL` on a Mac), call `get_devices()`, enable the GPU device, and check that `has_active_device()` is true; `scene.cycles.device` alone can say `GPU` while the CPU does the work. The first GPU render after a Blender or macOS update can spend a few minutes compiling shaders: let it finish.
2. **Take the render slot.** Parallel renders share one GPU, so they finish no sooner and each holds its own memory. `python3 ~/.agents/skills/blender-3d/render_slot.py acquire` prints an id; exit 75 means another agent is rendering, so do other work and retry. Release it with `render_slot.py release <id>`, also when the render fails. The slot expires after 15 minutes: for a background job use `acquire --ttl 2100` and release only when `status` says the job has ended. Modeling, exports and viewport previews don't need it.
3. **Draft first.** While shape, camera or lighting is still changing, render at `samples: 24`, `resolution: [1120, 630]` and only the cameras you changed. Past sessions took about 7 s per draft against 39 to 109 s at full quality. Save full quality for the final pass.
4. **Several cameras, frames, or 48+ samples:** call `render` with `action: "start"`. It returns a `job_id` while Blender keeps working. Check with `action: "status"` and that `job_id`. Don't edit the scene or quit that Blender instance until the job ends.
5. **To be woken when it finishes,** run a capped wait on the last output file with Bash `run_in_background: true`, then check `status`: `for i in $(seq 1 360); do [ -s "$LAST" ] && break; sleep 5; done`. A failed render never writes its file, so the cap matters. Use a new output folder each time, or an old image ends the wait early.
6. **Don't queue readers behind a render.** A contact sheet or image read sent in the same batch waits for the whole render.

## Big or detailed models (buildings, vehicles, hero props; any tool)
1. **References first:** one main picture plus a sheet with front, side, back and top views. If the user gave none, make or find them, and state the triangle limit before building.
2. **Rough version of the whole thing,** then at least three rounds: render the same views, compare with the references, list the mismatches, fix the worst ones. Passing `--strict` or a watertight check doesn't mean it looks right.
3. **Stay in budget:** count triangles each round and reuse repeated parts. Split anything over the engine's per-mesh limit.
4. **Finish** with the last renders beside the references and say what is still weak.

## Characters & complex hero models (sculpt -> retopo/bake -> rig)
1. **High-poly first:** For characters, creatures, or complex organic shapes, sculpt high-poly first (dense quads/subdivisions) to lock silhouette and style before worrying about game topology; for hard-surface hero weapons/vehicles, use SubD + Bevel + Boolean cuts instead of un-beveled primitive stacks.
2. **Retopo & bake:** Project the high-poly detail onto a clean low-poly game mesh and bake **Normal, AO, and PBR maps** (keep higher poly density for first-person viewmodels, leaner for distant third-person props).
3. **Animation-ready rigging:** Tell the retopo pass up front if the mesh will be skinned/rigged so bending joints (elbows, knees, neck, shoulders) get even deforming **quad edge loops**, then test multiple extreme poses and fix seam/weight pinching before export.

## Asset spec (put in every game-asset brief)
- **Scale and axes:** real size in target units, origin, forward and up axes.
- **Budget:** max triangles, texture size and material count. For Roblox, check the current import limits in the official docs first; mobile sets the budget.
- **Maps:** PBR base color, normal, roughness, metallic. Put scratches and engravings in the maps, not the geometry.
- **Parts:** separate named objects for anything that moves, correct pivots, empties for attachment points.
- **Output:** `.glb` or `.fbx` plus the `.blend`, and side and three-quarter renders beside the reference. Render, compare, fix the worst mismatch.
- **Roblox lighting:** use Lighting, Atmosphere and `SurfaceAppearance`. Custom renderer features (SSGI, parallax occlusion, virtual texturing) are not available.

## Available sub-skills (95)
analog-found-footage-horror, animation, anime-style, apocalypse-worlds, archviz, asset-optimization, biome-worlds, blender-director, blender-modeler, body-horror-style, brutalist-mood, camera-cinematography, cartoon-style, character-archetypes, character-artist, chibi-style, cloth-sim, collision-proxy, comic-book-style, compositing, cosmic-eldritch-horror, cozy-wholesome-mood, creature-artist, dark-gritty-mood, dream-surreal-mood, dream-weirdcore-style, environment-artist, export-pipeline, fantasy-worlds, folk-horror-style, frutiger-aero-style, genre-action-combat, genre-card-party-idle, genre-metroidvania-roguelike, genre-narrative-vn, genre-open-world-sandbox, genre-puzzle-platformer, genre-racing-sports, genre-rpg, genre-shooter, genre-soulslike, genre-stealth, genre-strategy-sim, genre-survival, geometry-nodes, godot-export, hair-groom, hand-painted-style, hard-surface, hd-2d-style, historical-worlds, horror-style, indie-horror-aesthetics, isometric-style, lighting, liminal-space-style, lod-pipeline, lookdev, lowpoly-style, manga-style, mascot-puppet-horror, materials, meshy-3d, minimalist-style, neon-retrofuturism, noir-style, painterly-style, physics-sim, pixel-art-style, procedural-modeling, prop-artist, psx-horror-style, qa-review, realistic-style, rendering, retopology, retro-16bit-style, retro-8bit-style, rigging, scene-assembly, sci-fi-punk-worlds, sculpting, set-dressing, stop-motion-craft-style, stylized-style, texture-workflow, unity-export, unreal-export, uv-workflow, vector-style, vegetation-artist, vehicle-artist, vfx-fx, visual-console-eras, voxel-style
