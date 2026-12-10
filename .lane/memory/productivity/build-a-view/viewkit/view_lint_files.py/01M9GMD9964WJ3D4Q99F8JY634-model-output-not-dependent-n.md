---
id: 01M9GMD9964WJ3D4Q99F8JY634
anchor: def _check_model_claims
created: 2026-12-10T18:45:49Z
norm: '1'
sig: 130c204d40f3fcfc
body_hash: 3713571d2b6e7e13
raw_hash: 0fda17096725b3f4
lines: 314-360
supersedes: 01M9GM15BE1EG6D09ES1DNXE88
---

model-output-not-dependent needs each input to be a direct graph dependency of at least one output, not of every output. Direct, because staleness spreads one edge at a time. At least one, because a script with several outputs (rent_vs_own_model.py in the datacenter view) reads some inputs for only one of them; requiring all outputs forced false depends_on edges.
