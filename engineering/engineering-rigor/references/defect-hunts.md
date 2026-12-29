# Hunting defects that nobody reported

## Start from the false belief

A bug report from another system seldom fits your code line by line. Name what that
system wrongly believed, for example "this index still points to the live segment".
List your own stored beliefs of that kind: lengths, indices, versions, valid flags,
high-water marks, cache keys. Walk each one through every path that changes the belief
or the data: first use, partial hit, restart, failure half way, eviction, rollback, a
second user.

## Questions that find them

| Ask | It finds |
| --- | --- |
| Who sets this value, and is it still true after this path? | Marks that went stale |
| Is the value that was checked also the value that is used? | Rounding or clamping after the check |
| What stays behind when this fails or returns early, and does the caller know? | State that was half reset |
| Which lines select, copy and publish the same data? What are the three ranges at the exact boundary? | Data that was published and never copied |
| Who else uses the rule that was just found wrong? | The siblings of the defect |
| Which argument always has the same value in the tests, and what does the real caller pass? | Shapes that nobody tested, silent fallbacks |
| Which line enforces this limit? | Settings that nothing reads |
| Which test used to reach the code whose condition I just narrowed? | Tests that went quiet |

Write ranges as numbers. "Published 5 to 9, copied from 6" is visible at once. "The
ranges look consistent" is how such a defect survives.

## Show that a user can reach it

Follow each suspect back to the real call site, the defaults, the limits and the order
of selection. Then write it down as a sequence of requests that somebody can send.
This removes the suspects that cannot happen and gives you the test.

## Model what is right

When a wrong result is hard to see, track for each piece of data whether it is right,
and leave the values out. Start with everything wrong. Run the real decision functions
on this model and check every later use after each step. Add a check that the benefit
survives: a repair that switches the feature off passes all the others.

Run the full set of cases once and record the count. Keep a sample that is fast enough
to run always, and show that it still catches the known-bad variants. Count how often
each risky condition occurred, and how often all of them occurred together. Thousands
of passing cases that never meet the third condition prove nothing about it.

## Judge what you found

It is a defect when a check at the output fails; raw values and scores count as
output, because the visible answer can hide an error. A broken internal rule without a
wrong output is a suspect: report it with the event that would expose it.

Put each old rule back alone and read which tests fail. When a narrow test catches a
rule that a broad one misses, the inputs of the broad test never get there.

**Complete when:** each path that the request names has a verdict with its source, and
each finding has a sequence that somebody can run.
