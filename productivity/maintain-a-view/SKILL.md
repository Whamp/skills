---
name: maintain-a-view
description: One pass that keeps a view package true. It reads what is new, re-derives what went stale, resolves and scores forecasts, and ends unchanged, updated or blocked with at most one commit.
disable-model-invocation: true
license: MIT
---

# Maintain a view

A view rots when the world moves. This skill is one **pass** over a view
package that `build-a-view` made: it reads the evidence that arrived since the
last pass, changes the claims that the evidence touches, re-derives everything
that depended on them, resolves forecasts that came due, and tells the owner
only when something that matters changed.

The package format is the contract. `view.toml` names the `viewkit`
directory, which holds the checker and the documents. Read
`package-format.md` there before your first pass. Its neighbours
(`claims-and-defeaters.md`, `assumptions-and-questions.md`, `forecasting.md`,
`forecaster-brief.md`) say how to write each part.

## Outcomes

End on exactly one, and say which:

- **unchanged**: every new source was read; none touched a claim, a reading or
  a forecast. The pass is logged, and a new source that no corpus holds is
  saved and indexed; nothing else in the package changes.
- **updated**: one commit of changes that the checker accepts.
- **blocked**: the pass could not finish. Restore the package to its state
  before the pass, commit nothing, and say exactly what blocked it.

## Edit scope

Edit only the view package. A corpus error, a broken data store or a checker
defect is reported to the owner and left as found. The checker is the judge:
change the package, never the checker or its tolerance.

## Pass

0. **Locate and snapshot.** Find the package (`view.toml` with
   `status = "active"`) and the checker at its `viewkit` path. Find the project
   adapter for the evidence, data and commit commands. Run the checker: with
   errors before you start, the outcome is `blocked` unless the only errors are
   readings that came due. Copy the package to a temporary **baseline**
   directory. Set `pass` in `view.toml` to the next number.

1. **Gather what is new.** Three lists:
   - sources published or ingested after the last `evidence_horizon` that bear
     on the question (the adapter's command, plus any the owner handed you);
   - forecasts whose `resolution_date` is today or earlier;
   - assumptions whose `next_reading` is today or earlier.

   All three empty: skip to step 8 with outcome `unchanged`.

2. **Source wave.** One read-only reader per new source, run together. Short
   sources may share a reader. A reader reads the whole source; for a very
   long one it reads every section that bears on the question and says which
   sections it skipped. Each returns, for every claim the source bears on:
   `supports`, `contradicts`, `narrows` or `updates a reading`, with the
   verbatim quote and its location. A reader also returns "bears on no claim"
   when that is what it found. Readers never edit the package and never see the
   current probabilities.

3. **Record the evidence.** Snapshot sources that no corpus holds and add them
   to `sources/index.toml` with `first_pass`. Write one evidence claim for each
   distinct fact that changes a claim, a reading or a forecast. A fact that
   several sources repeat gets one claim, from the source closest to its
   origin. Then change the claim it touches:
   - `contradicts`: add a defeater of kind `counter` that names the new claim.
     The claim still holds while its support outweighs the new evidence. Set
     it to `contested` when the two are about equal, and to `broken` when the
     evidence shows it false;
   - `narrows`: accept the defeater and narrow the statement;
   - `supports`: answer an open defeater when the new claim answers it. Support
     that answers no defeater needs no new claim.

   Each changed claim gets `changed_pass` set to this pass. A source that
   bears on no claim changes nothing but the index.

4. **Take readings and resolve forecasts.** For each due signpost, record the
   reading with its evidence claim and set the next date. A new source that
   states a signpost's value is a reading whenever it arrives: record it in
   this pass, even when `next_reading` is later. When a reading meets
   its trigger, set `fired_pass` and `status = "broken"`. A reading that
   cannot be taken moves the date and adds a `[[gap]]`. For each due forecast,
   apply its `resolution_rule` to its `resolution_source`, record the outcome
   with an evidence claim, and delete the open questions that named it. An
   event that did not happen has no source to quote: resolve it without a
   claim, and name in its last log entry the sources you checked. A forecast
   whose `resolution_source` published nothing is `void`; delete its
   questions the same way. When
   that leaves a vulnerable assumption with no open question, register the
   next forecast for its signpost in the same pass.

5. **Re-derive what went stale.** Run `view_graph.py stale <package>`. For
   each stale claim, read its dependencies as they now are and decide again:
   does the statement still follow? Set `derived_pass`. When the statement or
   status changes, set `changed_pass` too; that makes the next layer stale.
   Repeat until the command lists nothing. A claim whose dependency is broken
   cannot hold: narrow it, contest it or break it.

6. **Re-forecast.** For each stale forecast: when a claim it rests on changed
   its statement or status, run the panel again with the brief and the current
   claims; when only a defeater or a supporting figure changed, log an
   `update` entry with the reason. An `update` entry keeps the last
   probability, unless a resolved question's conditional probabilities give
   the new one; any other move needs the panel. A resolved forecast is
   finished and is never stale.
   Recompute each open question's three probabilities against the new scenario
   probabilities, add questions from new panel disagreement, and reorder.
   Run `view_score.py score <package>` when a forecast resolved.

7. **Rewrite the reader view.** Lead `## What changed` with this pass: what
   arrived, which claims moved, the probabilities before and after, any fired
   trigger and its action, and the score of any resolved forecast.

8. **Close the pass.** Append the pass line to `passes.jsonl` with the
   outcome, the new `evidence_horizon`, and `interrupt` as
   `view_graph.py interrupt <package>` computes it. Run
   `view_lint.py <package> --baseline <baseline>` until it reports zero
   errors. For `unchanged`, only `view.toml`'s pass number, `passes.jsonl` and
   the source index differ from the baseline. Commit once, the way the adapter
   says.

9. **Tell the owner, or stay quiet.** When `interrupt` is true, send the
   owner the `## What changed` section and the action a fired trigger names,
   the way the adapter says. With no way named, lead your report with them.
   When it is false, the pass line is the whole report.

## Triage

- New evidence against a claim is **view drift**: fix the view in this pass.
- A quote that no longer occurs in its source means the source changed:
  re-read the source, replace or break the claim, and say so in the pass line.
- A source out of reach is a **gap**: name it; leave paywalls and logins alone.
- A wrong record in the corpus, a failing data store or a checker defect is
  **not yours**: report it and leave it as found.
- The view's `decision_date` has passed, or the owner retired it: set
  `status = "retired"`, log the pass, and stop scheduling passes for it.
