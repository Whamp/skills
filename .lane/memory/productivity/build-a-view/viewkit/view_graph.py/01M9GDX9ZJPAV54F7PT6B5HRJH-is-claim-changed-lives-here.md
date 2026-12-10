---
id: 01M9GDX9ZJPAV54F7PT6B5HRJH
anchor: def is_claim_changed
created: 2026-12-10T16:52:14Z
norm: '1'
sig: a542f353fa90b78b
body_hash: ff50e1ff3ec8c0b4
raw_hash: cb88c86f71076c35
lines: 203-213
---

is_claim_changed lives here, not in view_lint_claims: view_lint_claims imports view_graph, so view_graph cannot import any view_lint module (circular import).
