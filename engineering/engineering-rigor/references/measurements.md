# When a number decides

## Before you tune

- Leave the part out of the whole system and time that. This is the most that you can
  win. Then ask why the limit is where it is.
- Find out what the program waits for. Counts of instructions, queries or allocations
  predict time only where it waits for them.
- Rank targets by the room that is left, times their share of the whole, with the real
  mix of sizes.
- Look at what is flat or missing: sizes that did not improve, workers without entries
  in the profile, small jobs that take longer than large ones. Take a timeline on one
  side of such a jump and find the single operation behind it before you move the
  threshold next to it.
- Write the "keep it if" line now: metric, sizes, threshold.

## Make the comparison fair

- Ask the running process what the baseline is: mode, build, flags, path. Two versions
  in one process can share a static or a setting that was read once.
- Use the arguments of the real caller, up to its largest size, with its data and its
  load pattern. Add one other pattern, such as bursts with pauses: a tight loop can
  hide a regression that the pauses show.
- Check the results of every timed run. A version that skips work is fast.
- Reset or refuse what survives from run to run: caches, files, placement, warm-up,
  other processes.
- Alternate old, new, new, old. When a restart costs more than a run, put the variants
  behind a switch that the running process reads. Take the switch out afterwards and
  prove that with a search.

## Know the noise

- Compare the old version with a second copy of itself first, under another name or in
  another place. The difference is your floor. More rounds shrink scatter and leave a
  bias as it is.
- When the old version disagrees with itself, find the input of the metric that
  changed, such as placement, hit rate or queue length, and compare equal units of
  work.
- A log of clock speed or load is a control only when something reads it.

## Read the result

- Split before you average: by size, by mode, by load. One average hid a loss of 41%
  next to a gain of 19%.
- Measure in place. A part that wins alone can win nothing in the whole system.
- Take one change at a time out of the final state. Changes alter each other's effect.
- Give each number its conditions: machine, sizes, load, clock.

## Keep or drop

- After a win, profile the same case again. The limit has moved.
- Record a dropped idea with its number, its conditions and what would reopen it. Test
  it again when those conditions change.
- When you rewrite a prototype cleanly, measure against the prototype too.

**Complete when:** the noise floor stands next to the gain, the results of the timed
runs were compared, and the gain was measured on the path that production takes.
