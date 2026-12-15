---
name: testing
description: Use to choose, write or review tests, prove fixes, diagnose flakes and assess coverage or mutation results. Routes examples, generated properties, fuzzing and browser exploration.
---

# Testing

Find a realistic way the change could be wrong. Choose the smallest test that
would tell the difference. Let software explore variations and keep confirmed
failures as reproducible regressions.

## 1. Find the promises

Inspect the request, callers, types, relevant code and existing tests. For each
changed behavior ask what must change, what must survive, and what happens if
an operation repeats, fails, or finishes out of order. A heading rename might
need one updated expectation. Saving a draft might need many reply orders.

For each independent risk, record a short contract card in your working notes.
One line can suffice. Name the promise and its source, the public observation,
a plausible wrong result, and how to distinguish it. Include adjacent behavior
the change could break. Flag uncertain requirements before enforcing them.

For interacting features or unclear properties, use
[worked examples](references/discovering-properties.md) to find candidate
guarantees **before** choosing tests. Skip this for obvious single cases.

**Ready when** every claim has an independent check or an explicit gap.

## 2. Choose how to search and where to observe

Choose per risk. Keep examples for named regressions and critical journeys.

- **Examples** for specific cases or small tables. Reuse an existing test when
  it already observes the behavior.
- **Property-based testing** for many values, histories or schedules with a
  simple rule. Load `property-based-testing`. For instance, vary the order of
  saves and replies while checking which revision survives.
- **Fuzzing** when coverage feedback helps explore input variations, such as
  file formats with many parsing branches. Load `fuzzing` to assess the
  target, expected results, engine and budget. Consider readers without writers.

Follow applicable project standards. If a specialist is unavailable, name
the gap and continue independently useful checks. Record the choice on the card.

Use the narrowest surface that can expose the defect. Test through the actual
artifact or journey when its wiring matters. Replace only unrelated or unsafe
dependencies and account for lost realism. Read only matching guidance:

- [Integration and contracts](references/integration-and-contract.md) for database, service, queue, file or wire boundaries.
- [Browser journeys](references/e2e.md) for browser behavior, including unusual interaction sequences and Bombadil.
- [JavaScript and TypeScript](references/javascript-typescript.md) or [Rust](references/rust.md) for language-specific execution decisions.
- [Adversarial audit](references/adversarial-test-audit.md) when reviewing generated or suspiciously weak tests.
- [Suite maintenance](references/test-suite-maintenance.md) for flakes, coverage, mutation results, quarantine or removal.
- Load an installed `tdd` skill when the user requests test-first sequencing.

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

## 4. Close the evidence

Return here from every branch. Run focused checks while iterating. On the final
patch confirm collection, rerun affected checks and run required project gates.
Inspect the diff after any command that rewrites files. Recheck affected claims.

For failed, skipped, flaky, empty or already red runs, or a complex change with
multiple claims, use the [evidence audit](references/closing-evidence.md).
Keep commands and outstanding limitations. A passing subset cannot clear a
failure elsewhere.

**Done when** every card has current evidence or an explicit limitation, all
changed paths are accounted for and no deliberate defect remains.
