# Polish mode

A long, picky visual pass for work that really matters: a game's main map, a hero model, a trailer, a landing page. Run it when the user says "polish mode" or replies "yes" to an offer. Never start it on your own; suggest it in one line at most.

Adapted from a prompt shared by [@Voxyz_ai](https://x.com/Voxyz_ai/status/2136507271966564771).

## Limits
- **Time:** one hour, unless the user names another limit. Save the start time (`date +%s`) and check it before each round. Reserve roughly the last 10–15% (up to 10 minutes for a 1-hour run) for the final render and report.
- **Usage:** normal routing, leases and effort caps apply. Polish mode never raises effort, adds paid usage or skips an approval. If the router says to pause, stop and report.
- **Scope:** make what was asked for look and feel better. No new features, screens or content types. Publishing and uploads still need approval.
- **Safety copy:** before starting, save a version to go back to (a commit, a saved `.blend`, or a place file copy).

Make the creative calls yourself. Stop to ask only if something is blocked, needs approval or would change the scope.

## Steps
1. **References.** Study 1 to 6 pictures of the real thing (fewer for short sessions). Write down what makes it look right: shape, scale, materials, light, small details. Use them for quality only, and don't copy another game's art.
2. **Rough version.** Get the whole thing working end to end before polishing any part.
3. **Look and fix, again and again.** Most of the time goes here. Each round:
   - Render or screenshot the same views with quick settings, then zoom in on the corners and the background too.
   - Compare with the references and list what looks wrong, worst first. Fix the worst and look again.
   - **Motion:** compare back-to-back frames for flicker, popping, sliding and strange movement.
   - **Interactive:** play it like a real player, including turning around, bumping into things and trying the edges. For Roblox, do this in Studio.
   - **Rebuild rule:** if a part still looks off after three fixes, throw it out and build it another way.
4. **Fresh critic.** Halfway through, treat the work as a first draft. Route a reviewer that didn't build it, give it only the request, the references and the current pictures or frames, and ask for the worst problems. Fix them. Repeat once near the end if changes were made and time allows (counts toward the 2-round global cap).
5. **Final version.** Render at full quality, following the render rules in `blender-3d`. Look at that final file too, and check it still runs and stays in budget (triangles, frame rate, file size).

## Brief for the worker
Give the worker steps 1 to 3 and 5, the time left, the owned files and the budget, plus: `Aim for work that someone who does this for a living would be impressed by. Make visuals look better.` The coordinator runs step 4.

## Report
Show before and after pictures. Say how long it took, how many rounds ran, what is still weak and what couldn't be checked.
