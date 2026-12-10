"""Dependency graph of a view package: dependents, staleness, assumptions.

Claims depend on claims through depends_on and through each defeater's
answered_by and raised_by; forecasts depend on claims through forecasts.toml
depends_on.
The package works like a build: a claim is stale when a dependency changed
(changed_pass) after the claim was last derived (derived_pass); a forecast is
stale when a dependency changed after the pass of its latest log entry.

CLI:
    python3 view_graph.py dependents <package> <claim-id>
    python3 view_graph.py stale <package>
    python3 view_graph.py assumptions <package>
    python3 view_graph.py interrupt <package>
    python3 view_graph.py unused <package>
    python3 view_graph.py brief <package> <forecast-id> [--today DATE]
    python3 view_graph.py digest <package>
    python3 view_graph.py recheck <package> --baseline <dir>
    python3 view_graph.py close <package> --baseline <dir> [--correction TEXT]...
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from view_package import Claim, ModelEntry, ViewPackage, load_view_package

# Returns the claim ids one claim points to along one kind of edge.
ClaimEdges = Callable[[Claim], tuple[str, ...]]


def graph_edges(claim: Claim) -> tuple[str, ...]:
    """Edges of the full dependency graph: depends_on, answered_by, raised_by."""
    return claim.graph_dependencies()


def support_edges(claim: Claim) -> tuple[str, ...]:
    """Edges to the claims this one needs: depends_on plus answered_by.

    raised_by is left out: a claim that argues against this one does not
    ground it and does not tie it to a forecast.
    """
    return claim.support_dependencies()


def depends_on_edges(claim: Claim) -> tuple[str, ...]:
    """Edges through depends_on only."""
    return claim.depends_on


@dataclass(frozen=True)
class ClaimDependents:
    """Everything that depends on one claim, directly or through other claims."""

    claim_ids: tuple[str, ...]
    forecast_ids: tuple[str, ...]


@dataclass(frozen=True)
class StaleItem:
    """A claim or forecast derived before one of its dependencies changed."""

    kind: str  # "claim" or "forecast"
    item_id: str
    file: str
    dependency_id: str
    dependency_changed_pass: int
    derived_pass: int  # claim derived_pass, or pass of the forecast's latest entry


@dataclass(frozen=True)
class InterruptDecision:
    """Whether one pass must interrupt the owner, and why."""

    pass_number: int
    pending: bool  # True when the pass has no passes.jsonl line yet
    expected: bool
    reasons: tuple[str, ...]


def find_dependency_cycles(claims: Mapping[str, Claim]) -> list[tuple[str, ...]]:
    """Return each cycle of the full dependency graph as the claim ids along it."""
    visiting: set[str] = set()
    done: set[str] = set()
    cycles: list[tuple[str, ...]] = []
    for start in sorted(claims):
        if start in done:
            continue
        path = [start]
        stack: list[Iterator[str]] = [iter(graph_edges(claims[start]))]
        visiting.add(start)
        while stack:
            dependency = next(stack[-1], None)
            if dependency is None:
                stack.pop()
                finished = path.pop()
                visiting.discard(finished)
                done.add(finished)
            elif dependency in visiting:
                cycles.append(tuple(path[path.index(dependency) :]))
            elif dependency in claims and dependency not in done:
                visiting.add(dependency)
                path.append(dependency)
                stack.append(iter(graph_edges(claims[dependency])))
    return cycles


def reachable_claim_ids(
    claims: Mapping[str, Claim], start_ids: Iterable[str], edges: ClaimEdges
) -> set[str]:
    """Return the claims reached from start_ids along edges, start_ids excluded."""
    seen: set[str] = set()
    pending = [
        dependency
        for start in start_ids
        if start in claims
        for dependency in edges(claims[start])
    ]
    while pending:
        current = pending.pop()
        if current in seen or current not in claims:
            continue
        seen.add(current)
        pending.extend(edges(claims[current]))
    return seen


def forecast_reached_claim_ids(package: ViewPackage, edges: ClaimEdges) -> set[str]:
    """Return every claim some forecast reaches through its depends_on and edges."""
    direct = {
        claim_id
        for forecast in package.forecasts.values()
        for claim_id in forecast.depends_on
        if claim_id in package.claims
    }
    return direct | reachable_claim_ids(package.claims, direct, edges)


def is_assumption_load_bearing(package: ViewPackage, claim_id: str) -> bool:
    """True when a conclusion or a forecast reaches the claim through depends_on."""
    if claim_id in forecast_reached_claim_ids(package, depends_on_edges):
        return True
    conclusions = [c.id for c in package.claims.values() if c.kind == "conclusion"]
    return claim_id in reachable_claim_ids(
        package.claims, conclusions, depends_on_edges
    )


def find_claim_dependents(package: ViewPackage, claim_id: str) -> ClaimDependents:
    """Return the claims and forecasts that depend on a claim, transitively."""
    found: set[str] = set()
    pending = [claim_id]
    while pending:
        current = pending.pop()
        for claim in package.claims.values():
            if current in graph_edges(claim) and claim.id not in found:
                found.add(claim.id)
                pending.append(claim.id)
    found.discard(claim_id)
    reached = found | {claim_id}
    forecast_ids = [
        forecast.id
        for forecast in package.forecasts.values()
        if reached.intersection(forecast.depends_on)
    ]
    return ClaimDependents(tuple(sorted(found)), tuple(sorted(forecast_ids)))


def find_stale_items(package: ViewPackage) -> list[StaleItem]:
    """Return every stale claim and forecast with the dependency that made it so."""
    stale: list[StaleItem] = []
    for claim in package.claims.values():
        for dependency_id in graph_edges(claim):
            dependency = package.claims.get(dependency_id)
            if dependency and claim.derived_pass < dependency.changed_pass:
                stale.append(
                    StaleItem(
                        "claim",
                        claim.id,
                        claim.file,
                        dependency.id,
                        dependency.changed_pass,
                        claim.derived_pass,
                    )
                )
    for forecast in package.forecasts.values():
        latest = package.latest_log_entry(forecast.id)
        # A resolved or void forecast is finished: new evidence cannot move it.
        if latest is None or forecast.status != "open":
            continue
        for dependency_id in forecast.depends_on:
            dependency = package.claims.get(dependency_id)
            if dependency and latest.pass_number < dependency.changed_pass:
                stale.append(
                    StaleItem(
                        "forecast",
                        forecast.id,
                        "forecasts.toml",
                        dependency.id,
                        dependency.changed_pass,
                        latest.pass_number,
                    )
                )
    return stale


def is_claim_changed(claim: Claim, before: Claim | None) -> bool:
    """True when a claim is new, or its statement, status or defeaters changed.

    'before' is the same claim in the baseline (the package before the pass).
    This is what makes a claim count as changed in a pass: its changed_pass
    must then be the pass, and the pass line lists it in changed_claims.
    """
    return before is None or (
        (before.statement, before.status, before.defeaters)
        != (claim.statement, claim.status, claim.defeaters)
    )


def describe_stale_item(item: StaleItem) -> str:
    """Return one line saying why an item is stale and how to refresh it."""
    if item.kind == "claim":
        return (
            f"claim {item.item_id} is stale: depends on {item.dependency_id}, "
            f"which changed in pass {item.dependency_changed_pass} after this claim "
            f"was derived in pass {item.derived_pass}; re-derive it and set "
            f"derived_pass = {item.dependency_changed_pass} or later."
        )
    return (
        f"forecast {item.item_id} is stale: depends on {item.dependency_id}, which "
        f"changed in pass {item.dependency_changed_pass} after the latest log "
        f"entry (pass {item.derived_pass}); append a forecast-log.jsonl entry "
        f"for pass {item.dependency_changed_pass} or later."
    )


def is_assumption_vulnerable(claim: Claim) -> bool:
    """An assumption is vulnerable when it has an open defeater."""
    return any(d.status == "open" for d in claim.defeaters)


def reading_meets_trigger(claim: Claim) -> bool:
    """Return True when an assumption's latest reading meets its trigger."""
    trigger, reading = claim.trigger, claim.reading
    if trigger is None or reading is None:
        return False
    if trigger.op == "occurs":
        return reading.value is True
    value = reading.value
    if isinstance(value, bool) or value is None or trigger.value is None:
        return False
    match trigger.op:
        case "<":
            return value < trigger.value
        case "<=":
            return value <= trigger.value
        case ">":
            return value > trigger.value
        case ">=":
            return value >= trigger.value
    return False


