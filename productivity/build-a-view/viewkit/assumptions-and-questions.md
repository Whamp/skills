# Assumptions, triggers and open questions

Read this when a view has conclusions and you must find what they rest on, what to watch, and what to learn next. It applies Assumption-Based Planning (Dewar, RAND 1993), Dynamic Adaptive Policy Pathways, and the conditional trees of the Forecasting Research Institute. Field names and rules are those of `package-format.md`.

## Terms

- **Assumption**: a claim with `kind = "assumption"`. The view takes it as given and cannot yet show it.
- **Load-bearing**: a conclusion or a forecast reaches the assumption through `depends_on`. Every assumption must be load-bearing. Delete one that nothing reaches.
- **Vulnerable**: the assumption has a `[[defeater]]` whose `status` is `open`. The checker computes this. There is no field to set.
- **Signpost**: one published quantity, or one event, that shows whether the assumption still holds.
- **Trigger**: the signpost value at which the assumption counts as false.
- **Reading**: the latest signpost value, taken from an evidence claim that quotes it.
- **Scenario**: one outcome of the forecast that `[base_rate].forecast` names. **P** is its `p[scenario]` in the latest log entry of that forecast.
- **Panel run**: one independent forecaster run. It gives a probability for each scenario and its reasons. A `panel` entry has at least three.
- **Open question**: one future event that will resolve, and whose answer would move P.

## 1. Find the assumptions

Work down from each `conclusion` claim.

1. Read its `statement` and the claims in its `depends_on`.
2. Ask: "What must be true for this to hold, that these claims do not already show?"
3. Ask the same of each `inference` on the way down. An inference that needs an unstated premise hides an assumption.
4. Test each premise before you add it. Suppose it is false. Re-read the claim that needs it. If that claim's statement would not change, and no other entry of `[decision].actions` would be better, the premise is not needed. Drop it. `depends_on` lists only claims that are needed.
5. Write each needed premise as its own claim with `kind = "assumption"`. Add its id to the `depends_on` of the claim that needs it.
6. Look hardest at premises of four types: the future repeats the recent past; one company stands for the market; one price layer stands for all layers; a source's model stands for measured data.

Every conclusion reaches at least one assumption. If one does not, its premise is still hidden. Find it.

## 2. Write the defeaters

Every assumption has at least one `[[defeater]]`: a known reason it could be false. Choose its `kind` from the list in the format. State the event or fact that would make the assumption false.

- Leave it `open` while nothing answers it. The assumption is then vulnerable, and it needs an open question (section 5).
- Set it `answered` only when claims that `holds` show it does not apply. List them in `answered_by` and write `answer`. Do not answer a defeater to avoid writing a question.
- Set it `accepted` when it is true. Narrow the assumption, or set its `status` to `contested` or `broken`.

## 3. Write the signpost and the trigger

Every assumption has a signpost and a trigger. A later pass reads new sources and must decide, with no judgment, whether the trigger fired. Write for that pass.

- `signpost`: one quantity with its unit, or one event. Name the exact series. "SemiAnalysis public H100 rental index, USD per GPU-hour" works. "GPU demand" does not. When timing matters, put the date in it: "OpenAI revenue run-rate as reported for June 2027".
- Choose a quantity that a source states as a number. A reading comes from an evidence claim, and every number in an evidence statement must appear in its quote. Arithmetic belongs in an inference.
- `signpost_source`: where a reading is published. Prefer free sources. If only a paid source has it, add a `[[gap]]`.
- `trigger = { op = "<", value = 2.80 }`. `op` is `<`, `<=`, `>`, `>=` or `occurs`. For `occurs` the signpost is an event, and the trigger has no `value`.
- Set the level before the panel runs, from a level a source names or from the signpost's own history. A level the signpost crossed in normal times is noise. Do not move a trigger because a forecast says it will fire: that forecast is information about the assumption. If you must correct a level, do it once, and record the old level and the reason as a defeater on the assumption.
- Cover the main reason of each conclusion. When a conclusion says what limits or drives the outcome (funding, demand, power), one signpost must measure that thing.
- Make every action reachable. Each entry of `[decision].actions` is the `trigger_action` of at least one assumption, or the stance the view holds now. A stance with triggers that can only confirm it cannot be tested: give it a way out at a level the evidence says can happen.
- Record the latest reading that exists. Before you close a build or a pass, check each `signpost_source` for a newer figure than the one recorded.
- Put `value` where the assumption stops being true. Do not put it at an extreme that will never happen. Use a level a source names: a past low, a rating boundary, a source's own test.
- Use one signpost and one threshold. For "keeps slowing for several quarters", choose a quantity that measures it, such as growth over the last two quarters.
- `trigger_action`: the entry of `[decision].actions` the owner moves to when the trigger fires. Copy it exactly.
- `next_reading`: the date the next reading is due.
- `reading = { value = 3.57, claim = "c-..." }`: the latest value and the evidence claim that states it. For `occurs`, `value` is `true` or `false`. Omit `reading` until one exists. While an `occurs` event has not happened, no source states that, so leave `reading` out, move `next_reading`, and say in the pass summary where you looked.

