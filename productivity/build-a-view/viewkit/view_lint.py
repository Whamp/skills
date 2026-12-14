"""Check a view package against references/package-format.md.

Usage:
    python3 view_lint.py <package-dir> [--json] [--baseline <dir>]

Exit code 0 only when the package has zero errors. Every error has a stable
rule id (listed in LINT_RULES below), a package-relative file and a one-line
message that says what to fix. With --baseline, the checker also compares
claims and the three append-only logs against a copy of the package from
before the pass.

To add a rule: register its id and requirement in LINT_RULES, emit it from a
check_* function in the view_lint_*.py module for its file, and add that
function to LINT_CHECKS if it is new. tests/test_view_lint.py fails until the
rule also has a planted-fault test.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

from view_lint_claims import (
    check_assumptions,
    check_changes_against_baseline,
    check_claim_graph,
    check_claim_identity,
    check_claim_kind_fields,
    check_claim_status,
    check_defeaters,
    check_evidence_claims,
    check_staleness,
)
from view_lint_files import (
    check_history_against_baseline,
    check_models,
    check_pass_numbers,
    check_passes,
    check_reading_log,
    check_source_snapshots,
    check_view_config,
    check_view_markdown,
)
from view_lint_forecasts import (
    check_forecast_log,
    check_forecast_register,
    check_questions,
    check_scenario_forecast,
)
from view_package import LintFinding, ViewPackage, load_view_package

# Every rule id the checker can report, with the requirement it enforces.
LINT_RULES: dict[str, str] = {
    # Files and fields (view_package.py).
    "file-missing": "Every required package file exists.",
    "toml-invalid": "Every TOML file parses.",
    "jsonl-invalid": "Every JSON Lines line is one JSON object.",
    "field-missing": "Every required field is present.",
    "field-type": "Every field has its declared type.",
    "field-value": "Every enumerated field uses an allowed value.",
    "duplicate-id": "Claim, forecast, question and source ids are unique.",
    # view.toml (view_lint_files.py).
    "schema-unsupported": "view.toml schema is 1.",
    "view-id-mismatch": "view.toml id equals the directory name.",
    "decision-actions-too-few": "[decision].actions has at least two entries.",
    "base-rate-claim-unknown": "[base_rate].claims is not empty and names claims.",
    "base-rate-claim-not-evidence": "[base_rate].claims names evidence claims.",
    # Claims (view_lint_claims.py).
    "claim-file-name-mismatch": "A claim's file name equals its id.",
    "claim-id-prefix": "Claim ids start with c-.",
    "depends-on-empty": "Inferences and conclusions have a non-empty depends_on.",
    "defeater-missing": "Inferences, assumptions, conclusions have a defeater.",
    "evidence-has-dependencies": "Evidence claims have an empty depends_on.",
    "source-not-allowed": "Only evidence claims have [source].",
    "quote-not-in-source": "quote occurs in the file at source.path.",
    "quote-not-unique": "quote occurs in the file at source.path exactly once.",
    "source-file-unreadable": "source.path resolves to a readable text file.",
    "statement-number-not-in-quote": "Every number in statement is in quote.",
    "stake-empty": "source.stake is not empty.",
    "stake-defeater-missing": "interested = true has a stake defeater.",
    "clocks-event-after-published": "An event after publication is a forecast.",
    "source-id-unknown": "A sources/ path uses an id from sources/index.toml.",
    "source-id-path-mismatch": "source.id indexes the file source.path names.",
    "defeater-answer-empty": "Answered and accepted defeaters have an answer.",
    "defeater-answered-by-empty": "Answered defeaters list answered_by.",
    "defeater-answered-by-not-holding": "Claims in answered_by hold.",
    "defeater-changed-after-claim": "Claim changed_pass >= defeater changed_pass.",
    "claim-holds-on-broken": "A claim that holds has no broken dependency.",
    "trigger-invalid": "An occurs trigger has no value.",
    "trigger-action-unknown": "trigger_action is one of [decision].actions.",
    "reading-invalid": "reading.value is a number, or true/false for occurs.",
    "reading-claim-not-evidence": "reading.claim is an evidence claim.",
    "trigger-met-not-fired": "A reading that meets the trigger sets fired_pass.",
    "fired-assumption-not-broken": "An assumption whose trigger fired is broken.",
    "fired-pass-reset": "With --baseline: a fired assumption keeps fired_pass.",
    "next-reading-overdue": "next_reading is on or after the latest pass date.",
    "assumption-not-load-bearing": "A conclusion or forecast reaches it.",
    "vulnerable-assumption-unquestioned": "A question names each open-doubt one.",
    "dependency-unknown": "depends_on, answered_by, raised_by name claims.",
    "dependency-cycle": "The dependency graph has no cycle.",
    "conclusion-unsupported": "Every conclusion reaches an evidence claim.",
    "conclusion-no-assumption": "Every conclusion reaches an assumption.",
    "conclusion-unforecast": "Every conclusion is reached by a forecast.",
    "claim-stale": "derived_pass >= changed_pass of every dependency.",
    "forecast-stale": "Latest log pass >= changed_pass of every dependency.",
    "claim-change-unrecorded": "With --baseline: a changed claim records the pass.",
    "history-rewritten": "With --baseline: the .jsonl logs keep the baseline lines.",
    "pass-in-future": "No recorded pass is later than view.toml pass.",
    # forecasts.toml and forecast-log.jsonl (view_lint_forecasts.py).
    "forecast-resolution-empty": "Resolution rule, date and source are not empty.",
    "forecast-outcomes-invalid": "Categorical outcomes: two or more, distinct.",
    "forecast-resolved-incomplete": "A resolved forecast has outcome, resolved_on.",
    "forecast-outcome-invalid": "outcome is yes/no or one of the outcomes.",
    "forecast-log-missing": "Every forecast has at least one log entry.",
    "base-rate-forecast-not-categorical": "[base_rate].forecast is categorical.",
    "scenario-rule-incomplete": "The scenario rule defines every outcome.",
    "base-rate-prior-invalid": "The prior covers the scenarios and sums to 1.",
    "base-rate-not-first": "The first scenario entry has basis base-rate.",
    "base-rate-entry-mismatch": "The first scenario entry equals the prior.",
    "log-forecast-unknown": "Log entries name registered forecasts.",
    "probability-out-of-range": "Probabilities are in [0, 1].",
    "scenario-outcomes-mismatch": "A categorical p has exactly the outcomes.",
    "scenario-sum": "A categorical p sums to 1 (tolerance 0.005).",
    "log-reason-empty": "Every log entry has a non-empty reason.",
    "log-out-of-order": "Log dates and passes never go down.",
    "analyst-not-binary": "An analyst entry is only for a binary forecast.",
    "analyst-panel-fields": "An analyst entry has neither runs nor seats.",
    "panel-runs-too-few": "A panel entry lists at least five runs.",
    "panel-mean-mismatch": "A panel p equals the pooled runs (tolerance 0.01).",
    "panel-seats-mismatch": "A panel entry's seats has one seat per run.",
    # questions.toml (view_lint_forecasts.py).
    "question-scenario-unknown": "scenario is one of the scenario outcomes.",
    "question-p-event-invalid": "0 < p_event < 1.",
    "question-incoherent": "The question's implied P matches (tolerance 0.03).",
    "question-origin-missing": "Exactly one of assumption and runs is present.",
    "question-assumption-unknown": "assumption names an assumption claim.",
    "question-runs-invalid": "runs names two runs of that pass's panel entry.",
    "question-runs-agree": "The two runs differ by at least 0.05.",
    "question-action-unknown": "changes_action is empty or one of the actions.",
    "question-order": "changes_action first, then by value, highest first.",
    "question-tag-mismatch": "wait resolves by commit_by; forecast resolves later.",
    "question-forecast-unknown": "wait and forecast questions name a forecast.",
    "question-forecast-not-open": "The named forecast is open.",
    "question-how-empty": "acquire questions have a non-empty how.",
    # passes.jsonl, sources/ and VIEW.md (view_lint_files.py).
    "pass-sequence": "Pass numbers start at 1 and rise by one.",
    "pass-last-mismatch": "The last pass equals view.toml pass.",
    "pass-kind-mismatch": "Pass 1 is a build; later passes are maintain passes.",
    "fired-triggers-mismatch": "fired_triggers lists the triggers that fired.",
    "interrupt-mismatch": "interrupt of the last pass matches the rule.",
    "source-unlisted": "Every file in sources/ is in sources/index.toml.",
    "source-listed-missing": "Every sources/index.toml file exists.",
    "source-hash-mismatch": "sha256 matches the file.",
    # models/ and reading-log.jsonl (view_lint_files.py).
    "model-unindexed": "Every script in models/ has exactly one index entry.",
    "model-file-missing": "Every models/index.toml entry names a file in models/.",
    "model-claim-unknown": "A model's inputs and outputs name existing claims.",
    "model-no-output": "A model names the claim that states its result.",
    "model-output-kind": "A model output is an inference or a conclusion.",
    "model-output-not-dependent": "Each model input is a dependency of one of its outputs.",
    "reading-log-line-invalid": "A reading-log line names a source; claims >= 0.",
    "view-md-first-heading": "The first second-level heading is What changed.",
    "view-md-too-long": "VIEW.md has at most 900 words.",
}

PackageCheck = Callable[[ViewPackage], list[LintFinding]]

LINT_CHECKS: tuple[PackageCheck, ...] = (
    check_view_config,
    check_claim_identity,
    check_claim_kind_fields,
    check_evidence_claims,
    check_defeaters,
    check_claim_status,
    check_assumptions,
    check_claim_graph,
    check_staleness,
    check_pass_numbers,
    check_forecast_register,
    check_scenario_forecast,
    check_forecast_log,
    check_questions,
    check_passes,
    check_source_snapshots,
    check_models,
    check_reading_log,
    check_view_markdown,
)


class UnregisteredLintRuleError(RuntimeError):
    """A check emitted a rule id that LINT_RULES does not register."""


def check_view_package(
    package: ViewPackage, baseline: ViewPackage | None = None
) -> list[LintFinding]:
    """Run every lint rule on a loaded package; return all errors found.

    'baseline' is the package as it was before the current pass; when given,
    changed claims must record the current pass, and forecast-log.jsonl,
    passes.jsonl and reading-log.jsonl must start with the baseline's lines.
    """
    findings = list(package.load_findings)
    for check in LINT_CHECKS:
        findings += check(package)
    if baseline is not None:
        findings += check_changes_against_baseline(package, baseline)
        findings += check_history_against_baseline(package, baseline)
    unregistered = {f.rule for f in findings} - LINT_RULES.keys()
    if unregistered:
        raise UnregisteredLintRuleError(
            f"Lint rule ids not in LINT_RULES: {sorted(unregistered)}"
        )
    return findings


def lint_view_package_dir(
    package_dir: Path, baseline_dir: Path | None = None
) -> list[LintFinding]:
    """Load a package directory (and optional baseline) and check it."""
    baseline = load_view_package(baseline_dir) if baseline_dir is not None else None
    return check_view_package(load_view_package(package_dir), baseline)


def main(argv: list[str] | None = None) -> int:
    """Run the view_lint CLI; return 0 only when there are zero errors."""
    parser = argparse.ArgumentParser(
        description="Check a view package; exit 0 only with zero errors."
    )
    parser.add_argument("package", type=Path, help="the view package directory")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument(
        "--baseline",
        type=Path,
        help="a copy of the package from before the pass",
    )
    args = parser.parse_args(argv)
    if not args.package.is_dir():
        print(f"Not a directory: {args.package}", file=sys.stderr)
        return 2
    findings = lint_view_package_dir(args.package, args.baseline)
    if args.json:
        payload = {
            "package": str(args.package),
            "error_count": len(findings),
            "errors": [
                {"rule": f.rule, "file": f.file, "message": f.message} for f in findings
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        for finding in findings:
            print(f"{finding.rule} {finding.file}: {finding.message}")
        print(f"{len(findings)} error(s)" if findings else "0 errors: package valid")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
