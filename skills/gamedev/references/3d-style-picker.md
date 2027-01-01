# 3D style picker

Use when an expensive game, hero prop set, or trailer has no agreed art style and the user wants to pick. Skip for quick prototypes or when creative judgment was delegated. Pick 2 or 3 that fit, show the same object in each on a clickable choice page, let the user choose, then write the choice into the game brief. Never mix styles in one game by accident.

| Style | What makes it read | Starting palette | Works in Roblox? |
|---|---|---|---|
| Low poly | Flat faces, strong tapered silhouette, few colours | `#E03923 #FFE2A7 #71665C #211C20` | Yes, cheap on phones |
| Voxel / blocky | Everything built from cubes, stepped edges | `#5495F1 #9BD72A #A86041 #55DFEC` | Yes; merge cubes, watch part count |
| Vinyl toy | Oversized round head, smooth glossy plastic, tiny highlights | `#FF91BE #FB435D #6AE9EF #FFD671` | Yes; smooth meshes, low roughness |
| Mecha | Armour panels, visible round joints, one glowing accent | `#0C1125 #F67B31 #95DAFF #B8AAA5` | Yes; separate parts per joint |
| Neon wireframe | Dark body, glowing grid lines, loose light strands | `#161234 #30E8FD #FF54AD #8452F7` | Partly; Neon parts or a grid texture |
| Pixel art 3D | Low-resolution image, dithering, about 24 colours | `#E86B3D #58C447 #2E70CC #FFD154` | Textures only; the full look needs a screen shader |
| Thermal | Heat colours by brightness, cool dark world | `#1D0B54 #A31978 #F5681D #FFF3A8` | Mostly thumbnails and trailers |
| Riso print | Two inks, halftone dots, slight misprint | `#FF4066 #18348C #F6EEDC #6E265A` | Thumbnails and trailers |
| Engraving | Wavy ink lines and cross-hatching on cream | `#161519 #52504C #B5B0A3 #F4EFE2` | Thumbnails and trailers |
| ASCII terminal | Green glyphs, scanlines, dark vignette | `#030B06 #145C32 #3CFF88 #E8FFF0` | In-game screens and trailers |

**Prompt shape:** subject + 2 or 3 shape rules from the table + surface and shading + setting + the four colours. Example: "A supply crate, flat-shaded low poly, tapered silhouette, sharp wedges, on dry sand under a red sun, using these four colours."

The Roblox column is our own judgement, not tested. Deeper recipes: the matching `*-style` folders in `~/.agents/skill-packs/blender-skills/`. Styles and colours from a post by @Demetrius_Grego on X, reworded.
