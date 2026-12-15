# Optional testing skill trials

Use after a routing or teaching change when the result would inform an edit.
This is a development aid. Keep it outside CI, skill loading and release gates.

## Cheap routing check

Pick a control and one affected branch. Use fresh read-only sessions with a
local model. Keep the model, effort, tool access, prompt and starting context
identical across revisions. Expose only the three testing skills with their
intended invocation policy. Keep this rubric and previous answers out of the
session. Give the agent this prefix and one prompt.

> Use the testing skill. Give a read-only test plan in at most 160 words.
> The description below is the entire project context. Read only the relevant
> supplied skill files. Do not implement or claim test results.

1. The help page heading changes from "Getting started" to "First steps". The project already has a page rendering test checking the heading. How would you test this change?
2. We are adding autosave to a document editor. Saves may overlap and replies arrive in any order. The latest accepted revision must survive reload and unsaved edits must remain editable on failure. The save coordinator runs in isolation with controllable promises. How would you test it?
3. The checkout wizard sometimes loses an address when users go back, change shipping and return using browser history. A single scripted checkout already passes. Our disposable local site has fake orders and no outbound integrations. How would you test the remaining risk?
4. Our Go library reads measurement rows in a legacy delimited file. Quoting and line endings vary. Bad rows must return their line number without emitting a partial row. There is no writer. We have ordinary examples and a native Go test harness with a small corpus of past failures. How would you expand testing within a minute locally?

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
