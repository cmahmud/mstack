# Review, Debugging, and Verification Patterns

Load on demand when running a substantial review, debugging a stubborn failure, or designing a project-local verification harness.

## 1. Adversarial review lenses (scale by diff size)

Always state the **Intent** (what the author is trying to achieve) first so reviewers challenge whether the code achieves that intent cleanly rather than inventing new scope.

- **Small (`<50` lines, 1–2 files):** **Skeptic** only.
- **Medium (`50–200` lines, 3–5 files):** **Skeptic + Minimalist**.
- **Large (`200+` lines or architectural):** **Skeptic + Minimalist + Architect**.

### Lenses
- **Skeptic (correctness):** What inputs, states, or ordering break this? What error paths are swallowed? What is assumed instead of proven?
- **Minimalist (simplicity):** What can be deleted without losing the stated goal? Where are abstractions with a single call site or config for hypothetical future uses?
- **Architect (structure):** Where do responsibilities leak across boundaries? What coupling or concurrency assumption will hurt first?

### Verdict format
- `Intent`: one line.
- `Verdict`: `PASS` (no high-severity findings) | `CONTESTED` (reviewers disagree) | `REJECT` (consensus high-severity finding).
- `Findings`: severity, `file:line`, lens, impact/likelihood/repro, concrete fix.
- `What went well`: 1–3 concise items.
- `Lead judgment`: accept / defer / reject per finding with a one-line reason.

## 2. Debugging: suspect state before code

Check in this order before editing application code:
1. **Runtime state** — open quota leases, stale queues, orphaned background tasks/sessions.
2. **Environment** — running processes, ports, tool versions, stale caches.
3. **Config** — invalid JSON/TOML, mismatched model/tier settings, skill frontmatter.
4. **Persistent files** — lock files, temp files, partial writes.
5. **Code** — only after ruling out 1–4. Trace to root cause; never paper over symptoms.

## 3. Structural enforcement & TS/JS anti-slop linting

Before adding a prose rule or memory note, ask: *can a lint rule, hook, or test enforce this instead?*
- For **TypeScript / JavaScript** repos, prefer [`cloudflare/oxlint-config`](https://github.com/cloudflare/oxlint-config) (which absorbed most of `dmmulroy/anti-slop` and is actively maintained) to catch low-evidence patterns, silent catches, and dead fallbacks deterministically at lint time.

## 4. Verification harness shape (for large apps / games)

When creating a project-local verification skill:
- Start with a **`doctor`** check (build freshness, port/process ownership, environment health).
- **Isolate checkouts:** refuse to drive the user's live app instance from a worktree/branch unless explicitly targeted (`--checkout`).
- Split verification into **short per-feature cards** answering four questions: (1) what exists, (2) how a user reaches it, (3) how to drive it with the harness, (4) what usually lies or flakes.
