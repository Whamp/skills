"""Checker rules for view.toml, passes.jsonl, sources/, models/, the reading log
and VIEW.md.

Each check_* function takes a loaded ViewPackage and returns LintFindings. The
rule ids and their one-line requirements are registered in view_lint.py.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from view_graph import compute_interrupt, find_fired_triggers, is_pass_pending
from view_package import (
    FORECAST_LOG_FILE,
    MODELS_DIR,
    MODELS_INDEX_FILE,
    PASSES_FILE,
    READING_LOG_FILE,
    SOURCES_DIR,
    SOURCES_INDEX_FILE,
    VIEW_FILE,
    VIEW_MARKDOWN_FILE,
    LintFinding,
    ViewPackage,
)

SUPPORTED_SCHEMA = 1
VIEW_MARKDOWN_MAX_WORDS = 900
VIEW_MARKDOWN_FIRST_HEADING = "## What changed"


def check_view_config(package: ViewPackage) -> list[LintFinding]:
    """Schema version, id equals directory name, actions, base-rate claims."""
    view = package.view
    if view is None:
        return []
    findings: list[LintFinding] = []
    if view.schema != SUPPORTED_SCHEMA:
        findings.append(
            LintFinding(
                "schema-unsupported",
                VIEW_FILE,
                f"schema is {view.schema}; this checker reads schema = "
                f"{SUPPORTED_SCHEMA}.",
            )
        )
    if view.id != package.root.resolve().name:
        findings.append(
            LintFinding(
                "view-id-mismatch",
                VIEW_FILE,
                f"id {view.id!r} differs from the directory name "
                f"{package.root.resolve().name!r}; make them equal.",
            )
        )
    if len(view.decision_actions) < 2:
        findings.append(
            LintFinding(
                "decision-actions-too-few",
                VIEW_FILE,
                "[decision].actions needs at least two actions to choose between.",
            )
        )
    if not view.base_rate.claims:
        findings.append(
            LintFinding(
                "base-rate-claim-unknown",
                VIEW_FILE,
                "[base_rate].claims is empty; list the evidence claims behind "
                "the rate.",
            )
        )
    for claim_id in view.base_rate.claims:
        claim = package.claims.get(claim_id)
        if claim is None:
            findings.append(
                LintFinding(
                    "base-rate-claim-unknown",
                    VIEW_FILE,
                    f"[base_rate].claims names {claim_id!r}, which is not a claim.",
                )
            )
        elif claim.kind != "evidence":
            findings.append(
                LintFinding(
                    "base-rate-claim-not-evidence",
                    VIEW_FILE,
                    f"[base_rate].claims names {claim_id!r}, a {claim.kind}; "
                    "list evidence claims only.",
                )
            )
    return findings


def check_pass_numbers(package: ViewPackage) -> list[LintFinding]:
    """No recorded pass number is later than view.toml pass."""
    if package.view is None:
        return []
    current = package.view.pass_number
    recorded: list[tuple[str, str, int]] = []
    for claim in package.claims.values():
        recorded.append((claim.file, "changed_pass", claim.changed_pass))
        recorded.append((claim.file, "derived_pass", claim.derived_pass))
        recorded.append((claim.file, "fired_pass", claim.fired_pass))
        for index, defeater in enumerate(claim.defeaters):
            label = f"defeater[{index}].changed_pass"
            recorded.append((claim.file, label, defeater.changed_pass))
    for entry in package.forecast_log:
        recorded.append((entry.file, "pass", entry.pass_number))
    for source in package.sources or []:
        label = f"source {source.id!r} first_pass"
        recorded.append((SOURCES_INDEX_FILE, label, source.first_pass))
    for line in package.reading_log:
        recorded.append((line.file, "pass", line.pass_number))
    return [
        LintFinding(
            "pass-in-future",
            file,
            f"{label} is {number}, later than view.toml pass {current}.",
        )
        for file, label, number in recorded
        if number > current
    ]


def check_passes(package: ViewPackage) -> list[LintFinding]:
    """Sequence, last pass, kinds, fired triggers and the interrupt flag."""
    findings: list[LintFinding] = []
    passes = package.passes
    for position, record in enumerate(passes, start=1):
        if record.pass_number != position:
            findings.append(
                LintFinding(
                    "pass-sequence",
                    record.file,
                    f"pass is {record.pass_number} but this is line {position}; "
                    "pass numbers start at 1 and rise by one.",
                )
            )
        if position == 1 and (record.kind, record.outcome) != ("build", "built"):
            findings.append(
                LintFinding(
                    "pass-kind-mismatch",
                    record.file,
                    'The first pass must have kind "build" and outcome "built".',
                )
            )
        if position > 1 and (
            record.kind != "maintain"
            or record.outcome not in ("unchanged", "updated", "blocked")
        ):
            findings.append(
                LintFinding(
                    "pass-kind-mismatch",
                    record.file,
                    'A later pass must have kind "maintain" and outcome '
                    "unchanged, updated or blocked.",
                )
            )
    if package.view is None:
        return findings
    if not passes or passes[-1].pass_number != package.view.pass_number:
        last = passes[-1].pass_number if passes else "none"
        findings.append(
            LintFinding(
                "pass-last-mismatch",
                PASSES_FILE,
                f"The last line's pass is {last}; it must equal view.toml pass "
                f"{package.view.pass_number}.",
            )
        )
    if not passes:
        return findings
    last = passes[-1]
    expected_fired = find_fired_triggers(package, last.pass_number)
    if set(last.fired_triggers) != expected_fired:
        findings.append(
            LintFinding(
                "fired-triggers-mismatch",
                last.file,
                f"fired_triggers must be exactly {sorted(expected_fired)}: the "
                "assumptions whose reading meets the trigger and whose "
                "changed_pass is this pass.",
            )
        )
    # While a pass is pending, compute_interrupt answers for it, not for the
    # last line; pass-last-mismatch already reports that state.
    decision = None if is_pass_pending(package) else compute_interrupt(package)
    if decision is not None and decision.expected != last.interrupt:
        why = "; ".join(decision.reasons) or "no interrupt condition holds"
        findings.append(
            LintFinding(
                "interrupt-mismatch",
                last.file,
                f"interrupt must be {str(decision.expected).lower()} ({why}).",
            )
        )
    return findings


def read_file_lines(root: Path, relative: str) -> list[str]:
    """Return one package file's lines, or [] when it is missing or not UTF-8."""
    try:
        return (root / relative).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []


