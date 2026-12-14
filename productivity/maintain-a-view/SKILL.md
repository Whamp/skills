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
(`claims-and-defeaters.md`, `assumptions-and-questions.md`, `decision-model.md`,
`forecasting.md`, `forecaster-brief.md`, `reader-brief.md`) say how to write each
part. Its "Pass tools" section lists the commands a pass uses.

## Outcomes

End on exactly one, and say which:

- **unchanged**: every new source was read; none touched a claim, a reading or
  a forecast. The pass is logged, each source read is in the reading log, and
  a new source that no corpus holds is saved into `sources/` and indexed;
  nothing else in the package changes.
- **updated**: one commit of changes that the checker accepts.
- **blocked**: the pass could not finish. Restore the package to its state
  before the pass, commit nothing, and say exactly what blocked it.

## Edit scope

Edit only the view package. This is about what the repository tracks: the
pass's working files (reader proposals, the decisions file, briefs, panel
runs) live outside the package, in the working folder the adapter names. A
corpus error, a broken data store or a checker
defect is reported to the owner and left as found. The checker is the judge:
change the package, never the checker or its tolerance.

A pass may also apply review findings when no new source arrived. It may
replace the scenario forecast only by setting the old one `void` with a
reason in its last log entry.

## Pass

0. **Locate and snapshot.** Find the package (`view.toml` with
   `status = "active"`) and the checker at its `viewkit` path. Find the project
   adapter for the evidence, data and commit commands. Run the checker: with
   errors before you start, the outcome is `blocked` unless the only errors are
   readings that came due. When this skill's `viewkit/VERSION` (in
   build-a-view) is newer than the copy's, copy the kit over and commit that
   alone first. Keep every historical log line and panel record unchanged.
   Copy the package to a temporary **baseline** directory. Set `pass` in `view.toml` to the next number.

1. **Gather what is new.** Start from the decision and its model. Identify
   which uncertain drivers could change the action and which early signals
   can now distinguish their paths. Spend the pass on those questions,
   including model work that new evidence makes useful. Gather five lists:
   - sources published or ingested on or after the last `evidence_horizon`
     that no claim cites yet, that `reading-log.jsonl` does not name, and
     that bear on the question (the adapter's command, plus any the owner
     handed you);
   - forecasts whose `resolution_date` is today or earlier;
   - assumptions whose `next_reading` is today or earlier;
   - the current value of every signpost that can be read today, taken before
     any panel runs;
   - analysis given to the owner since the last pass that is not in the
     package, each point checked again against its primary source.

   With no new source, no due forecast, no due reading, no signpost value
   that differs from its recorded reading and no analysis to check again:
   skip to step 9 with outcome `unchanged`.

2. **Read the sources.** Read them yourself or use readers for distinct
   research questions or specialist work. Follow `reader-brief.md` and
   `view_graph.py digest <package>` for evidence proposals. A reader may
   cover several sources. Each proposal names its reader and records every
   source read, including its scope. Keep proposals in the working folder.

3. **Record the evidence.** Run `view_apply.py check` on the proposals.
   Decide each proposed item, write the decisions file, and run
   `view_apply.py apply`; it adds the accepted items and the saved sources,
   and stamps the passes. A source that changes nothing is still saved and
   indexed this way, with no item accepted. Accept one evidence claim for each
   distinct fact that changes a claim, a reading or a forecast. A fact that
   several sources repeat gets one claim, from the source closest to its
   origin. Then change the claim it touches, through the decisions file's
   `edits` and `view_apply.py apply`:
   - `contradicts`: add a defeater of kind `counter` that names the new claim.
     The claim still holds while its support outweighs the new evidence. Set
     it to `contested` when the two are about equal, and to `broken` when the
     evidence shows it false;
   - `narrows`: accept the defeater and narrow the statement;
   - `supports`: answer an open defeater when the new claim answers it. Support
     that answers no defeater needs no new claim.

   `apply` sets `changed_pass` on each changed claim. A source that bears on
   no claim changes only the reading log, and the source index when the
   source is new. Give every `apply` of the pass all of the pass's proposal
   files.

4. **Take readings and resolve forecasts.** For each due signpost, record the
   reading with its evidence claim and set the next date. The evidence claim
   of a reading or of an outcome is a proposal item like any other: a reader
   takes it from the signpost's or the resolution's source in step 2. A new source that
   states a signpost's value is a reading whenever it arrives: record it in
   this pass, even when `next_reading` is later. When a reading meets
   its trigger, set `fired_pass` and `status = "broken"`. To record a
   reading, add it to the decisions file under `edits` and run
   `view_apply.py apply` again; it sets both when the reading meets the
   trigger. A reading that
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
   does the statement still follow? List the claim under `rederived` in the
   decisions file, or under `edits` when its statement or status changes.
   `view_apply.py apply` then sets `derived_pass`, and `changed_pass` for a
   change, which makes the next layer stale.
   Repeat until the command lists nothing. A claim whose dependency is broken
   cannot hold: narrow it, contest it or break it. When an input of a script
   in `models/` changed, run the script again before you re-derive its
   outputs. Work back from the action through the model's path, timing,
   ranges and breakpoints, following `decision-model.md` and the adapter.
   Test whether changed inputs alter the early signals or the action before
   spending effort on more claims. A value the script sets by judgment is a
   premise in `models/index.toml`, and its result is stated "under the model's
   premises".

   Finish every change to claims and readings before a new forecast judgment.
   A claim changed after that judgment makes its forecast stale again in the
   same pass.

