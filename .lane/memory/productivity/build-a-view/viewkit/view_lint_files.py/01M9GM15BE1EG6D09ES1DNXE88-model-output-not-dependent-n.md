---
id: 01M9GM15BE1EG6D09ES1DNXE88
anchor: def _check_model_claims
created: 2026-12-10T18:39:12Z
norm: '1'
---

model-output-not-dependent needs each input among the output's own graph dependencies, not reachable through other claims: staleness spreads one edge at a time, so an input reached only through an intermediate claim leaves the output fresh when that claim is re-derived unchanged.
