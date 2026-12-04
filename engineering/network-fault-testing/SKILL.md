---
name: network-fault-testing
description: Network fault testing for retries, timeouts, reconnects, and idempotency while a real network delays, drops, duplicates, reorders, or resets traffic. Use to design, run, or review a netem or Toxiproxy fault campaign, to test a whole client or service against a protocol stand-in, and to triage what such a campaign finds.
---

# Network fault testing

A network fault campaign runs the real code over a real socket, injects faults
on the link, and checks a contract against the far side's own record after the
link heals. It reaches what timeouts, retries, and reconnects do when the
outcome of a request is unknown. Generated search chooses the fault episodes
and shrinks a failure to the smallest episode that breaks the contract.

## 1. Commit or return

Prefer an in-process seam. When the code reaches the network through a
transport interface, a fake transport or a deterministic simulator such as
[turmoil](https://github.com/tokio-rs/turmoil) or
[madsim](https://github.com/madsim-rs/madsim) gives exact replay and runs fast.
Commit to real faults when the kernel TCP stack, TLS, a driver, or a client
library you cannot change is part of the risk.

| Fault to reach | Injector | Limits |
| --- | --- | --- |
| TCP latency, bandwidth, stalls, resets, timeouts | [Toxiproxy](https://github.com/Shopify/toxiproxy#toxics) | Userspace proxy without root. Clients must connect through it. TCP only; its `packet_loss` toxic drops chunks of the byte stream, not packets. No reordering, duplication, or corruption. |
| Packet loss, reordering, duplication, corruption, UDP, kernel retransmission | [netem](https://man7.org/linux/man-pages/man8/tc-netem.8.html) | Needs `CAP_NET_ADMIN` and the `sch_netem` module. Acts on egress only. |
| One application event, such as dropping every connection after the Nth message | A scripted fault in the far side | Covers only the event you script. |

Combine injectors when the risks combine: netem for the link and a scripted
connection drop for a server restart. Write one outcome:

```text
Commit:
System under test: <the real code that crosses the network>
Far side: <the real server, or a protocol stand-in>
Injector: <netem | Toxiproxy | scripted fault, and the fault each must reach>
Contract: <invariants and the document each comes from>
Truth: <the far-side record the oracle reads>
Budget: <case count and wall time>
```

or:

```text
Return: Use <property-based testing with a fake transport | explicit examples> because <why real faults add no reach>.
```

**Complete when:** one outcome is written, and on Commit every field names a
concrete file, command, or document.

## 2. State the contract under faults

A request that times out may or may not have taken effect. Write invariants
that accept both outcomes and let the far side's record settle which one
happened. Qualify each invariant by what the system promises:

- Every acknowledged write is durable: none lost.
- An effect is applied at most once where the API promises idempotency, for
  example through an idempotency key.
- Nothing appears that no client sent.
- The system ends within a stated deadline after the link heals, and when it
  cannot confirm an outcome it says so and names where to check.

Read the truth from the far side, never from the client: the client's view is
what is under test. Check ordering rules when the far side receives each
request, as well as at the end, because the end state can hide a moment when a
rule was broken.

**Complete when:** each invariant names its contract source, says how it treats
unknown outcomes, and reads the far side's record.

## 3. Build the far side

Run the real server when it runs locally and exposes its record. When the far
side is a vendor service that a test cannot use, and the system reaches it
through a client library you cannot change, read [protocol
stand-in](references/protocol-stand-in.md) and build one.

**Complete when:** the system under test connects to the far side over TCP, a
fault-free run completes, and every request that the far side does not answer
is counted.

## 4. Generate fault episodes

A fault episode is an impaired phase with generated settings, followed by a
heal. Use the property-based testing library of the project; for operation
sequences, use its state machine support (the `property-based-testing` skill
covers stateful testing). When the system runs as one long call that the test
cannot step, such as a whole job or session, generate a list of episodes
instead and fire each one at an application event: the Nth message that the far
side receives. An event trigger hits the same protocol moment on every replay;
a wall-clock trigger does not.

Scale the timeouts of the system down together so a case runs in seconds, for
example a 15 s request timeout to 1 s. Draw delays from coarse steps far from
each timeout, such as 0, 100, 250, and 700 ms each way against 1 s. A delay
near a boundary passes or fails with scheduling noise. End every case with a
heal and a bounded wait, then check.

**Complete when:** the generator produces both acknowledged and unknown
outcomes, every impaired phase ends healed, and outcome counts are recorded.

## 5. Isolate and reset

Run netem only inside a throwaway network namespace or container. Read [netem
isolation](references/netem-isolation.md) for the namespace, the preflight
probe, CI and Docker limits, the netem seed, and the wait for retransmissions.

Give every case and every shrink attempt a fresh far side and a reset injector.
Close every connection that a case opened in a `finally` block, short-lived
ones too, and reset process-global state that the client library keeps. A
leaked connection or handler fails the next case with an error that looks like
a fault finding.

**Complete when:** the preflight passes, host interfaces stay untouched, and
every case starts with no fault, no open connection, and fresh state.

## 6. Prove reach and discrimination

Count outcomes per case and print the counts after the campaign: unknown
outcomes, delays armed past a timeout, connection drops, how each run ended,
and requests the far side did not answer. Impaired phases must produce unknown
outcomes, not only slow successes.

Then run a safe counterfeit, such as a server that ignores the idempotency key,
and confirm that the property goes red and shrinks. Choose a counterfeit that
only the property can see. In a system with defense in depth, a later guard can
catch the counterfeit, and the property stays green while the guard you removed
is gone; that proves the later guard, not the property. Follow the
discrimination step of `property-based-testing`.

**Complete when:** the outcome counts show the risky path, and the counterfeit
fails with a small counterexample.

## 7. Triage, record, and convert

Record the case, the fault settings, and the netem `seed` when the system
supports it. A seed fixes netem's random choices only for the same packet
sequence; application timing still varies, so a failure may not replay exactly
and can vanish during shrinking. Hypothesis reports that as a flaky failure.

Sort each failure into one class:

- **Contract break**: an invariant fails. Fix the system.
- **Misleading report**: the system fails safe, but its message hides the
  cause, such as a raw socket error where the reader needs the request that
  failed and where to check its outcome. Fix the message.
- **Harness defect**: a gap in the far side, a leaked connection, or a missed
  reset. Fix the harness and rerun before you report anything.

Turn each understood failure of the system into an explicit regression test
through the fastest seam that reproduces it, often an in-process fake of the
socket that delivers the library's own disconnect event. Keep the campaign out
of the default test suite and document the command that runs it.

**Complete when:** every failure has its replay record and class, every harness
defect is fixed, and every understood failure of the system has an explicit
regression test.

## Worked example

[network_fault_retry.py](references/examples/network_fault_retry.py) runs a
small append-log server and client inside a network namespace. A write commits,
and netem delays its reply past the client's 300 ms timeout. The client retries
with the same idempotency key. After healing, a read must show each
acknowledged write exactly once, each unknown-outcome write at most once, and
nothing unsent. Run it from this skill's directory:

```sh
uv run --with hypothesis python references/examples/network_fault_retry.py
COUNTERFEIT_NO_DEDUP=1 uv run --with hypothesis python references/examples/network_fault_retry.py
```

The first command passes in under a minute. The second disables deduplication
and must fail. It takes a few minutes, because every shrink attempt replays real
network time, and it shrinks to one or two fault episodes, such as:

```text
state.fault_episode(delay_ms=100, loss_pct=0, seed=0, writes=1)
AssertionError: unknown-outcome w0 stored 2 times
```

The counterfeit proves only the exactly-once check. The example's in-memory
server cannot lose or invent a write, so the checks for lost and unsent writes
cannot fail here. They guard a real server, and each needs its own counterfeit
there, such as a server that drops a write after acknowledging it.

Inside a container or another namespace you made yourself, set
`NETWORK_FAULT_NAMESPACE=1` so the example does not call `unshare`.
