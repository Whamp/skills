---
name: simplify-pass
description: Review your complete body of work, then simplify it, remove dead code and leftovers, and redo shortcuts properly.
disable-model-invocation: true
version: 1.0.0
author: Will Hampson
license: MIT
---

# Simplify Pass

Review your complete body of work. Identify missed opportunities for simplicity, and apply them. Code that made sense halfway through may not anymore. Reuse code that makes sense to be shared. Remove code that is now dead. Find leftovers from previous attempts. Find shortcuts you took, and do them properly.

Your body of work is every change you made for the current task, not only the last edit. Read the full diff against the point where the task started. If the invocation names a narrower scope, review that scope.

Keep the intended behavior. After the changes, run the checks that cover the changed code.

The pass is complete when the checks pass and you can report what you simplified, shared, removed, and redid, or why a part needed no change.
