# Exploring browser behavior with Bombadil

Use Bombadil for unexpected combinations of real browser actions. Keep a
scripted journey for the critical path. Let the agent design the checks and
interpret failures. Let the runner choose actions in the loop.

## Prepare a disposable target

Choose a local fixture or resettable test deployment with synthetic records,
fake integrations and no live accounts, purchases, messages or external
effects. Isolate outbound traffic. Origin restrictions alone cannot prevent
server-side effects. Use a fresh browser and reset application state between
attempts. Keep traces private because they include screenshots and page data.

Check `bombadil --version`, `bombadil browser test --help` and Chrome or
Chromium availability. These commands were exercised with 0.8.1. Respect
project dependency rules. If unavailable, generate legal actions with the
existing browser runner or record the gap.

## Choose what a failure means

1. For a short health check, omit the spec. Inspect exceptions, promise
   rejections, console errors and HTTP failures against expected behavior.
   A clean log says nothing about a silent wrong result.
2. For a feature, extract a public observation and assert a product promise.
   A button may complete immediately. Require its promised result or allowed
   error, never an invented spinner. Only enforce a deadline the product owns.
3. For deep workflows, start from a legal fixture near the transition or
   weight available actions. Vary distracting navigation between runs. Check
   the trace for the trigger, its outcome and important action pairs. A run
   that never changed shipping cannot clear a shipping-history bug.

## Start broad, then check reach

Set `url` to the isolated target. Use an absolute `file://` URL for a local
file. Start with a fresh trace directory.

```sh
run=$(mktemp -d)
bombadil browser test --headless --time-limit 30s --exit-on-violation \
  --output-path "$run/health.bin" "$url"
bombadil trace "$run/health.bin"
```

Inspect which actions actually followed each other. Suppose changing a
delivery option must preserve the address when returning to review. Extract
the checkout identity, step, address and option together. Record the entered
address independently. Compare it on return for the same checkout with no
intervening address edit. A different option must actually have been selected.

If runs keep leaving the form, generate actions from the current step.
Favor completing missing fields, then advancing once enabled. Keep runs
where back and navigation remain available. Compare completed change-and-return
sequences under the same time budget. More clicks alone tell you little.

## Try a small example

Assume a local editor with only Edit and Cancel. Its single output displays
Original, Draft or Published. Edit must show Draft and Cancel must restore
Original. Neither may publish even briefly. The following
`editor.js` uses the CLI's bundled modules. Export the generators and checks
you want. A wildcard export can expose non-runnable helper values.

```js
import { always } from "@antithesishq/bombadil";
import { extract } from "@antithesishq/bombadil/browser";
export { clicks } from "@antithesishq/bombadil/browser/defaults/actions";
export { noUncaughtExceptions } from "@antithesishq/bombadil/browser/defaults/properties";

const value = extract(({ document }) => document.querySelector("output")?.textContent);
export const neverPublishes = always(() => value.current !== "Published");
```

This narrow property cannot detect a missing editor or broken Edit control.
Prove separately that Edit shows Draft and Cancel restores Original. In a
disposable fixture, making Cancel show Published yielded a two-click failure.
Replay reached both clicks after the fix and the violation disappeared.
If the fixture disables its last action, a free run may end with
`no actions available`. Report that stop separately. Use a finite replay or
provide a legal next action before claiming a completed run.

Reset the fixture and use a fresh trace directory for the custom spec.

```sh
run=$(mktemp -d)
bombadil browser test --headless --time-limit 30s --exit-on-violation \
  --output-path "$run/run.bin" "$url" editor.js
bombadil trace "$run/run.bin"
```

## Reproduce a violation

Reset before each command. Keep the same build, spec, starting data and
browser options. Replay is best effort. Shrinking is experimental.

```sh
bombadil browser test --headless --reproduce "$run/run.bin" "$url" editor.js
bombadil browser shrink --headless --trace "$run/run.bin" \
  --output-path "$run/small.bin" "$url" editor.js
bombadil trace "$run/small.bin"
```

Separate a bad assumption, a diverged replay and a confirmed product failure.
Check that the reduced sequence violates the same promise. Preserve a focused
regression at the cheapest faithful level and prove it against both builds.
Keep randomized discovery outside deterministic test and mutation gates.
For repeated use, record new defects, false alarms, replay success and
investigation time. Compare with the existing tests before expanding use.

See the [upstream manual](https://antithesishq.github.io/bombadil/) for
specifications, custom actions and version-specific options.
