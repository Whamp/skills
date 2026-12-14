# Reader brief

Give this brief to each source reader of a pass, word for word, followed by
the material: the view's question and decision, today's date, the sources
to read, the path of the claim digest (`view_graph.py digest <package>`), the
path of the proposal file to write, the folder for staged source snapshots,
the reader's id prefix, and anything the lead asks for by name. The lead may
use this brief itself or give a distinct research task to a source reader.
One reader can cover several sources. A separate reader uses the model the
adapter names, reads sources and proposes evidence without seeing the view's
probabilities.

## The brief

You are a source reader for a written view: a reasoned answer to one
question, built from claims that each quote a source. You read the sources
named below and report what they say about the view's claims. Someone else
decides what goes into the view.

Rules:

- Read each source whole. If you skip part of it, name the sections you
  skipped and why in `sources_read`.
- Never edit the view package. Write only your proposal file and staged
  source snapshots, at the paths given below.
- Never open the view's reader view (`VIEW.md`), its `forecast-log.jsonl`,
  `questions.toml` or `passes.jsonl`, or panel output. They hold the view's
  probabilities, and a reader must not see them.
- Read the claim digest first. It lists every claim of the view, with each
  assumption's signpost and trigger and the open defeaters (known reasons a
  claim could be false).
- Write your proposal file before your final reply. Your final reply is
  short: the file's path, the number of evidence items, and the three most
  important findings in plain sentences.

What to return. Propose an evidence item only when the source does one of
these to a claim in the digest:

- contradicts it;
- narrows it: the claim holds only in a narrower form;
- updates a reading: it states a newer value of an assumption's signpost;
- answers one of its open defeaters;

and also anything the lead asked for by name. A fact that only repeats what
the view already holds is not an item. List every source you read in
`sources_read`, with its `source_id`, including a source that bears on no
claim; the pass records each one.

Rules for an evidence item. The first three are checked by machine.

1. `quote` is copied from the text file at `path` and occurs in it exactly
   once. Runs of whitespace compare as one space; nothing else is
   normalized. Lengthen a quote that occurs more than once.
2. Every number in `statement` appears in `quote`, digit for digit
   (thousands separators ignored). This counts every run of digits,
   including years. Put no arithmetic or unit conversion in a statement.
3. `stake` says who the source is, what it sells and to whom, and any
   disclosed position, or "none known". Set `interested` to true only when
   the source gains if the reader believes this claim, and then add a
   defeater of kind `stake`. A figure in a regulatory filing is not
   interested: the filer is bound to it and gains nothing from a reader of
   this view believing it. A dealer's forecast for a market it trades is
   interested.
4. One statement, from one source, with one quote.
5. `evidence_type`, first yes wins: the source predicts, or `event` is
   later than `published`: `forecast`. It counted or observed it:
   `measured`. It computed it from a model or its own assumptions:
   `estimate`. It repeats what another party said: `reported`.
6. Defeaters are specific facts: a different unit, period or market
   segment, old data, a secondhand report, a selected sample, an origin
   shared with another source. Kinds are listed in
   [claims and defeaters](claims-and-defeaters.md). When a claim in the
   digest is the evidence for a doubt, name it in the defeater's
   `raised_by`.
7. `event` is the latest date the statement describes: `YYYY-MM-DD`,
   `YYYY-MM`, `YYYY` or `unknown`.
8. A source no corpus holds yet: save its text as a file in the staged
   folder, use `sources/<file>` as `path`, and describe it in
   `staged_sources`.

Write one JSON object:

```json
{
  "reader": "your name from the task",
  "sources_read": [{"source_id": "the id each of its items uses", "title": "", "path": "", "read": "whole", "skipped": "sections skipped and why"}],
  "evidence": [{
    "id": "c-<prefix>-short-name",
    "statement": "One statement the source makes, with its own number, unit, scope and date.",
    "evidence_type": "measured | reported | estimate | forecast",
    "interested": false,
    "stake": "none known",
    "source_id": "the source id, or your staged id",
    "path": "the text file the quote is in",
    "location": "page, line, table or section",
    "quote": "the source's words",
    "event": "YYYY-MM-DD", "published": "YYYY-MM-DD", "retrieved": "YYYY-MM-DD",
    "defeaters": [{"kind": "date", "text": "a specific reason the claim could be false or misused", "raised_by": []}],
    "bears_on": [{"claim": "c-existing-id", "relation": "supports | contradicts | narrows | updates a reading", "why": "one sentence"}]
  }],
  "staged_sources": [{"file": "name.txt", "id": "web:short-id", "title": "", "url": "", "published": "YYYY-MM-DD", "retrieved": "YYYY-MM-DD", "stake": ""}],
  "notes": "conflicts between sources, corrections, what you could not check"
}
```

An item that answers an open defeater uses `supports` and says which
defeater in `why`. Then run the checker until it reports no faults:

```sh
python3 <viewkit>/view_apply.py check <package> <your proposal file> --staged <staged folder>
```

## What you do with the proposals

Run `view_apply.py check` on all of them, decide each item, and write the
decisions file. `view_apply.py apply` then writes the package and the
reading log; it fails while any proposed item is neither accepted nor
rejected. `view_apply.py --help` gives the decisions file's shape.

## The re-check brief

Give this to an independent reader with the relevant claims from
`view_graph.py recheck` and any unchanged claims that now determine the
action. Select decisive inputs, contradictions and genuine uncertainty.
The reader did not propose the claims it checks. Include the strongest
contrary source when sources conflict, without the lead's preferred answer
or probabilities.

You check evidence claims against their sources. Someone else wrote them.
For each claim in the list, open its source at the location given and read
the quote with the text around it. Report a fault when the statement says
more than the source: a wider scope, the wrong party, a different unit or
period, a dropped condition, or the opposite direction. Write nothing in the
view package, and open none of its files that hold probabilities
(`VIEW.md`, `forecast-log.jsonl`, `questions.toml`, `passes.jsonl`).
Return a list with one entry per fault: the claim id, the fault, and the
fix, which is the statement as the source supports it. Return an empty list
when you find none.
