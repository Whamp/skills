---
id: 01M90XW2M3RD5SHJWJAACYC9SK
anchor: def settle
created: 2026-12-04T16:23:20Z
norm: '1'
---

Waits on ss, not only open_connections: a half-done handshake (SYN-RECV) or a client that closed with its request unacknowledged (FIN-WAIT-1) can still deliver a duplicate after the check. The namespace holds only the test sockets, so ss needs no further filter.
