# Finding properties in ordinary features

## Generate questions freely

Change the values, repeat or interrupt a step, swap events, cross a view or
storage boundary. Ask what must never happen, what must eventually happen,
what can be reversed and what must stay independent. Look for combinations
a single journey misses. For more ideas or help turning them into tests, use
[worked examples across application domains](property-examples.md).

## Be selective about answers

Start with the strongest actual promise. Under **Required**, write each line
as “source words” → observable check. Include necessary consequences. Under
**Open questions**, keep other combinations, failure policies, deadlines and
side effects that need confirmation. Run supported checks now.

Keep the condition attached to the claim. “After A, B” specifies what
happens when A occurs. It does not imply “only after A”. A success rule
alone leaves rejection, rollback and later restart behavior open. Check
that your fixture reaches A. Move checks outside that condition to **Open
questions** unless you can cite a second source.

> Users can filter and export reports. Export preserves column order.

- **Required** — “preserves column order” → compare exported headers with the
  chosen order. Use a nonalphabetical fixture to catch accidental sorting.
- **Open questions** — Does export include all rows or just visible ones?
  What survives a failed write? Try both scenarios. Either row policy could
  satisfy the source. Neither a successful run nor a failing test decides it.

If the documented caller totals only visible rows using that export,
trace its dependency. That can settle the row question without settling
failure recovery. Treat current implementation and naming as leads.

## Challenge the check

Imagine two valid implementations. A rejected update must leave the published
version unchanged. One editor retains the draft. Another reverts it. A test
requiring either display rejects a valid editor and can miss a partial write.
Check the published value independently after a real rejection. If retry
after reload with the same edits is also promised, check that separately.

Use distinguishable fixture values without requiring a particular ID scheme,
storage format or interface. For each proposed failure, point to the precise
promise it contradicts. If you cannot, move it to **Open questions**.
