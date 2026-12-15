---
name: property-based-testing
description: Property-based testing for quantified generated search, property review, and counterexample triage. Use when a broad domain, invariant, round trip, normalization rule, ordering relation, operation sequence, or schedule can challenge a compact independent oracle more effectively than a small explicit table; also use to design or review generators, shrinkers, properties, replay, and failure handling, and to test retries, timeouts, and reconnects under injected network faults.
---

# Property-based testing

Property-based search challenges a quantified domain for counterexamples. A green run is evidence over the searched cases, not proof over every value.

## Choose the branch

- **Write or design properties** — run the process below.
- **Review existing property tests** — load [reviewing property tests](references/reviewing-property-tests.md) and the matching framework adapter.
- **Investigate a failure** — load [triaging counterexamples](references/triaging-counterexamples.md) and the matching framework adapter.

## 1. Commit or return

Inspect the public behavior, its callers and existing tests. Before committing,
name a relation they require. Could a correct implementation break your proposed
rule? Correct the expectation while preserving the supported input domain.
Keep unresolved choices open and test the supported part. Write one outcome
before editing:

```text
Commit: Use <generated property | repository law runner | exhaustive enumeration>
to search <domain> for <risk>; continue to the oracle and search contracts below.
```

or:

```text
Return: Use Examples because <missing leverage>.
```

Commit when generated search covers a broad domain, sequence, or schedule more
effectively than a small explicit table. Repository-native generators and law
runners qualify. A tractable finite domain may commit to exhaustive enumeration.
Return when the meaningful cases are a small table, the oracle would duplicate
production logic, or effects cannot be isolated within budget.

**Complete when:** one concrete outcome is written. A specialist read without a
Commit or Return outcome is incomplete.

Decide on leverage before choosing dependencies. Follow applicable project
triggers and exception rules. A missing package cannot justify returning to
examples. Skip library selection for self-contained enumeration or an existing
law runner that needs no new tooling.

## Choose the library

For a generated property that needs a library, use the project's existing suitable property-based testing library. If none is
available or installed, **add the default library or ask for one**, as below. A
missing dependency is not a reason to skip property-based testing or switch to
examples.

For new adoption, recommend these defaults; they do not require replacing a
suitable existing library:

| Language | Default | Guidance |
| --- | --- | --- |
| Python | Hypothesis | [Hypothesis adapter](references/frameworks/hypothesis.md) |
| JavaScript or TypeScript | fast-check | [fast-check adapter](references/frameworks/fast-check.md) |
| Rust | Hegel (`hegeltest`) | [Hegel adapter](references/frameworks/hegel.md) |
| Go | `pgregory.net/rapid` | [rapid adapter](references/frameworks/rapid.md) |

For other languages, recommend a suitable library using current official
documentation; consult [other frameworks](references/frameworks/other-frameworks.md).
For an existing Rust/proptest setup, use the [proptest adapter](references/frameworks/proptest.md).
For an existing Java/jqwik setup, use the [jqwik adapter](references/frameworks/jqwik.md).

Check compatibility with the runtime, test runner, license requirements, and
repository dependency policy. When the repository's instructions or its owner's
standards pre-approve the recommended default as a test-only dependency, add it.
Otherwise, explain the proposed test dependency and wait for approval before
adding or installing it, including in external or shared projects. If approval
is declined or policy prohibits it, report the blocked property-testing work and
agree on alternative evidence rather than silently substituting examples.

Add the dependency with the project's package manager and test/development
dependency conventions. Record the dependency in the appropriate manifest and
lockfile when adding it, and run the properties through the normal test command.

**Complete when:** a suitable library is selected and available, or the missing
library and approval request or policy blocker are explicit.

## 2. State the contract

Write the property before its test code:

> For every `x` in domain `D` satisfying precondition `P`, observing the system produces relation `R` under equivalence `≈`.

