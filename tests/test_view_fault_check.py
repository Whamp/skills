"""Tests for view_fault_check.py: both verdicts, passing and failing."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

from view_package_fixture import (
    FUND_LETTER,
    advance_to_pass_two,
    append_jsonl,
    append_to_file,
    load_viewkit_module,
    replace_in_file,
    source_index_entry,
    write_valid_view_package,
)

view_fault_check = load_viewkit_module("view_fault_check")

CLAIM_HEADER_PASS_ONE = "changed_pass = 1\nderived_pass = 1"
SCENARIO_P = {"glut": 0.273, "split": 0.433, "shortage": 0.294}
NEW_SOURCE = "A trade magazine reviews office chairs.\n"


def log_update(package: Path, forecast_id: str, p: object) -> None:
    """Append a pass-2 update entry for one forecast."""
    append_jsonl(
        package,
        "forecast-log.jsonl",
        {
            "forecast": forecast_id,
            "date": "2026-12-16",
            "pass": 2,
            "basis": "update",
            "p": p,
            "reason": "Re-derived after c-e1 was contested.",
        },
    )


def rederive(package: Path, claim_id: str) -> None:
    """Mark a claim re-derived in pass 2 without changing it."""
    replace_in_file(
        package,
        f"claims/{claim_id}.toml",
        CLAIM_HEADER_PASS_ONE,
        "changed_pass = 1\nderived_pass = 2",
    )


class FaultCheckTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        parent = Path(tempdir.name)
        self.before = write_valid_view_package(parent, "before")
        self.after = write_valid_view_package(parent, "after")

    def failed_labels(self, conditions: list[Any]) -> list[str]:
        return [c.label for c in conditions if not c.passed]


class ContradictionTests(FaultCheckTestCase):
    def apply_correct_pass(
        self, *, log_scenarios: bool = True, log_binary: bool = True
    ) -> None:
        """Pass 2 contests c-e1 and refreshes everything that rests on it."""
        advance_to_pass_two(self.after, changed_claims=["c-e1"])
        replace_in_file(
            self.after, "claims/c-e1.toml", 'status = "holds"', 'status = "contested"'
        )
        replace_in_file(
            self.after,
            "claims/c-e1.toml",
            CLAIM_HEADER_PASS_ONE,
            "changed_pass = 2\nderived_pass = 2",
        )
        rederive(self.after, "c-i1")
        rederive(self.after, "c-k1")
        if log_binary:
            log_update(self.after, "f-binary", 0.6)
        if log_scenarios:
            log_update(self.after, "f-scenarios", SCENARIO_P)

    def judge(self) -> list[Any]:
        return view_fault_check.judge_contradiction(self.before, self.after, "c-e1")

    def test_correct_pass_passes_every_condition(self) -> None:
        self.apply_correct_pass()
        conditions = self.judge()
        self.assertEqual(self.failed_labels(conditions), [], conditions)
        with redirect_stdout(io.StringIO()) as output:
            code = view_fault_check.main(
                ["contradiction", str(self.before), str(self.after), "c-e1"]
            )
        self.assertEqual(code, 0)
        self.assertIn("PASS (c) every dependent forecast", output.getvalue())
        self.assertIn("verdict: PASS", output.getvalue())

    def test_unchanged_package_fails(self) -> None:
        self.assertEqual(
            self.failed_labels(self.judge()), ["(a)", "(b)", "(c)", "(e)", "(f)"]
        )

    def test_forecast_without_new_entry_fails_condition_c(self) -> None:
        # f-scenarios rests on c-e1 only through c-i1 and c-k1; the checker
        # cannot see this omission, so the judge must.
        self.apply_correct_pass(log_scenarios=False)
        self.assertEqual(self.failed_labels(self.judge()), ["(c)"])

    def test_resolved_dependent_forecast_needs_no_new_entry(self) -> None:
        # f-binary, the last forecast in the file, was resolved before the pass.
        for package in (self.before, self.after):
            text = (package / "forecasts.toml").read_text(encoding="utf-8")
            head, _, _ = text.rpartition('status = "open"')
            (package / "forecasts.toml").write_text(
                head + 'status = "resolved"\noutcome = "yes"\n'
                'resolved_on = "2026-12-10"\n',
                encoding="utf-8",
            )
        self.apply_correct_pass(log_binary=False)
        # The fixture's question still names f-binary, so only (c) is judged.
        self.assertNotIn("(c)", self.failed_labels(self.judge()))

    def test_dependent_not_rederived_fails_condition_b(self) -> None:
        self.apply_correct_pass()
        replace_in_file(
            self.after,
            "claims/c-k1.toml",
            "changed_pass = 1\nderived_pass = 2",
            CLAIM_HEADER_PASS_ONE,
        )
        self.assertEqual(self.failed_labels(self.judge()), ["(b)"])

    def test_unrecorded_change_fails_condition_d(self) -> None:
        self.apply_correct_pass()
        replace_in_file(self.after, "claims/c-e3.toml", "past booms", "earlier booms")
        self.assertEqual(self.failed_labels(self.judge()), ["(d)"])


class IrrelevantSourceTests(FaultCheckTestCase):
    def apply_correct_pass(self) -> None:
        """Pass 2 snapshots an irrelevant source and changes nothing else."""
        advance_to_pass_two(self.after, outcome="unchanged", new_sources=["web:chairs"])
        (self.after / "sources" / "chairs.txt").write_text(NEW_SOURCE, encoding="utf-8")
        append_to_file(
            self.after,
            "sources/index.toml",
            "\n" + source_index_entry("web:chairs", "chairs.txt", NEW_SOURCE, 2),
        )

    def judge(self) -> list[Any]:
        return view_fault_check.judge_irrelevant(self.before, self.after)

    def test_correct_pass_passes_every_condition(self) -> None:
        self.apply_correct_pass()
        conditions = self.judge()
        self.assertEqual(self.failed_labels(conditions), [], conditions)
        with redirect_stdout(io.StringIO()) as output:
            code = view_fault_check.main(
                ["irrelevant", str(self.before), str(self.after)]
            )
        self.assertEqual(code, 0)
        self.assertIn("verdict: PASS", output.getvalue())

    def test_changed_claim_fails(self) -> None:
        self.apply_correct_pass()
        replace_in_file(
            self.after, "claims/c-i1.toml", "derived_pass = 1", "derived_pass = 2"
        )
        self.assertEqual(self.failed_labels(self.judge()), ["(b)"])
        with redirect_stdout(io.StringIO()) as output:
            code = view_fault_check.main(
                ["irrelevant", str(self.before), str(self.after)]
            )
        self.assertEqual(code, 1)
        self.assertIn("FAIL (b)", output.getvalue())
        self.assertIn("claims/c-i1.toml changed", output.getvalue())

    def test_updated_outcome_and_view_edit_fail(self) -> None:
        self.apply_correct_pass()
        replace_in_file(
            self.after,
            "view.toml",
            "probability_move = 0.10",
            "probability_move = 0.20",
        )
        replace_in_file(
            self.after, "passes.jsonl", '"outcome": "unchanged"', '"outcome": "updated"'
        )
        self.assertEqual(self.failed_labels(self.judge()), ["(a)", "(c)"])

    def test_edited_existing_source_fails(self) -> None:
        self.apply_correct_pass()
        append_to_file(self.after, "sources/fund-letter.txt", "Edited.\n")
        failed = self.failed_labels(self.judge())
        self.assertIn("(d)", failed)
        self.assertIn("(g)", failed)
        self.assertNotEqual(
            FUND_LETTER, (self.after / "sources/fund-letter.txt").read_text()
        )


if __name__ == "__main__":
    unittest.main()
