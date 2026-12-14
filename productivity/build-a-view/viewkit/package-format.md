# View package format

A **view package** is one directory that holds one view: a reasoned answer to
one question, built from sources that disagree. Every file is plain text. The
checker `view_lint.py` in the viewkit enforces every rule marked **[lint]**. A
package is valid only when the checker reports zero errors.

Viewkit 8 adds the `analyst` basis for binary forecasts. Existing schema 1
packages from viewkit 7 remain valid. Upgrading the kit does not migrate or
rewrite package history. New analyst entries require viewkit 8 or later.

## Layout

```text
<package>/
  view.toml            identity, decision, base rate, interrupt rules, gaps
  VIEW.md              one-page reader view
  claims/<id>.toml     one file per claim
  forecasts.toml       forecast register: questions with resolution rules
  forecast-log.jsonl   dated probabilities, append-only
  questions.toml       open questions, ranked
  passes.jsonl         one line per build or maintain pass, append-only
  reading-log.jsonl    optional: one line per source each pass read, append-only
  sources/             text snapshots of sources that no corpus holds
    index.toml
  models/              optional: scripts that compute inferences
    index.toml
```

A **pass** is one run of build-a-view (pass 1) or maintain-a-view (pass 2, 3,
...). `view.toml` holds the current pass number. Every change records the pass
that made it.

Dates are `YYYY-MM-DD`. A clock may also be `YYYY-MM`, `YYYY` or `unknown`.

## view.toml

```toml
schema = 1
id = "datacenter-glut-vs-shortage"        # equals the directory name [lint]
question = "Does US AI datacenter capacity end in a glut or a shortage?"
created = "2026-12-09"
status = "active"                          # active | retired
pass = 1
decision_date = "2028-12-31"               # the view ends on this date
corpus_root = "../.."                      # base for claim source paths; omit when every source is in sources/
viewkit = "../.viewkit"                    # where the checker lives

[decision]
statement = "How much refinancing risk to accept in datacenter credit."
actions = ["Prefer amortizing debt inside an investment-grade lease", "Avoid debt that needs refinancing after 2030"]   # at least two [lint]
commit_by = "2027-06-30"                   # the date the decision must be made

[base_rate]
reference_class = "Capital-spending booms in new infrastructure since 1990"
summary = "In 4 of 6 cases capacity exceeded demand within 5 years of peak spending."
claims = ["c-base-rate-capex-booms"]       # evidence claims behind the rate [lint: exist, kind evidence]
forecast = "f-scenarios"                   # the scenario forecast this prior applies to
prior = { glut = 0.45, split = 0.35, shortage = 0.20 }

[interrupt]
probability_move = 0.10                    # tell the owner when a scenario has moved this much
triggers = true                            # tell the owner when any trigger fires

[[gap]]
name = "Paid SemiAnalysis content"
effect = "No access to its B300/GB300 price series; the public H100 index is used in its place."
```

## Claims

One file per claim, `claims/<id>.toml`. The file name equals `id` **[lint]**.
Ids start with `c-`.

| Kind | What it is | Must have **[lint]** | Must not have **[lint]** |
| --- | --- | --- | --- |
| `evidence` | A statement that one source makes | `[source]`, `evidence_type`, `interested`, `[clocks]` | a non-empty `depends_on` |
| `inference` | A step we reason from other claims | non-empty `depends_on`, one or more `[[defeater]]` | `[source]` |
| `assumption` | Something the view takes as given and cannot yet show | one or more `[[defeater]]`, `signpost`, `signpost_source`, `trigger`, `trigger_action`, `next_reading` | `[source]` |
| `conclusion` | A statement the decision rests on | non-empty `depends_on`, one or more `[[defeater]]` | `[source]` |

Fields that every claim has:

```toml
id = "c-interconnect-queue-120gw"
kind = "evidence"
statement = "Utilities report 120 GW of signed large-load agreements."
status = "holds"                 # holds | contested | broken
changed_pass = 1                 # pass that last changed the statement, the status or the defeaters
derived_pass = 1                 # pass that last checked this claim (see Staleness)
depends_on = []                  # every listed claim is needed for this one
```

