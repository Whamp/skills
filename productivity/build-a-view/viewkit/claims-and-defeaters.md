# Claims and defeaters

Read this while you turn sources into claims or check an argument for holes. Field names follow `package-format.md`.
A **claim** is one statement in `claims/<id>.toml`. A **defeater** is a known, specific reason a claim could be false. The view is sound only when each defeater on the path to a conclusion is answered, absorbed into the claim, or left open where the reader can see it.

## 1. Split a source into evidence claims

- Give each evidence claim one statement, from one source, with one `quote`. Split a sentence that makes two points. When two sources say the same thing, write two claims.
- Keep the source's own number, unit, scope and time. Every number in `statement` appears in `quote`. The checker counts every run of digits, including years and digits inside words such as "19th-century" or "fiscal 2027". When the quote lacks the number, reword the statement without it.
- Put your own arithmetic and unit conversions in an `inference` that depends on the evidence claims. When a script in `models/` does the arithmetic, record it in `models/index.toml` ([package format](package-format.md)). A value that the script sets and does not read from a claim is a premise: list it there, and state the result "under the model's premises", never as a finding.
- Quote the source's own words from its text snapshot, not from a summary. Make the quote long enough to occur only once in the file.
- Fill `[clocks]`. `event` is the latest date the statement describes (for a forecast, the date it predicts), or "unknown". `published` is when the source appeared. `retrieved` is when you read it.

## 2. Choose `evidence_type`

Ask these questions in order. Take the first answer that is yes.

1. Does the source predict, or is `event` later than `published`? Use `forecast`.
2. Did the source count or observe it (a price index, a filing, a ledger)? Use `measured`.
3. Did the source compute it from a model or from its own assumptions, including its own reading of data? Use `estimate`.
4. Does the source repeat what another party said or disclosed? Use `reported`.
Example: utilities disclosed 120 GW of signed load, and a broker's report repeats it: `reported`. The broker divides by 1.2 to get 100 GW of compute: `estimate`.

## 3. State the source's stake

Write `stake` for every evidence claim: who the source is, what it sells and to whom, and any disclosed position. Write "none known" when there is none. Set `interested = true` when the source gains if the reader believes this claim: it holds the asset, sells the product, or is reporting on itself. Then add a defeater with `kind = "stake"`. Examples: a fund holds shares in a lab, so the fund's figures for that lab are interested. A lab's report of its own progress is interested. A firm that sells research and holds no positions gains nothing from its counts, so they are not.

## 4. Write inferences, assumptions and conclusions

- An `inference` is one step you reason: convert, combine, compare, or generalize. Do one step per claim.
- A conclusion says no more than its weakest dependency. Words such as "all", "every", "none" and "in every scenario" need a claim for each member. Check each sentence of `VIEW.md` the same way.
- `interested` is about the claim, not the publisher. It is true only when the source gains if the reader believes this claim. A filed figure that cuts against the source, or a measured value it has no reason to bend, is not interested. The same figure from the same source gets the same flag in every claim that uses it.
- A claim or a defeater never states the view's own forecast probability or what the panel said. Those live in `forecast-log.jsonl` and `VIEW.md`.
- A defeater is for a doubt you cannot remove. When a defeater says the statement leaves out a unit, a condition or a scope, fix the statement.
- Discount both sides the same way. When the reader view says one side rests on interested sources, it gives the same count for the other side.
- Evidence that nothing rests on cannot move the view. Before the panel runs, run `view_graph.py unused <package>`. Connect each listed claim that bears on a scenario to an inference, or name it in the `raised_by` of a `counter` defeater on the conclusion it weakens. Look hardest at the claims that cut against your conclusions.
- When a claim in the package is the evidence for a doubt, name it in the defeater's `raised_by`, not in `depends_on`. Then the forecasters see it, and a change to it makes the doubted claim stale.
- List in `depends_on` every claim the step needs: if that claim broke, the step would fail. Leave out claims that only add colour.
- An `assumption` is something the view takes as given and cannot yet show. Give it a defeater, a `signpost` and its `signpost_source`, a `trigger`, a `trigger_action` (one entry of `[decision].actions`) and a `next_reading` date. A conclusion or a forecast must reach it; delete an assumption that nothing reaches.
- A `conclusion` is a statement the decision rests on. It must reach at least one evidence claim and at least one assumption, and at least one forecast must reach it through `depends_on`.
- Set `status`. `holds`: you judge it true on the current evidence; open defeaters may remain as stated doubt. `contested`: sources you trust disagree and you cannot settle it. `broken`: the evidence shows it is false, or its trigger fired. A claim that holds has no dependency that is broken.

