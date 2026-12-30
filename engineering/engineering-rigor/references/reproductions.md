# Checks that must fail on the old version

Run the check on the known-bad version first. It has four verdicts, and only the first
one counts:

| Verdict | It means |
| --- | --- |
| Wrong, for the predicted reason | The check works |
| Right | The scenario missed the defect |
| The control is wrong too | Nothing was tested |
| The scenario did not occur | Nothing was tested |

Let the script print the verdict. It exits with success only when the scenario
occurred and the control was right. Repair a test that has nothing to check; a filter
that takes it off the list hides a check that cannot fail.

When a simulation predicts the verdict, let it start from the empty state and send the
script's own requests. Each state that you set by hand is an assumption.

## When the known-bad version passes

Doubt the check in this order:

1. Can the system answer the question at all? Ask it without the risky state.
2. Does the bad state still exist when the question comes, or was it evicted, flushed
   or overwritten?
3. Did this request use it? Find the counter or log line, and assert it.
4. Do you look where the defect shows? Build the bad state once, then vary the place
   where you look.
5. What did earlier work leave behind?

## When it fails

- Trace one wrong value to its source. A single red run can be luck.
- Plant every leftover that the failure depends on, with values that differ clearly
  from the right ones. Leftovers that resemble them can hide the error.
- Repeat with another seed, twice in a row on one running system, on a system that
  has served other work, and **while** concurrent callers hit the same shared state
  at realistic load. Report the rate that you saw across enough runs (for example,
  10 runs under load) to see flakes.
- If concurrent traffic can overwrite the state your check sets up, do not stop
  after one brief pass: use the available time budget to repeat the setup-and-probe
  cycle until the defect appears or the budget runs low, keeping each round fast
  and isolated from other callers' data.
- Run the old version on cases that should pass. List everything else that differs
  between the two versions before you name the cause.
- When the control misses a limit by a hair, compute the expected value independently
  and keep the limit.

## When it depends on timing

Delay the side that has the right to the data, fill the result area with invalid
values, and take away one wait at a time. The wrong order then shows in every run, and
the right order still passes.

## When the visible result can hide the error

Go one level down, to raw values, bytes, counters or the first state that differs.
Compare with a reference that took the same path, so that equality can be exact.
Measure two identical runs first. Put the old rule back inside the test, and print how
far off it is: a small distance means a weak scenario.

**Complete when:** the last edit of the check was followed by a red on the old version
and a green on the new one, both more than once.
