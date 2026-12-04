# Network faults

Use this page when a property must hold while the network delays, drops, or
resets traffic. The property generates operation sequences and fault settings,
runs the real system under those faults, checks the contract after healing, and
shrinks a failure to the smallest fault that breaks it.

## Choose the injector

Prefer an in-process seam. When the code reaches the network through a
transport interface, a fake transport or a deterministic simulator such as
[turmoil](https://github.com/tokio-rs/turmoil) or
[madsim](https://github.com/madsim-rs/madsim) gives exact replay and runs fast.
Inject real faults only when the kernel TCP stack, TLS, or a driver is part of
the risk.

| Fault to reach | Injector | Limits |
| --- | --- | --- |
| TCP latency, bandwidth, stalls, resets, timeouts | [Toxiproxy](https://github.com/Shopify/toxiproxy#toxics) | Userspace proxy without root. Clients must connect through it. TCP only; its `packet_loss` toxic drops chunks of the byte stream, not packets. No reordering, duplication, or corruption. |
| Packet loss, reordering, duplication, corruption, UDP, kernel retransmission | [netem](https://man7.org/linux/man-pages/man8/tc-netem.8.html) | Needs `CAP_NET_ADMIN` and the `sch_netem` module. Acts on egress only. |
| One application event, such as dropping the reply after the write commits | A scripted fixture that triggers on that event | Covers only the event you script. |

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
- The system recovers within a stated deadline after the link heals.

**Complete when:** each invariant names its contract source and says how it
treats unknown outcomes.

### 2. Model faults as commands

Make fault transitions commands in the [state machine](stateful-and-concurrent-testing.md):
a healthy phase, an impaired phase with generated settings, and a healed phase
with a bounded wait. End every impaired phase with a heal, so the check runs
after every generated sequence. Draw delays from coarse steps that sit far from
the client's timeout boundaries; a delay near a boundary passes or fails with
scheduling noise.

**Complete when:** the generator produces both acknowledged and unknown
outcomes, every impaired phase ends healed, and outcome counts are recorded.

### 3. Isolate and reset

Run netem in a throwaway network namespace or container, never on the host's
real interface. `unshare -rn` creates an unprivileged
[user namespace](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
with a new network namespace. The new namespace contains only loopback, and it
starts down: bring `lo` up. Put both endpoints in the namespace, or connect
namespaces with a veth pair.

netem delays and drops egress packets. On `lo`, the request and the reply each
pass the qdisc, and a new TCP connection passes it four times (SYN, SYN-ACK,
request, reply). Assert against the configured settings, not raw timings.

Start with a preflight probe: bring `lo` up, then add and remove a netem qdisc
with a `seed`. Exit with a clear message when it fails. CI runners may block
unprivileged user namespaces (Ubuntu 24.04 sets
`kernel.apparmor_restrict_unprivileged_userns`), withhold `CAP_NET_ADMIN`, or
lack `sch_netem`. On GitHub-hosted runners, run the test with `sudo`. In
Docker, start the container with `--cap-add NET_ADMIN`.

Give every test case and every shrink attempt a fresh system and a reset
injector. Remove the fault in teardown. Before the check, wait for abandoned
requests to land: a client that gave up has not stopped the kernel from
retransmitting its request. Without that bounded wait, a duplicate lands after
the check or in the next case, and shrinking stops reproducing it.

**Complete when:** the preflight passes, host interfaces stay untouched, and
every case starts with no fault and fresh state.

### 4. Prove reach and discrimination

Count the outcomes per phase to show that the fault reaches the intended path:
impaired phases must produce unknown outcomes, not only slow successes. Then
run a safe counterfeit, such as a server that ignores the idempotency key, and
confirm the property goes red and shrinks. Follow [prove
discrimination](../SKILL.md#5-prove-discrimination).

**Complete when:** the outcome counts show the risky path, and the counterfeit
fails with a small counterexample.

### 5. Record replay and separate campaigns

Record the operation sequence, the fault settings, and the netem `seed`. A seed
fixes netem's random choices only for the same packet sequence; application
timing and scheduling still vary, so a failure may not replay exactly and can
vanish during shrinking. Hypothesis reports that as a flaky failure. Keep
exploratory fault campaigns separate from stable CI tests. Once a minimal case
is understood, turn it into an explicit regression test, preferably through the
transport seam or a scripted fixture.

**Complete when:** every failure has its replay record, and each understood
failure has an explicit regression test.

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