def find_fired_triggers(package: ViewPackage, pass_number: int) -> set[str]:
    """Assumptions whose trigger fired in pass N (fired_pass equals N)."""
    return {
        claim.id
        for claim in package.claims.values()
        if claim.kind == "assumption" and claim.fired_pass == pass_number
    }


def scenario_probabilities_at_end_of_pass(
    package: ViewPackage, pass_number: int
) -> dict[str, float] | None:
    """Return the scenario forecast's last logged p with pass <= pass_number."""
    forecast = package.scenario_forecast()
    if forecast is None:
        return None
    entries = [
        entry
        for entry in package.forecast_log
        if entry.forecast == forecast.id and entry.pass_number <= pass_number
    ]
    if not entries or not isinstance(entries[-1].p, dict):
        return None
    return entries[-1].p


def is_pass_pending(package: ViewPackage) -> bool:
    """True when view.toml's pass is later than the last line of passes.jsonl."""
    if package.view is None:
        return False
    logged = package.passes[-1].pass_number if package.passes else 0
    return package.view.pass_number > logged


def compute_interrupt(
    package: ViewPackage, pending_corrections: Sequence[str] = ()
) -> InterruptDecision | None:
    """Decide whether the pass being closed must interrupt the owner.

    That pass is the pending one when view.toml's pass is later than the last
    line of passes.jsonl; its fired triggers then come from the claims'
    fired_pass, and its corrections are pending_corrections, since only the
    pass line records them. Otherwise it is the last logged pass, with its
    fired_triggers and corrections. None when view.toml is missing, or there
    is neither a logged nor a pending pass.

    True when it is pass 1; or [interrupt].triggers is true and triggers
    fired; or the pass corrects statements the owner was told; or some
    scenario moved by at least probability_move since the end of the last
    earlier pass whose interrupt was true; or the scenario forecast was
    replaced since that pass.
    """
    if package.view is None:
        return None
    pending = is_pass_pending(package)
    if pending:
        pass_number = package.view.pass_number
        fired = tuple(sorted(find_fired_triggers(package, pass_number)))
        corrections = tuple(pending_corrections)
        earlier = [p for p in package.passes if p.interrupt]
    elif package.passes:
        last = package.passes[-1]
        pass_number, fired = last.pass_number, last.fired_triggers
        corrections = last.corrections
        earlier = [p for p in package.passes[:-1] if p.interrupt]
    else:
        return None
    reasons: list[str] = []
    if pass_number == 1:
        reasons.append("it is pass 1")
    if package.view.triggers and fired:
        reasons.append(f"triggers fired: {', '.join(fired)}")
    if corrections:
        reasons.append(
            f"it corrects {len(corrections)} statement(s) the owner was told"
        )
    current = scenario_probabilities_at_end_of_pass(package, pass_number)
    if earlier and current is not None:
        reference_pass = earlier[-1].pass_number
        reference = scenario_probabilities_at_end_of_pass(package, reference_pass)
        move = package.view.probability_move
        if reference is None:
            # No earlier entry to compare with: the scenarios were redefined.
            reasons.append(
                f"the scenario forecast was replaced after pass {reference_pass}"
            )
        for scenario, probability in sorted(current.items()):
            before = (reference or {}).get(scenario)
            if before is not None and abs(probability - before) >= move - 1e-9:
                reasons.append(
                    f"scenario {scenario} moved from {before:g} at the end of "
                    f"pass {reference_pass} to {probability:g}"
                )
    return InterruptDecision(pass_number, pending, bool(reasons), tuple(reasons))


