# Free game art (game-assets)

Finds free models, textures, skies, sprites, UI, icons, sounds and music, checks each license and writes the credits. Use it before modeling a common prop from scratch. Tool: [Rare-Works/game-assets](https://github.com/Rare-Works/game-assets), MIT, pinned to 0.68.0 (tested 2026-12-25). Run it as a command, don't add its MCP server. Don't use `@latest`: it changes daily, so test a new version before moving the pin.

```sh
export GAME_ASSETS_NO_UPDATE_CHECK=1
uvx --python 3.12 game-assets@0.68.0 search "snowmobile" --kind model --limit 12
uvx --python 3.12 game-assets@0.68.0 preview <id> <id> -o /absolute/path/options.png
uvx --python 3.12 game-assets@0.68.0 place <id> <slot-name> --project <game folder> --engine roblox
```

`--kind`: model, texture, hdri, sprite, tileset, background, ui, audio, font, effect, voice, animation. `--no-ai` leaves out art marked as AI-made. `<command> --help` lists the rest.

## Steps
1. Search with short, generic words. Search words go to outside sites, so never include the game's name, private plans or personal details.
2. Preview up to 16 results in one picture and look at it. When the look matters, show it to the user and let them pick.
3. Place only the picks. Files go under `assets/`, with `game-assets.json` and `ASSET_CREDITS.md` beside them. Commit both, and copy source and license into the vault asset register.

## Rules
- **License:** CC0 only by default. Use `--credit` (CC-BY) only if the user agrees to show credits in the game.
- **Brands:** a free license doesn't cover names, logos or product designs. Skip or rework anything that looks like a real brand or another game, and rename the file and its parts.
- **AI-made art:** tell the user when a pick is marked AI-made or AI-written.
- **Keys:** none are needed. Don't ask for or set one unless the user wants Poly Pizza or Sketchfab.
- **Roblox:** max 20,000 triangles per mesh. The user or the approved Studio workflow does the import; uploads and publishing still need explicit owner approval.
- **WebP textures:** search results say `WebP textures`, but `place` doesn't warn about them inside a GLB. Roblox may refuse them, so convert to PNG first.

## Convert WebP textures inside a GLB to PNG
Changing the format and repacking in Blender does not work: the export keeps WebP. Load a saved PNG instead:

```sh
IN=/abs/in.glb OUT=/abs/out.glb TMP_TEX="$(mktemp -d)" blender -b --factory-startup --python-exit-code 1 --python-expr "
import bpy, os
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.environ['IN'])
for n, old in enumerate([i for i in bpy.data.images if i.file_format == 'WEBP']):
    path = os.path.join(os.environ['TMP_TEX'], f'{n}.png')
    old.file_format = 'PNG'
    old.save(filepath=path)
    new = bpy.data.images.load(path)
    new.colorspace_settings.name = old.colorspace_settings.name
    old.user_remap(new)
bpy.ops.export_scene.gltf(filepath=os.environ['OUT'])
"
```

Check that `strings out.glb | grep -c EXT_texture_webp` prints 0, then render it to confirm the textures still show. Tested for GLB output only; the Studio import itself is untested.
