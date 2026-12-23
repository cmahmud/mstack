# First 10 minutes check

Use when building or changing a game's opening, before paid ads, or when new players leave early. Source for the API: Roblox funnel events docs, checked 2026-12-23.

## Design check (play it as a brand-new player, on phone controls)
- First real action within seconds, first reward within the first minute. No long intro, no wall of text.
- Always one obvious next step, shown in the world (arrow, glow, marker) more than in text.
- Unlock systems one at a time. Shops, prestige, pets and codes stay hidden or quiet until they matter.
- No popups, purchase prompts or group prompts before the player has had fun.
- Something new to look forward to around minutes 3, 7 and 10.

These are starting points to test, not proven numbers.

## Tracking
1. **Steps:** 5 to 8 onboarding steps tied to real actions, step 1 on `PlayerAdded`:
   `AnalyticsService:LogOnboardingFunnelStepEvent(player, step, stepName)`
2. **Time:** for first-time players only, a second funnel for still playing at 1, 3, 5, 7 and 10 minutes:
   `AnalyticsService:LogFunnelStepEvent(player, "FirstSession", sessionId, step, stepName)`
3. Log from the server, when the server itself sees the action. Never log a step just because a client said so.
4. Logging a later step marks earlier ones complete, so keep steps strictly in order.
5. Events only send from a published game, not Studio. Publishing needs the owner's approval. In Studio, test the step logic with a stand-in logger.
6. Results: Creator Hub, Analytics, Funnel. Set the date range to start after the latest change to the steps.

## Reading it
- Fix the biggest single drop first. Match the time drop to the step players were on.
- Change one thing, then compare a similar group (same traffic source, similar size).
- Under about 100 new players, treat it as a hint. Ad traffic and friends behave differently, so do not mix them.
- One public example (115 new players, Dec 2026): still playing were 78% at 1 minute, 54% at 3, 38% at 7 and 19% at 10. It is one game, not a target.
- Do not buy more ads while one early step is losing a large share of players.
