---
name: testing
description: Use to choose, write or review tests, prove fixes, diagnose flakes and assess coverage or mutation results. Routes examples, generated properties, fuzzing, invariant proofs and browser exploration.
---

# Testing

Find realistic defects. Let software explore variations. Keep confirmed
failures as reproducible regressions.

Open a guide when it could change the next check or how you verify it.
When writing tests, start once you know the assertion and how to reach it.
Revisit the guidance when a new question arises.

## 1. Find the promises

Start with the requested result. Ask what changes, what survives and what
happens on repetition, interruption or reordered replies.
For interacting features or unclear rules, read
[property discovery](references/discovering-properties.md) before choosing tests.

Generate hypotheses freely. Investigate using requirements, callers, types,
code and tests. Keep a one-line contract card per risk. For ambiguous features,
use these two headings in the plan.

- **Required** — pair each assertion with the exact words or caller dependency
  that require it. Check the requested result first.
- **Open questions** — “I don't know” is valid after investigation. Say what
  would settle it. Explore without prescribing outcomes. Keep testing known
  promises. Two features can coexist without a promised interaction.

Check both directions.

- What justifies each assertion? Could a valid alternative fail it?
- For each requirement, which check fails if only that requirement breaks?

## 2. Choose how to search and where to observe

Examples and properties work at any scope. Choose each independently.
Keep examples for named regressions and critical journeys. Convert any
recurring manual check or unwritten release verification into a
repeatable single-command test when automation is feasible, so future
runs inherit it without tribal memory.

- **Examples** for specific cases or small tables. Reuse an existing test when
  it already observes the behavior.
- **Property-based testing** for many values, histories or schedules with a
  simple rule. Load `property-based-testing`. For instance, vary the order of
  saves and replies while checking which revision survives.
- **Fuzzing** when coverage feedback helps explore input variations, such as
  file formats with many parsing branches. Load `fuzzing` to assess the
  target, expected results, engine and budget. Consider readers without writers.
- **Invariant proofs** when a self-contained state machine, budget, cap, quota,
  rate limit, ledger, workflow transition, or access policy has invariants that
  must hold across every run. Load `gdp-wired` (`gdp-wired-cli check` on shipped
  code, or dev-dependency proofs in TypeScript).

Record the choice on the card. Follow project standards. If a specialist
is unavailable, name the gap and continue useful checks.

Use the narrowest surface that can expose the defect. Test through the actual
artifact or journey when its wiring matters. Replace only unrelated or unsafe
dependencies and account for lost realism.

### Writing tests

- [Integration and contracts](references/integration-and-contract.md) for database, service, queue, file or wire boundaries.
- [Browser journeys](references/e2e.md) for scripted journeys and Bombadil exploration of UI health or interaction sequences. For terminal interfaces see the [terminal note](references/e2e.md#terminal-interfaces).
- [JavaScript and TypeScript](references/javascript-typescript.md) or [Rust](references/rust.md) for language-specific execution decisions.
- Load an installed `tdd` skill when the user requests test-first sequencing.

### Reviewing existing tests

- [Adversarial audit](references/adversarial-test-audit.md) to challenge what an existing test would catch, especially generated or suspicious tests.
- [Suite maintenance](references/test-suite-maintenance.md) for flakes, coverage, mutation results, quarantine or removal.

**Ready when** the chosen search can reach the risk and the observation can expose it.

## 3. Prove the check works

Use project conventions. Derive expectations independently from the contract,
a worked example or a simpler model. Control relevant time, order, locale and
external responses. Check the meaningful result, including any promised recovery.

Run against the bug or before implementation, then against the fix. For existing
behavior use an available mutation tool or a safe, temporary wrong implementation.
Check that the intended assertion fails for the right reason. Restore all
temporary changes. If impractical, record the untested defect and constraint.

**Ready when** each check demonstrably distinguishes the wrong result or
its limit is clear.

## 4. Verify the results

Return here from every branch. Run focused checks while iterating. On the final
patch confirm collection, rerun affected checks and run required project gates.
Inspect the diff after any command that rewrites files. Recheck affected claims.

Recheck both directions. Remove any pass condition that assumes an answer
to an open question.

Use the [evidence audit](references/closing-evidence.md) to assess failed,
skipped, flaky, empty or already red runs, or to verify multiple claims
against the final results. Keep commands and limitations. A passing subset
cannot clear a failure elsewhere.

**Done when** every risk has current evidence or an explicit limitation, all
changed paths are accounted for and no deliberate defect remains.