Status:

- `holds`: we judge it true on the current evidence. Open defeaters may remain as stated doubt.
- `contested`: sources that we trust disagree and we cannot settle it.
- `broken`: the evidence shows it is false, or its trigger fired.
- **[lint]** A claim that `holds` has no dependency that is `broken`.

### Evidence claims

```toml
evidence_type = "reported"       # measured | reported | estimate | forecast
interested = false               # true when the source gains if the reader believes this claim

[source]
id = "source:direct-pdf:pdf-sha256:..."   # identity in the corpus, or an id from sources/index.toml
path = "research/extracts/<publisher>/2026/....md"   # text file; relative to corpus_root, or "sources/<file>" inside the package
location = "page 3"
quote = '''signed large-load agreements of 120 GW'''
stake = "Sell-side credit research; no disclosed position."

[clocks]
event = "2026-09-30"             # the latest date the statement describes, or "unknown"; "2026-09" counts as its last day
published = "2026-12-08"
retrieved = "2026-12-09"
```

Evidence types:

- `measured`: the source observed or counted it (a price index, a filing).
- `reported`: the source repeats what a named party said or what it gathered.
- `estimate`: the source computed it from a model or from its own assumptions.
- `forecast`: the source predicts it.

Rules:

- **[lint]** `quote` occurs in the file at `source.path` exactly once. Runs of
  whitespace compare as one space. Nothing else is normalized. When a quote
  occurs more than once, lengthen it.
- **[lint]** Every number in `statement` also appears in `quote` (thousands
  separators ignored). Put unit conversions and arithmetic in an inference.
- **[lint]** `stake` is not empty. Write "none known" when there is none.
- **[lint]** When `interested = true`, the claim has a defeater with `kind = "stake"`.
- **[lint]** When `clocks.event` is later than `clocks.published`, `evidence_type` is `forecast`.
  A month or year counts from its first day, so an event in the month or year
  that contains the publication date is not later.

### Defeaters

A **defeater** is a known reason the claim could be false.

```toml
[[defeater]]
kind = "denominator"             # stake | forecast | estimate | denominator | segment | date | secondhand | selection | shared-origin | counter | gap
text = "Signed load is not built load; Texas letters of intent are credited at 50%."
status = "open"                  # open | answered | accepted
answer = ""                      # required when answered or accepted
answered_by = []                 # required when answered: claims that answer it
raised_by = []                   # optional: claims that carry the evidence for the doubt
changed_pass = 1                 # pass that added or last changed this defeater
```

Kinds:

| Kind | The doubt |
| --- | --- |
| `stake` | The source gains if the reader believes the claim. |
| `forecast` | A prediction is presented as a fact. |
| `estimate` | The number comes from a model or from assumptions, not from a count. |
| `denominator` | The number has a different base, unit or period than the use made of it. |
| `segment` | The claim is about a different part of the market than the conclusion. |
| `date` | The fact is old and may no longer be true. |
| `secondhand` | The source repeats another party and did not see the original. |
| `selection` | The evidence was chosen from a larger set that may say otherwise. |
| `shared-origin` | Sources that seem to agree draw on the same original data. |
| `counter` | A named source says the opposite. |
| `gap` | Evidence that would settle it is missing or out of reach. |

- `open`: nobody has answered it. It stays as stated doubt.
- `answered`: the claims in `answered_by` show it does not apply.
- `accepted`: it is true. The statement was narrowed to allow for it (the claim may then hold), or the status was set to `contested` or `broken`.
- **[lint]** `answered` needs a non-empty `answer` and `answered_by`; each listed claim exists and `holds`. `accepted` needs a non-empty `answer`.
- **[lint]** The claim's `changed_pass` is at least each of its defeaters' `changed_pass`.
- `raised_by` names the claims in the package that are the evidence for the
  doubt, such as the claim behind a `counter` defeater. List them here, not in
  `depends_on`: the claim does not need them, they argue against it.
