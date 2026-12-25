"""Checker rules for claims: kinds, evidence quotes, defeaters, assumptions, graph.

Each check_* function takes a loaded ViewPackage and returns LintFindings. The
rule ids and their one-line requirements are registered in view_lint.py.
"""

from __future__ import annotations

import re
from pathlib import Path

from view_graph import (
    depends_on_edges,
    find_dependency_cycles,
    find_stale_items,
    graph_edges,
    is_assumption_load_bearing,
    is_assumption_vulnerable,
    is_claim_changed,
    reachable_claim_ids,
    reading_meets_trigger,
    support_edges,
)
from view_package import (
    SOURCES_DIR,
    Claim,
    LintFinding,
    ViewPackage,
    parse_clock_end,
    parse_clock_start,
)

# A number as written in prose: digits, optional thousands commas, optional decimals.
_STATEMENT_NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_WHITESPACE_RUN = re.compile(r"\s+")


def collapse_whitespace(text: str) -> str:
    """Replace every run of whitespace with one space; nothing else changes."""
    return _WHITESPACE_RUN.sub(" ", text)


def count_quote_occurrences(quote: str, haystack: str) -> int:
    """Count where quote occurs in collapsed text, overlaps included."""
    needle = collapse_whitespace(quote)
    count, start = 0, haystack.find(needle)
    while start != -1:
        count += 1
        start = haystack.find(needle, start + 1)
    return count


def find_prose_numbers(text: str) -> set[str]:
    """Return the numbers written in text, with thousands separators removed."""
    return {match.replace(",", "") for match in _STATEMENT_NUMBER.findall(text)}


def resolve_claim_source_path(
    package: ViewPackage, path: str, staged_dir: Path | None = None
) -> Path | None:
    """Return the file a claim's source.path names, or None when unresolvable.

    'staged_dir' holds source snapshots that are not yet copied into the
    package's sources/; a sources/<file> path missing there is read from it.
    """
    if path.startswith(f"{SOURCES_DIR}/"):
        in_package = package.root / path
        if staged_dir is not None and not in_package.is_file():
            return staged_dir / path.removeprefix(f"{SOURCES_DIR}/")
        return in_package
    if package.view is None or package.view.corpus_root is None:
        return None
    return package.root / package.view.corpus_root / path


def check_claim_identity(package: ViewPackage) -> list[LintFinding]:
    """File name equals id; ids start with c-."""
    findings: list[LintFinding] = []
    for claim in package.claims.values():
        if Path(claim.file).stem != claim.id:
            findings.append(
                LintFinding(
                    "claim-file-name-mismatch",
                    claim.file,
                    f"Claim id {claim.id!r} differs from its file name; rename the "
                    f"file to claims/{claim.id}.toml or fix the id.",
                )
            )
        if not claim.id.startswith("c-"):
            findings.append(
                LintFinding(
                    "claim-id-prefix",
                    claim.file,
                    f"Claim id {claim.id!r} must start with 'c-'.",
                )
            )
    return findings


def check_claim_kind_fields(package: ViewPackage) -> list[LintFinding]:
    """The must-have and must-not-have columns of the claim kind table."""
    findings: list[LintFinding] = []
    for claim in package.claims.values():
        if claim.kind in ("inference", "conclusion") and not claim.depends_on:
            findings.append(
                LintFinding(
                    "depends-on-empty",
                    claim.file,
                    f"A {claim.kind} needs a non-empty depends_on; list the claims "
                    "it rests on.",
                )
            )
        needs_defeater = ("inference", "assumption", "conclusion")
        if claim.kind in needs_defeater and not claim.defeaters:
            findings.append(
                LintFinding(
                    "defeater-missing",
                    claim.file,
                    f"A {claim.kind} needs at least one [[defeater]]; add a known "
                    "reason it could be false.",
                )
            )
        if claim.kind == "evidence" and claim.depends_on:
            findings.append(
                LintFinding(
                    "evidence-has-dependencies",
                    claim.file,
                    "An evidence claim must have an empty depends_on; move the "
                    "reasoning into an inference.",
                )
            )
        if claim.kind in needs_defeater and claim.source is not None:
            findings.append(
                LintFinding(
                    "source-not-allowed",
                    claim.file,
                    f"A {claim.kind} must not have [source]; put the quote in an "
                    "evidence claim and depend on it.",
                )
            )
    return findings


