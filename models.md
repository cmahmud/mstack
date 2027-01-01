# mstack model configuration for T3. One line per role.
# Coarse-boundary frontier stack + DeepSeek bulk-first overflow:
#   Plan / architecture:          Claude Opus 5.5 (medium ONLY — default planner/orchestrator; Opus 5.6 medium only as bounded specialist subagent, never high+)
#   Primary eng / debug / review: GPT-6.3 Astra (low DEFAULT; medium via --astra / escalation only)
#   Primary Gemini coder / UI:    Gemini Helium (low/medium — capped at medium; default for regular subagents & swarm)
#   Gemini research / workers:    Gemini 4 Hydrogen (low/medium — research, docs, tests, bounded parallel workers)
#   Independent review (Gemini):  Gemini 4 Neon (medium — reserved mainly for review; codes only when necessary)
#   Bulk / low-complexity FIRST:  opencode/deepseek-v4.1-flash-free (variant=low|high, 1214 Free)
#                                 or pi/mistral-api/deepseek-v4-1-flash-1017 (high; payg=False)
# Off automatic routing: Opus high+ (never use), Sonnet, Haiku, Luna, GPT-6.2, Gemini Carbon.
# defaults: 3
# budget: small (medium)
feature, refactoring: antigravity/gemini-helium thought_level=medium
bug-fix: codex/gpt-6.3-astra reasoningEffort=low serviceTier=default
perf-issue: codex/gpt-6.3-astra reasoningEffort=low serviceTier=default
hillclimb: antigravity/gemini-helium thought_level=medium
planning and architecture: claudeAgent/claude-opus-5-5 effort=medium
arena runners: codex/gpt-6.3-astra reasoningEffort=low serviceTier=default, antigravity/gemini-helium thought_level=medium
arena cross-judge pool: codex/gpt-6.3-astra reasoningEffort=low serviceTier=default, antigravity/gemini-4-neon thought_level=medium
swarm workers: antigravity/gemini-helium thought_level=low
interrogate reviewers: codex/gpt-6.3-astra reasoningEffort=low serviceTier=default, antigravity/gemini-4-neon thought_level=medium
session hook: off
