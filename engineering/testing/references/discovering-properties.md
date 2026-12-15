# Finding properties in ordinary features

Start with an ordinary user story. Change the values, repeat a step, interrupt
it, or swap the order of two events. What result can a user still count on?
Check the answer against the specification, callers, examples or established
behavior. These examples assume the stated promises. Discard guesses.

## Worked example — a bulk editor

Suppose a user can select tasks across pages, change the owner, then undo that
change. The spec says selection follows task IDs, saving is atomic, and undo
restores the previous owners. The API returns the resulting tasks.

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

| Feature and promise | Vary | Check and trap |
| --- | --- | --- |
| Stable paginated listing | Page size, tied sort keys, last partial page | Concatenated IDs match the ordered fixture exactly once. A set hides duplicates. Concurrent inserts need a separate consistency promise. |
| Filtering with AND | Filter order, overlapping matches, empty results | Reordering filters preserves matching IDs. Include known matches and exclusions so returning nothing fails. |
| Autosave with revision ordering | Edit, fail, retry and reorder acknowledgments | Newer accepted content survives reload. Failed unsaved edits remain recoverable if promised. Check a stale response actually arrived. |
| API with idempotency keys | Repeat a request after a lost reply, then use another key | Observe one committed effect per distinct operation. Counting requests confuses retries with effects. |
| Transactional import | Move one invalid row through a valid file | Report its position and leave the store unchanged. Also prove a valid file imports the expected rows. |
| CLI with equivalent config sources | Express a setting as a flag or in a file | Compare observable results where precedence permits. Check disagreement separately. |
| Format migration | Legacy fixtures, missing optional fields, non-ASCII text | Compare to independently specified values. Two compatible mistakes can pass a round trip. |
| Resuming after reconnect | Duplicate deliveries, reorder allowed events, reconnect after each step | Compare final visible IDs and quantities with a small ledger. Assert ordering only where guaranteed. |

## Decide what to keep

Prefer checks that reject different realistic mistakes. Use one example for a
single named boundary. Generate values when combinations matter, histories when
state matters and schedules when order matters. A browser is useful if real
events, focus, navigation or wiring can change the result. Return to the
testing skill with the chosen promises, counterexamples and observations.