def describe_assumption(package: ViewPackage, claim: Claim) -> str:
    """Return one line: assumption id, vulnerable mark, trigger and reading."""
    trigger, reading = _describe_trigger(claim), _describe_reading(claim)
    vulnerable = "yes" if is_assumption_vulnerable(claim) else "no"
    load_bearing = "yes" if is_assumption_load_bearing(package, claim.id) else "no"
    met = "yes" if reading_meets_trigger(claim) else "no"
    return (
        f"{claim.id}  vulnerable={vulnerable}  load-bearing={load_bearing}"
        f"  trigger={trigger}  reading={reading}  met={met}"
        f"  fired_pass={claim.fired_pass}  status={claim.status}"
        f"  next_reading={claim.next_reading}"
    )


def conclusion_or_forecast_reached(package: ViewPackage) -> set[str]:
    """Return every claim a conclusion or a forecast reaches through graph_edges."""
    conclusions = [c.id for c in package.claims.values() if c.kind == "conclusion"]
    reached = reachable_claim_ids(package.claims, conclusions, graph_edges)
    return reached | forecast_reached_claim_ids(package, graph_edges)


def find_unused_evidence(package: ViewPackage) -> list[str]:
    """Return evidence claims that nothing in the view rests on, sorted by id.

    Used means: reached from a conclusion or a forecast through depends_on,
    answered_by or raised_by, named by the base rate, or named as an
    assumption's reading. An unused claim was read and recorded but cannot
    move any conclusion or forecast, so a contradiction of it would change
    nothing.
    """
    used = conclusion_or_forecast_reached(package)
    if package.view is not None:
        used |= set(package.view.base_rate.claims)
    used |= {
        claim.reading.claim
        for claim in package.claims.values()
        if claim.kind == "assumption" and claim.reading is not None
    }
    return sorted(
        claim.id
        for claim in package.claims.values()
        if claim.kind == "evidence" and claim.id not in used
    )


