---
name: engineering-rigor
description: Calibrate checks before trusting them on hard engineering work. Use when the real hardware, system or load is out of reach, when hunting defects nobody reported, or when a passing test, benchmark, emulator, simulation or reproduction could still miss the failure.
---

# Engineering rigor

A wrong check can look exactly like success. The test never reaches the new path.
The baseline of the benchmark runs in the wrong mode. The model assumes the one step
that holds the defect.

So treat every test, benchmark, emulator, model, profiler and script as an
**instrument**. Its reading counts after **calibration**, and only for what the
instrument can see.

**Does one check cover the change?** Break the changed line, see that check fail for
the reason you expect, restore the line, report, and leave this skill. Stay when a
mistake would be silent, when the real target cannot run here, or when the decision
rests on a check that nobody has seen fail.

Before step 2, read the guide that fits:

- [Stand-ins](references/stand-ins.md): hardware, a service, load or access is
  missing.
- [Defect hunts](references/defect-hunts.md): an audit, a doubtful area, or a bug
  report from another system.
- [Measurements](references/measurements.md): a number decides what stays.
- [Reproductions](references/reproductions.md): a check has to fail on the old
  version and pass on the new one.
- [Long runs](references/long-runs.md): the work outlives your context, or somebody
  else continues it.

## 1. Write down the claims

Open a notes file outside the diff (such as a temporary directory or a sibling scratch
folder). List the sentences that you want to be able to write at the end, such as
"same results", "no race", "20% faster" or "not affected". Next to each one, write
the observation that would refute it.

- Copy in every path, item and limit that the request names. Each one ends with
  evidence or with "not checked".
- Facts in the request are claims too: the cause, the count, "X is the bottleneck",
  "all tests pass". Check the ones that the work stands on.
- Search the code, its history and its other branches for earlier measurements,
  rejected attempts and a sibling that already does it right.
- Keep the version before your change runnable. For a fix it is the known-bad, for
  anything else the reference.

**Complete when:** each claim has an observation that would refute it, and each item
that the request names is in the list.

## 2. Get an instrument that runs the real code

Reading finds suspects. Running settles them. When hardware, access, cost or danger
keeps you away from the real system, build a stand-in that executes the code that
ships. "Cannot be tested here" is a claim too. Its evidence is the stand-in that you
tried and the step that stopped it.

**Complete when:** each claim names a command that executes the shipped code, or the
step that stopped your stand-in.

## 3. Calibrate it

| Instrument | Known-bad, has to go red | Known-good, has to stay green |
| --- | --- | --- |
| Test, audit script | The old version, or one planted defect | A case whose answer comes from the specification |
| Benchmark | The old version, slowed by the gain that you hope for | The old version against a copy of itself |
| Emulator, simulation, model | An input that fails on the real system, or a planted defect | A result recorded on the real system |
| Search with zero hits | A planted match | A file that has none |

Keep one record for each claim in the notes file, for example:

```text
Claim:       the cache returns the same rows as the database
Check:       python compare.py --seed 7, line "N of M rows differ"
Known-bad:   no invalidation on delete -> "12 of 4000 rows differ", all deleted ids
Known-good:  cache switched off -> "0 of 4000 rows differ"
Reach:       "cache hits: 2913" in the same run
Blind to:    parallel writers (one client), expiry (the fake clock stands still)
```

**A green counts only after the known-bad went red for the reason you predicted.**

- **Known-bad.** Put in one defect at a time: the old rule, a missing step, an
  off-by-one at the boundary. Predict the message, then read it. Break every layer
  that the claim stands on: the rules, and also the copying, the wiring and the
  settings. A caught defect speaks only for the layer that it touches. One for each
  layer is enough; then go on to the next claim.
  [`known_bad.py`](scripts/known_bad.py) applies a list of defects, compares each
  failure with your prediction and restores the files, e.g.
  `python3 <skill-dir>/scripts/known_bad.py variants.json --timeout 30 -- <cmd>`;
  `--help` shows the JSON format.
- **Reach.** Let the check print what it really used: build, path, parameters,
  number of cases. Stop at a failed build, and read the exit code of the command
  itself, not of the pipe behind it.
- **Inputs that can show the error.** Distinct rows, sizes on both sides of each
  limit, ties, duplicates, missing values, late and repeated messages. Put the defect
  in and count the outputs that change.