def _check_quote(
    package: ViewPackage,
    claim: Claim,
    staged_dir: Path | None,
    source_texts: dict[Path, str],
) -> list[LintFinding]:
    """Check one quote; 'source_texts' keeps the collapsed text of each source."""
    source = claim.source
    if source is None:
        return []
    path = resolve_claim_source_path(package, source.path, staged_dir)
    if path is None:
        return [
            LintFinding(
                "source-file-unreadable",
                claim.file,
                f"source.path {source.path!r} is outside sources/ and view.toml "
                "has no corpus_root; set corpus_root or snapshot the source.",
            )
        ]
    try:
        if path not in source_texts:
            text = path.read_text(encoding="utf-8")
            source_texts[path] = collapse_whitespace(text)
    except (OSError, UnicodeDecodeError):
        return [
            LintFinding(
                "source-file-unreadable",
                claim.file,
                f"Cannot read source.path {source.path!r} as UTF-8 text at {path}; "
                "fix the path or snapshot the source into sources/.",
            )
        ]
    if not source.quote.strip():
        return [
            LintFinding(
                "quote-not-in-source",
                claim.file,
                "source.quote is empty; copy the supporting words from the source.",
            )
        ]
    occurrences = count_quote_occurrences(source.quote, source_texts[path])
    if occurrences == 0:
        return [
            LintFinding(
                "quote-not-in-source",
                claim.file,
                f"source.quote does not occur verbatim in {source.path}; copy it "
                "exactly (only whitespace runs may differ).",
            )
        ]
    if occurrences > 1:
        return [
            LintFinding(
                "quote-not-unique",
                claim.file,
                f"source.quote occurs {occurrences} times in {source.path}; "
                "lengthen it until it occurs once.",
            )
        ]
    return []


def _check_source_index_reference(
    package: ViewPackage, claim: Claim
) -> list[LintFinding]:
    source = claim.source
    if source is None or not source.path.startswith(f"{SOURCES_DIR}/"):
        return []
    entries = {entry.id: entry for entry in package.sources or []}
    entry = entries.get(source.id)
    if entry is None:
        return [
            LintFinding(
                "source-id-unknown",
                claim.file,
                f"source.id {source.id!r} is not in sources/index.toml; use the id "
                "of the index entry for this file.",
            )
        ]
    if f"{SOURCES_DIR}/{entry.file}" != source.path:
        return [
            LintFinding(
                "source-id-path-mismatch",
                claim.file,
                f"source.id {source.id!r} indexes sources/{entry.file}, but "
                f"source.path is {source.path!r}; make them name the same file.",
            )
        ]
    return []


def _check_evidence_fields(claim: Claim) -> list[LintFinding]:
    findings: list[LintFinding] = []
    source = claim.source
    if source is not None:
        missing = sorted(
            find_prose_numbers(claim.statement) - find_prose_numbers(source.quote)
        )
        if missing:
            findings.append(
                LintFinding(
                    "statement-number-not-in-quote",
                    claim.file,
                    f"Numbers {', '.join(missing)} in statement are not in "
                    "source.quote; quote them, or move the arithmetic into an "
                    "inference.",
                )
            )
        if not source.stake.strip():
            findings.append(
                LintFinding(
                    "stake-empty",
                    claim.file,
                    "source.stake is empty; say what the source gains, or write "
                    '"none known".',
                )
            )
    if claim.interested and not any(d.kind == "stake" for d in claim.defeaters):
        findings.append(
            LintFinding(
                "stake-defeater-missing",
                claim.file,
                'interested = true needs a [[defeater]] with kind = "stake".',
            )
        )
    clocks = claim.clocks
    if clocks is not None and claim.evidence_type != "forecast":
        # A month or year that contains the publication date is not after it.
        event_start = parse_clock_start(clocks.event)
        published_end = parse_clock_end(clocks.published)
        if event_start and published_end and event_start > published_end:
            findings.append(
                LintFinding(
                    "clocks-event-after-published",
                    claim.file,
                    f"clocks.event {clocks.event} is later than clocks.published "
                    f'{clocks.published}; set evidence_type = "forecast".',
                )
            )
    return findings


