# End-to-end browser testing

Use a browser test when the risk lives in a user journey, browser behavior, deployment configuration, or wiring across components. Prefer a narrower test when one component can prove the same contract.

For a broad health check on a disposable, interactive site, start with
[bounded Bombadil exploration](bombadil.md) even without a known bug.
Use agent inspection to understand the UI and investigate findings. Let the
runner explore and keep reproducible tests for confirmed defects.

## Name the journey

Record the reason for browser-level evidence:

```text
Journey: <who does what and reaches which observable outcome>
Risk: <integration or regression this browser test can expose>
Boundaries: <browser, API, auth, database, queue, third party>
Existing evidence: <what narrower tests already prove>
```

Keep the suite centered on critical journeys and boundary failures rather than repeating every validation case below the browser layer.

When starting a new end-to-end suite, get one complex critical journey that crosses most of the system passing first under a single command with isolated seeded state. Solving authentication, data seeding, and external test-mode boundaries on the first journey gives every later test a proven pattern.

**Complete when:** the journey, risk, and browser-only reason are explicit.

## Generated browser journeys

Keep a scripted example for critical paths. If a defect depends on unexpected
action order, first ask whether a reducer or coordinator can expose it with
generated histories. When real history, focus, events or cross-component
wiring matter, read [Bombadil exploration](bombadil.md) for a bounded search
on an isolated site. Use the existing browser runner for known sequences.

During either kind of journey, check for unexpected uncaught errors and failed
requests relevant to the feature. Distinguish intentional failures, unrelated
noise and product defects. Verify the actual outcome even when logs are clean.

## Assert as a user

With Playwright, prefer role, label, text, and intentional test-id locators over CSS or XPath structure. Use locator assertions, URL assertions, response waits, or application readiness signals instead of fixed sleeps.

Assert durable outcomes:

- visible or accessible state
- successful navigation
- persisted data observed through the UI or a supported public API
- a specific recovery path after a realistic failure

Keep each assertion near the action that makes it true. Network calls and DOM structure are assertions only when they are themselves the contract.

**Complete when:** every assertion describes an outcome a user or public client can observe.

## Isolate state and boundaries

Create unique data per test or worker. Reuse authenticated storage state or a fixture when login is outside the journey. Clean up durable records, or use isolated records with a safe expiry. Make tests independent of order and shared accounts before adding parallel workers.

Keep real the boundaries that motivate the test. Replace only a dependency that is unavailable, destructive, expensive, or intentionally fault-injected. Route replacements through Playwright network controls or a supported application seam, and record the realism lost.

**Complete when:** the test passes alone, in a changed order, and under its intended parallelism without residue from another test.

## Hide mechanics, not behavior

Put repeated setup and domain actions behind fixtures or focused helpers. A helper should name a meaningful operation such as `createPaidAccount` or `publishDraft`, not rename a click.

Use a page object only when it hides substantial selector, navigation, or synchronization detail shared across tests. Keep the journey readable without opening helper implementations.

**Complete when:** repeated mechanics have one owner and the test body still tells the user story.

## Prove and operate

Use the main testing process to show the journey goes red for its named counterfeit. On CI failure, preserve the Playwright trace plus the screenshots, video, console output, network evidence, and server logs justified by the project's budget.

Treat retries as classification: a test that passes on retry is flaky, not healthy. Reproduce it with the recorded project, seed, worker count, and repeat settings; inspect the trace; classify application race, test race, leaked state, environment failure, or unstable contract; then stress the fix.

Quarantine only through the tracked process in [test suite maintenance](test-suite-maintenance.md).

## Terminal interfaces

For a terminal UI, vary keys, resizing and interruption in a disposable
fixture. Check promised state and recovery. Keep a scripted regression.
Bombadil 0.8.1 marks its terminal driver experimental. Consult
`bombadil terminal test --help` before considering it. Use an isolated
test program without access to real user data or external effects.

## Primary references

- [Playwright best practices](https://playwright.dev/docs/best-practices)
- [Playwright auto-retrying assertions](https://playwright.dev/docs/test-assertions)
- [Playwright trace viewer](https://playwright.dev/docs/trace-viewer)
