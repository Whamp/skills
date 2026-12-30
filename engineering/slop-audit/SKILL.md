---
name: slop-audit
description: Find unnecessary code and tests, have a second reviewer defend each candidate, and report without editing.
disable-model-invocation: true
argument-hint: "[optional paths]"
---

# Audit unnecessary code

Work read-only. Return the report in the conversation. Do not edit files, run
project code, post comments, open pull requests or start a cleanup. Apply the
same limits to the reviewer.

## 1. Account for the whole scope

Default to the repository. If the user names paths, audit those paths and
follow references outside them for evidence. Record the revision and local
changes. Inventory source and tests, including new non-ignored files. Identify
generated and third-party files separately and exclude them unless requested.

Read every included file in full. Track coverage against the inventory and
retrieve any truncated sections. If gaps remain, name them and mark the audit
partial. Never extrapolate from a sample.

## 2. Make a case for removal

Look for unused paths, pass-through layers, options that never vary, obsolete
compatibility code, impossible branches, duplicate logic, comments that repeat
the code, and tests that cannot catch a distinct regression. Existing scanner
results are leads. Code style or suspected authorship proves nothing.

For each candidate, name the exact range, the smallest change, and why behavior
would survive. For duplicates, identify what stays. For tests, name the fault
that remaining coverage still catches. Check the contract, entry points,
configuration, build scripts, dynamic lookup, public exports and downstream
users. An empty reference search alone cannot establish that deletion is safe.
Check lint rules, type checks and mutation tests for obligations that a caller
search misses. Finish these checks before sending candidates for review.

## 3. Try to keep it

Give a fresh, independent reviewer the candidate locations and proposed
changes in one batch. Ask them to inspect the code and make the strongest
case for keeping **each** item. Request a concrete caller, contract, failure
or lost regression check with a source location. Do not pass along your
verdict. Wait for that review before reporting results.

Check the evidence yourself. Give each candidate one outcome. Recommend it
as proposed, amend it to preserve a requirement, withdraw it, or leave it
unresolved. State what an amendment must retain. If either pass is missing,
mark the affected candidates unresolved and explain why.

## 4. Report

Lead with what is worth doing and why. Give the scope, revision, files read
versus inventoried, exclusions and gaps. Group recommendations by cause and
rank by benefit and risk. Cite file and line ranges, the evidence for removal,
the reviewer's strongest objection and how you resolved it.

Derive counts and line estimates from the same final list. Count each candidate
once, even if it needs several edits. For recommended and amended changes,
subtract replacement lines, count overlapping ranges once and exclude uncertain
savings and mutually exclusive alternatives. Check that group totals add up.
Zero is a valid result. Show useful rejected candidates and what saved them.
List actual bugs separately with their triggering conditions and effects.

Based on [Theo's audit prompt](https://x.com/theo/status/2136193762397438207).
