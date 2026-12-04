# netem isolation

Use this page before you apply netem. It keeps faults off the host's real
interfaces and makes every case start clean.

## Namespace

`unshare -rn` creates an unprivileged
[user namespace](https://man7.org/linux/man-pages/man7/user_namespaces.7.html)
with a new network namespace. The new namespace contains only loopback, and it
starts down: bring `lo` up. Put both endpoints in the namespace, or connect
namespaces with a veth pair.

A campaign can re-execute itself under `unshare -rn` and set an environment
variable, such as `NETWORK_FAULT_NAMESPACE=1`, so the child does not do it again.
Re-execute with the same interpreter and the same module form
(`python -m package.campaign`), so imports resolve as they did. Print the path
of the code under test at start, so you know which checkout ran.

Inside the namespace, the far side can bind the real port of the service it
replaces. The system's default settings then work unchanged, and a real service
on the host's port is never reached.

## How netem acts on loopback

netem delays and drops egress packets. On `lo`, the request and the reply each
pass the qdisc, and a new TCP connection passes it four times (SYN, SYN-ACK,
request, reply). Assert against the configured settings, not raw timings.
netem's `reorder` needs a `delay`.

## Preflight

Bring `lo` up, then add and remove a netem qdisc. Exit with a clear message
when it fails. CI runners may block unprivileged user namespaces (Ubuntu 24.04
sets `kernel.apparmor_restrict_unprivileged_userns`), withhold
`CAP_NET_ADMIN`, or lack `sch_netem`. On GitHub-hosted runners, run the test
with `sudo`; keep your `PATH`, as in `sudo env "PATH=$PATH" uv run …`. When
netem is missing, load it first with `sudo modprobe sch_netem`. A Docker
container already has its own network namespace, and Docker's default seccomp
profile blocks new user namespaces. Start the container with
`--cap-add NET_ADMIN` and apply netem inside it directly, without `unshare`.

netem's `seed` option needs iproute2 6.6 and Linux 6.6 or later. Ubuntu 24.04
and Debian 12 ship iproute2 6.1, which rejects it. Probe for the seed
separately and run unseeded when it is missing, so that an old `tc` does not
fail the preflight.

## Heal and settle

Remove the fault in teardown, also when the case fails. Removing the netem
qdisc discards the packets still queued in it, so TCP must retransmit them
after the heal. Before the check, wait for abandoned requests to land: a client
that gave up has not stopped the kernel from retransmitting its request. Wait
until no socket to the server is half-connected (`SYN-RECV`), open, or closing
with unacknowledged data (`FIN-WAIT-1`). Inside a namespace, `ss` lists only
the test's own sockets. Without that bounded wait, a duplicate lands after the
check or in the next case, and shrinking stops reproducing it.
