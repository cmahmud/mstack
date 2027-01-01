# Map builder

Takes a game map from an idea to a finished, playable place. Use it when the user wants a new map or world, or a full redo of one. For one prop use `blender-3d`; for better lighting on a finished map use `roblox-visual-pass.md`.

Work in order. **Offer checkpoints at each gate, and honor advance approval if the user tells you to proceed** (still check the playable layout before expensive art). If the user already has some of this (a finished map, concept art, a blueprint), start at the first missing step.

Save everything in one folder in the game project, such as `design/map/`, with links in the project's vault if it has one. `vision.md` there is the source of truth, so a new thread can carry on from it.

## 1. Interview → `vision.md`
Read what the project already says first and don't ask about it again. Then ask in rounds of 3 to 5 short questions, each with a recommended answer. Two or three rounds are usually enough. Cover:
- **Gameplay:** what players do here, how many at once, session length, first minute, what brings them back.
- **Map:** the areas, what each is for, how players move (walk, drive, fly), landmarks, secrets.
- **Atmosphere:** feeling, time of day, weather, colors, sounds, games or places they like and why.
- **Limits:** phone or desktop, engine, what must stay, what they don't want.

Write one page: the vision in three sentences, the list of areas, must-haves, must-nots, and 5 to 10 checks the critic will use later. **Gate: user approves the vision.**

## 2. Moodboard
Collect 3 to 5 references per area with source links, plus a palette, materials and light for the whole map. No agreed style yet? Use `3d-style-picker.md`. Show it as one page of pictures, not a list of links. References are for mood and quality only: never copy another game's map, characters or art.

## 3. Concept art and blueprint
- **Concept art:** one wide picture per area, all in the same style, then a close-up only where a detail matters. Use an image tool that's already part of the user's plans. Ask before anything that costs extra or needs a new key. With no image tool, use rough 3D renders. Mark AI-made pictures as concept only.
- **Top-down blueprint:** areas, paths, spawn, landmarks, points of interest, blocked edges and sight lines, with a north arrow, a scale bar and real sizes (studs in Roblox). Write travel times between areas from the game's real movement speed. Draw it as a clean SVG or generated plan with exact sizes; an AI picture can't be measured.

**Gate: user approves the look and the blueprint.** Offer changes per area, so one bad area doesn't restart the rest.

## 4. Playable grey box
Build the whole map from plain blocks at blueprint sizes, with spawn, collisions and the main paths working. No textures or detail. Read `level-design` in `~/.agents/skill-packs/gamedev-skills-selected/` if it's installed.

Play it in the real engine: walk every route, time the trips, check jumps, camera, dead ends, falling out, and whether a new player can tell where to go. Fix the layout now and update the blueprint to match. **Gate: user plays it and approves the layout.**

## 5. Asset list
One table: name, area, how many, size, triangle limit, moving parts, source, license, status. Mark each as **free** (`free-game-art.md`), **build** (`blender-3d`) or **reuse**. Hero pieces first. Set a budget for the whole map as well as each piece, with phones as the limit if the game runs on them.

## 6. Build one area at a time
1. Finish one small area completely first: models, materials, light. **Gate: user approves it as the quality bar.**
2. Then do the other areas to match, replacing grey boxes without moving the approved layout.
3. In each area: models, then materials, then light (`roblox-visual-pass.md` for Roblox), and compare with its concept art. Measure frame rate and triangles after each area, not only at the end.

Modeling can run in parallel with separate files. Only one agent edits the open Studio place at a time. Save a version before each area.

## 7. Critic and polish
Send a fresh reviewer that built none of it. Give it `vision.md`, the concept art, the blueprint and current pictures from fixed spots, plus a play video if there is one. It checks each item from step 1, area by area, and lists what falls short, worst first. Fix, then review once more only if changes were made (skip a second review if round 1 is clean; counts toward the 2-round global cap). If the user wants more than that, suggest polish mode.

Finish with the concept art beside the real thing for each area, the performance numbers, credits for free assets, and what is still weak.

## Always
- Normal routing, leases and effort caps apply. For large maps, note which step is next and roughly how much is left; split across sessions only when needed.
- Uploads, publishing and paid generation need the user's explicit OK each time.
- Don't add areas or features the user didn't approve. Put new ideas in a "later" list in `vision.md`.