Ground `D`, `P`, `R`, and `≈` in specifications, public documentation, types, callers, and established tests. Treat names as search leads. Separate supported inputs from invalid inputs when their contracts differ, including the required error or rejection behavior.

**Complete when:** every term in the quantified statement has a source, and any unresolved choices are explicit and excluded from assertions.

## 3. Choose an oracle

Write the oracle contract before the generator:

```text
Oracle source: <specification, reference, worked literal, invariant, law, or public postcondition>
Observation: <public result or relation>
Counterfeit: <plausible defect the oracle could reject>
```

Choose among a direct postcondition, independent differential model, round trip,
metamorphic relation, preservation relation, algebraic law, or specified
invalid-input behavior. A safety observation detects crashes and hangs; semantic
correctness needs a semantic relation.

Keep the oracle structurally independent from production. Read
[designing properties](references/designing-properties.md) when the compact
oracle remains unclear or distinct risks require a portfolio.

**Complete when:** the oracle has a grounded public observation and could reject
the named counterfeit.

## 4. Design the search

Write the search contract before framework code:

```text
Generator: <supported and invalid partitions, including dependent inputs>
Distribution: <risk-bearing categories that must occur>
Failure handling: <shrinker, smallest failing case, or repository replay mechanism>
Replay: <seed, serialized case, explicit case, or framework replay artifact>
Budget: <case count or wall-time bound>
```

Generate dependent values jointly. Keep small and boundary values reachable.
Use the selected library or repository-native generators. Load only the matching
framework adapter for syntax and shrink behavior. A tractable finite domain may
use exhaustive enumeration; label that evidence as enumeration rather than
claiming generative shrinking.

Load [generators and shrinking](references/generators-and-shrinking.md) when the
domain or shrink strategy remains unclear. Load [stateful and concurrent
testing](references/stateful-and-concurrent-testing.md) for invariants without
a full model, promises over time, sequences or schedules,
[network faults](references/network-faults.md) when the property must hold while the network delays, drops, or resets traffic, and [advanced
search](references/advanced-search.md) only after ordinary generation cannot
reach a named risk.

**Complete when:** the search contract is concrete, the framework or repository
mechanism is selected, and every intentional domain limit has a reason.

## 5. Prove discrimination

Run the property against the target defect, pre-fix behavior, or a safe temporary
counterfeit. Keep temporary mutations out of the final change.

**Complete when:** the search goes red for the named relation on every safely
exercisable counterfeit, or each unproven counterfeit and constraint is recorded.

## 6. Operate the test

Run the repository's normal test command with its normal seed policy.
When adding or materially changing a randomized property, also run one bounded
search with a fresh seed outside deterministic gates. Use the project's search
command or a process-local override. Confirm the runner actually executed the
changed test and no test-local seed defeated the override. Record the seed or
replay artifact on failure. A fresh search adds nothing to exhaustive enumeration.

Check the risky cases actually occurred. A rule about retries can pass every
case if the first attempt always succeeds. Force or classify the relevant
outcome, then show the assertion can fail. When the ordinary suite is unavailable
or already red, use current base-revision or CI evidence when available and
record the limitation. Confirm that risk-bearing categories occur, failures
replay through the declared mechanism and reduce when that mechanism supports
reduction, and the search fits its declared budget. Keep each confirmed, minimized failure as a durable example or committed replay case.

Use [triaging counterexamples](references/triaging-counterexamples.md) before
changing production code in response to a generated failure. When another skill
or plan owns the parent evidence, return the result to its final audit.

**Complete when:** the corrected implementation is green; observed search reach
matches the stated contract; failures replay and reduce as supported by the
declared mechanism; ordinary example-test results are green or accounted for;
and any parent evidence is closed.

## Product seams

- Test through existing public observations whenever they express the contract.
- Change a production seam only when the change improves the product design independently of enabling a property.
- Preserve example tests that document named scenarios; properties add domain search rather than replacing useful examples.
- Honor an explicit request for example-only tests.
