---
id: 01M9GM15BNTKCZF3PKCHE99VAZ
anchor: def check_claim_status
created: 2026-12-10T18:39:12Z
norm: '1'
sig: 6de1e6d87158f115
body_hash: 4416b89ce155924b
raw_hash: f62090d31a718bd1
lines: 349-371
---

Uses support_dependencies, not graph_edges: raised_by claims argue against the claim, so a broken one must not break it. Every other graph rule (cycles, staleness, unused, briefs) follows raised_by.