- Claims in `answered_by` and `raised_by` count as dependencies in the graph
  and staleness rules below, so they are used, they reach the forecasts'
  briefs, and a change to one makes the claim stale. A claim that `holds` may
  have a `broken` claim in `raised_by`: a broken counter-claim does not break
  the claim it doubts.

### Assumptions

Every assumption is **load-bearing**: **[lint]** a conclusion or a forecast
reaches it through `depends_on`. An assumption that nothing reaches is deleted.
An assumption is **vulnerable** when it has a defeater that is `open`. The
checker computes both; there are no fields to set.

```toml
kind = "assumption"
signpost = "SemiAnalysis public H100 rental index, USD per GPU-hour"
signpost_source = "https://semianalysis.com/..."      # where a reading is published
trigger = { op = "<", value = 2.80 }       # op: < | <= | > | >= | occurs ; no value for occurs
trigger_action = "Avoid debt that needs refinancing after 2030"   # equals one entry of [decision].actions [lint]
next_reading = "2027-01-15"                # when the next reading is due
reading = { value = 3.57, claim = "c-h100-index-dec9" }   # latest reading; omit until one exists. For occurs: value = true | false
fired_pass = 0                             # 0 until the trigger fires; then the pass in which it fired
```

- **[lint]** `reading.claim` is an evidence claim.
- **[lint]** When the reading meets the trigger, `fired_pass` is not 0.
- **[lint]** An assumption whose `fired_pass` is not 0 is `broken`, and it stays broken. To rely on it again, write a new assumption.
- **[lint]** For every assumption that is not broken, `next_reading` is on or
  after the date of the latest pass. A pass that cannot take a due reading
  moves the date and adds a `[[gap]]` that names the assumption.
- **[lint]** Every conclusion reaches at least one assumption through `depends_on`.
- **[lint]** Every vulnerable assumption that is not broken is the `assumption` of at least one open question.

### Graph rules

- **[lint]** `depends_on`, `answered_by` and `raised_by` name existing claims, and the graph has no cycle.
- **[lint]** Every `conclusion` reaches at least one `evidence` claim.
- **[lint]** Every `conclusion` is reached by at least one forecast.

### Staleness

The package works like a build: a claim is **stale** when something it depends
on changed after the claim was last derived.

- **[lint]** For every claim X and every dependency D of X:
  `X.derived_pass >= D.changed_pass`.
- **[lint]** For every forecast F and every claim D in `F.depends_on`: the pass
  of F's latest log entry `>= D.changed_pass`.
- For an evidence claim, `derived_pass` is the last pass that re-read the quote in its source.
- When a pass changes a claim's `statement`, `status` or defeaters, it sets
  `changed_pass` to the current pass. The checker then reports each dependent
  as stale until the pass re-derives it and sets its `derived_pass`. If the
  re-derivation changes the dependent, its `changed_pass` moves too, and the
  staleness spreads to the next layer.
- **[lint, with --baseline DIR]** DIR is a copy of the package from before the
  pass. A claim whose `statement`, `status` or defeaters differ from the
  baseline has `changed_pass` equal to the current pass. `forecast-log.jsonl`,
  `passes.jsonl` and `reading-log.jsonl` still start with every line of the
  baseline's copies: a pass appends to them and never rewrites them.
- `view_graph.py dependents <package> <claim-id>` lists everything that
  depends on a claim. `view_graph.py stale <package>` lists what is stale.
  `view_graph.py assumptions <package>` lists each assumption with its
  vulnerable mark, reading and trigger.

## forecasts.toml

```toml
[[forecast]]
id = "f-scenarios"
kind = "categorical"             # binary | categorical
question = "Which scenario describes US AI compute on 2028-12-31?"
outcomes = ["glut", "split", "shortage"]     # categorical only; exclusive and exhaustive
resolution_rule = "glut: the index is below 1.50 on the resolution date; shortage: above 4.00; split: otherwise"
resolution_date = "2028-12-31"
resolution_source = "SemiAnalysis public H100 rental index"
depends_on = ["c-..."]           # claims this forecast rests on
status = "open"                  # open | resolved | void
outcome = ""                     # binary: "yes" | "no"; categorical: one of outcomes
resolved_on = ""
```

