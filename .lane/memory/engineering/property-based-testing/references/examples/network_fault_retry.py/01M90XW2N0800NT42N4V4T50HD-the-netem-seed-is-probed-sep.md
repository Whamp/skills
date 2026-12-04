---
id: 01M90XW2N0800NT42N4V4T50HD
anchor: def preflight
created: 2026-12-04T16:23:20Z
norm: '1'
sig: 8fdc702c16c68df2
body_hash: 80fe287972e3192d
raw_hash: 9212f51772ffb5be
lines: 187-203
---

The netem seed is probed separately and is optional: iproute2 before 6.6 (Ubuntu 24.04, Debian 12) rejects it, and that must not fail the preflight. Verified with a forced seed failure on 2026-12-04.