def check_evidence_claims(
    package: ViewPackage, staged_dir: Path | None = None
) -> list[LintFinding]:
    """Quote found once, numbers quoted, stake, clocks and source index use.

    'staged_dir' is for checking proposed claims (view_apply.py check): their
    sources/ files may still sit in a staging directory.
    """
    findings: list[LintFinding] = []
    source_texts: dict[Path, str] = {}
    for claim in package.claims.values():
        if claim.kind != "evidence":
            continue
        findings += _check_quote(package, claim, staged_dir, source_texts)
        findings += _check_source_index_reference(package, claim)
        findings += _check_evidence_fields(claim)
    return findings


def check_defeaters(package: ViewPackage) -> list[LintFinding]:
    """Answered and accepted defeaters carry answers; changed_pass is ordered."""
    findings: list[LintFinding] = []
    for claim in package.claims.values():
        for index, defeater in enumerate(claim.defeaters):
            label = f"defeater[{index}]"
            if defeater.status in ("answered", "accepted") and not (
                defeater.answer.strip()
            ):
                findings.append(
                    LintFinding(
                        "defeater-answer-empty",
                        claim.file,
                        f"{label} is {defeater.status} but answer is empty; write "
                        "the answer.",
                    )
                )
            if defeater.status == "answered" and not defeater.answered_by:
                findings.append(
                    LintFinding(
                        "defeater-answered-by-empty",
                        claim.file,
                        f"{label} is answered but answered_by is empty; list the "
                        "claims that answer it.",
                    )
                )
            for answer_id in defeater.answered_by:
                answering = package.claims.get(answer_id)
                if answering is not None and answering.status != "holds":
                    findings.append(
                        LintFinding(
                            "defeater-answered-by-not-holding",
                            claim.file,
                            f"{label} is answered by {answer_id}, whose status is "
                            f"{answering.status}; reopen the defeater or answer it "
                            "with claims that hold.",
                        )
                    )
            if claim.changed_pass < defeater.changed_pass:
                findings.append(
                    LintFinding(
                        "defeater-changed-after-claim",
                        claim.file,
                        f"{label} changed in pass {defeater.changed_pass}, after "
                        f"the claim's changed_pass {claim.changed_pass}; set "
                        f"changed_pass = {defeater.changed_pass}.",
                    )
                )
    return findings


def check_claim_status(package: ViewPackage) -> list[LintFinding]:
    """A claim that holds has no broken dependency.

    raised_by claims are left out: a broken counter-claim does not break the
    claim it doubts.
    """
    findings: list[LintFinding] = []
    for claim in package.claims.values():
        if claim.status != "holds":
            continue
        for dependency_id in claim.support_dependencies():
            dependency = package.claims.get(dependency_id)
            if dependency is not None and dependency.status == "broken":
                findings.append(
                    LintFinding(
                        "claim-holds-on-broken",
                        claim.file,
                        f"Claim holds but depends on broken {dependency_id}; "
                        "re-derive it and set status to contested or broken, or "
                        "drop the dependency.",
                    )
                )
    return findings


def _latest_pass_date(package: ViewPackage) -> str:
    return package.passes[-1].date if package.passes else ""