def check_history_against_baseline(
    package: ViewPackage, baseline: ViewPackage
) -> list[LintFinding]:
    """The three .jsonl logs still start with the baseline's lines."""
    findings: list[LintFinding] = []
    for relative in (FORECAST_LOG_FILE, PASSES_FILE, READING_LOG_FILE):
        before = read_file_lines(baseline.root, relative)
        after = read_file_lines(package.root, relative)
        changed = [
            number
            for number, line in enumerate(before, start=1)
            if number > len(after) or after[number - 1] != line
        ]
        if changed:
            findings.append(
                LintFinding(
                    "history-rewritten",
                    f"{relative}:{changed[0]}",
                    f"This line differs from the baseline or was removed; {relative} "
                    "is append-only. Restore the baseline's lines and append below "
                    "them.",
                )
            )
    return findings


def check_source_snapshots(package: ViewPackage) -> list[LintFinding]:
    """Every file in sources/ is indexed, exists and matches its sha256."""
    if package.sources is None:
        return []
    sources_dir = package.root / SOURCES_DIR
    findings: list[LintFinding] = []
    indexed = {entry.file for entry in package.sources}
    for path in sorted(p for p in sources_dir.rglob("*") if p.is_file()):
        name = path.relative_to(sources_dir).as_posix()
        if name != "index.toml" and name not in indexed:
            findings.append(
                LintFinding(
                    "source-unlisted",
                    f"{SOURCES_DIR}/{name}",
                    "This file is not listed in sources/index.toml; add a "
                    "[[source]] entry or delete the file.",
                )
            )
    for entry in package.sources:
        path = sources_dir / entry.file
        if not path.is_file():
            findings.append(
                LintFinding(
                    "source-listed-missing",
                    SOURCES_INDEX_FILE,
                    f"source {entry.id!r} lists file {entry.file!r}, which is not "
                    "in sources/; add the file or remove the entry.",
                )
            )
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry.sha256:
            findings.append(
                LintFinding(
                    "source-hash-mismatch",
                    SOURCES_INDEX_FILE,
                    f"source {entry.id!r} sha256 does not match "
                    f"sources/{entry.file}; set sha256 = {digest!r} if the file "
                    "is the right snapshot.",
                )
            )
    return findings


