# Stand-ins for a system that you cannot run

"Blocked" hides a smaller question: which part of the shipped code can run here, and
what is the smallest thing underneath it that has to be replaced?

This is cheaper than it looks. In the work behind this skill, an agent needed 15
minutes for an interpreter that runs the compiled code of a missing processor, 7 more
for a shim of the vendor library, and 5 for a simulation that stopped a planned
rewrite.

A stand-in answers "is it right?". For "is it fast?", see the last section.

## Choose the cut

Replace the lowest boundary that you can, so that most of the shipped code runs
unchanged.

| Out of reach | Replace | Still real |
| --- | --- | --- |
| Processor, accelerator, device | An interpreter for the instructions that occur in the compiled output | What the compiler produced |
| Driver or vendor library | A shim with the same symbols that carries out or records each call | The host program and its order of calls |
| Cluster or network | A transport inside one process with seeded delay, reordering, loss and duplicates | The protocol code |
| Database or paid service | A local engine, or recorded exchanges | Queries and error handling |
| Scheduler or clock | A controlled clock and a seeded order of events | The concurrent code |
| Production load | A recorded trace with the real sizes and the real mix | The server |
| A redesign that is too large to try | A simulation from measured step times | Nothing: it only ranks ideas |

When the decision that you doubt sits deep inside code that cannot run here, look for
a way to call that decision alone, with the shipped lines unchanged. Then list the
decisions that stay out of reach.

## Build it in this order

1. Run one real case with the old version from end to end.
2. List every operation that the shipped code uses, with its data types, against what
   the stand-in supports. Stop with an error at everything else. A default branch
   turns a gap into a wrong result.
3. Compare each feature with a source that you did not write: the manual, or output
   recorded on the real system. Do this on the day you first rely on the feature.
   "It ran" says nothing about "it is right".
4. Fill memory and rows that nobody has written with the value that a faulty read
   would use: the highest score, the newest time stamp. A neutral marker can pass
   unnoticed.
5. Run the existing tests of the project through it, then the known-bad variants.

**Complete when:** each operation in the list names its source, and the stand-in has
rejected a broken build.

Comparing old code with new code is blind to an error of the stand-in, because both
go through it. Feed one non-zero input, one row or one event at a time instead. The
pattern of the wrong positions names the fault.

Make a simulation reproduce a number that was measured today before you ask it about
a change. Say which constants you fitted.

When a model describes code that already runs somewhere, replay a log of that code
through the model, with the data that was moved as well as the decisions. Then see it
reject the log of a broken build.

## Order and concurrency

Carry out the commands in every legal order that you can afford: fixed priorities
first, then seeded random ones. Record each read and write, and check that
conflicting ones are ordered. For a database or a service, check the recorded history
against the isolation or the order that it promises.

Comparing outputs is not enough. In one case the output was still right in half of
the runs after a needed wait had been removed, while the check of the ordering caught
every run.

## Keep recording apart from checking

A stub that accepts everything prints "not checked". If it prints "pass", the report
will say "pass".

## When the stand-in turns out wrong

Find each earlier result that used the faulty feature, repeat those, baselines
included, and say so in the report.

## When the real thing is forbidden

Make the forbidden call impossible: hide the device with an environment variable, or
put a harmless program of the same name first on the path. Read a wrapper script
before you start it. When a guard in the product blocks your substitute, leave the
guard alone and patch a scratch copy.

## Hand over to the real system

Write the commands that will settle the open claims, each with the expected result
and the line that decides keep or drop. Rehearse them with harmless arguments. When a
check that passed on the stand-in fails there, ask two questions: does the old version
fail too, and why did it pass before?

Take speed from the real system, or from something that reproduces a number measured
on the real one.