def _check_assumption_trigger(package: ViewPackage, claim: Claim) -> list[LintFinding]:
    findings: list[LintFinding] = []
    trigger, reading = claim.trigger, claim.reading
    if trigger is not None and trigger.op == "occurs" and trigger.value is not None:
        findings.append(
            LintFinding(
                "trigger-invalid",
                claim.file,
                'An "occurs" trigger takes no value; remove trigger.value.',
            )
        )
    actions = package.view.decision_actions if package.view else ()
    if claim.trigger_action not in actions:
        findings.append(
            LintFinding(
                "trigger-action-unknown",
                claim.file,
                f"trigger_action {claim.trigger_action!r} is not one of "
                "view.toml [decision].actions; copy one entry exactly.",
            )
        )
    if trigger is not None and reading is not None and reading.has_value:
        wants_flag = trigger.op == "occurs"
        if isinstance(reading.value, bool) != wants_flag:
            expected = "true or false" if wants_flag else "a number"
            findings.append(
                LintFinding(
                    "reading-invalid",
                    claim.file,
                    f"reading.value must be {expected} for a {trigger.op!r} trigger.",
                )
            )
    if reading is not None:
        reading_claim = package.claims.get(reading.claim)
        if reading_claim is None or reading_claim.kind != "evidence":
            findings.append(
                LintFinding(
                    "reading-claim-not-evidence",
                    claim.file,
                    f"reading.claim {reading.claim!r} must name an evidence claim "
                    "that records the reading.",
                )
            )
    if reading_meets_trigger(claim) and claim.fired_pass == 0:
        findings.append(
            LintFinding(
                "trigger-met-not-fired",
                claim.file,
                "The reading meets the trigger; set fired_pass to the current pass "
                'and status = "broken".',
            )
        )
    if claim.fired_pass != 0 and claim.status != "broken":
        findings.append(
            LintFinding(
                "fired-assumption-not-broken",
                claim.file,
                f"The trigger fired in pass {claim.fired_pass}; the assumption must "
                'stay status = "broken". Write a new assumption to rely on it again.',
            )
        )
    return findings


def check_assumptions(package: ViewPackage) -> list[LintFinding]:
    """Triggers, readings, next_reading, load-bearing and questioned assumptions."""
    findings: list[LintFinding] = []
    latest_pass_date = _latest_pass_date(package)
    questioned = {q.assumption for q in package.questions}
    for claim in package.claims.values():
        if claim.kind != "assumption":
            continue
        findings += _check_assumption_trigger(package, claim)
        next_reading = parse_clock_end(claim.next_reading)
        latest = parse_clock_end(latest_pass_date)
        if (
            next_reading
            and latest
            and next_reading < latest
            and claim.status != "broken"
        ):
            findings.append(
                LintFinding(
                    "next-reading-overdue",
                    claim.file,
                    f"next_reading {claim.next_reading} is before the latest pass "
                    f"({latest_pass_date}); take the reading, or move the date and "
                    "add a [[gap]] naming this assumption.",
                )
            )
        if not is_assumption_load_bearing(package, claim.id):
            findings.append(
                LintFinding(
                    "assumption-not-load-bearing",
                    claim.file,
                    "No conclusion or forecast reaches this assumption through "
                    "depends_on; connect it or delete it.",
                )
            )
        if (
            is_assumption_vulnerable(claim)
            and claim.status != "broken"
            and claim.id not in questioned
        ):
            findings.append(
                LintFinding(
                    "vulnerable-assumption-unquestioned",
                    claim.file,
                    "This assumption has an open defeater but no question names "
                    "it; add a question with assumption = "
                    f"{claim.id!r}.",
                )
            )
    return findings


