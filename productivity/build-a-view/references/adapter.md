# Project adapter

A **project adapter** is a short project-local document, usually a skill, that
tells build-a-view and maintain-a-view how this project works. Without one,
the skills still work: every source is snapshotted into the package.

An adapter states:

- **Views root**: the directory that holds view packages, and where the
  viewkit copy lives (default `<views-root>/.viewkit/`).
- **Corpus**: the value of `corpus_root`, the command that searches evidence,
  how to restrict it to a publication date, and how a result maps to
  `[source]` fields (`id`, `path`, `location`) and to `[clocks]`.
- **New sources**: the command that lists sources published or ingested after
  a date. maintain-a-view uses it to find what is new since the last
  `evidence_horizon`.
- **Data**: the stores that resolve forecasts and take signpost readings, and
  how to read them as of a past date.
- **Decision models**: the outputs, horizons and constraints required for
  this project's decisions; available model commands and input stores; the
  ranges, breakpoints and early signals the reader needs. See the portable
  [decision model method](../viewkit/decision-model.md).
- **Panel**: the command that runs the forecasters, if the project has one,
  and the panel seats: the model that each run uses.
- **Source verification**: the independent reader or review route available
  for decisive inputs, contradictions and genuine uncertainty. Name any
  required specialist expertise or source access. Source reading can be done
  by the lead; using a separate agent is a choice about the work, not one seat
  per source. Record model identity when agents are used.
- **Working folder**: where a pass keeps its working files (reader proposals,
  the decisions file, briefs, panel runs). It is outside the package, so the
  package holds only the view.
- **Rules**: what a view may and may not say or do in this project (for
  example "a view is a judgment, never an instrument recommendation"), what
  must not be copied into the repository, and how changes are committed.
  Include this rule, so that it also covers answers given between passes: in
  a report or an answer to the owner, each figure from the package carries
  its claim id, and a figure that no claim holds is labelled "unchecked".
- **Gaps**: sources known to be out of reach, so each view names them.
