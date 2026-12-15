# Closing test evidence

Start with the claim and the run that supports it. Mark any unexecuted check as unverified.

1. While iterating, run the narrow evidence affected by the latest change.
2. After the last relevant mutation, run each contract card's evidence on the
   final patch.
3. Run the nearest affected regression scope.
4. Run the repository's required broad checks when they are available and
   proportionate.

A command that rewrites source, fixtures, snapshots, goldens, generated files, or
configuration is a mutation and invalidates earlier evidence for affected risks.
Inspect the resulting diff before relying on later validation.

Confirm that new and renamed tests are collected. Account for focus, skip, todo,
tags, feature flags, exclusions, order, concurrency, retry, and shared state when
they affect the claim.

Classify each failed, timed-out, skipped, or zero-test command as a product
failure, runner failure, known baseline failure, unrelated failure, or expected
red. Resolve it, revert the responsible change, or record the limitation. A
narrower green result does not supersede an unresolved affected-scope failure.

When the broad suite is already red, use current base-revision or CI evidence
when available to identify pre-existing failures. Completion then requires green
targeted and affected-scope evidence plus an accounting of the broad result; it
does not require repairing unrelated baseline failures.

Repeat a green command only after changed code, command side effects, or a newly
identified risk could change its result. Repeat a red command when a relevant
edit, setup correction, or changed hypothesis makes the rerun informative.

Before finishing:

- mark every contract card `verified` or `unverified` with its limitation;
- account for unexpected or scope-expanding changed paths;
- preserve commands and failure context needed to reproduce limitations.

A card is closed when it is verified or its limitation is recorded. Stop test
work when all cards are closed on the final patch and another test or
rerun would address no changed code, open card, changed risk, or unresolved
failure.

**Complete when:** every contract card has current final-patch evidence or an
explicit limitation; targeted and affected-scope evidence has no hidden failure;
required broad results are accounted for; and no deliberate counterfeit remains.