## 5. Find defeaters

Run this checklist on every claim. Each inference and conclusion gets at least one defeater. Write each one as a specific fact, with the number or source that shows it. Attach it to the claim whose statement fails if the defeater is true: problems with a source go on its evidence claim, and problems with a step go on the inference that takes the step.

| `kind` | Ask |
| --- | --- |
| `stake` | Does the source gain if this is believed? |
| `forecast` | Is a prediction written as a fact? Check `event` against `published`. |
| `estimate` | Is a model output or opinion treated as an observation? |
| `denominator` | Do two numbers use a different unit, base, adjustment or definition (load or compute GW; run-rate or booked revenue; list or paid price)? |
| `segment` | Is the claim about a different chip, market layer, company, region or contract length than the step needs? |
| `date` | Is the evidence old, or about a different period than the step needs? |
| `secondhand` | Does the source repeat a leak or a write-up it did not see itself? |
| `selection` | Is the sample skewed, or is part of the data unseen (paywalled, redacted)? |
| `shared-origin` | Do two "independent" sources draw on the same data or the same party? |
| `counter` | Does other evidence, from this source or another, say otherwise? |
| `gap` | Does the statement follow from its dependencies? Name the missing link. |

## 6. Decide a defeater's `status`

- `answered`: a claim in the package shows the defeater false or irrelevant. List it in `answered_by`; it must hold. Write one sentence in `answer`.
- `accepted`: the defeater is true. First change the claim: narrow `statement` to allow for it (the narrowed claim may then hold), or set `status` to `contested` or `broken`. Then say in `answer` what you changed.
- `open`: nobody can answer it yet. Leave it open; it is the view's stated doubt.
- An assumption with an `open` defeater is vulnerable. Add an open question to `questions.toml` whose `assumption` names it.

## 7. When something changes

When a pass changes a claim's `statement` or `status`, or adds or changes one of its defeaters, set the claim's `changed_pass` (and that defeater's `changed_pass`) to the current pass. Claims in `answered_by` and `raised_by` count as dependencies. Run `view_graph.py dependents <package> <claim-id>`, or `view_graph.py stale <package>`. Re-derive each dependent, then set its `derived_pass`. For an evidence claim, `derived_pass` is the last pass that re-read the quote in its source.

## 8. Worked example: "November's crack is narrow"

The datacenter report says the November price fall does not end the shortage. Below is one of the three evidence claims behind that reading, then the inference that takes the step.

```toml
id = "c-sa-contract-prices-ease"
kind = "evidence"
statement = "For many GPU contracts, prices are easing for the first time."
status = "holds"
changed_pass = 1
derived_pass = 1
evidence_type = "measured"
interested = false
depends_on = []
[source]
id = "web:semianalysis-x-2026-12-04"
path = "sources/semianalysis-x-2026-12-04.txt"
location = "post on B300 and GB300 contract prices"
quote = '''For many contracts, it's the first time we're seeing prices ease off.'''
stake = "Sells GPU price data and models to buyers and sellers; no disclosed position."
[clocks]
event = "2026-11-30"
published = "2026-12-04"
retrieved = "2026-12-09"
```

```toml
id = "c-price-fall-limited-to-newest-chips"
kind = "inference"
statement = "The November price fall is new supply clearing for the newest chips, not a broad fall in demand."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = ["c-sa-contract-prices-ease", "c-sa-not-weak-demand", "c-sa-h100-index-2026-high"]
[[defeater]]
kind = "counter"
text = "The public B200 index fell 11% in November, so older chips fell too."
status = "answered"
answered_by = ["c-sa-b200-index-new-high"]
answer = "The B200 index recovered to a new 2026 high of $7.11 in December."
changed_pass = 1
[[defeater]]
kind = "selection"
text = "The B300 and GB300 price series is paid and unseen, so the breadth of the fall is unknown."
status = "open"
answer = ""
changed_pass = 1
```

`c-sa-not-weak-demand` ("This isn't weak demand.") is SemiAnalysis's own reading, so its type is `estimate` and it carries a defeater of kind `estimate`. A conclusion that compute stays scarce through 2027 would depend on this inference. Its `segment` defeater (Musk: rents fall for blocks under about 5,000 GPUs) is true. So the conclusion is narrowed to large, well-networked clusters. The narrowed conclusion holds, and the defeater is `accepted`.
