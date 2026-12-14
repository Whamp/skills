---
name: build-a-view
description: Build a view package from a question and a pile of conflicting sources. Every conclusion traces to a quoted source, every forecast has a resolution rule, and a checker proves the package.
disable-model-invocation: true
license: MIT
---

# Build a view

A **view** is a reasoned answer to one question, built from sources that
disagree, that its owner can act on. This skill builds a **view package**: a
directory where every conclusion traces to a quoted source, every assumption
has a signpost and a trigger, and every forecast has a resolution rule and gets
scored. You write the package for two readers who start cold: the owner, who
reads one page, and the agent that runs `maintain-a-view` months later.

Work back from the decision. Spend research on the uncertain drivers that
could change the action, the path to the outcome, and the early signals that
would distinguish those paths. Use base rates, explicit models and scored
forecasts to test the judgment.

Read [the package format](viewkit/package-format.md) before you start. It
is the contract. The **checker** (`viewkit/view_lint.py`) enforces it.

## 1. Set up

- Find the **project adapter**: a project-local skill or document that says
  where views live, how to search evidence, and which rules apply
  ([what an adapter states](references/adapter.md)). With no adapter, ask the
  owner where the package goes, and snapshot every source into `sources/`.
- Copy this skill's `viewkit/` directory to the path the adapter names
  (default `<views-root>/.viewkit/`) when it is missing or its `VERSION` is
  older. The copy holds the checker and the format documents, so the package
  stays checkable on a machine without this skill. An upgrade changes the kit,
  not the package's historical log lines or old panel records.
- Create the package directory. Its name is the view's `id`.

**Complete when** `python3 <viewkit>/view_lint.py <package>` runs and reports
errors about missing files, not a crash.

## 2. Frame the question

Answer these from the material. Ask the owner only what you cannot observe.

- The **question**, in one sentence.
- The **decision** the view serves, at least two **actions** the owner could
  take, the date the decision must be made (`commit_by`), and the date the view
  ends (`decision_date`).
- The uncertain drivers that could change the action, their plausible ranges,
  the path and timing from each driver to the decision, and the breakpoint
  where the preferred action changes ([decision models](viewkit/decision-model.md)).
- Two to four **scenarios**: exclusive, exhaustive, each defined by a
  measurable outcome at a date ([how to write a question that resolves](viewkit/forecasting.md)).

**Complete when** `view.toml` and the scenario forecast in `forecasts.toml`
are written, and a stranger could resolve the scenario forecast from its rule.

## 3. State the base rate first

Before you read the case argument, name a reference class, count its cases,
and record the prior ([base rates](viewkit/forecasting.md)).

**Complete when** `[base_rate]` is filled, its claims exist as evidence claims,
and the first line of `forecast-log.jsonl` is the prior with
`"basis": "base-rate"`.

## 4. Read every source in full and write evidence claims

- List the pile: every source the owner gave, plus what the adapter's evidence
  search finds on each side of the question. Search for the side that the
  pile under-represents.
- Read the sources, charts and footnotes included. Organize the work around
  the decisive questions. Use source readers when a separate task needs them;
  a reader may cover several sources. Follow [the reader brief](viewkit/reader-brief.md)
  for evidence proposals, including when you write them yourself. Check them
  with `view_apply.py check`, decide each, and write them with
  `view_apply.py apply` ([claims and defeaters](viewkit/claims-and-defeaters.md)).
- Snapshot each source that no corpus holds into `sources/`, with its
  publication date and retrieval date.
- Add a `[[gap]]` for every source that is paid, blocked or unread. Leave
  paywalls and logins alone.

**Complete when** every source in the pile was read in full or is named in a
gap, each source that bears on the question has claims, and the checker
reports no quote, number or source error.

## 5. Build the argument

Write the inferences, assumptions and conclusions that connect the evidence to
the decision, each with its defeaters
([claims and defeaters](viewkit/claims-and-defeaters.md),
[assumptions and signposts](viewkit/assumptions-and-questions.md)). Build the
[decision model](viewkit/decision-model.md) where arithmetic or the path of a
driver could change the action. Follow the adapter's model requirements.
Record scripts in `models/index.toml`, with each value set by judgment as a
premise. State results "under the model's premises".

