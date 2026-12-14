# Model the decision

Start with the action the owner must choose and the date of that choice.
Work back to the uncertain drivers that could change the action. Follow the
project adapter's requirements for model outputs, horizons and data.

## Build the causal path

For each decisive driver, state its current reading, plausible range, timing,
and the mechanism that connects it to the outcome and the action. Separate
what a source measured from an estimate and from your judgment. Attach the
inputs to evidence claims and uncertain premises to assumption claims.

Model the path over the relevant horizon, including delays and constraints.
A single end-date number can hide a failure before then. Use arithmetic when
it can test the argument. A small table or equation is enough when code adds
nothing. Register scripts in `models/index.toml` with their inputs, premises
and outputs. Keep calculation notes beside the model.

Show the consequence of each plausible driver range, then the combinations
that could change the action. State correlations or constraints that make a
combination implausible. Scenario combinations establish coverage, not
probabilities. Estimate their weights only when evidence and reasoning support
them, and label unestimated weights explicitly.

## Find the breakpoint and the early signal

Find the level, timing or combination at which the preferred action changes.
Distinguish an economic breakpoint from the cutoff used to score a forecast.
If a breakpoint cannot yet be estimated, name the missing input and how much
its plausible range changes the decision. Avoid precision the evidence cannot
support.

For each load-bearing assumption, choose the earliest observable signal that
would distinguish the competing paths before the action must be taken.
Name its source, unit, expected direction, date or cadence, latest reading and
trigger. State how the signal could mislead, including revisions or coverage
gaps. Record the assumption's signpost and trigger in its claim, and register
an event forecast when an open question needs one.

Prioritize research whose answer could change the action, materially change
its margin of safety, or distinguish the paths while there is time to act.
A stable supporting fact needs less work than an uncertain premise that
controls the result. Test the strongest contrary case against the same model.

## Report the result

Show the path, the consequential ranges, the action's breakpoint, and the next
early signal in `VIEW.md`. State results under the model's premises and name
the assumptions that dominate them. Explain how evidence and model results
inform probabilities. A sensitivity range is not a probability distribution.
Keep source verification separate from checking arithmetic. Either can be
correct while the other is wrong.
