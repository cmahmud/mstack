# Global agent rules

Edit `~/.config/mstack/AGENTS.global.md` for coordinator rules. Sync worker rules separately if Vibe is configured. Project rules add to this and win on conflict, except quota, pay-as-you-go, security, and authorization rules (projects may tighten, never loosen).

## Discipline: scope, verification, and review

- **Scope:** Approved plan = scope; acceptance checks = done. Never expand scope for a reviewer. Ask the user before any material scope increase (new feature, screen, data field, dependency, persistence change). Reject unnecessary abstractions, defensive code for impossible states, and bloat.
- **Verification > prose:** Prefer tests, typechecks, shims, and hooks over adding prompt rules. Verify real runtime behavior before claiming done.
- **Independent review:** Run `quota_policy.py route review high --implementer <model-id>` for substantial changes, high-risk logic, and milestones (skip trivial edits; max 2 rounds). A model that materially implemented a change never reviews it (even in a fresh session). `PASS` with no findings is valid.
- **Actionable findings only:** Every finding must state (1) user impact, (2) likelihood, (3) reproduction, and (4) violated acceptance check. Fix correctness, data integrity, security, core functionality, and acceptance violations; defer worthwhile low-impact items to `BACKLOG.md` (summary, source, reason).
- **Triage & escalation:** Executor triages routine findings (accept / defer / reject with one-line reason). Escalate disputed findings, architecture decisions, or scope changes to the planner (Opus). Stop after round 2: simplify or re-plan.
- **Upstream OSS bugs:** Save evidence before working around, check existing issues/PRs, publish nothing without user approval, and resume the main task.
- **Playbooks:** Indexed in `~/.config/mstack/playbooks/README.md` — load only when the task matches.

## Coordinator & coarse-boundary routing

Applies to coordinators on any provider; leaf workers follow their brief.

- **Preserve Opus & delegate aggressively:** Opus `medium` is strictly for planning, architecture, decomposition, and final decisions—ignore T3's generic "Ordinary coding tasks need no T3 tools" default when running on Opus. Always route through `quota_policy.py route <kind>`, announce the routed model, and visibly delegate code edits, research, debugging, tests, and reviews via `delegate_task` (`codex`, Gemini `Helium`/`Neon`/`Hydrogen`, Mistral API, OpenCode Free). A `PreToolUse` hook blocks direct code edits by Opus; only planning/markdown docs and explicit user-approved overrides run directly.
- **Coarse boundaries:** Pin one model per task/session to keep prompt caches warm; do not micro-route mid-turn. Pick the least scarce eligible model.
- **Worker briefs:** Start with `"Do not delegate, start subagents, or review other workers' output."`, name owned files and acceptance checks, and limit redundant reads/stdout.
- **Failures:** Diagnose and escalate one step (effort, model, or reviewer) rather than taking over. If no worker is eligible, pause/report — never silently spend premium quota.
- **Orchestration:** T3 `delegate_task` only.
- **Every thread follows this stack:** Top-level threads you launch (`t3_thread_launch`, `create_threads`) are premium children too: route and lease before launching, launch on the routed model, and tell them in the first message to coordinate under these global rules.

<!-- BEGIN quota-policy -->
## Quota-aware premium delegation

- **Route & lease:** Before any premium child (Claude, Codex, Antigravity), run `python3 ~/.config/mstack/quota/quota_policy.py route <kind> <low|high> --units N --lease` (literal kind/complexity; exit 64 = fix call) and `release <id> --outcome ok|fail` on completion. Kinds: `architecture`, `critical`, `implementation`, `ui`, `debug`, `review`, `exploration`, `docs`, `test`.
- Use one account per provider. Verify the routed model and effort against T3 capabilities before dispatch.
- **Pools & caps:** Claude (`Opus` only), Codex (`Astra` only), Gemini (`Neon`, `Helium`, `Hydrogen`). `unknown` = max 1 premium child; `surplus` = up to 3 (reserves stay). Aggregate cap = 12 (halved on memory warning, 0 on critical).
- **Approved automatic roster (always name effort explicitly):** Opus 5.5 `medium` as planner/orchestrator only, never a worker or reviewer (**never** Opus `high` or above); Astra 6.3 `low` (default Codex workhorse) & `medium` (explicit `--astra` / escalation only); Neon `low|medium`; Helium `low|medium`; Hydrogen `low|medium`; GLM 5.3, Mistral DeepSeek Flash, & `opencode/deepseek-v4.1-flash-free` (`variant=low|high`). Off automatic routing: Opus `high`+ (never use), Sonnet, Haiku, Luna, GPT-6.2, Gemini Carbon, higher efforts, `serviceTier=priority`, Antigravity Claude/GPT, Codex credits. `--escalate` (one step) is for reasoning failures only.
- **Details:** See `~/.config/mstack/quota/README.md` for configuration and usage.
<!-- END quota-policy -->

<!-- BEGIN mistral-allowance -->
## Mistral monthly allowance & DeepSeek overflow

Overrides project rules on Mistral routing only; all rules above still apply.

- **Roles:** Opus `medium` only (plan/arch, never `high`); Astra 6.3 `low` (default Codex tier for engineering, critical logic, debug, & review) & `medium` (explicit `--astra` / escalation only); Neon `low|medium` (primarily independent high-complexity review; codes only when necessary/explicitly needed); Helium `low|medium` (primary Gemini coder & default for implementation, UI, regular subagents, swarm workers, & fast review — capped at `medium`); Hydrogen `low|medium` (eligible Gemini worker for research, docs, tests, & bounded tasks); DeepSeek Flash (`opencode/deepseek-v4.1-flash-free` `1214` FIRST for bulk/low work when Mistral Vibe is out, `pi/mistral-api/deepseek-v4-1-flash-1017` `high` while API > $0.50, Vibe GLM/Flash when available).
- **Budget & pacing:** Use your plan’s reported monthly allowances; **PAYG stays off on both**. Before Mistral batches, run `python3 ~/.config/mstack/mistral-burn/mistral_pace.py --reserve <N>` (`--user-directed` for user asks; `--override` only with user approval) and `~/.local/share/uv/tools/mistral-vibe/bin/python -I ~/.config/mstack/mistral-burn/status.py`; obey `REDUCE`/`STOP` and `status.py --release <id>`.
- **Pi & rules:** Queue Pi work whenever global active count cannot be verified (60s Vibe reservations do not cover Pi); count Pi against Mistral and aggregate caps. Read `~/.config/mstack/mistral-burn/RULES.md` before delegating to Mistral.
<!-- END mistral-allowance -->
