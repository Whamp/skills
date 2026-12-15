---
name: verify-end-to-end
description: Prove a change works end to end the way a user meets it, and commit the tooling that starts, drives, and stops the system.
disable-model-invocation: true
license: MIT
---

# Verify End to End

Prove the change works the way a senior engineer would before opening a pull request: start the real system, use it the way a user does, and keep evidence that a skeptical reviewer would accept. Evidence counts as proof only when it would look different if the change were broken.

The work leaves two things behind: a verdict with evidence for this change, and the smallest tooling the next change can reuse to start, drive, and stop the system. Build that tooling as part of the job, including changes to the development environment.

## 1. Write the journeys

Read the diff against its base and the request that motivated it. For each user-visible claim, write one journey:

```text
Journey: <who> does <what> through <which surface>
Observe: <what the user sees, plus each side effect the claim depends on>
Failure signal: <what the same journey shows if the change is broken or absent>
```

Add one journey for the nearest existing behavior the change could break.

**Complete when:** every user-visible claim has a journey whose end state a user or public client can observe, and each journey names its failure signal.

## 2. Build the harness

Start from what the repository already has: its `AGENTS.md`, README quickstart, task runner, package scripts, container compose files, and existing browser or API tests. Reuse or build the smallest repeatable way to:

- **Start** every service the journeys touch, from an empty data directory, with migrations and seed data. Return only when the system is usable and is running the changed build: a seeded user can sign in, or the first real request succeeds. A port that answers is not yet usable.
- **Drive** each journey through the real user surface. Read [driving each surface](references/surfaces.md) for web, command-line, API, background-job, desktop, and mobile recipes.
- **Stop** exactly what Start created. Record process and container identifiers when they start, and stop only those, never by name or port.

Confirm that every writable dependency and outgoing destination is local, disposable, or a provider sandbox before the first start: no production or shared staging data, accounts, or live third-party endpoints. Give the instance its own ports, data directory, and browser profile. Read secrets from the environment or an untracked file, and commit only the names they need.

When a journey needs state that the user surface reaches only slowly, add a **maintenance shaft**: a development-only entry point that seeds data, advances a clock, or reads internal state. Shafts set up the scene and may confirm side effects. The action under test and its visible outcome always go through the user surface. Guard each shaft so production builds cannot reach it, and verify that guard.

**Complete when:** Start reaches a usable state on the changed build, and Stop leaves no stranded processes, containers, or ports.

## 3. Reproduce the failure on the base

For a bug fix or a subtle behavior change, run the same journey on the base revision in a temporary worktree and confirm it shows the failure signal. This proves the journey can tell the two revisions apart. Skip this step for net-new features whose outcome cannot exist on the base, and for changes whose schema or tooling the base cannot run. Record the reason for each skip. Remove the temporary worktree afterward.

**Complete when:** each bug-fix or behavior-change journey shows its failure signal on the base, or the reason it could not run is recorded.

## 4. Prove the change

Run every journey on the final code and record the commit it ran on. For each claimed effect, compare what happened with what the journey expects, and confirm persisted effects with a fresh read. Read the browser console, failed requests, and service logs from the run. An unexplained error fails the journey.

Then push on the change once, as a user would by accident: reload mid-flow, go back, submit empty or oversized input, use a second tab or user, or restart a service and confirm the state persisted. Choose the attempts that fit the changed area.

Keep the evidence in a directory that Git ignores, such as `.verify/<date>-<change>/`; add it to `.git/info/exclude` if needed. Use screenshots for visible state, a short video for timing or multi-step flows, and transcripts for terminal and HTTP work. Keep credentials and session state out of the evidence, and redact sensitive data before sharing it. Next to the evidence, record the commit and the exact command that reproduces each journey.

A failed journey is a finding. Record it with its evidence and keep the journey exact. After any code, tooling, or shaft edit, run the affected journeys again.

**Complete when:** every journey is verified, failed, or blocked on the final commit, with evidence of the action and its result. A journey whose decisive observation was unavailable is blocked.

## 5. Document and commit the tooling

Run Stop and confirm the evidence survived. Add a brief section to `AGENTS.md` that names the commands to start, drive, and stop the system, the seed accounts, each maintenance shaft and its guard, and the non-obvious prerequisites. Leave out what the scripts already state.

Stage the tooling and `AGENTS.md` files by name, inspect the staged diff for evidence, secrets, and unrelated edits, and commit them separately from the product change.

**Complete when:** a fresh agent with only `AGENTS.md` could start the system, run one journey, and stop it, and the commit holds only tooling and documentation.

## 6. Report

Lead with the overall verdict. Then give each journey its result (verified, failed, or blocked), its base result or the reason it was skipped, and a link to its evidence. Show the key screenshots or video directly to the user. Name what stays unverified, such as production-only configuration or a third-party sandbox, and say what realism each substitute lost.
