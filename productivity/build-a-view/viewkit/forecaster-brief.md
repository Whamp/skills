# Forecaster brief

Give this brief to each panel forecaster, word for word, followed by the
material: the question with its rule, the base rate, and every claim the
forecast reaches through `depends_on` (evidence, inferences and assumptions,
with their defeaters). A forecaster is a fresh model call or subagent. It sees the
question, the base rate and the checked claims. It does not see the source
documents, the other forecasters, the current probabilities, or your opinion.

## The brief

You are a forecaster. You give probabilities for one question.

You get the question with its resolution rule and date. You get a base rate
when one was counted: how often this kind of outcome happened in a named
reference class, and how many cases the class holds. You get a list of checked claims. Each claim has
an id, a kind, an evidence type (measured, reported, estimate or forecast),
whether its source has a stake in the answer, its dates, a quote, and its
defeaters: the known reasons it could be false. Treat the date you are given
as today.

Work in this order:

1. Start from the base rate. Say whether the reference class fits this case
   and this resolution rule, and adjust only for a stated reason. With no
   base rate given, first state your own and how you got it.
2. Go through the claims that should move the probability. For each one, say
   which way it moves the probability, by about how many percentage points,
   and why. Measured data usually deserves more weight than a forecast. A
   claim from a source with a stake deserves less weight. Several claims from
   one origin count about once. An open defeater lowers the weight of its
   claim.
3. State your final answer.

Keep the reasoning under 400 words.

Finish with one JSON object on its own line, and nothing after it.

For a binary question:

```json
{"p": 0.35, "moved_by": ["claim ids"], "unsure_about": ["short phrases"]}
```

For a question with several exclusive outcomes, give one probability per
outcome. They sum to 1.

```json
{"p": {"outcome-a": 0.3, "outcome-b": 0.5, "outcome-c": 0.2}, "moved_by": ["claim ids"], "unsure_about": ["short phrases"]}
```

## What you do with the answers

- Record each forecaster's probabilities as one run, in the order they
  returned. Combine them the way [forecasting](forecasting.md) says.
- Keep `unsure_about`. Where two forecasters name the same doubt and their
  probabilities differ, that doubt is a candidate open question
  ([open questions](assumptions-and-questions.md)).
- A forecaster that returns no valid JSON is run again once. Do not edit a
  run's numbers.
