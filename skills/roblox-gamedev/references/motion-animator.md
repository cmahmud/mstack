# Motion Animator (Studio animation plugin)

- Store: https://create.roblox.com/store/asset/79479827217305/Motion-Animator . Docs/thread: https://devforum.roblox.com/t/5041580 (by Chahier; checked 2026-12-22).
- Free during beta; the author plans to charge later. **The owner installs it.** Agents never buy or install plugins.
- **Status: agent connection not tested here.** Setup is in Studio under Motion's timeline: `?` > `Agents`. Show the owner those steps and get an OK before adding any MCP server or running any command from it.

## Use it for
Keyframing rigs or properties, IK and foot planting, retargeting, rigging and weight painting, secondary motion (dynamics), and cutscenes with camera, sound and effects. For a simple stock motion, try Studio's `generate_animation` or an existing animation first.

## Rules
1. **Save a version of the place before opening Motion.** It clears Studio's undo/redo history when it takes or releases control and when an animation is saved, renamed or deleted, including unrelated edits.
2. One agent at a time. No other Studio edits while Motion has control.
3. Motion saves live in `ServerStorage/MotionAnimations`, so save the place too.
4. Export to `AnimSaves` for review. **Publish to Roblox is an upload: owner approval every time.**
5. Best agent jobs: rig setup, IK chains, dynamics, blocking and cleanup. The owner judges the final feel.
6. Done means: played on the real rig at game speed; no foot sliding, joint pops or clipping; loop seam checked; priority and looping set.