- **[lint]** `resolution_rule`, `resolution_date` and `resolution_source` are not empty.
- **[lint]** `[base_rate].forecast` names a categorical forecast. Its outcomes
  are the view's scenarios, and its rule defines each one by a measurable
  outcome at a date.
- **[lint]** A resolved forecast has an `outcome` and `resolved_on`.

## forecast-log.jsonl

One JSON object per line. Lines are never edited or removed.

```json
{"forecast": "f-scenarios", "date": "2026-12-09", "pass": 1, "basis": "base-rate", "p": {"glut": 0.45, "split": 0.35, "shortage": 0.20}, "reason": "Prior from the reference class."}
{"forecast": "f-scenarios", "date": "2026-12-09", "pass": 1, "basis": "panel", "runs": [{"glut": 0.30, "split": 0.50, "shortage": 0.20}, {"glut": 0.30, "split": 0.50, "shortage": 0.20}, {"glut": 0.30, "split": 0.50, "shortage": 0.20}, {"glut": 0.30, "split": 0.50, "shortage": 0.20}, {"glut": 0.30, "split": 0.50, "shortage": 0.20}], "p": {"glut": 0.30, "split": 0.50, "shortage": 0.20}, "reason": "Five runs pooled; see the saved forecaster reasons."}
{"forecast": "f-h100-above-3", "date": "2026-12-09", "pass": 1, "basis": "analyst", "p": 0.62, "reason": "The latest rental reading remains above the threshold. Supply arriving before resolution lowers the estimate from its starting rate; the pace of that supply is the main uncertainty. See the forecast's input claims and model premises."}
```

- **[lint]** A binary `p` is in [0, 1]. A categorical `p` has exactly the
  forecast's outcomes and sums to 1 (tolerance 0.005).
- **[lint]** The first entry for the scenario forecast has `"basis": "base-rate"`
  and equals `[base_rate].prior`. The base rate comes before the case argument.
- **[lint]** Every forecast has at least one entry. Every entry has a non-empty
  `reason`. Entry dates and passes never go down.
