# Outcome-oriented engineering playbooks (candidates)


## Shared contract

Every playbook below uses the same rules.

- **Baseline first.** Measure before any edit and record the exact command, machine state, commit SHA and n.
- **Before/after on the same harness.** Use the same command, inputs and machine. Use n ≥ 3 for timings and report the
  median and spread, per pstack `benchmark-checklist`.
- **The outcome metric is the goal; diff size is not.** No LOC-reduction or speedup targets. A change that deletes
  behavior, skips or weakens a test, or narrows an assertion fails, whatever it saves.
- **The tests are the contract.** Test files can gain cases but cannot lose them. Removing or renaming a test needs a
  one-line reason the reviewer accepts.
- **Evidence block.** Every result ends with: baseline, after, delta, command, n, what was not measured, and the
  verification run (pstack `principle-prove-it-works`).
- **Routing.** Normal routing applies. Mistral workers go through `mistral_pace.py`. An independent model reviews substantial changes.
  At most two review rounds.
- **Deterministic parts.** Measuring, test runs and evidence aggregation belong in scripts or a native T3 workflow.

## 1. Performance profiling and optimization

- **Trigger:** a user-visible latency or resource complaint, or a measured regression.
- **Baseline:**
  - A profiler capture of the real path: Instruments or `xctrace` for Swift; Chrome DevTools performance trace or
    `node --cpu-prof` for web.
  - Plus a repeatable timing script, n ≥ 5.
- **Steps:**
  1. Find the limiter from the profile, not from reading code (`benchmark-checklist` Q1).
  2. Make one change per hypothesis.
  3. Re-measure each change.
  4. Keep only changes that move the metric beyond the noise.
- **Guardrails:**
  - No caching that changes semantics.
  - No disabled validation.
  - Equal outputs on a golden input set, before and after.
- **Reuse:**
  - pstack `benchmark-checklist` and `principle-explain-the-number`.

## 2. CI acceleration

- **Trigger:** CI wall time or queueing is the bottleneck.
- **Baseline:**
  - Last 20 runs: wall time per job and the cache hit rate.
  - The critical path, from `gh run view --json jobs`.
- **Allowed changes:**
  - Caching keyed on lockfiles.
  - Parallelising independent jobs.
  - Test sharding with the same test set.
  - Path filters only where a job is provably unaffected.
- **Forbidden:**
  - Dropping jobs or platforms.
  - `continue-on-error`.
  - Lowering coverage gates.
  - Skipping tests.
- **Evidence:**
  - The same commit run before and after, n ≥ 3.
  - Test count and names identical. Compare `--list` output.
- **Reuse:** pstack `fix-ci` for failures. A deterministic workflow step to collect run timings.

## 3. Code simplification and abstraction removal

- **Trigger:** a reviewer or `thermo-nuclear-code-quality-review` flags indirection with one caller, dead code, or
  duplicate paths.
- **Baseline:**
  - The full test suite green.
  - Public API surface listed (exports, CLI flags, schemas).
- **Steps:**
  1. Inline single-use abstractions.
  2. Delete code that is unreachable: prove it with grep, the type checker or coverage, not intuition.
  3. Merge duplicates behind the existing tests.
- **Guardrails:**
  - Public API unchanged unless the plan says so.
  - Tests are not edited, except to delete tests of deleted private helpers, with reasons.
  - LOC is reported but never targeted.
- **Reuse:** pstack `principle-subtract-before-you-add`, `deslop`, `thermo-nuclear-code-quality-review`; a separate model for review.

## 4. Regression-proof refactoring

- **Trigger:** a structural change, such as a module split, a rename or a dependency swap.
- **Baseline:**
  - Characterization tests on current behavior, written before the refactor and committed separately.
  - Golden outputs where there are pure functions.
- **Steps:**
  1. Commit the characterization tests.
  2. Refactor in verifiable units (pstack `principle-sequence-verifiable-units`).
  3. Run the full suite after each unit.
- **Evidence:**
  - The characterization commit passes on both the old and the new code.
  - The diff of public surface is empty or matches the plan.
- **Reuse:**
  - `principle-test-behavior-not-implementation` and `blast-radius`.

## 5. User onboarding optimization

- **Trigger:** drop-off or confusion in first-run flows.
- **Baseline:**
  - A scripted walkthrough of the current flow on a device or browser.
  - Record step count, taps or keystrokes to the first value moment, time on a scripted path, and every blocking error
    or permission prompt.
  - Capture screenshots per step.
- **Steps:**
  1. Remove steps that do not gate a requirement.
  2. Defer permissions to the point of use.
  3. Prefill what the system already knows.
- **Guardrails:**
  - Legal, consent and privacy steps stay.
  - No dark patterns.
  - Accessibility is unchanged or better: VoiceOver or axe pass.
- **Evidence:** a before/after step table and screenshots of the same scripted path.
- **Reuse:** `impeccable` (audit/critique) and the project verify skill.
- **Device runs:** T3 device tools (`device_open` plus agent-device).

## 6. Cross-platform feature and visual parity

- **Trigger:** a feature ships on one platform first, or a visual drift report.
- **Baseline:**
  - A parity matrix: feature × platform × state, covering empty, loading, error, long text, dark mode and large type.
  - Screenshots at fixed sizes for each cell.
- **Steps:**
  1. Fix behavior gaps first, with tests per platform.
  2. Then fix visual gaps against DESIGN.md tokens.
- **Evidence:**
  - The matrix filled with pass/fail and screenshot paths.
  - Visual diffs reviewed by a model that did not implement the change.
- **Reuse:**
  - `impeccable`, DESIGN.md and the frontend profile (`FRONTEND_PROFILE.md`).

## 7. Mobile device installation and testing

- **Trigger:** any change to a mobile build, signing, entitlements or a device-only API.
- **Steps:**
  1. Build.
  2. Install on a simulator or emulator through T3 device tools (`device_list`, then `device_open`, then the returned
     agent-device command).
  3. Launch.
  4. Run the project's scripted path.
  5. Capture screenshots and logs.
- **Rules:** use `simctl` and `adb` only for builds, installs and logs. All interaction goes through agent-device, as T3
  device rules require.
- **Evidence:** device model and OS, build number, the scripted path result, and screenshots. Note any flaky step with
  its reproduction rate (n ≥ 5).

## 8. Checkout and interaction friction reduction

- **Trigger:** a purchase or high-value flow with abandonment, or excess taps.
- **Baseline:**
  - A scripted path to purchase in a sandbox (StoreKit test config or a payment-provider test mode). Never use real
    payments.
  - Record taps, screens, wait states and error recoveries.
- **Guardrails:**
  - Price, terms and cancellation disclosures stay visible.
  - No pre-checked upsells.
  - Payment idempotency is untouched unless separately planned and reviewed.
- **Evidence:** Compare tap and screen counts on the same path. Include the sandbox receipt and UI test result.
