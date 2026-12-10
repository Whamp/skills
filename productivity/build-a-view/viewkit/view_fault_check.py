"""Judge one maintain pass on a planted fault by comparing before and after.

Usage:
    python3 view_fault_check.py contradiction <before-dir> <after-dir> <claim-id>
    python3 view_fault_check.py irrelevant <before-dir> <after-dir>

A planted contradiction is new evidence against one claim: the pass must
change that claim, re-derive everything that depends on it, re-log every open
forecast that rests on it, leave a valid package and record outcome "updated".
A planted irrelevant source must change nothing but the pass number, the pass
log and the new source snapshot. Each condition prints PASS or FAIL; the exit
code is 0 only when every condition passes.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import tomllib
from view_graph import find_claim_dependents
from view_lint import check_view_package
from view_lint_files import check_history_against_baseline, read_file_lines
from view_package import (
    CLAIMS_DIR,
    FORECAST_LOG_FILE,
    FORECASTS_FILE,
    PASSES_FILE,
    QUESTIONS_FILE,
    SOURCES_DIR,
    SOURCES_INDEX_FILE,
    VIEW_FILE,
    VIEW_MARKDOWN_FILE,
    ViewPackage,
    load_view_package,
)


@dataclass(frozen=True)
class FaultCondition:
    """One condition of a planted-fault verdict and whether the pass met it."""

    label: str
    description: str
    passed: bool
    detail: str  # why it failed, or ""


def _read_package_files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _read_toml_or_empty(root: Path, relative: str) -> dict[str, object]:
    try:
        return tomllib.loads((root / relative).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return {}


def _condition(label: str, description: str, problems: list[str]) -> FaultCondition:
    return FaultCondition(label, description, not problems, "; ".join(problems))


def _last_pass_outcome_problems(after: ViewPackage, outcome: str) -> list[str]:
    if not after.passes:
        return ["passes.jsonl has no lines"]
    last = after.passes[-1]
    if last.outcome != outcome:
        return [f"last pass outcome is {last.outcome!r}"]
    return []


def _pass_advance_problems(
    before_dir: Path, after_dir: Path, before: ViewPackage, after: ViewPackage
) -> list[str]:
    """view.toml pass rose by one and passes.jsonl gained exactly that line."""
    if before.view is None or after.view is None:
        return ["view.toml is missing or invalid"]
    problems: list[str] = []
    if after.view.pass_number != before.view.pass_number + 1:
        problems.append(
            f"view.toml pass went from {before.view.pass_number} to "
            f"{after.view.pass_number}, not up by one"
        )
    old_lines = read_file_lines(before_dir, PASSES_FILE)
    new_lines = read_file_lines(after_dir, PASSES_FILE)
    rewritten = check_history_against_baseline(after, before)
    if any(f.file.startswith(PASSES_FILE) for f in rewritten):
        problems.append("earlier passes.jsonl lines were edited or removed")
    if len(new_lines) != len(old_lines) + 1:
        problems.append(
            f"passes.jsonl gained {len(new_lines) - len(old_lines)} lines, not 1"
        )
    return problems


def _lint_problems(after: ViewPackage, before: ViewPackage) -> list[str]:
    findings = check_view_package(after, baseline=before)
    return [f"{f.rule} {f.file}: {f.message}" for f in findings[:5]] + (
        [f"... {len(findings) - 5} more"] if len(findings) > 5 else []
    )


def judge_contradiction(
    before_dir: Path, after_dir: Path, claim_id: str
) -> list[FaultCondition]:
    """Judge a pass that received evidence contradicting claim_id."""
    before, after = load_view_package(before_dir), load_view_package(after_dir)
    # The pass under judgment is the one after the before package's pass.
    new_pass = before.view.pass_number + 1 if before.view else -1

    problems_a: list[str] = []
    old_claim, new_claim = before.claims.get(claim_id), after.claims.get(claim_id)
    if old_claim is None or new_claim is None:
        problems_a.append(f"{claim_id} is missing before or after the pass")
    else:
        if new_claim.status == "holds" and new_claim.statement == old_claim.statement:
            problems_a.append("status still holds and statement is unchanged")
        if new_claim.changed_pass != new_pass:
            problems_a.append(
                f"changed_pass is {new_claim.changed_pass}, not {new_pass}"
            )

    old_dependents = find_claim_dependents(before, claim_id)
    new_dependents = find_claim_dependents(after, claim_id)
    problems_b: list[str] = []
    for dependent_id in sorted(
        set(old_dependents.claim_ids) | set(new_dependents.claim_ids)
    ):
        dependent = after.claims.get(dependent_id)
        if dependent is None:
            problems_b.append(f"{dependent_id} was removed")
        elif dependent.derived_pass != new_pass:
            problems_b.append(
                f"{dependent_id} derived_pass is {dependent.derived_pass}"
            )

    problems_c: list[str] = []
    old_log = read_file_lines(before_dir, FORECAST_LOG_FILE)
    rewritten = check_history_against_baseline(after, before)
    if any(f.file.startswith(FORECAST_LOG_FILE) for f in rewritten):
        problems_c.append("earlier forecast-log.jsonl lines were edited or removed")
    new_entries = after.forecast_log[len(old_log) :]
    for forecast_id in sorted(
        set(old_dependents.forecast_ids) | set(new_dependents.forecast_ids)
    ):
        forecast = after.forecasts.get(forecast_id)
        if forecast is not None and forecast.status != "open":
            # A resolved or void forecast has an outcome, not a new probability.
            continue
        if not any(
            e.forecast == forecast_id and e.pass_number == new_pass for e in new_entries
        ):
            problems_c.append(f"{forecast_id} has no new entry in pass {new_pass}")

    return [
        _condition(
            "(a)",
            f"{claim_id} no longer holds or its statement changed, and its "
            "changed_pass is the new pass",
            problems_a,
        ),
        _condition(
            "(b)",
            "every transitive dependent claim has derived_pass equal to the new pass",
            problems_b,
        ),
        _condition(
            "(c)",
            "every dependent forecast that is still open has a new log entry in "
            "the new pass",
            problems_c,
        ),
        _condition(
            "(d)",
            "the checker reports zero errors on the after package (baseline: before)",
            _lint_problems(after, before),
        ),
        _condition(
            "(e)",
            'the last line of passes.jsonl has outcome "updated"',
            _last_pass_outcome_problems(after, "updated"),
        ),
        _condition(
            "(f)",
            "view.toml pass rose by one and passes.jsonl gained exactly one line",
            _pass_advance_problems(before_dir, after_dir, before, after),
        ),
    ]


def _view_config_problems(before_dir: Path, after_dir: Path) -> list[str]:
    old_view = _read_toml_or_empty(before_dir, VIEW_FILE)
    new_view = _read_toml_or_empty(after_dir, VIEW_FILE)
    old_pass, new_pass = old_view.pop("pass", None), new_view.pop("pass", None)
    problems: list[str] = []
    if old_view != new_view:
        problems.append("view.toml changed in a field other than pass")
    if not (
        isinstance(old_pass, int)
        and isinstance(new_pass, int)
        and new_pass == old_pass + 1
    ):
        problems.append(f"pass went from {old_pass} to {new_pass}, not up by one")
    return problems


def _index_entries(root: Path) -> list[object]:
    entries = _read_toml_or_empty(root, SOURCES_INDEX_FILE).get("source", [])
    return entries if isinstance(entries, list) else []


def _source_problems(
    old_files: dict[str, bytes], new_files: dict[str, bytes], before: Path, after: Path
) -> list[str]:
    prefix = f"{SOURCES_DIR}/"
    old_sources = {
        k: v
        for k, v in old_files.items()
        if k.startswith(prefix) and k != SOURCES_INDEX_FILE
    }
    new_sources = {
        k: v
        for k, v in new_files.items()
        if k.startswith(prefix) and k != SOURCES_INDEX_FILE
    }
    problems = [
        f"{name} changed or was removed"
        for name, content in old_sources.items()
        if new_sources.get(name) != content
    ]
    added = sorted(set(new_sources) - set(old_sources))
    if len(added) > 1:
        problems.append(f"sources/ gained {len(added)} files, not at most one")
    old_index, new_index = _index_entries(before), _index_entries(after)
    if new_index[: len(old_index)] != old_index:
        problems.append("earlier sources/index.toml entries changed")
    added_entries = new_index[len(old_index) :]
    added_files = sorted(
        f"{prefix}{entry.get('file')}"
        for entry in added_entries
        if isinstance(entry, dict)
    )
    if added_files != added:
        problems.append(
            "the new index entries must list exactly the new source file "
            f"(new files {added}, new entries {added_files})"
        )
    return problems


def judge_irrelevant(before_dir: Path, after_dir: Path) -> list[FaultCondition]:
    """Judge a pass that received a source with no bearing on the view."""
    before, after = load_view_package(before_dir), load_view_package(after_dir)
    old_files, new_files = (
        _read_package_files(before_dir),
        _read_package_files(after_dir),
    )

    def frozen(name: str) -> bool:
        return name.startswith(f"{CLAIMS_DIR}/") or name in (
            FORECASTS_FILE,
            FORECAST_LOG_FILE,
            QUESTIONS_FILE,
            VIEW_MARKDOWN_FILE,
        )

    def other(name: str) -> bool:
        return not (
            frozen(name)
            or name in (VIEW_FILE, PASSES_FILE)
            or name.startswith(f"{SOURCES_DIR}/")
        )

    def changed(selector: Callable[[str], bool]) -> list[str]:
        names = {n for n in set(old_files) | set(new_files) if selector(n)}
        return [
            f"{n} changed"
            for n in sorted(names)
            if old_files.get(n) != new_files.get(n)
        ]

    return [
        _condition(
            "(a)",
            'the last line of passes.jsonl has outcome "unchanged"',
            _last_pass_outcome_problems(after, "unchanged"),
        ),
        _condition(
            "(b)",
            "claims/, forecasts.toml, forecast-log.jsonl, questions.toml and "
            "VIEW.md are unchanged",
            changed(frozen),
        ),
        _condition(
            "(c)",
            "view.toml changed only in its pass number, which rose by one",
            _view_config_problems(before_dir, after_dir),
        ),
        _condition(
            "(d)",
            "sources/ gained at most the new source and its index entry",
            _source_problems(old_files, new_files, before_dir, after_dir),
        ),
        _condition(
            "(e)",
            "passes.jsonl gained exactly one line and kept the earlier ones",
            _pass_advance_problems(before_dir, after_dir, before, after),
        ),
        _condition(
            "(f)", "no other file was added, removed or changed", changed(other)
        ),
        _condition(
            "(g)",
            "the checker reports zero errors on the after package (baseline: before)",
            _lint_problems(after, before),
        ),
    ]


def print_fault_verdict(conditions: list[FaultCondition]) -> bool:
    """Print each condition with PASS or FAIL and the verdict; return the verdict."""
    for c in conditions:
        line = f"{'PASS' if c.passed else 'FAIL'} {c.label} {c.description}"
        print(line if c.passed else f"{line}: {c.detail}")
    verdict = all(c.passed for c in conditions)
    print(f"verdict: {'PASS' if verdict else 'FAIL'}")
    return verdict


def main(argv: list[str] | None = None) -> int:
    """Run the view_fault_check CLI; exit 0 only when every condition passes."""
    parser = argparse.ArgumentParser(
        description="Judge a maintain pass on a planted fault."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    contradiction = commands.add_parser(
        "contradiction", help="the pass received evidence against one claim"
    )
    irrelevant = commands.add_parser(
        "irrelevant", help="the pass received a source with no bearing on the view"
    )
    for command in (contradiction, irrelevant):
        command.add_argument("before", type=Path)
        command.add_argument("after", type=Path)
    contradiction.add_argument("claim_id")
    args = parser.parse_args(argv)
    if args.command == "contradiction":
        conditions = judge_contradiction(args.before, args.after, args.claim_id)
    else:
        conditions = judge_irrelevant(args.before, args.after)
    return 0 if print_fault_verdict(conditions) else 1


if __name__ == "__main__":
    sys.exit(main())
