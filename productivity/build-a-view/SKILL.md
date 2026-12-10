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

The measured evidence behind this method: scored probabilities, base rates and
combining independent forecasters improve accuracy. Structure by itself does
not. So the structure here exists to make the view checkable and updatable, and
the numbers come from a base rate and a panel of forecaster runs.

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
  stays checkable on a machine without this skill.
- Create the package directory. Its name is the view's `id`.

**Complete when** `python3 <viewkit>/view_lint.py <package>` runs and reports
errors about missing files, not a crash.

## 2. Frame the question

Answer these from the material. Ask the owner only what you cannot observe.

- The **question**, in one sentence.
- The **decision** the view serves, at least two **actions** the owner could
  take, the date the decision must be made (`commit_by`), and the date the view
  ends (`decision_date`).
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
- Give each source to one reader (a subagent where the harness has them), on
  the reader model the adapter names. The reader reads the whole source,
  charts and footnotes included, and writes proposed evidence claims to a
  file in the adapter's working folder ([the reader brief](viewkit/reader-brief.md),
  [claims and defeaters](viewkit/claims-and-defeaters.md)). Check them with
  `view_apply.py check`, decide each, and write them with `view_apply.py apply`.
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
[assumptions and signposts](viewkit/assumptions-and-questions.md)). When a
script does the arithmetic, record it in `models/index.toml` with each value
it sets by judgment as a premise, and state its result "under the model's
premises", never as a finding.

Then run one **adversary**: an agent that receives the raw sources and the
claim files, without your notes or any probabilities, and does a short
seller's work. It looks for a
claim that its quote does not support, a number that does not reconcile, a
source with a stake that the view trusts too much, and the strongest missing
counter-argument. Record each finding as a defeater or fix the claim.

**Complete when** every conclusion reaches evidence and an assumption, every
assumption has a signpost and trigger, every adversary finding is recorded,
`view_graph.py unused` lists no claim that cuts against a conclusion, and the
checker reports no claim or graph error.

## 6. Forecast with a panel

- Register a binary forecast for each event that a trigger or an open question
  will need. Register them now: the wait for resolution is the one step that
  cannot be shortened.
- Run the panel on the scenario forecast and on each binary forecast
  ([panel rules](viewkit/forecasting.md), [the brief](viewkit/forecaster-brief.md)).
  `view_graph.py brief <package> <forecast-id>` prints each forecaster's
  material. Log each combined answer with its runs: `view_score.py pool`
  prints the line.

**Complete when** every forecast has a log entry whose runs the checker
accepts.

## 7. Rank the open questions

Take candidate questions from two places only: each vulnerable assumption, and
each point where two panel runs disagreed. Give each its three probabilities,
order them, and tag each `acquire`, `wait` or `forecast`
([open questions](viewkit/assumptions-and-questions.md)).

**Complete when** `questions.toml` passes the coherence and order rules.

## 8. Write the reader view

Write `VIEW.md` for the owner: one page, plain words. Lead with
`## What changed` (for a new view: what this view says that the owner's
earlier material did not). Then the scenario probabilities next to the prior,
what they mean for the decision, each assumption with its trigger and latest
reading, the top open questions with their tags, and the gaps.

**Complete when** a reader who sees only `VIEW.md` could say what the view
is, how sure it is, and what would change it.

## 9. Prove the package

- Append pass 1 to `passes.jsonl`.
- Run the checker. Fix the package until it reports zero errors. The checker
  is the judge: change the package, never the checker or its tolerance.
- Ask for one **independent reading** by a model from a different family where
  one is available: it receives the raw sources and the package, without your
  summary. It samples 30 evidence claims and reports each one whose statement
  says more than its quote. It also looks for numbers that do not reconcile, a
  source with a stake that the view trusts too much, the strongest missing
  counter-argument, and a scenario rule that favours one side. When the sample
  finds a fault, the same fault is in the claims it did not sample: re-check
  every evidence claim before the second round. Stop after two rounds and
  report what remains.
- Commit the package the way the adapter says.

**Complete when** the checker reports zero errors on the committed package and
the independent reading's findings are fixed or listed.

## 10. Hand over

Tell the owner, in this order: the view in three sentences, the probabilities
next to the prior, what would change it, the named gaps, and what only the
owner can supply. Point to `maintain-a-view` for keeping it true. Here and in
any later answer, each figure from the package carries its claim id, and a
figure that no claim holds is labelled "unchecked".
