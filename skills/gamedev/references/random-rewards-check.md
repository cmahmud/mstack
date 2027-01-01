# Random rewards check (simulate before tuning)

Use for anything rolled: cases, crates, eggs, drops, upgrade chances, trade-ups. It finds unlucky-player pain and money exploits that averages hide. It does not prove fun, pacing or real player behaviour; use `roblox-gameplay` for those.

## Steps
1. **Roll with the game's own code.** Run the real roll and reward modules in `rbx-headless` with a fixed seed. If you must copy the odds into a script, say so and check them against the live config first.
2. **Control.** Confirm the simulated odds match the configured odds, then run once with one odd deliberately wrong. The check must catch it.
3. **Three players:** careful (best value choices), average, and wasteful (opens the flashiest thing at once). Same starting save and same time budget.
4. **Runs:** Size trial count to the question and budget (e.g., 1,000–10,000 for quick checks; higher or seeded parallel runs only when testing sub-1% drops). Keep the wrong-odds control and unlucky-player checks.
5. **Report spread, not just the average:** median, unluckiest 5% and 1%, luckiest 5%, for:
   - opens and minutes until the first good reward
   - longest losing streak
   - money after 10, 30 and 60 minutes, and share of players who go broke or get stuck
   - value back per coin spent, for each case and for any open, sell, trade-up or reopen loop

## Flags
- Any repeatable loop that returns more than it costs: exploit, fix first.
- Unluckiest 1% stuck with nothing to do: add a floor, pity counter or free income.
- Median far below average: a few jackpots are hiding a poor normal experience.
- One case or strategy beats all others at every stage: the rest are dead content.

Change one number at a time, rerun with the same seeds, and show before and after. Real odds shown to players must match the code; for anything bought with Robux, check Roblox's current paid random item rules before shipping.

Idea adapted from `game-balance-check` in NVlabs/Skill2Env (Apache-2.0), rewritten.