# ---------------------------------------------------------------------------
# Forecaster briefs and reader digests: claim text without probabilities.
# ---------------------------------------------------------------------------

_CLAIM_KIND_ORDER = ("conclusion", "assumption", "inference", "evidence")
# A decimal probability such as 0.58 or .58; not 3.58, not 0.58.1.
_DECIMAL_PROBABILITY = re.compile(r"(?<![\w.])0?\.\d+(?!\w|\.\d)")
_FORECAST_WORDS = re.compile(r"\b(?:panel|forecast\w*|pass\s+\d+)\b", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")


@dataclass(frozen=True)
class ForecastLeak:
    """A sentence in claim text that may state the view's own forecast."""

    claim_id: str
    field: str  # "statement", or "defeater[N]" for a defeater's text or answer
    sentence: str


@dataclass(frozen=True)
class ClaimText:
    """Text built from claims for a forecaster or a reader, with its warnings."""

    text: str
    claim_ids: tuple[str, ...]
    leaks: tuple[ForecastLeak, ...]


def find_forecast_leaks(claims: Iterable[Claim]) -> list[ForecastLeak]:
    """Find sentences that look like the view's own forecast probability.

    A claim or defeater never states the view's forecast probability or what
    the panel said (claims-and-defeaters.md). This flags each sentence of a
    non-evidence statement, or of any defeater's text or answer, that holds a
    decimal probability and the word "panel" or "forecast", or a pass number
    such as "pass 2" (a probability the view held in an earlier pass). Evidence
    statements are left out: a source may publish its own forecast.
    """
    leaks: list[ForecastLeak] = []
    for claim in claims:
        texts = [] if claim.kind == "evidence" else [("statement", claim.statement)]
        texts += [
            (f"defeater[{index}]", f"{defeater.text} {defeater.answer}")
            for index, defeater in enumerate(claim.defeaters)
        ]
        for field, text in texts:
            leaks += [
                ForecastLeak(claim.id, field, sentence)
                for sentence in _SENTENCE_END.split(text)
                if _DECIMAL_PROBABILITY.search(sentence)
                and _FORECAST_WORDS.search(sentence)
            ]
    return leaks


def describe_forecast_leak(leak: ForecastLeak) -> str:
    """Return one warning line naming the claim to rewrite."""
    return (
        f"warning: {leak.claim_id} {leak.field} may state the view's own forecast "
        f"or the panel's answer: {leak.sentence!r}; rewrite the claim without it."
    )


def _sorted_by_kind(claims: Iterable[Claim]) -> list[Claim]:
    def rank(claim: Claim) -> tuple[int, str]:
        kind = claim.kind
        position = _CLAIM_KIND_ORDER.index(kind) if kind in _CLAIM_KIND_ORDER else 4
        return position, claim.id

    return sorted(claims, key=rank)


def _describe_trigger(claim: Claim) -> str:
    trigger = claim.trigger
    if trigger is None:
        return "none"
    return trigger.op if trigger.value is None else f"{trigger.op} {trigger.value:g}"


def _describe_reading(claim: Claim) -> str:
    reading = claim.reading
    if reading is None:
        return "none"
    return f"{reading.value} (from {reading.claim})"


def models_by_output(package: ViewPackage) -> dict[str, list[ModelEntry]]:
    """Map each output claim id to the models/index.toml entries that compute it."""
    found: dict[str, list[ModelEntry]] = {}
    for entry in package.models or []:
        for claim_id in entry.outputs:
            found.setdefault(claim_id, []).append(entry)
    return found


def describe_model(entry: ModelEntry) -> str:
    """Return the sentence saying a script computed a claim, with its premises."""
    if not entry.premises:
        return f"Computed by models/{entry.file}."
    return (
        f"Computed by models/{entry.file} under these premises set by judgment: "
        + " ".join(entry.premises)
    )


def _format_brief_claim(claim: Claim, models: Sequence[ModelEntry]) -> list[str]:
    """Format one claim for a forecaster, who has no tools to open a source.

    An evidence claim leaves out its quote, the stake sentence when its source
    has no stake (the header says so), and the answers of its answered
    defeaters. Every other claim keeps all of its text.
    """
    if claim.kind == "evidence" and claim.source and claim.clocks:
        stake = "yes" if claim.interested else "no"
        lines = [
            (
                f"### {claim.id} (evidence; {claim.evidence_type}; source has a "
                f"stake: {stake}; status {claim.status}; event {claim.clocks.event}; "
                f"published {claim.clocks.published})"
            ),
            f"Statement: {claim.statement}",
        ]
        if claim.interested:
            lines.append(f"Source stake: {claim.source.stake}")
    else:
        lines = [
            f"### {claim.id} ({claim.kind}; status {claim.status})",
            f"Statement: {claim.statement}",
        ]
        if claim.kind == "assumption":
            lines.append(
                f"Signpost: {claim.signpost}. Trigger: {_describe_trigger(claim)}. "
                f"Latest reading: {_describe_reading(claim)}. Next reading due "
                f"{claim.next_reading}."
            )
        if claim.depends_on:
            lines.append(f"Rests on: {', '.join(claim.depends_on)}")
    lines += [describe_model(entry) for entry in models]
    for defeater in claim.defeaters:
        line = f"- Defeater ({defeater.kind}, {defeater.status}): {defeater.text}"
        answer_cut = claim.kind == "evidence" and defeater.status == "answered"
        if defeater.answer and not answer_cut:
            line += f" Answer: {defeater.answer}"
        lines.append(line)
    return [*lines, ""]


def _format_base_rate(package: ViewPackage, forecast_id: str) -> list[str]:
    view = package.view
    if view is None or view.base_rate.forecast != forecast_id:
        return [
            "# Base rate",
            "",
            (
                "No base rate was counted for this question. State your own base "
                "rate first, and how you got it."
            ),
            "",
        ]
    prior = ", ".join(f"{k} {v:g}" for k, v in view.base_rate.prior.items())
    return [
        "# Base rate",
        "",
        f"Reference class: {view.base_rate.reference_class}",
        "",
        view.base_rate.summary,
        "",
        f"Prior from the reference class: {prior}",
        "",
    ]


def build_forecaster_brief(
    package: ViewPackage, forecast_id: str, today: str
) -> ClaimText:
    """Build the material a panel forecaster gets for one forecast.

    The question and its rule, the base rate (or the line asking the
    forecaster for its own), and every claim the forecast reaches through
    depends_on, answered_by and raised_by, conclusions first, then
    assumptions, inferences and evidence, each output of a model with the
    script and its premises. It holds no probability from forecast-log.jsonl.
    forecaster-brief.md is the instruction text that goes before it.
    """
    forecast = package.forecasts[forecast_id]
    direct = [c for c in forecast.depends_on if c in package.claims]
    reached = set(direct) | reachable_claim_ids(package.claims, direct, graph_edges)
    claims = _sorted_by_kind(package.claims[c] for c in reached)
    lines = [f"Today is {today}.", "", "# Question", "", forecast.question, ""]
    if forecast.kind == "categorical":
        lines += [f"Outcomes: {', '.join(forecast.outcomes)}", ""]
    lines += [
        f"Resolution rule: {forecast.resolution_rule}",
        "",
        (
            f"Resolution date: {forecast.resolution_date}. Resolution source: "
            f"{forecast.resolution_source}."
        ),
        "",
        *_format_base_rate(package, forecast_id),
        f"# Checked claims ({len(claims)})",
        "",
        (
            "Conclusions come first, then assumptions, inferences and evidence. An "
            "inference is the view's own reasoning or arithmetic from the claims it "
            "rests on."
        ),
        "",
    ]
    models = models_by_output(package)
    for claim in claims:
        lines += _format_brief_claim(claim, models.get(claim.id, []))
    return ClaimText(
        "\n".join(lines),
        tuple(c.id for c in claims),
        tuple(find_forecast_leaks(claims)),
    )


def _format_digest_claim(claim: Claim, models: Sequence[ModelEntry]) -> list[str]:
    lines = [f"- {claim.id}: {claim.statement}"]
    lines += [f"  {describe_model(entry)}" for entry in models]
    if claim.kind == "assumption":
        lines.append(
            f"  Signpost: {claim.signpost}; trigger: {_describe_trigger(claim)}; "
            f"latest reading: {_describe_reading(claim)}; next reading due "
            f"{claim.next_reading}."
        )
    if claim.kind != "evidence":
        lines += [
            f"  Open defeater ({d.kind}): {d.text}"
            for d in claim.defeaters
            if d.status == "open"
        ]
    return lines


def build_reader_digest(package: ViewPackage) -> ClaimText:
    """Build the claim list a source reader matches sources against.

    Every claim's id and statement under a heading for its kind, the script
    and premises of each model output, each assumption's signpost, trigger
    and latest reading, and the open defeaters of the non-evidence claims,
    which a new source may answer. It holds no probability from
    forecast-log.jsonl.
    """
    claims = _sorted_by_kind(package.claims.values())
    models = models_by_output(package)
    view = package.view
    counts = ", ".join(
        f"{sum(1 for c in claims if c.kind == kind)} {kind}"
        for kind in _CLAIM_KIND_ORDER
    )
    lines = [
        f"# Claims of the view {view.id if view else package.root.name}",
        "",
        f"Question: {view.question if view else ''}",
        "",
        f"{len(claims)} claims: {counts}.",
    ]
    for kind in _CLAIM_KIND_ORDER:
        lines += ["", f"## {kind.capitalize()} claims", ""]
        for claim in claims:
            if claim.kind == kind:
                lines += _format_digest_claim(claim, models.get(claim.id, []))
    return ClaimText(
        "\n".join(lines) + "\n",
        tuple(c.id for c in claims),
        tuple(find_forecast_leaks(claims)),
    )


# ---------------------------------------------------------------------------
# Re-check list: changed evidence that the view rests on, for a second reader.
# ---------------------------------------------------------------------------


def _quote_changed(claim: Claim, before: Claim) -> bool:
    if claim.source is None or before.source is None:
        return claim.source != before.source
    return claim.source.quote != before.source.quote


def find_recheck_claims(package: ViewPackage, baseline: ViewPackage) -> list[Claim]:
    """Return the evidence claims a second reader checks in its source, by id.

    A claim is listed when a conclusion or a forecast reaches it, and it is
    new since the baseline or its statement or source quote differs from the
    baseline's. The checker proves that a quote occurs and holds the
    statement's numbers, not that the statement follows from the source.
    """
    listed: list[Claim] = []
    for claim_id in sorted(conclusion_or_forecast_reached(package)):
        claim = package.claims[claim_id]
        if claim.kind != "evidence":
            continue
        before = baseline.claims.get(claim_id)
        if (
            before is None
            or before.statement != claim.statement
            or _quote_changed(claim, before)
        ):
            listed.append(claim)
    return listed


def build_recheck_list(package: ViewPackage, baseline: ViewPackage) -> ClaimText:
    """Build the list for the re-check reader: id, statement, source and quote."""
    claims = find_recheck_claims(package, baseline)
    corpus_root = package.view.corpus_root if package.view else None
    corpus = (
        str((package.root / corpus_root).resolve())
        if corpus_root is not None
        else "nowhere: this package keeps every source in sources/"
    )
    lines = [
        "# Evidence claims to re-check against their sources",
        "",
        (
            f"{len(claims)} claims. A path that starts with sources/ is inside the "
            f"package at {package.root.resolve()}; any other path is under {corpus}."
        ),
        "",
    ]
    for claim in claims:
        source = claim.source
        if source is None:
            continue
        lines += [
            f"## {claim.id}",
            "",
            f"Statement: {claim.statement}",
            f"Source: {source.path}, {source.location}",
            f"Quote: {' '.join(source.quote.split())}",
            "",
        ]
    return ClaimText("\n".join(lines), tuple(c.id for c in claims), ())


# ---------------------------------------------------------------------------
# Closing a pass: the computed fields of its passes.jsonl line.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PassClose:
    """The fields of a pending pass's line that the package itself decides."""

    pass_number: int
    new_sources: tuple[str, ...]
    changed_claims: tuple[str, ...]
    fired_triggers: tuple[str, ...]
    corrections: tuple[str, ...]
    interrupt: InterruptDecision


def _cited_source_ids(package: ViewPackage) -> set[str]:
    cited = {c.source.id for c in package.claims.values() if c.source is not None}
    return cited | {entry.id for entry in package.sources or []}


def _first_read_source_ids(
    package: ViewPackage, baseline: ViewPackage, pass_number: int
) -> set[str]:
    """Sources in this pass's reading-log lines that nothing before it names."""
    earlier = {e.source for e in package.reading_log if e.pass_number < pass_number}
    now = {e.source for e in package.reading_log if e.pass_number == pass_number}
    return now - earlier - _cited_source_ids(baseline)


def compute_pass_close(
    package: ViewPackage, baseline: ViewPackage, corrections: Sequence[str] = ()
) -> PassClose | None:
    """Compute pass, new_sources, changed_claims, fired_triggers and interrupt.

    'baseline' is the package before the pass. 'corrections' names each
    statement the owner was told earlier that this pass found wrong; any
    makes interrupt true. None when no pass is pending (view.toml's pass
    already has its passes.jsonl line). new_sources holds the sources that a
    claim cites or sources/index.toml lists now but not in the baseline, and
    the sources in this pass's reading-log.jsonl lines that no earlier line,
    baseline claim or baseline index entry names. A corpus source that a
    reader read and that bears on no claim is found through the reading log.
    """
    interrupt = compute_interrupt(package, corrections)
    if interrupt is None or not interrupt.pending:
        return None
    changed = [
        claim.id
        for claim in package.claims.values()
        if is_claim_changed(claim, baseline.claims.get(claim.id))
    ]
    return PassClose(
        pass_number=interrupt.pass_number,
        new_sources=tuple(
            sorted(
                (_cited_source_ids(package) - _cited_source_ids(baseline))
                | _first_read_source_ids(package, baseline, interrupt.pass_number)
            )
        ),
        changed_claims=tuple(sorted(changed)),
        fired_triggers=tuple(
            sorted(find_fired_triggers(package, interrupt.pass_number))
        ),
        corrections=tuple(corrections),
        interrupt=interrupt,
    )


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Show dependents, stale items, assumptions and the interrupt "
        "decision of a view package; build forecaster briefs, reader digests and "
        "the re-check list; compute the closing fields of a pass."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    dependents_parser = commands.add_parser(
        "dependents", help="list claims and forecasts that depend on a claim"
    )
    dependents_parser.add_argument("package", type=Path)
    dependents_parser.add_argument("claim_id")
    for name, help_text in (
        ("stale", "list stale claims and forecasts; exit 1 when any"),
        ("assumptions", "list assumptions with vulnerable mark, trigger, reading"),
        ("interrupt", "print whether the pending or last pass must interrupt"),
        ("unused", "list evidence claims that no conclusion or forecast rests on"),
        ("digest", "print every claim for source readers, with no probabilities"),
    ):
        commands.add_parser(name, help=help_text).add_argument("package", type=Path)
    recheck_parser = commands.add_parser(
        "recheck",
        help="list new or changed evidence that a forecast or a conclusion reaches",
    )
    recheck_parser.add_argument("package", type=Path)
    recheck_parser.add_argument(
        "--baseline",
        type=Path,
        required=True,
        help="a copy of the package from before the pass",
    )
    brief_parser = commands.add_parser(
        "brief", help="print the forecaster brief material for one forecast"
    )
    brief_parser.add_argument("package", type=Path)
    brief_parser.add_argument("forecast_id")
    brief_parser.add_argument(
        "--today",
        type=datetime.date.fromisoformat,
        default=datetime.datetime.now(datetime.UTC).date(),
        help="the date the forecaster treats as today (default: today in UTC)",
    )
    close_parser = commands.add_parser(
        "close", help="print the computed fields of the pending pass line as JSON"
    )
    close_parser.add_argument("package", type=Path)
    close_parser.add_argument(
        "--baseline",
        type=Path,
        required=True,
        help="a copy of the package from before the pass",
    )
    close_parser.add_argument(
        "--correction",
        action="append",
        default=[],
        metavar="TEXT",
        help="a statement the owner was told earlier that this pass found wrong, "
        "with what is right; repeat once per statement",
    )
    return parser


def _print_claim_text(claim_text: ClaimText, label: str) -> None:
    """Print the text on stdout; warnings and its size on stderr."""
    print(claim_text.text)
    for leak in claim_text.leaks:
        print(describe_forecast_leak(leak), file=sys.stderr)
    size = len(claim_text.text.encode("utf-8"))
    print(
        f"{label}: {len(claim_text.claim_ids)} claims, {size} bytes, "
        f"{len(claim_text.leaks)} warnings",
        file=sys.stderr,
    )


def _run_dependents(package: ViewPackage, claim_id: str) -> int:
    if claim_id not in package.claims:
        print(f"Unknown claim id: {claim_id}", file=sys.stderr)
        return 2
    dependents = find_claim_dependents(package, claim_id)
    for dependent_id in dependents.claim_ids:
        print(f"claim {dependent_id}")
    for forecast_id in dependents.forecast_ids:
        print(f"forecast {forecast_id}")
    return 0


def _run_interrupt(package: ViewPackage) -> int:
    decision = compute_interrupt(package)
    if decision is None:
        print("Cannot decide: view.toml is missing, or there is no pass.")
        return 2
    state = "pending, not yet in passes.jsonl" if decision.pending else "logged"
    print(f"interrupt: {str(decision.expected).lower()}")
    print(f"  for pass {decision.pass_number} ({state})")
    for reason in decision.reasons:
        print(f"  because {reason}")
    if decision.pending:
        print("  corrections are not counted until close --correction")
    return 0


def _run_brief(package: ViewPackage, forecast_id: str, today: datetime.date) -> int:
    if forecast_id not in package.forecasts:
        print(f"Unknown forecast id: {forecast_id}", file=sys.stderr)
        return 2
    brief = build_forecaster_brief(package, forecast_id, today.isoformat())
    _print_claim_text(brief, f"brief {forecast_id}")
    return 0


def _run_close(
    package: ViewPackage, baseline_dir: Path, corrections: Sequence[str]
) -> int:
    if any(not text.strip() for text in corrections):
        print(
            "A --correction is empty. Give the wrong statement and what is right.",
            file=sys.stderr,
        )
        return 2
    close = compute_pass_close(package, load_view_package(baseline_dir), corrections)
    if close is None:
        print(
            "No pending pass: view.toml's pass already has its passes.jsonl line, "
            "or view.toml is missing. close computes the line of a pass that has "
            "none yet.",
            file=sys.stderr,
        )
        return 2
    fields = {
        "pass": close.pass_number,
        "new_sources": list(close.new_sources),
        "changed_claims": list(close.changed_claims),
        "fired_triggers": list(close.fired_triggers),
        "interrupt": close.interrupt.expected,
    }
    if close.corrections:
        fields["corrections"] = list(close.corrections)
    print(json.dumps(fields))
    for reason in close.interrupt.reasons:
        print(f"interrupt because {reason}", file=sys.stderr)
    return 0


def _run_stale(package: ViewPackage) -> int:
    stale = find_stale_items(package)
    for item in stale:
        print(describe_stale_item(item))
    return 1 if stale else 0


def main(argv: list[str] | None = None) -> int:
    """Run the view_graph CLI; return the process exit code."""
    args = _build_argument_parser().parse_args(argv)
    package = load_view_package(args.package)
    match args.command:
        case "dependents":
            return _run_dependents(package, args.claim_id)
        case "assumptions":
            for claim in package.claims.values():
                if claim.kind == "assumption":
                    print(describe_assumption(package, claim))
            return 0
        case "interrupt":
            return _run_interrupt(package)
        case "unused":
            for claim_id in find_unused_evidence(package):
                print(claim_id)
            return 0
        case "brief":
            return _run_brief(package, args.forecast_id, args.today)
        case "digest":
            _print_claim_text(build_reader_digest(package), "digest")
            return 0
        case "recheck":
            recheck = build_recheck_list(package, load_view_package(args.baseline))
            _print_claim_text(recheck, "recheck")
            return 0
        case "close":
            return _run_close(package, args.baseline, args.correction)
        case _:
            return _run_stale(package)


if __name__ == "__main__":
    sys.exit(main())