- `basis` is `base-rate`, `panel` (several forecaster runs, combined),
  `analyst` (an explicit binary judgment), or `update` (a maintain pass's
  unchanged odds or a resolved question's conditional probability).
- **[lint]** `analyst` is only for a binary forecast and has neither `runs`
  nor `seats`, even empty lists. Its `reason` explains the starting rate,
  decisive evidence or model, the resulting judgment and remaining
  uncertainty ([forecasting](forecasting.md)). The checker enforces a
  non-empty reason; its substance needs source verification.
- `seats` (optional, on a `panel` entry) names the model seat of each run, in
  the order of `runs`, so later scores can compare seats. `view_score.py pool`
  writes it when every run record names its `seat`, and refuses a file where
  only some do. **[lint]** When present it
  is a list of non-empty strings with one entry per run.
- **[lint]** A `panel` entry lists at least five `runs`. A binary `p` equals
  the mean of the runs in log-odds (runs clipped to [0.01, 0.99]; tolerance
  0.01). A categorical `p` equals the normalized geometric mean of the runs
  (each probability floored at 0.01; tolerance 0.01).

`view_score.py` scores resolved forecasts with the Brier score, using the last
entry dated before `resolved_on`.

## questions.toml

Open questions are the unknowns that could move the decision. Each is tied to
one event that will resolve, and to one scenario. Each comes from one of two
places: a vulnerable assumption, or a point where panel runs
disagreed. A question list from one brainstorm is unreliable.

```toml
[[question]]
id = "q-openai-revenue-reaccelerates"
text = "Does OpenAI's revenue run-rate pass $65B by 2027-06-30?"
scenario = "shortage"            # the scenario whose probability this moves
p_event = 0.35
p_scenario_if_event = 0.35
p_scenario_if_not = 0.13
changes_action = ""              # "" or one entry of [decision].actions that the answer would change
assumption = "c-openai-funding-holds"    # exactly one of assumption / runs
# runs = { pass = 1, low = 0, high = 3 }  # positions (counted from 0) of two runs in that pass's scenario panel entry
tag = "wait"                     # acquire | wait | forecast
forecast = "f-openai-65b"        # required for wait and forecast: the registered forecast of the event
how = ""                         # required for acquire: where the answer can be found now
```

- P is `p[scenario]` in the latest log entry of the scenario forecast.
- **[lint]** `scenario` is one of the scenario forecast's outcomes, and
  `0 < p_event < 1`.
- **[lint]** Coherence: `p_event * p_scenario_if_event + (1 - p_event) *
  p_scenario_if_not` equals P (tolerance 0.03).
- **[lint]** Exactly one of `assumption` and `runs` is present. `assumption`
  names an assumption. For `runs`, the two runs' `p[scenario]` differ by at
  least 0.05.
- Value of a question = `p_event * |p_scenario_if_event - P| + (1 - p_event) *
  |p_scenario_if_not - P|`: the expected size of the move.
- **[lint]** Order: questions with a non-empty `changes_action` come first,
  then the rest. Inside each group, the highest value comes first.
- Tags: `acquire` when the answer exists now and can be found or bought.
  Otherwise **[lint]** `wait` when the forecast's `resolution_date` is on or
  before `[decision].commit_by`, and `forecast` when it is later.
- **[lint]** A `wait` or `forecast` question names an existing, open
  forecast. An `acquire` question has a non-empty `how`. When the forecast
  resolves, the pass logs an `update` entry on the scenario forecast whose
  reason names the question, and deletes the question.

## passes.jsonl

```json
{"pass": 1, "date": "2026-12-09", "kind": "build", "outcome": "built", "evidence_horizon": "2026-12-09", "new_sources": [], "changed_claims": [], "fired_triggers": [], "interrupt": true, "summary": "..."}
{"pass": 2, "date": "2026-12-16", "kind": "maintain", "outcome": "updated", "evidence_horizon": "2026-12-16", "new_sources": ["..."], "changed_claims": ["c-..."], "fired_triggers": [], "interrupt": false, "summary": "..."}
```

- `outcome` of a maintain pass is `unchanged`, `updated` or `blocked`.
- `evidence_horizon` is the latest publication date the pass looked at.
- `corrections` (optional) lists each statement the owner was given earlier,
  in an earlier `VIEW.md` or report, that was already wrong when it was
  given, with what is right. A statement that was right then, and that new
  evidence has since changed, is an update, not a correction.
  **[lint]** When present it is a list of non-empty strings.
- **[lint]** The last line's `pass` equals `view.toml pass`. Pass numbers rise by one.
- **[lint]** `fired_triggers` of pass N is exactly the set of assumptions whose
  `fired_pass` is N.
- **[lint]** `interrupt` of the last pass is true exactly when it is pass 1,
  or `triggers` is true and `fired_triggers` is not empty, or `corrections`
  is not empty, or some scenario's
  probability differs by at least `probability_move` from its value at the
  end of the last earlier pass with `interrupt` true, or the scenario forecast
  was replaced since that pass (the old one is `void` and `[base_rate].forecast`
  names a new one).
  `view_graph.py interrupt <package>` computes it. While a pass is running
  (`view.toml pass` is above the last line's pass), it answers for that pass
  without its corrections, which only `close --correction` and the pass line
  carry.

## reading-log.jsonl

Optional. One JSON object per line: one source that one pass read. A source
that a reader read and that changed nothing is recorded here, so a later pass
does not take it for a new source. `view_apply.py apply` writes the lines of
the current pass from the readers' proposals and the decisions file.

```json
{"pass": 5, "source": "corpus:jpm-weekly-2026-12-12", "reader": "r3", "scope": "whole; skipped: the rates appendix", "claims": 0}
```

- `claims` is the number of evidence claims from the source that the pass
  added or changed; 0 means it was read and nothing from it was used.
- **[lint]** `pass` is an integer no later than `view.toml pass`, `source` is
  not empty, and `claims` is an integer of 0 or more.
- Lines are never edited by a later pass (see the `--baseline` rule above).

## sources/index.toml

```toml
[[source]]
id = "web:salp-letter-5"
file = "salp-letter-5.txt"
title = "Situational Awareness LP, Letter 5"
url = "https://..."
published = "2026-11-24"         # YYYY-MM-DD, YYYY-MM or YYYY as the source shows it, or "unknown"
retrieved = "2026-12-09"
sha256 = "..."
stake = "Hedge fund that holds the assets it writes about."
first_pass = 1                   # the pass that first read this source
```

- **[lint]** Every file in `sources/` is listed, and `sha256` matches the file.
- **[lint]** A claim whose `source.path` starts with `sources/` uses an `id` from this index.

## models/

Optional. Scripts that compute what an inference or a conclusion states, with
`models/index.toml` saying what each script reads and what it assumes.
Markdown files, such as `README.md` or a report a script writes, may describe
them.

```toml
[[model]]
file = "scenario_cells.py"
inputs = ["c-..."]      # claims whose values the script reads
premises = ["Each payer keeps paying while its own cash covers the lease."]   # each value or link the script sets by judgment and does not read from a claim; [] when there is none
outputs = ["c-inf-..."] # claims whose statements carry the script's results
```

- A **premise** is a value or a link that the script sets by judgment instead
  of reading it from a claim. A result of a model with premises holds only
  under them: its claim says "under the model's premises", and the brief and
  the digest print the premises beside it.
- When an input changed, run the script again before you re-derive its outputs.
- **[lint]** Every file in `models/` other than `index.toml` and Markdown
  files has exactly one entry, and every entry's `file` exists in `models/`.
- **[lint]** `inputs` and `outputs` name existing claims, and an entry has
  at least one output. Each output is an
  inference or a conclusion. Each input is a direct dependency of at least one
  output, so a change to the input makes the output it feeds stale. A script
  with several outputs may read an input for only one of them.

## VIEW.md

The reader view is for the owner, who has not seen the package. It is one page.

- **[lint]** The first second-level heading is `## What changed`.
- **[lint]** It has at most 900 words.
- It states the current scenario probabilities next to the base-rate prior,
  the decision implication, each assumption with its trigger and latest
  reading, the top open questions, and the named gaps.
- It states plainly that it is a judgment and not an instrument
  recommendation when the project's rules require that.

## Pass tools

Each tool prints `--help`. None of them writes outside the package it names.

- `view_graph.py digest <package>` prints every claim with its kind and
  statement, each assumption's signpost and trigger, and the open defeaters,
  with no probability. Source readers get it with the
  [reader brief](reader-brief.md).
- `view_apply.py check <package> <proposal.json>... [--staged DIR]` runs the
  checker's evidence rules on readers' proposal files. `view_apply.py apply
  <package> <decisions.json> [--proposals <file>...] [--staged DIR]` writes the
  accepted items, new claims and edits, with the pass stamps above, and this
  pass's `reading-log.jsonl` line for each source the proposals read. It
  fails, writing nothing, while any proposed item is undecided.
- `view_graph.py brief <package> <forecast-id>` prints the material for the
  [forecaster brief](forecaster-brief.md): the question, its rule, the base
  rate, and every claim the forecast reaches, with each model output's script
  and premises. An evidence claim appears without its quote, without its
  source's stake sentence when the source has no stake, and without the
  answers of its answered defeaters. It warns on stderr when a claim's text
  states a probability of the view.
- `view_graph.py recheck <package> --baseline DIR` lists each evidence claim
  that a forecast or a conclusion reaches and that is new since the baseline,
  or whose statement or quote changed: its id, statement, source path,
  location and quote, for the re-check reader in the
  [reader brief](reader-brief.md). It prints the count on stderr.
- `view_score.py pool <runs.jsonl> --package <package> --forecast <id>
  --reason TEXT` combines panel runs and prints the `forecast-log.jsonl` line.
- `view_graph.py close <package> --baseline DIR [--correction TEXT]...` prints
  the pass line's `new_sources`, `changed_claims`, `fired_triggers` and
  `interrupt`, and `corrections` when any `--correction` is given (one per
  corrected statement). `new_sources` includes each source in this pass's
  `reading-log.jsonl` lines that no earlier line, baseline claim or baseline
  index entry names.
