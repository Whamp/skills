# Worked examples of property discovery

## Worked example — a bulk editor

Suppose a user can select tasks across pages, change the owner, then undo that
change. The spec says selection follows task IDs. Saving sets only those
owners, even on repeat. Rejection commits nothing. Undo restores the prior
owners. The API returns the resulting tasks. Use an isolated collection.

| Question | Independent observation | Plausible defect |
| --- | --- | --- |
| What changes? | Each selected ID has the requested owner. | Only visible rows change. |
| What survives? | Other tasks and unrelated fields match a snapshot. | Off-page selection uses row numbers. |
| What repeats? | Reapplying the same owner leaves the owner map unchanged. | An assignment accidentally toggles. |
| What reverses? | Edit then undo restores the original map, including mixed owners. | Undo assigns everyone the first owner's value. |
| What happens on failure? | After a rejected batch, rereading shows the original map. | Writes before the first invalid row persist. |

Vary page sizes, selection across pages, duplicate labels, prior owners and
failure positions. Include a selected task that actually needs a change.
A no-op implementation passes both preservation and undo alone. Check the
intermediate result too. Compare by ID against the original input, without
calling production selection helpers.

Use a small state test for selection, a transaction test for rollback and a
single browser journey if page navigation itself loses selection. Reuse checks
that cover several risks. No property count is required.

## Transfer the idea

Each row assumes the stated guarantee. A feature with the same name may
make a different promise.

| Feature and promise | Vary | Check and trap |
| --- | --- | --- |
| Stable snapshot with a specified total order | Page size, tied sort keys, last partial page | Concatenated IDs match the ordered fixture exactly once. A set hides duplicates. Concurrent inserts need a separate consistency promise. |
| Filtering with AND | Filter order, overlapping matches, empty results | Reordering filters preserves matching IDs. Include known matches and exclusions so returning nothing fails. |
| Autosave persists the newest accepted revision | Edit, fail, retry and reorder acknowledgments | Newer accepted content survives reload. Failed unsaved edits remain recoverable if promised. Check a stale response actually arrived. |
| Successful creation once per operation key | Repeat a request after a lost reply, then use another key | Observe one committed effect per distinct operation. Counting requests confuses retries with effects. |
| Atomic import reporting bad row positions | Move one invalid row through a valid file | Report its position and leave the store unchanged. Also prove a valid file imports the expected rows. |
| CLI with equivalent config sources | Express a setting as a flag or in a file | Compare observable results where precedence permits. Check disagreement separately. |
| Format migration | Legacy fixtures, missing optional fields, non-ASCII text | Compare to independently specified values. Two compatible mistakes can pass a round trip. |
| Reconnect with exactly-once effects | Duplicate deliveries, reorder allowed events, reconnect after each step | Compare final visible IDs and quantities with a small ledger. Assert ordering only where guaranteed. |

## Decide what to keep

Prefer checks that reject different realistic mistakes. For example, a
rejected optimistic edit might be rolled back by restoring an old snapshot.
If later edits must survive, accept a second edit to a different field before
rejecting the first. Check both fields after settlement. Checking only the
rollback misses the lost edit.

Use one example for a single named boundary. Generate values when combinations
matter, histories when state matters and schedules when order matters. A browser is useful if real
events, focus, navigation or wiring can change the result. Return to the
testing skill with the chosen promises, counterexamples and observations.