6. **Verify the decisive evidence.** Run `view_graph.py recheck <package>
   --baseline <baseline>` to find changed evidence. Target independent source
   verification at inputs that determine the action, contradictions and genuine
   uncertainty, including unchanged claims when they become decisive. Use
   `reader-brief.md`'s re-check brief and the adapter's available independent
   reader. Prefer a different model family when available. Verify scope,
   numbers, dates, source incentives and the strongest contrary case.
   Record the checked claims and findings in the working folder. Fix faults
   through `view_apply.py apply` and repeat step 5. Expand the check when a
   fault implicates other claims from the same source or the same error.
   List unresolved faults and unavailable independent checks as gaps.

7. **Re-forecast.** Finish all claim and reading changes first. For each
   stale forecast whose load-bearing premise changed its statement or status,
   run a panel for a categorical forecast. For a binary forecast, append an
   `analyst` judgment with its probability and substantive reason, or use a
   panel when independent estimates would address a genuine uncertainty.
   A new scenario forecast also needs a panel. Follow `forecasting.md`.

   When only a defeater or a supporting figure changed, log an `update`
   entry with the reason. An `update` keeps the last probability unless a
   resolved question's conditional probabilities give the new one. Any other
   probability move needs an explicit new judgment using `analyst` for binary
   forecasts or a panel. Preserve old entries, including all panel runs and
   seats. A resolved forecast is finished and is never stale.
   `view_graph.py brief <package> <forecast-id>` prints the current material.
   `view_score.py pool` prints a panel's combined log line.
   Recompute each open question's three probabilities against the new scenario
   probabilities, add questions from vulnerable assumptions or panel
   disagreement, and reorder. Run `view_score.py score <package>` when a
   forecast resolved.

8. **Rewrite the reader view.** Make `VIEW.md` a current, one-page argument
   that someone can read without earlier passes. Open with prose before the
   first second-level heading. State the answer, today's decision, its main
   causal reason and the strongest opposing evidence on the first screen.
   For investments, name the exposure, horizon and who bears the cost.
   Use a benchmark the project permits, such as a rent or credit spread for
   a sector view. Respect limits on security recommendations.
   Order the argument by likely effect on the decision. A new source earns
   prominence through its consequence, not its arrival date.

   Keep `## What changed` as the first second-level heading. Date this pass's
   update and state which conclusions changed, why, and whether the action
   changed. Include probabilities before and after, any fired trigger and its
   action, and the score of any resolved forecast. Name each
   **correction**: a statement in the earlier reader view, or in earlier
   reports to the owner, that was already wrong when the owner was given it.
   A statement that was right then, and that new evidence has since changed,
   is an ordinary update, not a correction.

   Keep the thesis readable outside this update history. Show decisive
   quantities on comparable units, scope and dates, and separate observations
   from estimates and assumptions. Explain the model path and ranges that
   matter now, with the assumptions that drive them. Distinguish the economic
   breakpoint for changing the action from the cutoff for scoring a scenario.
   State the next observable evidence that would change the action. Retain the
   prior, current probabilities, assumption readings and triggers, open
   questions and gaps required by `package-format.md`.

   Finish by reading the page alone as its intended reader. Can you explain
   today's action, its decisive premise, the strongest objection, the
   uncertainty and what would change the action? Cut repeated conclusions,
   unexplained research labels and sentences that could describe any
   investment unchanged. Link facts with descriptive source names. Keep
   raw identifiers in the evidence record. Stay within 900 words by moving
   detailed calculations and secondary cases into linked model notes.

9. **Close the pass.** Run `view_graph.py close <package> --baseline
   <baseline>`, with one `--correction TEXT` for each correction step 8
   named, where TEXT says what was wrong and what is right. It prints the pass line's `new_sources`, `changed_claims`,
   `fired_triggers`, `interrupt` and any `corrections`. Append the pass line
   to `passes.jsonl` with those, the outcome and the new `evidence_horizon`. Run
   `view_lint.py <package> --baseline <baseline>` until it reports zero
   errors. For `unchanged`, only `view.toml`'s pass number, `passes.jsonl`,
   `reading-log.jsonl`, the source index and saved source files differ from
   the baseline. Commit once, the way the adapter
   says.

10. **Tell the owner, or stay quiet.** When `interrupt` is true, send the
   owner the pass's `corrections` first, when it has any, then the
   `## What changed` section and the action a fired trigger names, the way
   the adapter says. With no way named, lead your report with them. When
   `interrupt` is false, the pass line is the whole report, unless the
   adapter asks for a full report. In any report or answer to the owner,
   each figure from the package carries its claim id, and a figure that no
   claim holds is labelled "unchecked".

## Triage

- New evidence against a claim is **view drift**: fix the view in this pass.
- A quote that no longer occurs in its source means the source changed:
  re-read the source, replace or break the claim, and say so in the pass line.
- A source out of reach is a **gap**: name it; leave paywalls and logins alone.
- A wrong record in the corpus, a failing data store or a checker defect is
  **not yours**: report it and leave it as found.
- The view's `decision_date` has passed, or the owner retired it: set
  `status = "retired"`, log the pass, and stop scheduling passes for it.