def check_claim_graph(package: ViewPackage) -> list[LintFinding]:
    """Dependencies exist, no cycle, conclusions supported and forecast."""
    findings: list[LintFinding] = []
    claims = package.claims
    for claim in claims.values():
        for dependency_id in graph_edges(claim):
            if dependency_id not in claims:
                findings.append(
                    LintFinding(
                        "dependency-unknown",
                        claim.file,
                        f"depends_on, answered_by or raised_by names "
                        f"{dependency_id!r}, which is not a claim; fix the id or "
                        "add the claim.",
                    )
                )
    for forecast in package.forecasts.values():
        for dependency_id in forecast.depends_on:
            if dependency_id not in claims:
                findings.append(
                    LintFinding(
                        "dependency-unknown",
                        "forecasts.toml",
                        f"forecast {forecast.id!r} depends_on {dependency_id!r}, "
                        "which is not a claim; fix the id.",
                    )
                )
    for cycle in find_dependency_cycles(claims):
        findings.append(
            LintFinding(
                "dependency-cycle",
                claims[cycle[0]].file,
                f"Dependency cycle {' -> '.join((*cycle, cycle[0]))}; break it.",
            )
        )
    forecast_reached = {
        claim_id
        for forecast in package.forecasts.values()
        for claim_id in forecast.depends_on
    }
    forecast_reached |= reachable_claim_ids(claims, forecast_reached, support_edges)
    for claim in claims.values():
        if claim.kind != "conclusion":
            continue
        supported = reachable_claim_ids(claims, [claim.id], support_edges)
        if not any(claims[c].kind == "evidence" for c in supported):
            findings.append(
                LintFinding(
                    "conclusion-unsupported",
                    claim.file,
                    "This conclusion reaches no evidence claim; ground it in "
                    "evidence through depends_on.",
                )
            )
        assumed = reachable_claim_ids(claims, [claim.id], depends_on_edges)
        if not any(claims[c].kind == "assumption" for c in assumed):
            findings.append(
                LintFinding(
                    "conclusion-no-assumption",
                    claim.file,
                    "This conclusion reaches no assumption through depends_on; "
                    "name the assumption it rests on.",
                )
            )
        if claim.id not in forecast_reached:
            findings.append(
                LintFinding(
                    "conclusion-unforecast",
                    claim.file,
                    "No forecast reaches this conclusion; add it to a forecast's "
                    "depends_on.",
                )
            )
    return findings


def check_staleness(package: ViewPackage) -> list[LintFinding]:
    """derived_pass and latest log passes are at least each dependency's change."""
    findings: list[LintFinding] = []
    for item in find_stale_items(package):
        if item.kind == "claim":
            findings.append(
                LintFinding(
                    "claim-stale",
                    item.file,
                    f"Stale: depends on {item.dependency_id}, changed in pass "
                    f"{item.dependency_changed_pass} after derived_pass "
                    f"{item.derived_pass}; re-derive it and set derived_pass = "
                    f"{item.dependency_changed_pass} or later.",
                )
            )
        else:
            findings.append(
                LintFinding(
                    "forecast-stale",
                    item.file,
                    f"forecast {item.item_id!r} is stale: {item.dependency_id} "
                    f"changed in pass {item.dependency_changed_pass} after its "
                    f"latest log entry (pass {item.derived_pass}); log a new entry.",
                )
            )
    return findings


def check_changes_against_baseline(
    package: ViewPackage, baseline: ViewPackage
) -> list[LintFinding]:
    """A claim changed since the baseline has changed_pass equal to the pass.

    A claim that is new since the baseline counts as changed. An assumption
    that had fired in the baseline keeps its fired_pass.
    """
    if package.view is None:
        return []
    current_pass = package.view.pass_number
    findings: list[LintFinding] = []
    for claim in package.claims.values():
        before = baseline.claims.get(claim.id)
        changed = is_claim_changed(claim, before)
        if before is not None and before.fired_pass not in (0, claim.fired_pass):
            findings.append(
                LintFinding(
                    "fired-pass-reset",
                    claim.file,
                    f"fired_pass was {before.fired_pass} before this pass; a fired "
                    "assumption stays broken. Restore it and write a new "
                    "assumption instead.",
                )
            )
        if changed and claim.changed_pass != current_pass:
            findings.append(
                LintFinding(
                    "claim-change-unrecorded",
                    claim.file,
                    "statement, status or defeaters differ from the baseline but "
                    f"changed_pass is {claim.changed_pass}; set it to "
                    f"{current_pass}.",
                )
            )
    return findings
