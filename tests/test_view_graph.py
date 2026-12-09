"""Tests for view_graph.py: dependents, two-layer staleness, assumptions, interrupt."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from view_package_fixture import (
    advance_to_pass_two,
    append_jsonl,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

view_graph = load_viewkit_module("view_graph")
view_package = load_viewkit_module("view_package")

CLAIM_HEADER_PASS_ONE = "changed_pass = 1\nderived_pass = 1"


def run_graph_cli(*args: str) -> tuple[int, str]:
    """Run view_graph.main and return (exit code, stdout)."""
    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()):
        code = view_graph.main(list(args))
    return code, output.getvalue()


def set_claim_passes(package: Path, claim_id: str, changed: int, derived: int) -> None:
    """Set a claim's changed_pass and derived_pass (both start at 1)."""
    replace_in_file(
        package,
        f"claims/{claim_id}.toml",
        CLAIM_HEADER_PASS_ONE,
        f"changed_pass = {changed}\nderived_pass = {derived}",
    )


class GraphTestCase(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.package = write_valid_view_package(Path(tempdir.name))

    def stale_pairs(self) -> set[tuple[str, str, str]]:
        """Return (kind, item, dependency) for every stale item."""
        package = view_package.load_view_package(self.package)
        return {
            (item.kind, item.item_id, item.dependency_id)
            for item in view_graph.find_stale_items(package)
        }


class DependentsTests(GraphTestCase):
    def test_dependents_follow_depends_on_transitively(self) -> None:
        code, output = run_graph_cli("dependents", str(self.package), "c-e1")
        self.assertEqual(code, 0)
        self.assertEqual(
            output.splitlines(),
            ["claim c-i1", "claim c-k1", "forecast f-binary", "forecast f-scenarios"],
        )

    def test_dependents_follow_answered_by(self) -> None:
        package = view_package.load_view_package(self.package)
        dependents = view_graph.find_claim_dependents(package, "c-e3")
        self.assertEqual(dependents.claim_ids, ("c-k1",))
        self.assertEqual(dependents.forecast_ids, ("f-scenarios",))

    def test_unknown_claim_exits_2(self) -> None:
        code, _ = run_graph_cli("dependents", str(self.package), "c-missing")
        self.assertEqual(code, 2)


class StalenessTests(GraphTestCase):
    def test_valid_package_has_nothing_stale(self) -> None:
        self.assertEqual(run_graph_cli("stale", str(self.package)), (0, ""))

    def test_staleness_spreads_one_layer_per_rederivation(self) -> None:
        advance_to_pass_two(self.package, changed_claims=["c-e1"])
        # Pass 2 changes evidence c-e1: its direct dependents go stale.
        set_claim_passes(self.package, "c-e1", changed=2, derived=2)
        self.assertEqual(
            self.stale_pairs(),
            {("claim", "c-i1", "c-e1"), ("forecast", "f-binary", "c-e1")},
        )
        # Re-deriving c-i1 changes it: the next layer (c-k1) goes stale.
        set_claim_passes(self.package, "c-i1", changed=2, derived=2)
        self.assertEqual(
            self.stale_pairs(),
            {("claim", "c-k1", "c-i1"), ("forecast", "f-binary", "c-e1")},
        )
        # Re-deriving c-k1 changes it too: the scenario forecast goes stale.
        set_claim_passes(self.package, "c-k1", changed=2, derived=2)
        self.assertEqual(
            self.stale_pairs(),
            {("forecast", "f-binary", "c-e1"), ("forecast", "f-scenarios", "c-k1")},
        )
        code, output = run_graph_cli("stale", str(self.package))
        self.assertEqual(code, 1)
        self.assertIn("forecast f-scenarios is stale: depends on c-k1", output)
        # Logging both forecasts in pass 2 clears the last stale items.
        for forecast_id, p in (
            ("f-binary", 0.6),
            ("f-scenarios", {"glut": 0.273, "split": 0.433, "shortage": 0.294}),
        ):
            append_jsonl(
                self.package,
                "forecast-log.jsonl",
                {
                    "forecast": forecast_id,
                    "date": "2026-12-16",
                    "pass": 2,
                    "basis": "update",
                    "p": p,
                    "reason": "Re-derived after c-e1 changed.",
                },
            )
        self.assertEqual(self.stale_pairs(), set())

    def test_resolved_forecast_is_never_stale(self) -> None:
        # f-binary resolved in pass 1; a later change to c-e1 cannot move it.
        advance_to_pass_two(self.package, changed_claims=["c-e1"])
        set_claim_passes(self.package, "c-e1", changed=2, derived=2)
        forecasts = self.package / "forecasts.toml"
        text = forecasts.read_text(encoding="utf-8")
        binary_at = text.index('id = "f-binary"')
        resolved = text[binary_at:].replace('status = "open"', 'status = "resolved"', 1)
        forecasts.write_text(text[:binary_at] + resolved, encoding="utf-8")
        self.assertEqual(self.stale_pairs(), {("claim", "c-i1", "c-e1")})


class UnusedEvidenceTests(GraphTestCase):
    def test_valid_package_uses_every_evidence_claim(self) -> None:
        code, output = run_graph_cli("unused", str(self.package))
        self.assertEqual((code, output), (0, ""))

    def test_evidence_that_nothing_rests_on_is_listed(self) -> None:
        # c-e2 supports only c-i1; cut that edge and nothing rests on it.
        replace_in_file(
            self.package,
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1"]',
        )
        code, output = run_graph_cli("unused", str(self.package))
        self.assertEqual((code, output.splitlines()), (0, ["c-e2"]))


class AssumptionAndInterruptTests(GraphTestCase):
    def test_assumptions_lists_vulnerable_mark_trigger_and_reading(self) -> None:
        code, output = run_graph_cli("assumptions", str(self.package))
        self.assertEqual(code, 0)
        self.assertIn("c-a1  vulnerable=yes  load-bearing=yes  trigger=< 2.8", output)
        self.assertIn("reading=3.57 (from c-e1)  met=no", output)

    def test_pass_one_interrupts(self) -> None:
        code, output = run_graph_cli("interrupt", str(self.package))
        self.assertEqual(code, 0)
        self.assertIn("interrupt: true", output)

    def test_replaced_scenario_forecast_interrupts(self) -> None:
        # Pass 2 redefines the scenarios: the current scenario forecast has no
        # pass-1 entry to compare with, so the owner must be told.
        advance_to_pass_two(self.package)
        log = self.package / "forecast-log.jsonl"
        text = log.read_text(encoding="utf-8")
        log.write_text(
            text.replace('"forecast": "f-scenarios"', '"forecast": "f-old"'),
            encoding="utf-8",
        )
        append_jsonl(
            self.package,
            "forecast-log.jsonl",
            {
                "forecast": "f-scenarios",
                "date": "2026-12-16",
                "pass": 2,
                "basis": "base-rate",
                "p": {"glut": 0.45, "split": 0.35, "shortage": 0.20},
                "reason": "Prior under the new rule.",
            },
        )
        package = view_package.load_view_package(self.package)
        decision = view_graph.compute_interrupt(package)
        self.assertTrue(decision.expected)
        self.assertIn("replaced after pass 1", decision.reasons[0])

    def test_scenario_move_of_probability_move_interrupts(self) -> None:
        advance_to_pass_two(self.package)

        def log_scenarios(glut: float, split: float) -> None:
            append_jsonl(
                self.package,
                "forecast-log.jsonl",
                {
                    "forecast": "f-scenarios",
                    "date": "2026-12-16",
                    "pass": 2,
                    "basis": "update",
                    "p": {"glut": glut, "split": split, "shortage": 0.294},
                    "reason": "Moved.",
                },
            )

        def decision() -> bool:
            package = view_package.load_view_package(self.package)
            return view_graph.compute_interrupt(package).expected

        log_scenarios(0.323, 0.383)  # glut moved 0.05 from 0.273: below 0.10
        self.assertFalse(decision())
        log_scenarios(0.373, 0.333)  # glut moved 0.10 from 0.273: interrupt
        self.assertTrue(decision())


if __name__ == "__main__":
    unittest.main()