The trigger fires when a pass records a reading that meets it. That pass sets the assumption's `fired_pass` and `changed_pass` to the pass and its `status = "broken"`, lists the id in `fired_triggers`, and re-derives what `view_graph.py dependents` lists. If a due reading cannot be taken, the pass moves `next_reading` and adds a `[[gap]]` that names the assumption. `view_graph.py assumptions` lists each assumption with its vulnerable mark, reading and trigger.

## 4. Find candidate questions

A model's advance list of its own cruxes has little relation to the factors that actually change its conclusion across runs (Reber et al., arXiv:2610.21006). So do not brainstorm questions. Take them from two places only.

1. Disagreement between panel runs. Take the panel entry of the scenario forecast. Sort its runs by their probability for one scenario. Read the reasons of the highest and the lowest run. Find the fact they believe differently. Turn that fact into one event. Record `runs = { pass = 1, low = 0, high = 3 }`: the pass, and the positions (from 0) of the two runs in that entry. Their `p[scenario]` must differ by at least 0.05.
2. Vulnerable assumptions. The event is the open defeater coming true, or the trigger firing, by a date. Record the id in `assumption`.

Each question has exactly one of `assumption` and `runs`. It names one event, the date it resolves, and the source that settles it. Its `scenario` is the scenario that the event moves most.

## 5. Produce the three probabilities

- `p_event`: the chance the event happens. It is above 0 and below 1.
- `p_scenario_if_event`: P if you learned tomorrow that the event happened.
- `p_scenario_if_not`: P if you learned tomorrow that it did not.

Estimate all three separately before you compute anything. Then check coherence: p_event x p_scenario_if_event + (1 - p_event) x p_scenario_if_not must equal P within 0.03. If it does not, pick the number you trust least, think again, and change it. Never solve for one number from the other two: the check then passes and tests nothing. When P changes in a later pass, estimate all three again.

## 6. Rank by expected move

value = p_event x |p_scenario_if_event - P| + (1 - p_event) x |p_scenario_if_not - P|. For coherent numbers this is close to 2 x p_event x (1 - p_event) x |p_scenario_if_event - p_scenario_if_not|. A question is worth most when its event is near even odds and its two answers lead far apart.

An answer has value only if it could change what the owner does. Set `changes_action` to the entry of `[decision].actions` that an answer would change, or "" if none would. List questions with a non-empty `changes_action` first, then the rest. In each group, the highest value comes first.

## 7. Tag each question

- `acquire`: the answer exists now and can be found or bought. Write in `how` where, then go and look.
- `wait`: the event's forecast has a `resolution_date` on or before `[decision].commit_by`. Name that open forecast in `forecast`.
- `forecast`: the `resolution_date` is after `commit_by`. Name the open forecast. The owner acts on the forecast.

When the forecast resolves, the pass logs an `update` entry on the scenario forecast whose `reason` names the question, and deletes the question.

## Worked example (datacenter view; probabilities illustrative)

Conclusion `c-concl-no-broad-glut-before-2028`: rents for older compute do not fall broadly before 2028. The report says older chips keep their value only while power stays scarce. Suppose power stops being scarce: owners retire older GPUs, rents fall, and the conclusion flips. So the premise is needed, and becomes `c-assume-power-scarce-2027`. Its defeater is open, so it is vulnerable: about 4 GW of new short-term supply arrives in 2027 (report, section 2).

```toml
signpost = "SemiAnalysis public H100 rental index, USD per GPU-hour"
signpost_source = "gpu-index.semianalysis.com"
trigger = { op = "<", value = 2.80 }    # its January 2026 level: Dec 9 was $3.57, 27% above January
trigger_action = "Avoid debt that needs refinancing after 2030"   # copied from [decision].actions
next_reading = "2027-01-09"
reading = { value = 3.57, claim = "c-h100-index-2026-12-09" }
```

Question. Two pass-1 panel runs disagree on glut. Run 0 says 0.15, because spend rose about 4x after the stalls of late 2024 and late 2025. Run 3 says 0.35, because it reads October's spend stall as a turn. Their difference becomes one event: "OpenRouter weekly paid spend for the week of 2027-03-29 is at least 2x the week of 2026-11-16." P(glut) = 0.25. First estimates: 0.55, 0.18 and 0.45. Check: 0.55 x 0.18 + 0.45 x 0.45 = 0.30, off by 0.05. The least trusted is 0.45: one more flat quarter does not outweigh the credit limits on the build. Revised to 0.34: 0.099 + 0.153 = 0.252, inside 0.03. Value = 0.55 x 0.07 + 0.45 x 0.09 = 0.079. The report finds its fixed-income table barely depends on the scenario, so `changes_action = ""`. The forecast resolves on 2027-04-05, before `commit_by` (2027-06-30), so the tag is `wait`.

```toml
[[question]]
id = "q-openrouter-spend-rebounds"
text = "Is OpenRouter weekly paid spend for the week of 2027-03-29 at least 2x the week of 2026-11-16?"
scenario = "glut"
p_event = 0.55
p_scenario_if_event = 0.18
p_scenario_if_not = 0.34
changes_action = ""
runs = { pass = 1, low = 0, high = 3 }
tag = "wait"
forecast = "f-openrouter-spend-2x"
how = ""
```