Verify decisive inputs against the original source, including its scope,
denominator, date and uncertainty. Seek the strongest contrary evidence.
Use a targeted independent source check for a decisive input, contradiction
or inference whose uncertainty could change the action. Give the checker the
source and claims without your preferred answer or probabilities, using the
[re-check brief](viewkit/reader-brief.md#the-re-check-brief). Record findings as
defeaters or corrections. A separate agent is useful when it supplies that
independence or needed expertise; agent counts and fixed samples are not
completion criteria. Record any unavailable independent check as a gap.

**Complete when** the decision follows through an explicit argument, the
model shows the ranges and breakpoints that matter, and each load-bearing
assumption has an early signal and trigger. Record verification findings,
leave no unused counter-evidence, and clear the checker's claim and graph
errors.

## 6. Forecast the uncertain events

- Register a binary forecast for each event that a trigger or an open question
  will need. Register them now: the wait for resolution cannot be shortened.
- Run a panel for the new scenario forecast. For binary forecasts, use an
  explicit `analyst` entry with a probability and substantive reasoning, or a
  panel when independent estimates would resolve a genuine uncertainty.
  Follow [forecasting rules](viewkit/forecasting.md) and the adapter.
- `view_graph.py brief <package> <forecast-id>` prints the current material.
  For a panel, `view_score.py pool` combines its runs into the log line.

**Complete when** every forecast has an accepted log entry, and each judgment
explains how the base rate, evidence and model support its probability.

## 7. Rank the open questions

Take candidate questions from two places only: each vulnerable assumption, and
each point where two panel runs disagreed. Give each its three probabilities,
order them, and tag each `acquire`, `wait` or `forecast`
([open questions](viewkit/assumptions-and-questions.md)).

**Complete when** `questions.toml` passes the coherence and order rules.

## 8. Write the reader view

Write `VIEW.md` as a one-page argument for someone who has not followed the
research. Open with prose before the first second-level heading. On the first
screen, state the answer, the decision it supports now, the main causal reason,
and the strongest evidence against it. Make the argument specific enough to
challenge. For investments, name the exposure, horizon and who bears the cost.
Use a benchmark the project permits, such as a rent or credit spread for a
sector view. Respect limits on security recommendations.

Keep `## What changed` as the first second-level heading. Date it and explain
what this new view adds to the owner's earlier material. Order the rest by
likely effect on the decision, rather than source arrival or research sequence.

Show the decisive quantities on comparable units, scope and dates. Separate
observations from estimates and assumptions. Explain how the model's ranges
affect the decision and which assumptions drive that result. Use the economic
breakpoint and early signals from step 5 to say what would change the action.
Show scenario probabilities next to the prior, and distinguish their scoring
cutoffs from the economic breakpoint. Include each assumption's latest reading
and trigger, the top open questions with their tags, and the gaps.

For example, replace "Demand remains resilient, but risks warrant monitoring"
with a concrete argument. For a fictional equipment lessor, write something like this.

> The lease protects the lender until June. After that, annual rent can fall
> only 10% before cash falls short. The owner collects $10m today and needs
> $9m to cover costs and debt payments. Two customers want to renew, but
> neither has signed. A binding offer above $9m would ease that concern.

**Complete when** you read only the finished page as its intended reader and
can explain the action, its decisive premise, the strongest objection, the
uncertainty and the evidence that would change the action. Remove repeated
conclusions, unexplained research labels and sentences that could describe any
investment unchanged. Link facts with descriptive source names. Keep raw
identifiers in the evidence record. Stay within 900 words by moving detailed
calculations and secondary cases into linked model notes.

## 9. Prove the package

- Append pass 1 to `passes.jsonl`.
- Run the checker. Fix the package until it reports zero errors. The checker
  is the judge: change the package, never the checker or its tolerance.
- Confirm that step 5's targeted verification covers the inputs and contrary
  evidence that determine the final action. Re-check affected claims after a
  correction. Expand a check when a fault points to other claims from the
  same source or with the same error. List unresolved findings and gaps.
- Commit the package the way the adapter says.

**Complete when** the checker reports zero errors on the committed package and
the verification findings are fixed or listed.

## 10. Hand over

Tell the owner, in this order: the view in three sentences, the probabilities
next to the prior, what would change it, the named gaps, and what only the
owner can supply. Point to `maintain-a-view` for keeping it true. Here and in
any later answer, each figure from the package carries its claim id, and a
figure that no claim holds is labelled "unchecked".
