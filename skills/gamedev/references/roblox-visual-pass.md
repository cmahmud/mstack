# Roblox visual pass

For making a working Roblox game look better. Sources: Roblox docs for lighting and post-processing, checked 2026-12-23. Check `roblox-dev-skill` if an API looks different.

## Method
1. Agree the look first: one reference image or a short style line. Stylized is a valid goal; realistic is not automatically better.
2. Fix 3 to 5 camera spots (spawn, main loop area, one wide view, one interior or night). Capture "before" shots.
3. Work in the order below, **one group at a time**, with the same shots after each. Keep only what clearly helps; undo the rest.
4. Do not change gameplay, collisions, layout or UI readability.

## Order
1. **Style:** `Lighting.LightingStyle` = `Realistic` or `Soft`. Set `PrioritizeLightingQuality` true only if close-up light matters more than view distance. Both are set in Studio, not by a game script. Do not use the deprecated `Lighting.Technology`.
2. **Light:** time of day, `Brightness`, `ExposureCompensation`, `Ambient`, `OutdoorAmbient`, `GlobalShadows`, `ShadowSoftness` (Realistic only).
3. **Sky and reflections:** a `Sky` that fits, then `EnvironmentDiffuseScale` and `EnvironmentSpecularScale` (near 1 makes metal and smooth surfaces look right).
4. **Depth:** `Atmosphere` for haze, `Clouds` if the sky is visible. Players must still see where to go.
5. **Materials:** fitting built-in materials, `MaterialVariant` for reusable looks, `SurfaceAppearance` (color, normal, roughness, metalness) on hero MeshParts. Fix flat, stretched or mismatched surfaces first.
6. **Local lights:** a few that point at goals, shops and paths. Shadows only on the ones that need them.
7. **Finish, lightly:** `ColorCorrectionEffect`, `BloomEffect`, `SunRaysEffect`, `ColorGradingEffect`. `DepthOfFieldEffect` for menus or cutscenes, not normal play.

## Not available or not wanted
- Roblox owns the renderer: no custom anti-aliasing, screen-space effects, HDRI pipeline or shaders. Ignore generic "AAA rendering" prompts that ask for them.
- No built-in motion blur, and full-screen `BlurEffect` is not a substitute.

## Done when
- Before and after shots from the same spots, at high and low graphics quality.
- Frame rate and memory compared before and after on a phone-class device or emulation. Say which; emulation is not proof of real phone speed.
- Text, enemies, pickups and paths are still easy to see.
- The visual critic in `gamedev` has reviewed it: two rounds at most, no "repeat until 9/10" loops.