- **Leftovers.** List what survives from one run to the next: caches, files, buffers,
  processes, build output. Reset it, or plant it yourself. When other callers share
  that state concurrently, calibrate the check under active concurrent load rather
  than only on an idle system.
- After each edit of a check, see it red again.

**Complete when:** each record holds the failure line that you saw and a count, and
each planted defect that survived has led to an input that exposes it, or to a reason
why no such input exists.

## 4. Do the work, and stop at surprises

- Run the correctness check on the first version that builds, before you tune it or
  build on it.
- Write each doubt and each planned check into the notes at once. Only a run, or code
  that you had not opened, takes it off the list.
- Predict a result before you read it. A reading that differs is a surprise: it speaks
  about the instrument first and about the code second. Explain it before the next
  change.

| Reading | Suspect first | Next call |
| --- | --- | --- |
| Zero differences, or no effect at all | The new code did not run | Count what was compared; print the path taken with the arguments of the real caller |
| The first result is what you hoped for | The baseline | Print the mode, build, arguments and data that the baseline used |
| Old and new both fail | The harness, or the question | Record "nothing tested" and repair the harness |
| A planted defect survives | It changes nothing, or no input reached it | Compare how much ran (cases, states, lines) with the healthy run |
| Same input, different result | Leftovers, timing, iteration order | Trace one wrong value to its source, then plant that state |
| Less work takes longer, or a number is impossible | A fallback, a fixed limit | Sort by size and look for the jump |
| A job ends much sooner than it can | Its exit code | Read its log; check that the product exists and is new |
| Two explanations in a row were wrong | Your picture of the failure | Group all good and bad cases by each property of the input |
| "That is only noise" | The explanation | Find a case where it demands exactly zero, and look there |

**Complete when:** each surprise has a cause that you tested, or a line in the report.

## 5. Go where the instruments are blind

The defect that remains sits in what they replaced, assumed or never fed in. Two
instruments from one author share their assumptions.

- Take each "Blind to" line. Open the real code of that step and compare it with the
  assumption, in numbers, at the exact boundary.
- Answer a doubt with something new: a run, a file that you had not opened, or a
  question that you had not asked. "I judged that safe earlier" is a doubt.
- Follow the whole path from the entry point to the result, through the files that you
  did not touch. A diff cannot show the faulty line that it leaves unchanged.
- If you can start a sub-agent, give a fresh one the claims, the path and the "Blind
  to" lines, and keep your conclusions out. Prefer another model where you may choose
  one. Ask for a concrete input that breaks a claim.

**Complete when:** every "Blind to" line has a result from something else, or stands
in the report as not checked.

## 6. Report at the strength of the evidence

In your draft notes, mark each statement as ran, read, inferred or not run, then
state those limits naturally in plain prose in the report you hand over (do not leave
bracketed tags on sentences). Write a result only after you have read the output.
Then search your draft for these claims and check what they need:

| Claim | Needs |
| --- | --- |
| cannot be tested | The step that stopped the stand-in |
| passes | How many ran, and the red on the known-bad |
| fixed | The old version failing the same check |
| faster, smaller | What the baseline ran, the noise, right results in the same runs, the effect in the whole system, the worst case beside the average |
| safe, not affected | One row for each path that the request names, with how it was checked |
| normal use never does this | That use, generated and run on the old and the new version |
| all, every, none, same, final | A count from a search or from the data |
| because, only when | A run in which taking that condition away took the effect away |

Copy numbers from output files, with their conditions. Name what you dropped, with
its number and with what would reopen it. Text that somebody will pass on, such as a
mail, a changelog entry or a commit message, leaves your report behind: write its
limits into the text itself, and the case that got worse.

The evidence decides what you report. The person who asked decides what ships. Fix a
defect that falls within the task and can be repaired cleanly; do not use a fixable
defect as a reason to leave the task undone. When the remaining trade-off still
speaks against the request, ask if the requester can answer. Only when finishing
unattended, still do the reversible part that does no harm, put the counter-evidence
into the first sentences, and give the step that takes the change back; stop before
any unfixed step that would still lose data or cannot be reversed.

**Complete when:** a reader can trace each statement to a command or a line, and sees
what was not checked.

Where the `testing` skill is installed, it decides which tests to write and how. This
skill decides what a reading is worth.
