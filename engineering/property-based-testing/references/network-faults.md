# Network faults

Use this page when a property must hold while the network delays, drops, or
resets traffic. The property generates operation sequences and fault settings,
runs the real system over a real socket under those faults, checks the contract
against the far side's own record after healing, and shrinks a failure to the
smallest fault that breaks it.

## Choose the injector

Prefer an in-process seam. When the code reaches the network through a
transport interface, a fake transport or a deterministic simulator such as
[turmoil](https://github.com/tokio-rs/turmoil) or
[madsim](https://github.com/madsim-rs/madsim) gives exact replay and runs fast.
Inject real faults only when the kernel TCP stack, TLS, a driver, or a client
library you cannot change is part of the risk.

| Fault to reach | Injector | Limits |
| --- | --- | --- |
| TCP latency, bandwidth, stalls, resets, timeouts | [Toxiproxy](https://github.com/Shopify/toxiproxy#toxics) | Userspace proxy without root. Clients must connect through it. TCP only; its `packet_loss` toxic drops chunks of the byte stream, not packets. No reordering, duplication, or corruption. |
| Packet loss, reordering, duplication, corruption, UDP, kernel retransmission | [netem](https://man7.org/linux/man-pages/man8/tc-netem.8.html) | Needs `CAP_NET_ADMIN` and the `sch_netem` module. Acts on egress only. |
| One application event, such as dropping the reply after the write commits or every connection after the Nth message | A scripted fault in the far side that triggers on that event | Covers only the event you script. |

Combine injectors when the risks combine, such as netem for the link and a
scripted connection drop for a server restart.

**Complete when:** the injector is chosen and the fault it must reach is named.

## Process

### 1. State the contract under faults

A request that times out may or may not have taken effect. Write invariants
that accept both outcomes and let a read over the healed link settle which one
happened. Qualify each invariant by what the system promises:

- Every acknowledged write is durable: none lost.
- An effect is applied at most once where the API promises idempotency, for
  example through an idempotency key.
- Nothing appears that no client sent.
- The system recovers within a stated deadline after the link heals. When it
  cannot confirm an outcome, it says so and names where to check.

Read the truth from the far side, never from the client: the client's view is
what is under test. Check ordering rules when the far side receives each
request, as well as at the end, because the end state can hide a moment when a
rule was broken.

**Complete when:** each invariant names its contract source, says how it treats
unknown outcomes, and reads the far side's record.

### 2. Build the far side

Run the real server when it runs locally and exposes its record. When the far
side is a vendor service that a test cannot use, and the system reaches it
through a client library you cannot change, read [protocol
stand-in](protocol-stand-in.md) and build one.

**Complete when:** the system under test connects to the far side over TCP, a
fault-free run completes, and every request that the far side does not answer
is counted.

### 3. Model faults as commands

Make fault transitions commands in the [state machine](stateful-and-concurrent-testing.md):
a healthy phase, an impaired phase with generated settings, and a healed phase
with a bounded wait. End every impaired phase with a heal, so the check runs
after every generated sequence.

When the system runs as one long call that the test cannot step, such as a
whole job or session, generate a list of fault episodes instead. Fire each one
at an application event, such as the Nth message that the far side receives. An
event trigger hits the same protocol moment on every replay; a wall-clock
trigger does not.

Scale the system's timeouts down together so a case runs in seconds, for
example a 15 s request timeout to 1 s. Draw delays from coarse steps that sit
far from each timeout, such as 0, 100, 250, and 700 ms each way against 1 s; a
delay near a boundary passes or fails with scheduling noise.

**Complete when:** the generator produces both acknowledged and unknown
outcomes, every impaired phase ends healed, and outcome counts are recorded.

### 4. Isolate and reset

Run netem in a throwaway network namespace or container, never on the host's
real interface. `unshare -rn` creates an unprivileged
[user namespace](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
with a new network namespace. The new namespace contains only loopback, and it
starts down: bring `lo` up. Put both endpoints in the namespace, or connect
namespaces with a veth pair.

A campaign can re-execute itself under `unshare -rn` and set an environment
variable, such as `NETWORK_FAULT_NAMESPACE=1`, so the child does not do it
again. Re-execute with the same interpreter and module form
(`python -m package.campaign`), so imports resolve as before, and print the
path of the code under test at start. Inside the namespace, the far side can
bind the real port of the service it replaces, so the system's default settings
work unchanged and a real service on the host is never reached.

netem delays and drops egress packets. On `lo`, the request and the reply each
pass the qdisc, and a new TCP connection passes it four times (SYN, SYN-ACK,
request, reply). Assert against the configured settings, not raw timings.

Start with a preflight probe: bring `lo` up, then add and remove a netem
qdisc. Exit with a clear message when it fails. CI runners may block
unprivileged user namespaces (Ubuntu 24.04 sets
`kernel.apparmor_restrict_unprivileged_userns`), withhold `CAP_NET_ADMIN`, or
lack `sch_netem`. On GitHub-hosted runners, run the test with `sudo`; keep
your `PATH`, as in `sudo env "PATH=$PATH" uv run …`. When netem is missing,
load it first with `sudo modprobe sch_netem`. A Docker container already has
its own network namespace, and Docker's default seccomp profile blocks new user
namespaces. Start the container with `--cap-add NET_ADMIN` and apply netem
inside it directly, without `unshare`.

netem's `seed` option needs iproute2 6.6 and Linux 6.6 or later. Ubuntu 24.04
and Debian 12 ship iproute2 6.1, which rejects it. Probe for the seed
separately and run unseeded when it is missing, so that an old `tc` does not
fail the preflight.

Give every test case and every shrink attempt a fresh system and a reset
injector. Close every connection the case opened in a `finally` block, short-lived
ones too, and reset process-global state that the client library keeps. A leaked
connection or handler fails the next case with an error that looks like a fault
finding. Remove the fault in teardown. Removing the netem qdisc discards the
packets still queued in it, so TCP must retransmit them after the heal. Before
the check, wait for abandoned requests to land: a client that gave up has not
stopped the kernel from retransmitting its request. Wait until no socket to the
server is half-connected (`SYN-RECV`), open, or closing with unacknowledged
data (`FIN-WAIT-1`). Inside a namespace, `ss` lists only the test's own
sockets. Without that bounded wait, a duplicate lands after the check or in the
next case, and shrinking stops reproducing it.

**Complete when:** the preflight passes, host interfaces stay untouched, and
every case starts with no fault, no open connection, and fresh state.

### 5. Prove reach and discrimination

Count the outcomes per phase to show that the fault reaches the intended path:
impaired phases must produce unknown outcomes, not only slow successes. Also
count delays armed past a timeout, connection drops, how each run ended, and
requests the far side did not answer. Then run a safe counterfeit, such as a
server that ignores the idempotency key, and confirm the property goes red and
shrinks. Choose a counterfeit that only the property can see. In a system with
defense in depth, a later guard can catch the counterfeit, and the property
stays green while the guard you removed is gone; that proves the later guard,
not the property. Follow [prove
discrimination](../SKILL.md#5-prove-discrimination).

**Complete when:** the outcome counts show the risky path, and the counterfeit
fails with a small counterexample.

### 6. Record, triage, and convert

Record the operation sequence, the fault settings, and the netem `seed` when
the system supports it. A seed fixes netem's random choices only for the same
packet sequence; application timing and scheduling still vary, so a failure may
not replay exactly and can vanish during shrinking. Hypothesis reports that as
a flaky failure.

Sort each failure into one class:

- **Contract break**: an invariant fails. Fix the system.
- **Misleading report**: the system fails safe, but its message hides the
  cause, such as a raw socket error where the reader needs the request that
  failed and where to check its outcome. Fix the message.
- **Harness defect**: a gap in the far side, a leaked connection, or a missed
  reset. Fix the harness and rerun before you report anything.

Keep exploratory fault campaigns separate from stable CI tests, and document
the command that runs them. Once a minimal case is understood, turn it into an
explicit regression test through the fastest seam that reproduces it: the
transport seam, a scripted fixture, or an in-process fake of the socket that
delivers the library's own disconnect event.

**Complete when:** every failure has its replay record and class, every harness
defect is fixed, and each understood failure of the system has an explicit
regression test.

## Worked example

[network_fault_retry.py](examples/network_fault_retry.py) runs a small
append-log server and client inside a network namespace. A write commits, and
netem delays its reply past the client's 300 ms timeout. The client retries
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
