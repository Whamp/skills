# Rust adapter: Hegel

Inspect `Cargo.toml`, the lockfile, `hegel.toml`, and nearby tests. Reuse the project's Hegel version, profiles, and replay conventions when present. For new adoption, follow [library selection](../../SKILL.md#choose-the-library), then add the `hegeltest` crate as a dev-dependency in the crate that owns the tests. Code imports it as `hegel`. Properties run through `cargo test`.

Hegel is in beta and changes fast. A `0.N.0` release may break the API, and a `0.N.M` release does not. From 0.1.0 in March 2026 to 0.54.3 in December 2026 it made 54 such releases, more than one a week; 0.54.0 renamed or replaced several generators. Keep the version in the lockfile and upgrade on purpose, not as a routine dependency update: read every changelog entry since the current version, upgrade, and run the full suite. At each upgrade, also check the changelog against the gaps in [Review Hegel for every language](#review-hegel-for-every-language). The crate builds its engine from source, so it needs no separate download or runtime. Linux and Apple Silicon macOS are fully supported; Rust on Windows is experimental.

Official reference: [hegel.dev](https://hegel.dev/), [API documentation](https://docs.rs/hegeltest), and [Compatibility](https://hegel.dev/compatibility)

## Core shape

```rust
use hegel::generators as gs;
use hegel::TestCase;

#[hegel::test]
fn run_length_encoding_round_trips(tc: TestCase) {
    let values = tc.draw(gs::vecs(gs::integers::<u8>()));

    let decoded = decode(&encode(&values));

    assert_eq!(decoded, values);
}
```

A test draws values from the `TestCase` as it runs. A later draw can use an earlier value directly, so dependent inputs need no special combinator: draw a collection, then draw an index bounded by its length. Use `tc.assume(condition)` only when accepted values remain common; construct sparse domains instead.

Confirm generator names and bounds, such as `min_value` and `max_value`, in the API documentation for the installed version.

## Shrinking and replay

Hegel shrinks the whole test case, not one value at a time, so values derived from a draw shrink with it. Exercise a planted failure and inspect the report. It shows each named draw as a `let` line, then a `#[hegel::reproduce_failure("…")]` line that replays the exact failing case when added below `#[hegel::test]`.

Hegel chooses a settings profile from the environment:

| Profile | When | Effect |
| --- | --- | --- |
| `development` | Locally | A fresh seed on each run. Failing cases are saved in `.hegel/examples` and replayed first on the next run. |
| `ci` | A CI variable is set, such as `CI` or `GITHUB_ACTIONS` | A fixed seed derived from the test name, no failure database, and no `too_slow` health check. |

A top-level `default = "<profile>"` entry in `hegel.toml` selects the profile for a project. Hegel looks for that file in the test's working directory and its parents, so a file at the package or workspace root is found under `cargo test`. `HEGEL_DEFAULT_PROFILE` overrides that entry, and `HEGEL_SEED`, `HEGEL_DERANDOMIZE`, `HEGEL_DATABASE`, and `HEGEL_TEST_CASES` override single settings. Follow the project's seed policy for its normal test command.

The fixed seed of the `ci` profile comes from the test's name, so renaming or moving a test changes its inputs. A `seed` or `profile` argument on one `#[hegel::test]` overrides the project's profile for that test, without a warning. Add `.hegel/` to `.gitignore`. Keep an understood minimal case as an explicit example test, or with `#[hegel::explicit_test_case]`, when it names a boundary of the contract.

Official reference: [Settings and profiles](https://docs.rs/hegeltest/latest/hegel/docs/settings/index.html)

## Stateful tests

State machines are built in. Put `#[rule]` and `#[invariant]` methods in an `impl` block marked `#[hegel::state_machine]`, then run the model inside a test:

```rust
#[hegel::test]
fn bounded_stack_matches_model(tc: TestCase) {
    let capacity = tc.draw(gs::integers::<usize>().max_value(4));
    let model = StackModel::new(capacity);
    hegel::stateful::machine(model).run(tc);
}
```

A failing run reports the numbered rule steps and the values drawn in each. Follow [stateful and concurrent testing](../stateful-and-concurrent-testing.md) for commands, preconditions, and postconditions. `Machine` can also run rules concurrently on worker threads; a concurrent failure may not replay exactly, so treat it as diagnostic evidence until a controlled schedule reproduces it.

Official reference: [stateful module](https://docs.rs/hegeltest/latest/hegel/stateful/index.html)

## Why Hegel is the Rust default

Hegel replaced proptest as the default for new Rust adoption on 2026-12-04, after a side-by-side test of both libraries on the same planted bugs:

- **Shrinking.** Hegel reduced a run-length-encoding bug to `[0, 0, 0, 0]`; proptest stopped at `[3, 3, 3, 3]`.
- **Replay.** Hegel replays saved failures automatically and prints a one-line reproduction. proptest needs its regression files managed by hand.
- **State machines.** Hegel includes them. proptest needs the separate `proptest-state-machine` crate.
- **Maintenance.** Antithesis maintains Hegel, with developers of Python's Hypothesis, and releases often. The proptest maintainers describe proptest as passively maintained.

The shrinking result comes from one planted bug, so it shows a difference but does not measure one. The next review measures how often each library finds the bugs, as described below.

The cost is beta churn: breaking minor releases until 1.0, one maintaining company, and a small user base. For an existing proptest project, keep proptest and use the [proptest adapter](proptest.md).

Return to proptest for new Rust adoption if Hegel makes no release for six months, or if Antithesis stops maintaining it. Projects already on Hegel then stay on their locked version until someone decides whether to migrate them.

## Review Hegel for every language

Hegel has libraries for Python, TypeScript, Go, C++, Java, OCaml, C#, and F#. One library for every language is the goal, but the 2026-12-04 comparison kept the other defaults:

- **TypeScript:** about 10 to 20 times slower per test case than fast-check, and nothing like fast-check's scheduler for testing the order in which promises settle.
- **Python:** no numpy or pandas generators, which Hypothesis has.
- **Go:** depends on an alpha release of `purego`, and a plain `panic` inside a state-machine rule crashed the whole test binary.

Review the defaults again when Hegel releases 1.0, when one of these gaps closes, or by 2027-06-01, whichever comes first. Repeat the comparison on the same planted bugs in each language: shrink result, how often each library finds the bug across 30 seeds, time per test case, replay, and stateful tests. Then update the [library table](../../SKILL.md#choose-the-library) and this section.

## Completion criterion

A Hegel property is ready when its draws reach the claimed domain, a planted failure shrinks to an intelligible case, the reproduction line or saved failure replays it, the project's seed policy holds for its normal test command, and the relevant Cargo test command passes.
