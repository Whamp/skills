"""Planted-fault tests for view_lint.py: one smallest violation per rule id.

Every rule id in view_lint.LINT_RULES has an entry in RULE_MUTATIONS that
breaks exactly that requirement in the valid fixture package; the test asserts
that the checker reports that rule id on the expected file. A rule removed
from the checker makes its mutation test fail; a rule added without a
mutation makes test_every_rule_has_a_planted_fault fail.
"""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path

from view_package_fixture import (
    ACTION_AVOID_REFINANCING,
    QUESTION_PRICES_HOLD,
    QUESTION_SUPPLY_PIPELINE,
    VIEWKIT_DIR,
    advance_to_pass_two,
    append_to_file,
    edit_jsonl_line,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

view_lint = load_viewkit_module("view_lint")

Mutation = Callable[[Path], None]


@dataclass(frozen=True)
class RuleMutation:
    """The smallest edit that breaks one rule, and the file the error names.

    'baseline' edits the --baseline copy (the package before the pass) when the
    rule compares against it.
    """

    apply: Mutation
    file: str
    baseline: Mutation | None = None


def replace(relative: str, old: str, new: str) -> Mutation:
    """Mutation: replace the single occurrence of old with new in a file."""
    return lambda package: replace_in_file(package, relative, old, new)


def set_log_field(line: int, key: str, value: object) -> Mutation:
    """Mutation: set one key of one forecast-log.jsonl line."""
    return lambda package: edit_jsonl_line(
        package, "forecast-log.jsonl", line, lambda record: record.update({key: value})
    )


def set_pass_field(key: str, value: object) -> Mutation:
    """Mutation: set one key of the only passes.jsonl line."""
    return lambda package: edit_jsonl_line(
        package, "passes.jsonl", 1, lambda record: record.update({key: value})
    )


def delete_file(relative: str) -> Mutation:
    """Mutation: delete one package file."""
    return lambda package: (package / relative).unlink()


def rename_claim_file(old: str, new: str, new_id: str | None = None) -> Mutation:
    """Mutation: rename a claim file, optionally changing the id inside it."""

    def apply(package: Path) -> None:
        if new_id is not None:
            old_id = Path(old).stem
            replace_in_file(
                package, f"claims/{old}", f'id = "{old_id}"', f'id = "{new_id}"'
            )
        (package / "claims" / old).rename(package / "claims" / new)

    return apply


def duplicate_corpus_quote(package: Path) -> None:
    """Make the c-e3 quote occur twice in its corpus file."""
    corpus_file = package.parents[1] / "corpus" / "reports" / "boom-history.md"
    corpus_file.write_text(
        corpus_file.read_text(encoding="utf-8")
        + "Again: In 4 of 6 cases capacity exceeded demand within 5 years.\n",
        encoding="utf-8",
    )


def swap_questions(package: Path) -> None:
    """Put the question without changes_action before the one with it."""
    (package / "questions.toml").write_text(
        QUESTION_SUPPLY_PIPELINE + "\n" + QUESTION_PRICES_HOLD, encoding="utf-8"
    )


def drop_forecast_log_line(line: int) -> Mutation:
    """Mutation: remove one line of forecast-log.jsonl."""

    def apply(package: Path) -> None:
        path = package / "forecast-log.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        del lines[line - 1]
        path.write_text("".join(lines), encoding="utf-8")

    return apply


def rename_scenario_key(package: Path) -> None:
    """Give the scenario panel entry an outcome the forecast does not have."""

    def change(record: dict[str, object]) -> None:
        record["p"] = {"glut": 0.273, "split": 0.433, "boom": 0.294}

    edit_jsonl_line(package, "forecast-log.jsonl", 2, change)


def contest_unconclusively(package: Path) -> None:
    """Remove every evidence path from conclusion c-k1."""
    replace_in_file(package, "claims/c-k1.toml", '["c-i1", "c-a1"]', '["c-a1"]')
    replace_in_file(
        package, "claims/c-k1.toml", 'answered_by = ["c-e3"]', 'answered_by = ["c-a1"]'
    )


def change_statement_in_pass_two(package: Path) -> None:
    """Pass 2 rewrites c-e1's statement but leaves changed_pass at 1."""
    advance_to_pass_two(package, changed_claims=["c-e1"])
    replace_in_file(package, "claims/c-e1.toml", "per hour.", "per hour today.")


def mark_c_a1_fired(package: Path) -> None:
    """In the baseline, c-a1's trigger fired in pass 1 and it broke."""
    replace_in_file(package, "claims/c-a1.toml", "fired_pass = 0", "fired_pass = 1")
    replace_in_file(
        package, "claims/c-a1.toml", 'status = "holds"', 'status = "broken"'
    )


def write_build_kind_in_pass_two(package: Path) -> None:
    """Log pass 2 with kind build instead of maintain."""
    advance_to_pass_two(package)
    edit_jsonl_line(package, "passes.jsonl", 2, lambda r: r.update(kind="build"))


def add_unlisted_source(package: Path) -> None:
    """Put a file in sources/ that sources/index.toml does not list."""
    (package / "sources" / "extra.txt").write_text("x\n", encoding="utf-8")


def write_non_utf8_passes(package: Path) -> None:
    """Replace passes.jsonl with bytes that are not UTF-8."""
    (package / "passes.jsonl").write_bytes(b"\xff\xfe{}\n")


def add_source_to_inference(package: Path) -> None:
    """Give the inference c-i1 a [source] table."""
    append_to_file(
        package,
        "claims/c-i1.toml",
        '\n[source]\nid = "x"\npath = "reports/boom-history.md"\n'
        'location = "1"\nquote = "Boom history."\nstake = "none known"\n',
    )


MODEL_FILE = "rent.py"
MODEL_INDEX = f"""[[model]]
file = "{MODEL_FILE}"
inputs = ["c-e1"]
premises = ["Rents stay at the index level for a year."]
outputs = ["c-i1"]
"""


def write_models(
    index: str | None = MODEL_INDEX, files: tuple[str, ...] = (MODEL_FILE,)
) -> Mutation:
    """Mutation: add models/ with these script files and this index."""

    def apply(package: Path) -> None:
        models = package / "models"
        models.mkdir()
        for name in files:
            (models / name).write_text("print(3.57)\n", encoding="utf-8")
        if index is not None:
            (models / "index.toml").write_text(index, encoding="utf-8")

    return apply


def reading_log_line(**fields: object) -> dict[str, object]:
    """Return one valid reading-log.jsonl line with some fields replaced."""
    return {
        "pass": 1,
        "source": "corpus:rental-survey",
        "reader": "r1",
        "scope": "whole",
        "claims": 1,
        **fields,
    }


def write_reading_log(*lines: dict[str, object]) -> Mutation:
    """Mutation: write reading-log.jsonl with these lines."""

    def apply(package: Path) -> None:
        text = "".join(json.dumps(line) + "\n" for line in lines)
        (package / "reading-log.jsonl").write_text(text, encoding="utf-8")

    return apply


def counter_raised_by(claim_ids: str) -> Mutation:
    """Mutation: give c-k1 an open counter defeater raised by these claims."""
    return lambda package: append_to_file(
        package,
        "claims/c-k1.toml",
        '\n[[defeater]]\nkind = "counter"\ntext = "Other evidence cuts the other '
        f'way."\nstatus = "open"\nraised_by = {claim_ids}\nchanged_pass = 1\n',
    )


RULE_MUTATIONS: dict[str, RuleMutation] = {
    # Files and fields.
    "file-missing": RuleMutation(delete_file("questions.toml"), "questions.toml"),
    "toml-invalid": RuleMutation(
        lambda p: append_to_file(p, "forecasts.toml", "[[forecast\n"),
        "forecasts.toml",
    ),
    "jsonl-invalid": RuleMutation(
        lambda p: append_to_file(p, "forecast-log.jsonl", "not json\n"),
        "forecast-log.jsonl:4",
    ),
    "field-missing": RuleMutation(
        replace(
            "claims/c-e1.toml",
            'statement = "The GPU rental index stood at 3.57 dollars per hour."\n',
            "",
        ),
        "claims/c-e1.toml",
    ),
    "field-type": RuleMutation(
        replace("claims/c-e1.toml", "changed_pass = 1", 'changed_pass = "1"'),
        "claims/c-e1.toml",
    ),
    "field-value": RuleMutation(
        replace("claims/c-e1.toml", 'status = "holds"', 'status = "maybe"'),
        "claims/c-e1.toml",
    ),
    "duplicate-id": RuleMutation(
        replace("forecasts.toml", 'id = "f-binary"', 'id = "f-scenarios"'),
        "forecasts.toml",
    ),
    # view.toml.
    "schema-unsupported": RuleMutation(
        replace("view.toml", "schema = 1", "schema = 2"), "view.toml"
    ),
    "view-id-mismatch": RuleMutation(
        replace("view.toml", 'id = "test-view"', 'id = "other-view"'), "view.toml"
    ),
    "decision-actions-too-few": RuleMutation(
        replace(
            "view.toml",
            'actions = ["Prefer amortizing debt inside an investment-grade lease", ',
            "actions = [",
        ),
        "view.toml",
    ),
    "base-rate-claim-unknown": RuleMutation(
        replace("view.toml", 'claims = ["c-e3"]', 'claims = ["c-missing"]'),
        "view.toml",
    ),
    "base-rate-claim-not-evidence": RuleMutation(
        replace("view.toml", 'claims = ["c-e3"]', 'claims = ["c-i1"]'), "view.toml"
    ),
    # Claims.
    "claim-file-name-mismatch": RuleMutation(
        rename_claim_file("c-e3.toml", "c-e3-old.toml"), "claims/c-e3-old.toml"
    ),
    "claim-id-prefix": RuleMutation(
        rename_claim_file("c-e3.toml", "x-e3.toml", "x-e3"), "claims/x-e3.toml"
    ),
    "depends-on-empty": RuleMutation(
        replace("claims/c-i1.toml", 'depends_on = ["c-e1", "c-e2"]', "depends_on = []"),
        "claims/c-i1.toml",
    ),
    "defeater-missing": RuleMutation(
        replace(
            "claims/c-i1.toml",
            '[[defeater]]\nkind = "denominator"\ntext = "Signed load is not built '
            'load."\nstatus = "open"\nchanged_pass = 1\n',
            "",
        ),
        "claims/c-i1.toml",
    ),
    "evidence-has-dependencies": RuleMutation(
        replace("claims/c-e1.toml", "depends_on = []", 'depends_on = ["c-e3"]'),
        "claims/c-e1.toml",
    ),
    "source-not-allowed": RuleMutation(add_source_to_inference, "claims/c-i1.toml"),
    "quote-not-in-source": RuleMutation(
        replace(
            "claims/c-e3.toml", "capacity exceeded demand", "capacity outran demand"
        ),
        "claims/c-e3.toml",
    ),
    "quote-not-unique": RuleMutation(duplicate_corpus_quote, "claims/c-e3.toml"),
    "source-file-unreadable": RuleMutation(
        replace("claims/c-e3.toml", "reports/boom-history.md", "reports/missing.md"),
        "claims/c-e3.toml",
    ),
    "statement-number-not-in-quote": RuleMutation(
        replace("claims/c-e3.toml", "in 4 of 6 past booms", "in 4 of 7 past booms"),
        "claims/c-e3.toml",
    ),
    "stake-empty": RuleMutation(
        replace("claims/c-e1.toml", 'stake = "none known"', 'stake = ""'),
        "claims/c-e1.toml",
    ),
    "stake-defeater-missing": RuleMutation(
        replace("claims/c-e2.toml", 'kind = "stake"', 'kind = "counter"'),
        "claims/c-e2.toml",
    ),
    "clocks-event-after-published": RuleMutation(
        replace("claims/c-e1.toml", 'event = "2026-12-01"', 'event = "2026-12-05"'),
        "claims/c-e1.toml",
    ),
    "source-id-unknown": RuleMutation(
        replace("claims/c-e2.toml", 'id = "web:fund-letter"', 'id = "web:other"'),
        "claims/c-e2.toml",
    ),
    "source-id-path-mismatch": RuleMutation(
        replace("claims/c-e2.toml", "sources/fund-letter.txt", "sources/other.txt"),
        "claims/c-e2.toml",
    ),
    "defeater-answer-empty": RuleMutation(
        replace(
            "claims/c-k1.toml",
            'answer = "Past booms show the same pattern."',
            'answer = ""',
        ),
        "claims/c-k1.toml",
    ),
    "defeater-answered-by-empty": RuleMutation(
        replace("claims/c-k1.toml", 'answered_by = ["c-e3"]', "answered_by = []"),
        "claims/c-k1.toml",
    ),
    "defeater-answered-by-not-holding": RuleMutation(
        replace("claims/c-e3.toml", 'status = "holds"', 'status = "contested"'),
        "claims/c-k1.toml",
    ),
    "defeater-changed-after-claim": RuleMutation(
        replace(
            "claims/c-i1.toml",
            'status = "open"\nchanged_pass = 1',
            'status = "open"\nchanged_pass = 2',
        ),
        "claims/c-i1.toml",
    ),
    "claim-holds-on-broken": RuleMutation(
        replace("claims/c-e1.toml", 'status = "holds"', 'status = "broken"'),
        "claims/c-i1.toml",
    ),
    "trigger-invalid": RuleMutation(
        replace(
            "claims/c-a1.toml",
            'trigger = { op = "<", value = 2.80 }',
            'trigger = { op = "occurs", value = 2.80 }',
        ),
        "claims/c-a1.toml",
    ),
    "trigger-action-unknown": RuleMutation(
        replace(
            "claims/c-a1.toml",
            f'trigger_action = "{ACTION_AVOID_REFINANCING}"',
            'trigger_action = "Do nothing"',
        ),
        "claims/c-a1.toml",
    ),
    "reading-invalid": RuleMutation(
        replace("claims/c-a1.toml", "value = 3.57", "value = true"),
        "claims/c-a1.toml",
    ),
    "reading-claim-not-evidence": RuleMutation(
        replace("claims/c-a1.toml", 'claim = "c-e1"', 'claim = "c-i1"'),
        "claims/c-a1.toml",
    ),
    "trigger-met-not-fired": RuleMutation(
        replace("claims/c-a1.toml", "value = 3.57", "value = 2.50"),
        "claims/c-a1.toml",
    ),
    "fired-assumption-not-broken": RuleMutation(
        replace("claims/c-a1.toml", "fired_pass = 0", "fired_pass = 1"),
        "claims/c-a1.toml",
    ),
    "next-reading-overdue": RuleMutation(
        replace(
            "claims/c-a1.toml",
            'next_reading = "2027-01-15"',
            'next_reading = "2026-12-01"',
        ),
        "claims/c-a1.toml",
    ),
    "assumption-not-load-bearing": RuleMutation(
        replace(
            "claims/c-k1.toml", 'depends_on = ["c-i1", "c-a1"]', 'depends_on = ["c-i1"]'
        ),
        "claims/c-a1.toml",
    ),
    "vulnerable-assumption-unquestioned": RuleMutation(
        replace(
            "questions.toml",
            'assumption = "c-a1"',
            "runs = { pass = 1, low = 0, high = 1 }",
        ),
        "claims/c-a1.toml",
    ),
    "dependency-unknown": RuleMutation(
        replace(
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1", "c-missing"]',
        ),
        "claims/c-i1.toml",
    ),
    "dependency-cycle": RuleMutation(
        replace(
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1", "c-e2", "c-k1"]',
        ),
        "claims/c-i1.toml",
    ),
    "conclusion-unsupported": RuleMutation(contest_unconclusively, "claims/c-k1.toml"),
    "conclusion-no-assumption": RuleMutation(
        replace("claims/c-k1.toml", '["c-i1", "c-a1"]', '["c-i1"]'),
        "claims/c-k1.toml",
    ),
    "conclusion-unforecast": RuleMutation(
        replace("forecasts.toml", 'depends_on = ["c-k1"]', 'depends_on = ["c-i1"]'),
        "claims/c-k1.toml",
    ),
    "claim-stale": RuleMutation(
        replace("claims/c-e1.toml", "changed_pass = 1", "changed_pass = 2"),
        "claims/c-i1.toml",
    ),
    "forecast-stale": RuleMutation(
        replace(
            "claims/c-k1.toml",
            'status = "holds"\nchanged_pass = 1',
            'status = "holds"\nchanged_pass = 2',
        ),
        "forecasts.toml",
    ),
    "claim-change-unrecorded": RuleMutation(
        change_statement_in_pass_two, "claims/c-e1.toml"
    ),
    "history-rewritten": RuleMutation(
        set_log_field(1, "reason", "Prior, restated."), "forecast-log.jsonl:1"
    ),
    "fired-pass-reset": RuleMutation(
        advance_to_pass_two, "claims/c-a1.toml", baseline=mark_c_a1_fired
    ),
    "pass-in-future": RuleMutation(
        replace("claims/c-e1.toml", "derived_pass = 1", "derived_pass = 5"),
        "claims/c-e1.toml",
    ),
    # forecasts.toml and forecast-log.jsonl.
    "forecast-resolution-empty": RuleMutation(
        replace(
            "forecasts.toml",
            'resolution_source = "Public GPU rental index"\ndepends_on = ["c-e1"]',
            'resolution_source = ""\ndepends_on = ["c-e1"]',
        ),
        "forecasts.toml",
    ),
    "forecast-outcomes-invalid": RuleMutation(
        replace(
            "forecasts.toml",
            'outcomes = ["glut", "split", "shortage"]',
            'outcomes = ["glut", "glut", "shortage"]',
        ),
        "forecasts.toml",
    ),
    "forecast-resolved-incomplete": RuleMutation(
        replace(
            "forecasts.toml",
            'depends_on = ["c-e1"]\nstatus = "open"',
            'depends_on = ["c-e1"]\nstatus = "resolved"',
        ),
        "forecasts.toml",
    ),
    "forecast-outcome-invalid": RuleMutation(
        replace(
            "forecasts.toml",
            'depends_on = ["c-e1"]\nstatus = "open"\noutcome = ""',
            'depends_on = ["c-e1"]\nstatus = "open"\noutcome = "maybe"',
        ),
        "forecasts.toml",
    ),
    "forecast-log-missing": RuleMutation(drop_forecast_log_line(3), "forecasts.toml"),
    "base-rate-forecast-not-categorical": RuleMutation(
        replace("view.toml", 'forecast = "f-scenarios"', 'forecast = "f-binary"'),
        "view.toml",
    ),
    "scenario-rule-incomplete": RuleMutation(
        replace("forecasts.toml", "; split: otherwise", ""), "forecasts.toml"
    ),
    "base-rate-prior-invalid": RuleMutation(
        replace("view.toml", "shortage = 0.20", "shortage = 0.30"), "view.toml"
    ),
    "base-rate-not-first": RuleMutation(
        set_log_field(1, "basis", "update"), "forecast-log.jsonl:1"
    ),
    "base-rate-entry-mismatch": RuleMutation(
        set_log_field(1, "p", {"glut": 0.44, "split": 0.36, "shortage": 0.20}),
        "forecast-log.jsonl:1",
    ),
    "log-forecast-unknown": RuleMutation(
        set_log_field(3, "forecast", "f-missing"), "forecast-log.jsonl:3"
    ),
    "probability-out-of-range": RuleMutation(
        set_log_field(3, "p", 1.2), "forecast-log.jsonl:3"
    ),
    "scenario-outcomes-mismatch": RuleMutation(
        rename_scenario_key, "forecast-log.jsonl:2"
    ),
    "scenario-sum": RuleMutation(
        set_log_field(2, "p", {"glut": 0.273, "split": 0.433, "shortage": 0.394}),
        "forecast-log.jsonl:2",
    ),
    "log-reason-empty": RuleMutation(
        set_log_field(1, "reason", ""), "forecast-log.jsonl:1"
    ),
    "log-out-of-order": RuleMutation(
        set_log_field(3, "date", "2026-12-01"), "forecast-log.jsonl:3"
    ),
    "analyst-not-binary": RuleMutation(
        set_log_field(2, "basis", "analyst"), "forecast-log.jsonl:2"
    ),
    "analyst-panel-fields": RuleMutation(
        set_log_field(3, "basis", "analyst"), "forecast-log.jsonl:3"
    ),
    "panel-runs-too-few": RuleMutation(
        set_log_field(3, "runs", [0.5, 0.8, 0.8, 0.5]), "forecast-log.jsonl:3"
    ),
    "panel-mean-mismatch": RuleMutation(
        set_log_field(3, "p", 0.70), "forecast-log.jsonl:3"
    ),
    "panel-seats-mismatch": RuleMutation(
        set_log_field(3, "seats", ["seat-a", "seat-b"]), "forecast-log.jsonl:3"
    ),
    # questions.toml.
    "question-scenario-unknown": RuleMutation(
        replace("questions.toml", 'scenario = "glut"', 'scenario = "boom"'),
        "questions.toml",
    ),
    "question-p-event-invalid": RuleMutation(
        replace("questions.toml", "p_event = 0.2", "p_event = 1.0"), "questions.toml"
    ),
    "question-incoherent": RuleMutation(
        replace(
            "questions.toml", "p_scenario_if_not = 0.223", "p_scenario_if_not = 0.3"
        ),
        "questions.toml",
    ),
    "question-origin-missing": RuleMutation(
        replace("questions.toml", "runs = { pass = 1, low = 0, high = 1 }\n", ""),
        "questions.toml",
    ),
    "question-assumption-unknown": RuleMutation(
        replace("questions.toml", 'assumption = "c-a1"', 'assumption = "c-i1"'),
        "questions.toml",
    ),
    "question-runs-invalid": RuleMutation(
        replace("questions.toml", "low = 0, high = 1", "low = 0, high = 6"),
        "questions.toml",
    ),
    "question-runs-agree": RuleMutation(
        replace("questions.toml", "low = 0, high = 1", "low = 0, high = 2"),
        "questions.toml",
    ),
    "question-action-unknown": RuleMutation(
        replace(
            "questions.toml",
            f'changes_action = "{ACTION_AVOID_REFINANCING}"',
            'changes_action = "Something else"',
        ),
        "questions.toml",
    ),
    "question-order": RuleMutation(swap_questions, "questions.toml"),
    "question-tag-mismatch": RuleMutation(
        replace("questions.toml", 'tag = "wait"', 'tag = "forecast"'),
        "questions.toml",
    ),
    "question-forecast-unknown": RuleMutation(
        replace("questions.toml", 'forecast = "f-binary"', 'forecast = "f-missing"'),
        "questions.toml",
    ),
    "question-forecast-not-open": RuleMutation(
        replace(
            "forecasts.toml",
            'depends_on = ["c-e1"]\nstatus = "open"',
            'depends_on = ["c-e1"]\nstatus = "void"',
        ),
        "questions.toml",
    ),
    "question-how-empty": RuleMutation(
        replace(
            "questions.toml",
            'how = "Read the utility interconnection filings."',
            'how = ""',
        ),
        "questions.toml",
    ),
    # passes.jsonl, sources/ and VIEW.md.
    "pass-sequence": RuleMutation(set_pass_field("pass", 2), "passes.jsonl:1"),
    "pass-last-mismatch": RuleMutation(
        replace("view.toml", "pass = 1", "pass = 2"), "passes.jsonl"
    ),
    "pass-kind-mismatch": RuleMutation(
        set_pass_field("kind", "maintain"), "passes.jsonl:1"
    ),
    "fired-triggers-mismatch": RuleMutation(
        set_pass_field("fired_triggers", ["c-a1"]), "passes.jsonl:1"
    ),
    "interrupt-mismatch": RuleMutation(
        set_pass_field("interrupt", False), "passes.jsonl:1"
    ),
    "source-unlisted": RuleMutation(add_unlisted_source, "sources/extra.txt"),
    "source-listed-missing": RuleMutation(
        delete_file("sources/fund-letter.txt"), "sources/index.toml"
    ),
    "source-hash-mismatch": RuleMutation(
        lambda p: append_to_file(p, "sources/fund-letter.txt", "Edited.\n"),
        "sources/index.toml",
    ),
    "view-md-first-heading": RuleMutation(
        replace("VIEW.md", "## What changed", "## Summary"), "VIEW.md"
    ),
    "view-md-too-long": RuleMutation(
        lambda p: append_to_file(p, "VIEW.md", "word " * 900), "VIEW.md"
    ),
    # models/ and reading-log.jsonl.
    "model-unindexed": RuleMutation(
        write_models(files=(MODEL_FILE, "extra.py")), "models/extra.py"
    ),
    "model-file-missing": RuleMutation(write_models(files=()), "models/index.toml"),
    "model-claim-unknown": RuleMutation(
        write_models(MODEL_INDEX.replace('inputs = ["c-e1"]', 'inputs = ["c-x"]')),
        "models/index.toml",
    ),
    "model-no-output": RuleMutation(
        write_models(MODEL_INDEX.replace('outputs = ["c-i1"]', "outputs = []")),
        "models/index.toml",
    ),
    "model-output-kind": RuleMutation(
        write_models(MODEL_INDEX.replace('outputs = ["c-i1"]', 'outputs = ["c-e2"]')),
        "models/index.toml",
    ),
    # c-k1 reaches c-e1 only through c-i1, so a change to c-e1 would not make
    # it stale unless re-deriving c-i1 changed c-i1.
    "model-output-not-dependent": RuleMutation(
        write_models(MODEL_INDEX.replace('outputs = ["c-i1"]', 'outputs = ["c-k1"]')),
        "models/index.toml",
    ),
    "reading-log-line-invalid": RuleMutation(
        write_reading_log(reading_log_line(source=" ")), "reading-log.jsonl:1"
    ),
}


# Rules emitted from more than one place get one planted fault per extra place.
SECONDARY_MUTATIONS: list[tuple[str, RuleMutation]] = [
    (
        "dependency-unknown",
        RuleMutation(
            replace("forecasts.toml", 'depends_on = ["c-k1"]', 'depends_on = ["c-x"]'),
            "forecasts.toml",
        ),
    ),
    (
        "probability-out-of-range",
        RuleMutation(
            replace(
                "questions.toml",
                "p_scenario_if_event = 0.473",
                "p_scenario_if_event = 1.473",
            ),
            "questions.toml",
        ),
    ),
    (
        "probability-out-of-range",
        RuleMutation(
            set_log_field(2, "p", {"glut": -0.1, "split": 0.806, "shortage": 0.294}),
            "forecast-log.jsonl:2",
        ),
    ),
    (
        "panel-mean-mismatch",
        RuleMutation(
            set_log_field(2, "p", {"glut": 0.3, "split": 0.4, "shortage": 0.3}),
            "forecast-log.jsonl:2",
        ),
    ),
    (
        "log-out-of-order",
        RuleMutation(set_log_field(3, "pass", 0), "forecast-log.jsonl:3"),
    ),
    (
        "forecast-outcomes-invalid",
        RuleMutation(
            replace(
                "forecasts.toml",
                'kind = "binary"\n',
                'kind = "binary"\noutcomes = ["yes", "no"]\n',
            ),
            "forecasts.toml",
        ),
    ),
    (
        "base-rate-claim-unknown",
        RuleMutation(
            replace("view.toml", 'claims = ["c-e3"]', "claims = []"), "view.toml"
        ),
    ),
    (
        "quote-not-in-source",
        RuleMutation(
            replace(
                "claims/c-e2.toml", "quote = '''signed load of 205 GW'''", 'quote = ""'
            ),
            "claims/c-e2.toml",
        ),
    ),
    (
        "source-file-unreadable",
        RuleMutation(
            replace("view.toml", 'corpus_root = "../../corpus"\n', ""),
            "claims/c-e1.toml",
        ),
    ),
    (
        "claim-stale",
        RuleMutation(
            replace(
                "claims/c-e3.toml",
                "changed_pass = 1\nderived_pass = 1",
                "changed_pass = 2\nderived_pass = 2",
            ),
            "claims/c-k1.toml",
        ),
    ),
    (
        "pass-kind-mismatch",
        RuleMutation(write_build_kind_in_pass_two, "passes.jsonl:2"),
    ),
    (
        "duplicate-id",
        RuleMutation(
            replace(
                "questions.toml", 'id = "q-supply-pipeline"', 'id = "q-prices-hold"'
            ),
            "questions.toml",
        ),
    ),
    (
        "field-missing",
        RuleMutation(
            replace("view.toml", 'commit_by = "2027-06-30"\n', ""), "view.toml"
        ),
    ),
    (
        "field-type",
        RuleMutation(set_pass_field("pass", "1"), "passes.jsonl:1"),
    ),
    (
        "jsonl-invalid",
        RuleMutation(
            lambda p: append_to_file(p, "passes.jsonl", "[]\n"), "passes.jsonl:2"
        ),
    ),
    (
        "jsonl-invalid",
        RuleMutation(write_non_utf8_passes, "passes.jsonl"),
    ),
    (
        "file-missing",
        RuleMutation(lambda p: shutil.rmtree(p / "claims"), "claims"),
    ),
    (
        "history-rewritten",
        RuleMutation(set_pass_field("summary", "Rewritten."), "passes.jsonl:1"),
    ),
    (
        "history-rewritten",
        RuleMutation(drop_forecast_log_line(3), "forecast-log.jsonl:3"),
    ),
    (
        "reading-log-line-invalid",
        RuleMutation(
            write_reading_log(reading_log_line(claims=-1)), "reading-log.jsonl:1"
        ),
    ),
    (
        "pass-in-future",
        RuleMutation(
            write_reading_log(reading_log_line(**{"pass": 2})), "reading-log.jsonl:1"
        ),
    ),
    (
        "dependency-unknown",
        RuleMutation(counter_raised_by('["c-missing"]'), "claims/c-k1.toml"),
    ),
    (
        "dependency-cycle",
        RuleMutation(counter_raised_by('["c-k1"]'), "claims/c-k1.toml"),
    ),
]


class ViewPackageTestCase(unittest.TestCase):
    """Gives each test a fresh valid package and a pristine baseline copy."""

    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.parent = Path(self.tempdir.name)
        self.baseline = write_valid_view_package(self.parent, "baseline")
        self.package = write_valid_view_package(self.parent, "base")

    def lint(self, with_baseline: bool = True) -> list[tuple[str, str]]:
        """Return (rule, file) for every error in the package."""
        findings = view_lint.lint_view_package_dir(
            self.package, self.baseline if with_baseline else None
        )
        return [(f.rule, f.file) for f in findings]


class ValidPackageTests(ViewPackageTestCase):
    def test_valid_package_has_zero_errors(self) -> None:
        self.assertEqual(self.lint(with_baseline=False), [])
        self.assertEqual(self.lint(with_baseline=True), [])

    def test_cli_exit_code_and_json_report(self) -> None:
        with redirect_stdout(io.StringIO()) as output:
            valid_exit = view_lint.main([str(self.package), "--json"])
        self.assertEqual(valid_exit, 0)
        self.assertEqual(json.loads(output.getvalue())["error_count"], 0)

        replace_in_file(self.package, "view.toml", "schema = 1", "schema = 2")
        with redirect_stdout(io.StringIO()) as output:
            invalid_exit = view_lint.main([str(self.package), "--json"])
        report = json.loads(output.getvalue())
        self.assertEqual(invalid_exit, 1)
        self.assertEqual(
            report["errors"][0]["rule"], "schema-unsupported", report["errors"]
        )
        self.assertTrue(report["errors"][0]["message"])

    def test_checker_runs_from_a_copied_viewkit(self) -> None:
        copy = self.parent / "copied-viewkit"
        shutil.copytree(
            VIEWKIT_DIR,
            copy,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        result = subprocess.run(
            [sys.executable, str(copy / "view_lint.py"), str(self.package)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class AnalystForecastTests(ViewPackageTestCase):
    """Analyst estimates are binary, explicit and separate from old panels."""

    def write_analyst_entry(self, **fields: object) -> None:
        """Replace the fixture's binary entry with an explicit analyst estimate."""

        def change(record: dict[str, object]) -> None:
            record.update(
                {
                    "basis": "analyst",
                    "p": 0.62,
                    "reason": "c-e1 remains above the threshold, but new supply in "
                    "c-a1 could lower prices before resolution. The assumed pace "
                    "of that supply makes 0.62 a judgment, not a measured rate.",
                }
            )
            record.pop("runs", None)
            record.pop("seats", None)
            record.update(fields)

        edit_jsonl_line(self.package, "forecast-log.jsonl", 3, change)

    def test_binary_analyst_probability_needs_no_panel(self) -> None:
        for probability in (0.0, 0.62, 1.0):
            with self.subTest(probability=probability):
                self.write_analyst_entry(p=probability)
                self.assertEqual(self.lint(with_baseline=False), [])

    def test_analyst_is_forbidden_for_categorical_forecasts(self) -> None:
        def change(record: dict[str, object]) -> None:
            record.update({"basis": "analyst"})
            record.pop("runs")

        edit_jsonl_line(self.package, "forecast-log.jsonl", 2, change)
        self.assertIn(
            ("analyst-not-binary", "forecast-log.jsonl:2"),
            self.lint(with_baseline=False),
        )

    def test_analyst_rejects_panel_fields_even_when_empty(self) -> None:
        for key, value in (
            ("runs", []),
            ("runs", [0.62] * 5),
            ("seats", []),
            ("seats", ["invented-panel"]),
        ):
            with self.subTest(key=key, value=value):
                self.write_analyst_entry(**{key: value})
                self.assertIn(
                    ("analyst-panel-fields", "forecast-log.jsonl:3"),
                    self.lint(with_baseline=False),
                )

    def test_analyst_requires_a_reason(self) -> None:
        self.write_analyst_entry(reason="  ")
        self.assertIn(
            ("log-reason-empty", "forecast-log.jsonl:3"),
            self.lint(with_baseline=False),
        )

        def remove_reason(record: dict[str, object]) -> None:
            del record["reason"]

        edit_jsonl_line(self.package, "forecast-log.jsonl", 3, remove_reason)
        self.assertIn(
            ("field-missing", "forecast-log.jsonl:3"),
            self.lint(with_baseline=False),
        )

    def test_analyst_requires_a_finite_scalar_probability_in_range(self) -> None:
        for probability in (
            -0.01,
            1.01,
            float("nan"),
            float("inf"),
            True,
            "0.62",
            None,
            {},
            [],
        ):
            with self.subTest(probability=probability):
                self.write_analyst_entry(p=probability)
                self.assertIn(
                    ("probability-out-of-range", "forecast-log.jsonl:3"),
                    self.lint(with_baseline=False),
                )

        def remove_probability(record: dict[str, object]) -> None:
            del record["p"]

        edit_jsonl_line(self.package, "forecast-log.jsonl", 3, remove_probability)
        self.assertIn(
            ("field-missing", "forecast-log.jsonl:3"),
            self.lint(with_baseline=False),
        )

    def test_appending_analyst_keeps_legacy_logs_byte_for_byte(self) -> None:
        advance_to_pass_two(self.package)
        before = (self.baseline / "forecast-log.jsonl").read_bytes()
        append_to_file(
            self.package,
            "forecast-log.jsonl",
            json.dumps(
                {
                    "forecast": "f-binary",
                    "date": "2026-12-16",
                    "pass": 2,
                    "basis": "analyst",
                    "p": 0.62,
                    "reason": "c-e1 and the supply assumption c-a1 support a lower "
                    "estimate after allowing for supply arriving before resolution.",
                }
            )
            + "\n",
        )
        self.assertEqual(self.lint(), [])
        self.assertTrue(
            (self.package / "forecast-log.jsonl").read_bytes().startswith(before)
        )
        with redirect_stdout(io.StringIO()) as output:
            status = view_lint.main(
                [
                    str(self.package),
                    "--baseline",
                    str(self.baseline),
                    "--json",
                ]
            )
        self.assertEqual(status, 0, output.getvalue())

    def test_converting_historical_panel_to_analyst_is_a_rewrite(self) -> None:
        self.write_analyst_entry()
        self.assertIn(("history-rewritten", "forecast-log.jsonl:3"), self.lint())


class PlantedFaultTests(ViewPackageTestCase):
    def test_every_rule_has_a_planted_fault(self) -> None:
        self.assertEqual(set(RULE_MUTATIONS), set(view_lint.LINT_RULES))

    def test_each_planted_fault_reports_its_rule(self) -> None:
        for rule, mutation in RULE_MUTATIONS.items():
            with self.subTest(rule=rule):
                self.package = write_valid_view_package(self.parent, f"m-{rule}")
                self.baseline = write_valid_view_package(self.parent, f"b-{rule}")
                mutation.apply(self.package)
                if mutation.baseline is not None:
                    mutation.baseline(self.baseline)
                reported = self.lint()
                self.assertIn((rule, mutation.file), reported)

    def test_each_secondary_planted_fault_reports_its_rule(self) -> None:
        for index, (rule, mutation) in enumerate(SECONDARY_MUTATIONS):
            with self.subTest(rule=rule, file=mutation.file):
                self.package = write_valid_view_package(self.parent, f"s-{index}")
                mutation.apply(self.package)
                self.assertIn((rule, mutation.file), self.lint())


class RequiredFieldTests(ViewPackageTestCase):
    """The must-have column of the claim kind table and the fields every claim has."""

    CASES = (
        ("c-e1", 'evidence_type = "measured"\n', "evidence_type"),
        ("c-e1", "interested = false\n", "interested"),
        ("c-e1", 'location = "paragraph 2"\n', "source.location"),
        ("c-e1", 'published = "2026-12-02"\n', "clocks.published"),
        ("c-a1", 'signpost = "GPU rental index, dollars per hour"\n', "signpost"),
        (
            "c-a1",
            'signpost_source = "https://example.com/rental-index"\n',
            "signpost_source",
        ),
        ("c-a1", 'trigger = { op = "<", value = 2.80 }\n', "trigger"),
        ("c-a1", f'trigger_action = "{ACTION_AVOID_REFINANCING}"\n', "trigger_action"),
        ("c-a1", 'next_reading = "2027-01-15"\n', "next_reading"),
        ("c-a1", "fired_pass = 0\n", "fired_pass"),
        ("c-i1", 'kind = "inference"\n', "kind"),
        ("c-i1", 'status = "holds"\n', "status"),
        ("c-i1", "derived_pass = 1\n", "derived_pass"),
        ("c-i1", 'depends_on = ["c-e1", "c-e2"]\n', "depends_on"),
        ("c-k1", 'answered_by = ["c-e3"]\n', "defeater[0].answered_by"),
    )

    def test_missing_required_claim_field_is_reported(self) -> None:
        for claim_id, line, field in self.CASES:
            with self.subTest(claim=claim_id, field=field):
                self.package = write_valid_view_package(self.parent, f"f-{field}")
                replace_in_file(self.package, f"claims/{claim_id}.toml", line, "")
                findings = view_lint.lint_view_package_dir(self.package)
                messages = [
                    f.message
                    for f in findings
                    if f.rule == "field-missing" and f.file == f"claims/{claim_id}.toml"
                ]
                self.assertTrue(any(f"field {field};" in m for m in messages), messages)

    def test_evidence_source_and_clocks_tables_are_required(self) -> None:
        source_table = (
            '[source]\nid = "corpus:boom-history"\npath = "reports/boom-history.md"\n'
            "location = \"table 1\"\nquote = '''In 4 of 6 cases capacity exceeded "
            "demand within 5 years'''\nstake = \"none known\"\n"
        )
        clocks_table = (
            '[clocks]\nevent = "2025"\npublished = "2026-01-15"\n'
            'retrieved = "2026-12-09"\n'
        )
        for table, field in ((source_table, "source"), (clocks_table, "clocks")):
            with self.subTest(field=field):
                self.package = write_valid_view_package(self.parent, f"t-{field}")
                replace_in_file(self.package, "claims/c-e3.toml", table, "")
                messages = [
                    f.message
                    for f in view_lint.lint_view_package_dir(self.package)
                    if f.rule == "field-missing"
                ]
                self.assertTrue(any(f"field {field};" in m for m in messages))

    def test_only_evidence_may_have_a_source(self) -> None:
        source = (
            '\n[source]\nid = "x"\npath = "reports/boom-history.md"\n'
            'location = "1"\nquote = "Boom history."\nstake = "none known"\n'
        )
        for claim_id in ("c-i1", "c-a1", "c-k1"):
            with self.subTest(claim=claim_id):
                self.package = write_valid_view_package(self.parent, f"s-{claim_id}")
                append_to_file(self.package, f"claims/{claim_id}.toml", source)
                self.assertIn(
                    ("source-not-allowed", f"claims/{claim_id}.toml"), self.lint()
                )

    def test_inference_assumption_and_conclusion_need_a_defeater(self) -> None:
        for claim_id in ("c-i1", "c-a1", "c-k1"):
            with self.subTest(claim=claim_id):
                self.package = write_valid_view_package(self.parent, f"d-{claim_id}")
                path = self.package / "claims" / f"{claim_id}.toml"
                text = path.read_text(encoding="utf-8")
                path.write_text(text.split("[[defeater]]")[0], encoding="utf-8")
                self.assertIn(
                    ("defeater-missing", f"claims/{claim_id}.toml"), self.lint()
                )


class RuleBoundaryTests(ViewPackageTestCase):
    def test_quote_compares_whitespace_runs_only(self) -> None:
        # The fixture quote has a line break where the source has spaces; it passes.
        replace_in_file(
            self.package, "claims/c-e1.toml", "the rental index", "The rental index"
        )
        self.assertIn(("quote-not-in-source", "claims/c-e1.toml"), self.lint())

    def test_statement_numbers_ignore_thousands_separators(self) -> None:
        corpus_file = self.parent / "corpus" / "reports" / "boom-history.md"
        append_to_file(corpus_file.parent, corpus_file.name, "Across 1,000 projects.\n")
        replace_in_file(
            self.package,
            "claims/c-e3.toml",
            "within 5 years'''",
            "within 5 years of peak spending.\nAcross 1,000 projects'''",
        )
        replace_in_file(
            self.package,
            "claims/c-e3.toml",
            'within 5 years."',
            'within 5 years across 1000 projects."',
        )
        self.assertEqual(self.lint(with_baseline=False), [])
        # 100 is a substring of 1000 but not the same number.
        replace_in_file(
            self.package, "claims/c-e3.toml", "1000 projects", "100 projects"
        )
        self.assertIn(
            ("statement-number-not-in-quote", "claims/c-e3.toml"), self.lint()
        )

    def test_partial_event_clock_containing_publication_is_not_after_it(
        self,
    ) -> None:
        # event "2026-12" and "2026" contain the publication date 2026-12-02.
        for event in ("2026-12", "2026"):
            with self.subTest(event=event):
                self.package = write_valid_view_package(self.parent, f"e-{event}")
                replace_in_file(
                    self.package,
                    "claims/c-e1.toml",
                    'event = "2026-12-01"',
                    f'event = "{event}"',
                )
                self.assertEqual(self.lint(), [])

    def test_partial_event_clock_after_publication_is_a_forecast(self) -> None:
        # Published 2026-11-30: December 2026 and the year 2027 start after it.
        for event in ("2026-12", "2027"):
            with self.subTest(event=event):
                self.package = write_valid_view_package(self.parent, f"a-{event}")
                replace_in_file(
                    self.package,
                    "claims/c-e1.toml",
                    'event = "2026-12-01"\npublished = "2026-12-02"',
                    f'event = "{event}"\npublished = "2026-11-30"',
                )
                self.assertIn(
                    ("clocks-event-after-published", "claims/c-e1.toml"), self.lint()
                )

    def test_source_index_published_may_be_a_partial_date(self) -> None:
        # A source that shows only its month keeps that precision in the index.
        index = self.package / "sources" / "index.toml"
        text = index.read_text(encoding="utf-8")
        index.write_text(
            text.replace('published = "2026-12-01"', 'published = "2026-12"'),
            encoding="utf-8",
        )
        self.assertEqual(self.lint(with_baseline=False), [])

        index.write_text(
            text.replace('published = "2026-12-01"', 'published = "December"'),
            encoding="utf-8",
        )
        self.assertIn(("field-type", "sources/index.toml"), self.lint(False))

    def test_questions_with_equal_action_group_are_ordered_by_value(self) -> None:
        replace_in_file(
            self.package,
            "questions.toml",
            f'changes_action = "{ACTION_AVOID_REFINANCING}"',
            'changes_action = ""',
        )
        self.assertEqual(self.lint(), [])
        swap_questions(self.package)
        replace_in_file(
            self.package,
            "questions.toml",
            f'changes_action = "{ACTION_AVOID_REFINANCING}"',
            'changes_action = ""',
        )
        self.assertIn(("question-order", "questions.toml"), self.lint())

    def test_panel_pooling_clips_and_floors_runs(self) -> None:
        # Runs 0, 1, 1 (listed twice) clip to 0.01, 0.99, 0.99: mean log-odds
        # ln(99) / 3, p = 1 / (1 + 99 ** (-1/3)) = 0.822.
        def change(record: dict[str, object]) -> None:
            record.update({"runs": [0.0, 1.0, 1.0] * 2, "p": 0.822})

        edit_jsonl_line(self.package, "forecast-log.jsonl", 3, change)
        self.assertEqual(self.lint(with_baseline=False), [])

    def test_panel_needs_five_runs(self) -> None:
        def five_runs(record: dict[str, object]) -> None:
            record.update({"runs": [0.5, 0.8, 0.8, 0.5, 0.8]})

        # Runs 0.5, 0.8, 0.8, 0.5, 0.8: mean log-odds 3 ln(4) / 5, p = 0.697.
        edit_jsonl_line(self.package, "forecast-log.jsonl", 3, five_runs)
        set_log_field(3, "p", 0.697)(self.package)
        self.assertEqual(self.lint(with_baseline=False), [])


class OptionalRecordTests(ViewPackageTestCase):
    """models/, raised_by, reading-log.jsonl and seats, each used correctly."""

    def test_a_model_index_that_describes_every_script_lints_clean(self) -> None:
        write_models()(self.package)
        (self.package / "models" / "README.md").write_text("Notes.\n")
        (self.package / "models" / "report.md").write_text("Results.\n")
        self.assertEqual(self.lint(), [])

    def test_an_input_may_feed_only_one_of_a_scripts_outputs(self) -> None:
        # c-k1 does not depend on c-e1; c-i1 does.
        index = MODEL_INDEX.replace('outputs = ["c-i1"]', 'outputs = ["c-i1", "c-k1"]')
        write_models(index)(self.package)
        self.assertEqual(self.lint(), [])

    def test_without_an_index_each_script_is_reported_once(self) -> None:
        write_models(index=None, files=(MODEL_FILE, "other.py"))(self.package)
        self.assertEqual(
            self.lint(),
            [
                ("model-unindexed", "models/other.py"),
                ("model-unindexed", "models/rent.py"),
            ],
        )

    def test_a_broken_counter_claim_does_not_break_the_claim_it_doubts(self) -> None:
        # c-e2 then supports nothing; it only raises a doubt on c-k1.
        replace_in_file(
            self.package,
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1"]',
        )
        counter_raised_by('["c-e2"]')(self.package)
        replace_in_file(
            self.package, "claims/c-e2.toml", 'status = "holds"', 'status = "broken"'
        )
        self.assertEqual(self.lint(with_baseline=False), [])

    def test_a_counter_claim_does_not_ground_a_conclusion(self) -> None:
        contest_unconclusively(self.package)
        counter_raised_by('["c-e2"]')(self.package)
        self.assertIn(
            ("conclusion-unsupported", "claims/c-k1.toml"),
            self.lint(with_baseline=False),
        )

    def test_a_conclusion_that_only_raises_a_doubt_needs_its_own_forecast(
        self,
    ) -> None:
        # c-k2 copies c-k1; no forecast lists it, and c-k1 only names it as
        # the evidence for a doubt.
        text = (self.package / "claims" / "c-k1.toml").read_text(encoding="utf-8")
        (self.package / "claims" / "c-k2.toml").write_text(
            text.replace('id = "c-k1"', 'id = "c-k2"'), encoding="utf-8"
        )
        counter_raised_by('["c-k2"]')(self.package)
        self.assertIn(
            ("conclusion-unforecast", "claims/c-k2.toml"),
            self.lint(with_baseline=False),
        )

    def test_a_script_with_two_index_entries_is_reported(self) -> None:
        write_models(MODEL_INDEX + MODEL_INDEX)(self.package)
        self.assertIn(("model-unindexed", f"models/{MODEL_FILE}"), self.lint())

    def test_reading_log_lines_and_seats_lint_clean(self) -> None:
        write_reading_log(reading_log_line(), reading_log_line(claims=0))(self.package)
        set_log_field(3, "seats", ["opus", "opus", "gpt", "gpt", "kimi", "kimi"])(
            self.package
        )
        self.assertEqual(self.lint(with_baseline=False), [])

    def test_a_pass_appends_to_the_baselines_reading_log(self) -> None:
        write_reading_log(reading_log_line())(self.baseline)
        advance_to_pass_two(self.package)
        write_reading_log(
            reading_log_line(), reading_log_line(**{"pass": 2, "claims": 0})
        )(self.package)
        self.assertEqual(self.lint(), [])

    def test_a_rewritten_reading_log_line_is_reported(self) -> None:
        write_reading_log(reading_log_line())(self.baseline)
        write_reading_log(reading_log_line(claims=2))(self.package)
        self.assertIn(("history-rewritten", "reading-log.jsonl:1"), self.lint())


CORRECTION = "VIEW.md said vacancy was 3.1%; the survey it cited says 3.6%."


class PassCorrectionTests(ViewPackageTestCase):
    def log_pass_two(self, **fields: object) -> None:
        """Log maintain pass 2, which moves nothing, with extra line fields."""
        advance_to_pass_two(self.package)
        edit_jsonl_line(
            self.package, "passes.jsonl", 2, lambda record: record.update(fields)
        )

    def test_corrections_require_interrupt(self) -> None:
        self.log_pass_two(corrections=[CORRECTION])
        self.assertIn(("interrupt-mismatch", "passes.jsonl:2"), self.lint(False))

    def test_corrections_with_interrupt_lint_clean(self) -> None:
        self.log_pass_two(corrections=[CORRECTION], interrupt=True)
        self.assertEqual(self.lint(False), [])

    def test_an_empty_corrections_list_does_not_interrupt(self) -> None:
        self.log_pass_two(corrections=[])
        self.assertEqual(self.lint(False), [])

    def test_corrections_must_be_a_list_of_non_empty_strings(self) -> None:
        for slot, value in enumerate((CORRECTION, [""], [" "], [3])):
            with self.subTest(corrections=value):
                self.package = write_valid_view_package(self.parent, f"m-{slot}")
                self.log_pass_two(corrections=value, interrupt=True)
                self.assertIn(("field-type", "passes.jsonl:2"), self.lint(False))


if __name__ == "__main__":
    unittest.main()