def _check_model_files(package: ViewPackage) -> list[LintFinding]:
    """Every script in models/ has one index entry; every entry's file exists.

    Markdown files are notes or reports about the scripts, not scripts.
    """
    models_dir = package.root / MODELS_DIR
    entries = package.models or []
    findings: list[LintFinding] = []
    for path in sorted(p for p in models_dir.iterdir() if p.is_file()):
        if path.name == "index.toml" or path.suffix == ".md":
            continue
        count = sum(1 for entry in entries if entry.file == path.name)
        if count != 1:
            findings.append(
                LintFinding(
                    "model-unindexed",
                    f"{MODELS_DIR}/{path.name}",
                    f"This file has {count} [[model]] entries in {MODELS_INDEX_FILE}; "
                    "give it exactly one, with its inputs, premises and outputs.",
                )
            )
    for entry in entries:
        if not (models_dir / entry.file).is_file():
            findings.append(
                LintFinding(
                    "model-file-missing",
                    MODELS_INDEX_FILE,
                    f"model {entry.file!r} is not a file in {MODELS_DIR}/; add the "
                    "file or remove the entry.",
                )
            )
    return findings


def _check_model_claims(package: ViewPackage) -> list[LintFinding]:
    """Inputs and outputs exist; outputs are reasoning, and each input feeds one.

    A script with several outputs may read an input for only one of them, so an
    input needs a direct edge to at least one output, not to all of them.
    """
    findings: list[LintFinding] = []
    for entry in package.models or []:
        subject = f"model {entry.file!r}"
        for claim_id in (*entry.inputs, *entry.outputs):
            if claim_id not in package.claims:
                findings.append(
                    LintFinding(
                        "model-claim-unknown",
                        MODELS_INDEX_FILE,
                        f"{subject} names {claim_id!r}, which is not a claim.",
                    )
                )
        if not entry.outputs:
            findings.append(
                LintFinding(
                    "model-no-output",
                    MODELS_INDEX_FILE,
                    f"{subject} names no output; name the inference or conclusion "
                    "that states its result.",
                )
            )
            continue
        outputs = [package.claims[i] for i in entry.outputs if i in package.claims]
        for output in outputs:
            output_id = output.id
            if output.kind not in ("inference", "conclusion"):
                findings.append(
                    LintFinding(
                        "model-output-kind",
                        MODELS_INDEX_FILE,
                        f"{subject} output {output_id!r} is a {output.kind}; a "
                        "script's result is an inference or a conclusion.",
                    )
                )
        unused = [
            i
            for i in entry.inputs
            if i in package.claims
            and not any(i in output.graph_dependencies() for output in outputs)
        ]
        if unused:
            findings.append(
                LintFinding(
                    "model-output-not-dependent",
                    MODELS_INDEX_FILE,
                    f"{subject} reads {', '.join(unused)}, but none of its outputs "
                    "depends on it; add it to depends_on of the output it feeds, "
                    "so that a change to the input makes that output stale.",
                )
            )
    return findings


def check_models(package: ViewPackage) -> list[LintFinding]:
    """models/index.toml describes every script in models/ and links real claims."""
    if package.models is None:
        return []
    return _check_model_files(package) + _check_model_claims(package)


def check_reading_log(package: ViewPackage) -> list[LintFinding]:
    """Each reading-log.jsonl line names a source and counts claims from zero."""
    return [
        LintFinding(
            "reading-log-line-invalid",
            line.file,
            "source must name the source that was read, and claims must be 0 or more.",
        )
        for line in package.reading_log
        if not line.source.strip() or line.claims < 0
    ]


def check_view_markdown(package: ViewPackage) -> list[LintFinding]:
    """VIEW.md opens with ## What changed and has at most 900 words."""
    text = package.view_markdown
    if text is None:
        return []
    findings: list[LintFinding] = []
    headings = [line.rstrip() for line in text.splitlines() if line.startswith("## ")]
    if not headings or headings[0] != VIEW_MARKDOWN_FIRST_HEADING:
        findings.append(
            LintFinding(
                "view-md-first-heading",
                VIEW_MARKDOWN_FILE,
                f"The first second-level heading must be "
                f"{VIEW_MARKDOWN_FIRST_HEADING!r}.",
            )
        )
    words = len(text.split())
    if words > VIEW_MARKDOWN_MAX_WORDS:
        findings.append(
            LintFinding(
                "view-md-too-long",
                VIEW_MARKDOWN_FILE,
                f"VIEW.md has {words} words; cut it to at most "
                f"{VIEW_MARKDOWN_MAX_WORDS}.",
            )
        )
    return findings
