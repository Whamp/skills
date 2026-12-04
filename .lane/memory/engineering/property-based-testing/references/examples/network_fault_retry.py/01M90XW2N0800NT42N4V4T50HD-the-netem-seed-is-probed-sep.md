---
id: 01M90XW2N0800NT42N4V4T50HD
anchor: def preflight
created: 2026-12-04T16:23:20Z
norm: '1'
---

The netem seed is probed separately and is optional: iproute2 before 6.6 (Ubuntu 24.04, Debian 12) rejects it, and that must not fail the preflight. Verified with a forced seed failure on 2026-12-04.
