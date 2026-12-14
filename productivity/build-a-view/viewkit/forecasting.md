# Forecasting in a view

How to write forecasts that can be scored, start them from a base rate, and
record an analyst judgment or combine forecaster runs. Field names follow
[package-format.md](package-format.md).

## Write a question that resolves

A forecast is useful only when a stranger could decide later whether it came
true. Each entry in `forecasts.toml` therefore states:

- **the event** in one sentence, with a number and a unit where it has one;
- **the date** on which it is decided (`resolution_date`);
- **the source** that decides it (`resolution_source`): a named series, filing
  or publication that will exist on that date;
- **the rule** (`resolution_rule`): how to read the source, including what
  happens when the source is revised, missing or ambiguous.

Test: give the rule to someone who has not read the view. If they would need
to ask you a question to resolve it, rewrite it.

The **scenarios** are one categorical forecast. Give each scenario a measurable
outcome at a date, make them exclusive, and make "none of the others" a scenario
so that they are exhaustive.

Then test the rule against each side's own story. Take the strongest source
that predicts each scenario, and follow the path it describes through your
rule. The path must resolve to that scenario. A rule under which the bears'
own path resolves as the bulls' scenario measures the rule, not the world:
change the measure, the level or the date until each side would accept it.
Measure where each side says the change will show first, and record what the
rule cannot see as a defeater on the conclusion.

The rule shapes the numbers. When a change of rule alone moves a scenario by
more than `probability_move`, say so in the reader view, and keep the rule
out of the argument: a conclusion or a stance rests on claims, never on "the
rule makes this unlikely". The owner settles the rule; each change of rule
voids the forecast and restarts its record.

## Start from the base rate

Do this before you read the case argument, so the argument cannot shape it.

1. Name a **reference class**: past cases of the same kind (for example
   "capital-spending booms in new infrastructure since 1990", or "30-day
   changes in this series since 2000").
2. Count: how many cases, and in how many did each scenario happen. Use data,
   not memory, when data exists. Write each count as an evidence claim with a
   quote, like any other claim.
3. Record the result in `[base_rate]` and as the first log entry, with
   `"basis": "base-rate"`.

State the prior for each scenario **as its resolution rule measures it**. A
reference class may say "most booms ended in a bust", while the rule asks for
a capex fall or a vacancy level by a date. Say how the class outcome maps onto
the rule's measure and date, and lower the prior for a rule that is narrower
or earlier than the class outcome.

A binary forecast gets a base rate too when its history can be counted, such
as how often a series moved that far in past windows of the same length.
When no class can be counted, say so in the analyst's reason or the panel's
brief and state the judgment used as the starting point.

A small or loosely matched reference class is still worth more than none. Say
how many cases it has, and add a defeater of kind `selection` or `segment` to
the base-rate claim when the match is loose.

## Choose the basis for the judgment

Use a panel for a scenario forecast when it is new or when a load-bearing
premise changes its statement or status. For a binary forecast, use an explicit analyst
judgment by default. Use a binary panel when independent estimates would
address a genuine uncertainty, or when the adapter requires one.

An analyst entry has `"basis": "analyst"`, a scalar `p` in [0, 1], and a
substantive `reason`. Explain the starting rate, the decisive evidence or model
premises, how they change the estimate, and what uncertainty remains. Name
relevant claims and model outputs. State judgment as judgment. An analyst
entry has neither `runs` nor `seats`, even empty lists. It is never used for a
categorical forecast. The checker tests the probability, the basis and a
non-empty reason; source verification must assess the reason's substance.

When a pass merely updates a supporting figure or a defeater, append an
`update` with unchanged odds and explain why. A resolved question may instead
supply its stated conditional probability. Other probability moves need a new
explicit judgment, using `analyst` for a binary forecast or a panel. Preserve
all earlier entries and their original bases, runs, seats and reasons.

## Run a panel of forecaster runs

One run is noisy. A panel is several runs on the same brief, combined. Runs
from one model are repeated estimates that share that model's errors and the
brief's framing, so combining them smooths the noise of single runs, not the
errors they share. The points where runs disagree are candidate open
questions.

- Run at least five forecasters. Each starts with only the brief in
  [forecaster-brief.md](forecaster-brief.md), the question with its resolution
  rule, the base rate, and the claims with their types, stakes, dates and
  defeaters. A forecaster never sees another forecaster's answer, the reader
  view, or an earlier probability.
- Use subagents where the harness has them, or the panel command that the
  project adapter names. The adapter may name seats from several model
  families. A seat that fails is replaced once. The panel command fails when
  the panel is still short of five runs, and `view_score.py pool` refuses
  fewer than five.
  The seat of each run is saved in the log entry's `seats`, so later scores
  can compare seats.
- Combine binary answers by the mean in log-odds, after clipping each to
  [0.01, 0.99]. Combine categorical answers by the normalized geometric mean,
  after flooring each probability at 0.01. Record every run in the log entry's
  `runs`. The checker recomputes the combination. `view_score.py pool` does
  the combination and prints the log line.
- Keep each forecaster's reasons. Where two runs differ by 0.05 or more on a
  scenario, the reasons name a candidate open question (see
  [assumptions-and-questions.md](assumptions-and-questions.md)).

## Score and learn

- `view_score.py score <package>...` gives the Brier score of every resolved
  forecast and a calibration table. Brier score for a binary forecast is
  `(p - outcome)^2`: 0 is perfect, 0.25 is what always answering 50% earns.
- Compare with the base rate: a view that does not beat its own prior on
  resolved forecasts is adding noise.
- When at least 30 forecasts have resolved across the project's views, read
  the calibration table. If forecasts near 80% come true about 65% of the time,
  say so in each reader view and pull new forecasts toward 50% by that much.
  With fewer resolved forecasts, the table is noise; do not adjust.
- Forecast horizons beyond about five years have little measured skill. For a
  long question, register nearer signposts that resolve within one or two
  years, and score those.
