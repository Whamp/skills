# Stateful and concurrent property testing

Use controlled schedules when correctness depends on interleaving. Track only the history needed to judge a result.

## Check a history without duplicating the system

Start with an observable invariant when no reference implementation is needed.
For example, a draft-only editor may allow edit, cancel and reload. Check after
each step that the published version is unchanged. Pair this with evidence
that edits actually appeared and that cancel restored the prior text. A frozen
editor satisfies the first check alone. Track only the facts the promise needs.

## Check promises over time

Distinguish the next observed state from the next relevant event. If a
draft must survive until discard or successful save, check it at each
intervening step, including after a failed save. Once a revision is accepted,
check that later replies for older revisions cannot replace it. Use these
rules only where the product promises them.

For eventual outcomes, name the trigger, correlation key, allowed outcomes
and any promised bound. For example, if the contract promises a result within five logical
ticks of submission, record the request ID and tick. Require success or an
explicit permitted error for **that ID** by tick five. An unrelated reply or
a spinner does not complete it. Use a controlled clock where possible. Finish
or drain outstanding obligations before ending an episode. An unfinished wait
is inconclusive. Without a product deadline, separate a runner timeout from
a product failure.

Count triggers and resolved outcomes. Exercise the boundary and a late or
missing result. Use a model when expected behavior depends on prior decisions.

## State-machine model

Define six parts together:

1. **Model state** — the smallest independent representation of expected behavior
2. **Real system** — a fresh or reliably reset instance under test
3. **Commands** — mutations, queries, lifecycle events, and expected failures
4. **Preconditions** — when each command is legal in the current model state
5. **Transitions** — how a successful command changes the model
6. **Postconditions and invariants** — observations compared after commands and across the sequence

Keep the model simpler than the real system. It should encode the contract, not reproduce caches, indexes, retries, or internal data structures.

## Generate legal sequences

Generate commands from the current model state. Reuse generated handles, keys, and objects through the framework's bundle, command, or state-machine abstraction. Select legal commands through their preconditions rather than drawing impossible commands inside the body and discarding them.

Include commands that expose lifecycle boundaries and interactions:

- create, update, query, and delete
- duplicate or conflicting operations
- empty and capacity states
- reset, close, reconnect, retry, and recovery
- invalid operations whose rollback is observable

Check command postconditions immediately, then check global invariants after each step. End-of-sequence checks alone can hide the operation that first corrupted state.

## Observe sequence coverage

Classify more than sequence length. Record:

- frequency of every command
- important adjacent command pairs
- transitions into empty, full, error, recovered, and terminal states
- key collisions, repeated handles, and stale references
- successful and rejected preconditions

A command present in the generator but absent from observed sequences is not covered.
If reset or navigation repeatedly cuts off a history, try
[swarm testing](advanced-search.md#swarm-testing) and compare reach.

## Shrink and isolate

Reset the real system for every generated test case and every shrink attempt. Keep cleanup deterministic and idempotent. Commands should carry only the data needed to replay them; shrinkers need to delete commands and simplify their arguments without leaving hidden external state.

A useful minimal counterexample identifies the shortest causal sequence, not merely the smallest individual values.

## Concurrent schedules

Establish the sequential model first. Then define the concurrent correctness relation explicitly: linearizability, serializability, at-most-once effects, ordering, idempotent retry, or another owned contract.

Control interleavings through the framework's scheduler, parallel-command support, deterministic executor, or a test seam around synchronization. Generate operations and schedule decisions; wall-clock sleeps provide neither reach nor replay.

Compare the concurrent history with a permitted sequential history or another precise model. Completion order, invocation order, and response order are different observations; assert only the ordering the contract owns.

Capture the schedule, seed, command sequence, and environment with a failure. A concurrency property without deterministic replay remains diagnostic evidence, not a stable regression test.

## Completion criterion

A stateful model is complete when every command has a precondition, transition, and observable postcondition; every important state and transition appears in collected evidence; each shrink attempt starts from isolation; failures reduce to a replayable causal sequence; and concurrent tests state and check a precise ordering model under a controlled schedule.
