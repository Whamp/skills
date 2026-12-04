"""Property: retries with an idempotency key survive network faults.

A write may commit while its reply is delayed past the client timeout. The
client retries with the same key, so the log must hold that write once.

Run (Linux; re-executes itself inside a throwaway network namespace):
    uv run --with hypothesis python network_fault_retry.py
Counterfeit (server ignores the key; must fail and shrink):
    COUNTERFEIT_NO_DEDUP=1 uv run --with hypothesis python network_fault_retry.py
Already in a throwaway network namespace, such as a Docker container started
with --cap-add NET_ADMIN: set NETWORK_FAULT_NAMESPACE=1 to skip unshare.
"""

import json
import os
import socket
import socketserver
import subprocess
import sys
import threading
import time
from collections import Counter

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    rule,
    run_state_machine_as_test,
)

# Budget: keeps the default run under about a minute. Each round trip passes
# netem on lo four times (SYN, SYN-ACK, request, reply). Delays step by 50 ms so
# each one sits far from a timeout boundary: 100 ms commits the write at 300 ms
# but delivers its reply at 400 ms, after the 300 ms attempt timeout.
ATTEMPT_TIMEOUT_S = 0.3
ATTEMPTS = 2
DELAYS_MS = st.sampled_from([0, 50, 100])
RECOVERY_S = 2.0  # contract: reads succeed within this time after healing
COUNTERFEIT = os.environ.get("COUNTERFEIT_NO_DEDUP") == "1"
OUTCOMES = Counter()
NETEM_SEED = True  # netem's seed needs iproute2 and Linux 6.6 or later
# Socket states in which an abandoned request can still reach the server.
IN_FLIGHT = ["state", "syn-recv", "state", "established", "state", "fin-wait-1"]


def netem(action, *params, check=True):
    cmd = ["tc", "qdisc", action, "dev", "lo", "root", *params]
    subprocess.run(cmd, check=check, capture_output=True)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        line = self.rfile.readline()
        if not line:
            return  # the client gave up before its request arrived
        request, srv = json.loads(line), self.server
        with srv.lock:
            key = request.get("key")
            if key is not None and not (srv.dedup and key in srv.seen):
                srv.seen.add(key)
                srv.log.append(key)
            reply = {"ok": True, "log": list(srv.log)}
        self.wfile.write(json.dumps(reply).encode() + b"\n")


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, dedup):
        super().__init__(("127.0.0.1", 0), Handler)
        self.log, self.seen, self.lock, self.dedup = [], set(), threading.Lock(), dedup
        self.open_connections = 0

    def process_request(self, request, client_address):
        with self.lock:
            self.open_connections += 1
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        super().shutdown_request(request)
        with self.lock:
            self.open_connections -= 1

    def settle(self, timeout):
        """Bounded wait for abandoned requests still retransmitting to land.

        A request can still arrive when its handshake is half done (SYN-RECV)
        or when the client closed with the request unacknowledged (FIN-WAIT-1).
        The namespace holds only this test's sockets, so ss sees them all.
        """
        port = self.server_address[1]
        give_up = time.monotonic() + timeout
        while time.monotonic() < give_up:
            ss = ["ss", "-Htn", *IN_FLIGHT, f"( sport = :{port} or dport = :{port} )"]
            pending = subprocess.run(ss, capture_output=True, text=True, check=True)
            if not pending.stdout.strip() and not self.open_connections:
                return
            time.sleep(0.02)

    def handle_error(self, request, client_address):
        pass  # replies to clients that already timed out fail; that is expected


def call(port, request, timeout=ATTEMPT_TIMEOUT_S):
    deadline = time.monotonic() + timeout
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
        sock.settimeout(max(deadline - time.monotonic(), 0.001))
        sock.sendall(json.dumps(request).encode() + b"\n")
        line = sock.makefile("rb").readline()
    return json.loads(line)  # an empty reply raises ValueError


def append(port, key):
    """Return True when acknowledged, False when the outcome is unknown."""
    for _ in range(ATTEMPTS):
        try:
            return call(port, {"op": "append", "key": key})["ok"]
        except (OSError, ValueError):
            continue  # retry with the same key
    return False


def read_log(port):
    give_up = time.monotonic() + RECOVERY_S
    while True:
        try:
            return call(port, {"op": "read"})["log"]
        except (OSError, ValueError):
            assert time.monotonic() < give_up, "no recovery within RECOVERY_S"


class NetworkFaultMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        netem("del", check=False)  # reset the injector for every case and shrink
        self.server = Server(dedup=not COUNTERFEIT)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]
        self.acked, self.unknown, self.writes = set(), set(), 0

    def write(self, phase):
        key = f"w{self.writes}"
        self.writes += 1
        acked = append(self.port, key)
        OUTCOMES[(phase, acked)] += 1
        (self.acked if acked else self.unknown).add(key)
        return acked

    @rule()
    def healthy_write(self):
        assert self.write("healthy"), "write failed on a healthy link"

    @rule(
        delay_ms=DELAYS_MS,
        loss_pct=st.integers(0, 20),
        seed=st.integers(0, 2**16),
        writes=st.integers(1, 2),
    )
    def fault_episode(self, delay_ms, loss_pct, seed, writes):
        """Healthy -> impaired -> healed, then wait for abandoned requests."""
        params = ["delay", f"{delay_ms}ms", "loss", f"{loss_pct}%"]
        if NETEM_SEED:
            params += ["seed", str(seed)]
        netem("replace", "netem", *params)
        for _ in range(writes):
            self.write("impaired")
        netem("del")
        self.server.settle(RECOVERY_S)

    @invariant()
    def log_matches_contract(self):
        counts = Counter(read_log(self.port))  # over the healed link
        for key in self.acked:
            assert counts[key] == 1, f"acknowledged {key} stored {counts[key]} times"
        for key in self.unknown:
            assert counts[key] <= 1, f"unknown-outcome {key} stored {counts[key]} times"
        assert set(counts) <= self.acked | self.unknown, "a write nobody sent"

    def teardown(self):
        netem("del", check=False)  # always remove the fault
        self.server.shutdown()
        self.server.server_close()


def preflight():
    global NETEM_SEED
    try:
        subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
        netem("replace", "netem", "delay", "1ms")
        netem("del")
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(
            f"preflight failed ({error}): needs CAP_NET_ADMIN and the sch_netem"
            " module (load it with: sudo modprobe sch_netem)"
        )
    try:
        netem("replace", "netem", "delay", "1ms", "seed", "1")
        netem("del")
    except subprocess.CalledProcessError:
        NETEM_SEED = False
        print("netem has no seed option (needs iproute2 6.6+); running unseeded")


if __name__ == "__main__":
    if os.environ.get("NETWORK_FAULT_NAMESPACE") != "1":
        os.environ["NETWORK_FAULT_NAMESPACE"] = "1"  # never touch the host's lo
        os.execvp("unshare", ["unshare", "-rn", sys.executable, *sys.argv])
    preflight()
    run_state_machine_as_test(
        NetworkFaultMachine,
        settings=settings(
            max_examples=15,
            stateful_step_count=5,
            deadline=None,
            report_multiple_bugs=False,  # shrink one failure; each attempt costs seconds
            database=None,  # exploratory run: the printed steps are the replay record
        ),
    )
    print("passed; outcomes (phase, acknowledged):", dict(OUTCOMES))
