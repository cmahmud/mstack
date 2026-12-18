# mstack model configuration for T3. One line per role.
# Coarse-boundary 4-model frontier stack + DeepSeek bulk overflow:
#   Plan / architecture:          Claude Opus 5.5 (medium ONLY — planner/orchestrator only, never high+)
#   Primary eng / debug / review: GPT-6.3 Astra (medium & low)
#   UI / frontend / repo impl:    Gemini 4 Neon (low/medium)
#   Everyday / subagents / fast:  Gemini Helium (low/medium/high — low: swarm/bounded, medium: research/general/low review, high: complex impl/critical/escalation)
#   Bulk / overflow:              pi/mistral-api/deepseek-v4-1-flash-1017 (high; payg=False)
#                                 or opencode/deepseek-v4.1-flash-free (variant=low|high, 1214 Free)
# Off automatic routing: Opus high+ (never use), Sonnet, Haiku, Luna, GPT-6.2, Gemini Carbon/Hydrogen.
# defaults: 3
# budget: small (medium)
feature, refactoring: antigravity/gemini-helium thought_level=high
bug-fix: codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default
perf-issue: codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default
hillclimb: antigravity/gemini-4-neon thought_level=medium
planning and architecture: claudeAgent/claude-opus-5-5 effort=medium
arena runners: codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default, antigravity/gemini-helium thought_level=high
arena cross-judge pool: codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default, antigravity/gemini-helium thought_level=medium
swarm workers: antigravity/gemini-helium thought_level=low
interrogate reviewers: codex/gpt-6.3-astra reasoningEffort=medium serviceTier=default, antigravity/gemini-helium thought_level=high
session hook: off
