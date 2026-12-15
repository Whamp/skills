# Finding properties in ordinary features

## Generate questions freely

Change the values, repeat or interrupt a step, swap events, cross a view or
storage boundary. Ask what must never happen, what must eventually happen,
what can be reversed and what must stay independent. Look for combinations
a single journey misses. For more ideas or help turning them into tests, use
[worked examples across application domains](property-examples.md).

## Find out what would settle the question

Follow references to the contract or trace a caller that depends on the
outcome. Use the evidence to decide which results to assert.

- **Promised or necessary** — assert the result. For an implied guarantee,
  explain which promise would break without it.
- **Observed** — record what happened. Today's implementation can be wrong.
- **Plausible** — try to reach the situation and observe it. Check any
  guarantees shared by all valid outcomes.
- **Missing or conflicting evidence** — name the gap and the source or
  decision that would settle it. Keep only that expectation open.

Keep the condition attached. “After A, B” does not imply “only after A”.
Check that the fixture reaches A. A success rule alone leaves rejection,
rollback and restart behavior open.

Start with the simplest case. Vary one condition. Does the same source
still require that result? Check your observations too. Reading a value
only after restarting the app can silently add a durability requirement.
Use distinguishable values without requiring a particular storage format
or identifier scheme.

> Users can filter and export reports. Export preserves column order.

- **Required** — “preserves column order” → compare exported headers with the
  chosen order. Use a nonalphabetical fixture to catch accidental sorting.
- **Open questions** — Does export include all rows or just visible ones?
  What survives a failed write? Either row policy could satisfy the source.

Try a filter that hides a row. You can still check column order. If a
documented caller relies on the export containing only visible rows to
compute a total, that settles the row question. Recovery may still be open.

## Look for a missed promise

A test that a value changed can pass when the new value is wrong. Compare
it with the requested value. Keep that check when adding a new side effect
or failure case.

## Challenge the check

Imagine two valid implementations. A rejected update must leave the published
version unchanged. One editor retains the draft. Another reverts it. A test
requiring either display rejects a valid editor and can miss a partial write.
Check the published value independently after a real rejection. If retry
after reload with the same edits is also promised, check that separately.

Check the whole plan for contradictions. If the row policy is open, a later
example, generated model or simulated defect must also allow both policies.
Keep the filtered case. Drop only the unsupported expectation.
