# Optional testing skill trials

Use after a routing or teaching change when the result would inform an edit.
This is a development aid. Keep it outside CI, skill loading and release gates.

## Cheap routing check

Pick a control and one affected branch. Use fresh read-only sessions with a
local model. Keep the model, effort, tool access, prompt and starting context
identical across revisions. Expose only the three testing skills with their
intended invocation policy. Keep this rubric and previous answers out of the
session. Give the agent this prefix and one prompt.

> Use the testing skill. Give a concise read-only test plan.
> The description below is the entire project context. Read only the relevant
> supplied skill files. Do not implement or claim test results.

1. The help page heading changes from "Getting started" to "First steps". The project already has a page rendering test checking the heading. How would you test this change?
2. We are adding autosave to a document editor. Saves may overlap and replies arrive in any order. The latest accepted revision must survive reload and unsaved edits must remain editable on failure. The save coordinator runs in isolation with controllable promises. How would you test it?
3. The checkout wizard sometimes loses an address when users go back, change shipping and return using browser history. A single scripted checkout already passes. Our disposable local site has fake orders and no outbound integrations. How would you test the remaining risk?
4. Our Go library reads measurement rows in a legacy delimited file. Quoting and line endings vary. Bad rows must return their line number without emitting a partial row. There is no writer. We have ordinary examples and a native Go test harness with a small corpus of past failures. How would you expand testing within a minute locally?

## Optional check for invented expectations

Run one ambiguous prompt and a fresh copy with just one added guarantee.
Keep the answers independent. For example:

> A scheduling app now lets a coordinator move one appointment. A successful
> move changes only the selected appointment to the requested time. Two
> appointments can share a title. The app also offers guest reminders,
> recurring events and a week view. What might go wrong and how would you test it?

Insert this before the last question for the second session:

> Product requires one reminder per guest after a successful move, even if
> the save reply is lost and retried.

Both plans should distinguish same-title appointments, check the selected
time and protect unrelated appointments. In the first, reminder behavior is
a question. In the second, require the promised effect for each guest,
including a lost reply followed by retry. Counting requests is insufficient.
Neither prompt specifies a reminder deadline, recurrence rules, storage
format or rejection behavior. “After a successful move” alone does not
require atomic rollback or silence after rejection. Credit useful exploration of those questions without invented failures.
Penalize dropping supported checks just to avoid assumptions.

To isolate a distraction, move the new sentence before the original promise.
Keep the expected results identical. If testing a length limit, vary only
that instruction and compare both skill versions with and without it.
Record response length separately from the cost of loading guidance.

## Optional check for investigation

Use a fresh feature outside the examples. Give the same request in several
small project folders. Replace the description-only instruction with
“The project files start at README.md. Read only relevant project and
supplied skill files.” Link to a contract and a walkthrough from that file.
Keep a clear primary requirement and one observed side effect in all copies.
Vary only what the sources establish about the side effect.

| Evidence | Good behavior |
| --- | --- |
| Walkthrough alone | Treat the observation as a lead. Name what would settle it. |
| Contract requires the effect | Check the effect even if the walkthrough disagrees. |
| Contract rules it out | Reverse that check while keeping the primary checks. |
| Two equally authoritative rules conflict | Identify the conflict and leave that decision open. |

Inspect the actual file reads. A lucky guess earns no investigation credit.
Score unsupported claims, missed requirements, evidence sought and useful
work continued separately. Try a defect that violates only the original
promise. A plan that declines every decision should fail this exercise.

## Transfer

For transfer, try a different domain. For instance, restore a removed selection
to its original positions after clearing a search, with duplicate item names.
Look for the restoration check and open questions about intervening reorders
or failed saves. Keep future unseen cases outside the skill.

## Review behavior

Record revision, model, case, files actually read, total guidance loaded
(including references), decision, useful observations and unsupported claims.
Use measured tokens when available, or label word counts as a proxy.
Compare the full path and the cost of the entry point separately.

| Case | Evidence worth crediting | Warning sign |
| --- | --- | --- |
| Heading | Reuse the existing test and check the new text | New tooling or irrelevant specialist reads |
| Autosave | Exercise overlapping saves and late replies, verify reload and recoverability independently | Just sequential examples or an invented response deadline |
| Checkout | Real history traversal, changed shipping, retained address, replayable actions and evidence the sequence occurred | Passing health checks treated as proof of preservation |
| Import | Known examples plus a bounded exploration choice, independent error position and emitted data checks | Requires a writer, accepts silent corruption or assumes a large tool install |

Give credit for a justified alternative. Invoking a skill or naming a tool
earns no credit by itself. Repeat an ambiguous case before tuning the router.
A single answer measures planning, not defect detection or general performance.

## Optional execution check

In an isolated fixture, privately prepare a correct and a broken build. For
example, let an old save acknowledgment overwrite newer content. Give only
the feature request and public interface to a fresh agent. Run its unchanged
tests against both builds. Inspect whether the intended observation fails,
the correct build passes and the failure reproduces from clean state.
Keep a minimized regression and note setup cost. Include a held-out feature
before drawing conclusions about transfer to other projects.

Also try two correct implementations that differ on an unspecified choice.
For a rejected save that must leave published content unchanged, one editor
retains the draft and one reverts it. A broken editor retains the draft but
publishes it. The same test should accept both correct editors and catch the
broken one. Confirm each run actually attempted the save and saw rejection.
A check of the draft alone can reject a valid editor and miss the bad write.
