"""Tests for view_graph.py: dependents, two-layer staleness, assumptions, interrupt."""

from __future__ import annotations

import dataclasses
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from view_package_fixture import (
    advance_to_pass_two,
    append_jsonl,
    append_to_file,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

view_graph = load_viewkit_module("view_graph")
view_lint = load_viewkit_module("view_lint")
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

    def test_a_pass_that_interrupted_for_corrections_is_the_reference(self) -> None:
        def log_pass(number: int, glut: float, **fields: object) -> None:
            replace_in_file(
                self.package, "view.toml", f"pass = {number - 1}", f"pass = {number}"
            )
            append_jsonl(
                self.package,
                "forecast-log.jsonl",
                {
                    "forecast": "f-scenarios",
                    "date": "2026-12-16",
                    "pass": number,
                    "basis": "update",
                    "p": {
                        "glut": glut,
                        "split": round(0.706 - glut, 3),
                        "shortage": 0.294,
                    },
                    "reason": "Moved.",
                },
            )
            append_jsonl(
                self.package,
                "passes.jsonl",
                {
                    "pass": number,
                    "date": "2026-12-16",
                    "kind": "maintain",
                    "outcome": "updated",
                    "evidence_horizon": "2026-12-16",
                    "new_sources": [],
                    "changed_claims": [],
                    "fired_triggers": [],
                    "interrupt": False,
                    "summary": "Maintain pass.",
                    **fields,
                },
            )

        def decision() -> bool:
            package = view_package.load_view_package(self.package)
            return view_graph.compute_interrupt(package).expected

        log_pass(2, 0.323)  # 0.05 from pass 1
        self.assertFalse(decision())
        log_pass(3, 0.323, interrupt=True, corrections=["A wrong statement."])
        self.assertTrue(decision())
        # 0.10 from pass 1 but 0.05 from pass 3, which showed the owner 0.323.
        log_pass(4, 0.373)
        self.assertFalse(decision())


def run_graph_cli_with_stderr(*args: str) -> tuple[int, str, str]:
    """Run view_graph.main and return (exit code, stdout, stderr)."""
    with (
        redirect_stdout(io.StringIO()) as output,
        redirect_stderr(io.StringIO()) as errors,
    ):
        code = view_graph.main(list(args))
    return code, output.getvalue(), errors.getvalue()


def start_pass_two(package: Path) -> None:
    """Step 0 of a maintain pass: view.toml pass = 2, no pass line yet."""
    replace_in_file(package, "view.toml", "pass = 1", "pass = 2")


def fire_c_a1_in_pass_two(package: Path) -> None:
    """Record a reading of 2.50, below c-a1's trigger of 2.80, in pass 2."""
    replace_in_file(package, "claims/c-a1.toml", "value = 3.57", "value = 2.50")
    replace_in_file(package, "claims/c-a1.toml", "fired_pass = 0", "fired_pass = 2")
    replace_in_file(
        package, "claims/c-a1.toml", 'status = "holds"', 'status = "broken"'
    )


class PendingPassInterruptTests(GraphTestCase):
    def test_pending_pass_answers_for_itself_not_the_last_line(self) -> None:
        # Before the pass-2 line exists, the last line is pass 1, which always
        # interrupts. Pass 2 moved nothing, so its answer is false.
        start_pass_two(self.package)
        code, output = run_graph_cli("interrupt", str(self.package))
        self.assertEqual(code, 0)
        self.assertEqual(
            output.splitlines()[:2],
            ["interrupt: false", "  for pass 2 (pending, not yet in passes.jsonl)"],
        )
        self.assertIn("corrections are not counted until close --correction", output)

    def test_pending_pass_reads_fired_triggers_from_the_claims(self) -> None:
        start_pass_two(self.package)
        fire_c_a1_in_pass_two(self.package)
        package = view_package.load_view_package(self.package)
        decision = view_graph.compute_interrupt(package)
        self.assertEqual(
            (decision.pass_number, decision.pending, decision.expected),
            (2, True, True),
        )
        self.assertEqual(decision.reasons, ("triggers fired: c-a1",))


class BriefAndDigestTests(GraphTestCase):
    LOGGED_PANEL_PROBABILITIES = ("0.716", "0.273", "0.433", "0.294", "0.8")

    def test_brief_holds_question_rule_and_every_reached_claim(self) -> None:
        code, output, errors = run_graph_cli_with_stderr(
            "brief", str(self.package), "f-scenarios", "--today", "2026-12-16"
        )
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith("Today is 2026-12-16."))
        self.assertIn("Resolution rule: glut: the index is below 1.50", output)
        self.assertIn("Prior from the reference class: glut 0.45", output)
        headings = [line for line in output.splitlines() if line.startswith("### ")]
        # f-scenarios -> c-k1 -> c-i1, c-a1 (depends_on) and c-e3 (answered_by).
        self.assertEqual(
            [h.split()[1] for h in headings],
            ["c-k1", "c-a1", "c-i1", "c-e1", "c-e2", "c-e3"],
        )
        self.assertIn("source has a stake: yes", output)
        self.assertIn("- Defeater (stake, open): The fund gains", output)
        self.assertIn("Answer: Past booms show the same pattern.", output)
        self.assertRegex(errors, r"brief f-scenarios: 6 claims, \d+ bytes, 0 warnings")

    def test_brief_leaves_out_evidence_text_a_forecaster_cannot_use(self) -> None:
        # c-e1's source has no stake and its defeater is answered; c-e2's
        # source has a stake.
        append_to_file(
            self.package,
            "claims/c-e1.toml",
            '\n[[defeater]]\nkind = "date"\ntext = "One print is old news."\n'
            'status = "answered"\nanswer = "The survey is weekly."\n'
            'answered_by = ["c-e3"]\nchanged_pass = 1\n',
        )
        _, output = run_graph_cli("brief", str(self.package), "f-scenarios")
        self.assertNotIn("Quote:", output)
        self.assertNotIn("Source stake: none known", output)
        self.assertIn("Source stake: The fund owns datacenter assets.", output)
        self.assertIn("- Defeater (date, answered): One print is old news.\n", output)
        self.assertNotIn("The survey is weekly.", output)

    def test_brief_contains_no_logged_panel_probability(self) -> None:
        for forecast_id in ("f-scenarios", "f-binary"):
            with self.subTest(forecast=forecast_id):
                package = view_package.load_view_package(self.package)
                brief = view_graph.build_forecaster_brief(
                    package, forecast_id, "2026-12-16"
                )
                for probability in self.LOGGED_PANEL_PROBABILITIES:
                    self.assertNotIn(probability, brief.text)

    def test_binary_brief_asks_for_the_forecasters_own_base_rate(self) -> None:
        _, output = run_graph_cli("brief", str(self.package), "f-binary")
        self.assertIn("No base rate was counted for this question.", output)
        self.assertNotIn("Prior from the reference class", output)

    def test_brief_warns_about_a_claim_that_states_the_panel_answer(self) -> None:
        replace_in_file(
            self.package,
            "claims/c-k1.toml",
            'text = "The pattern may not hold for this boom."',
            'text = "The pattern may not hold. The panel gave split 0.433."',
        )
        code, _, errors = run_graph_cli_with_stderr(
            "brief", str(self.package), "f-scenarios"
        )
        self.assertEqual(code, 0)
        self.assertIn("warning: c-k1 defeater[0] may state", errors)
        self.assertIn("1 warnings", errors)

    def test_leak_warning_needs_a_decimal_and_a_forecast_word(self) -> None:
        package = view_package.load_view_package(self.package)
        claim = package.claims["c-i1"]
        for statement, flagged in (
            ("The forecast panel put glut at 0.27.", True),
            ("Split was 0.58 and shortage 0.24 in pass 2.", True),
            ("The forecast says rents hold.", False),
            ("The claim was narrowed in pass 2.", False),
            ("Rents fell to 0.27 of their peak.", False),
            ("The index was 3.58 in the forecast window.", False),
        ):
            with self.subTest(statement=statement):
                changed = dataclasses.replace(claim, statement=statement)
                leaks = view_graph.find_forecast_leaks([changed])
                self.assertEqual(bool(leaks), flagged)

    def test_unknown_forecast_exits_2(self) -> None:
        code, _ = run_graph_cli("brief", str(self.package), "f-missing")
        self.assertEqual(code, 2)

    def test_digest_lists_every_claim_with_signposts_and_no_probabilities(
        self,
    ) -> None:
        code, output, errors = run_graph_cli_with_stderr("digest", str(self.package))
        self.assertEqual(code, 0)
        for claim_id in ("c-e1", "c-e2", "c-e3", "c-i1", "c-a1", "c-k1"):
            self.assertIn(f"- {claim_id}: ", output)
        self.assertIn(
            "Signpost: GPU rental index, dollars per hour; trigger: < 2.8; "
            "latest reading: 3.57 (from c-e1)",
            output,
        )
        self.assertIn("Open defeater (denominator): Signed load is not built", output)
        for probability in self.LOGGED_PANEL_PROBABILITIES:
            self.assertNotIn(probability, output)
        self.assertIn("digest: 6 claims", errors)


COUNTER_RAISED_BY_C_E2 = """
[[defeater]]
kind = "counter"
text = "The fund's signed-load figure cuts the other way."
status = "open"
raised_by = ["c-e2"]
changed_pass = 1
"""


class RaisedByTests(GraphTestCase):
    def setUp(self) -> None:
        super().setUp()
        # c-e2 stops supporting c-i1 and becomes the evidence for a doubt on c-k1.
        replace_in_file(
            self.package,
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1"]',
        )
        append_to_file(self.package, "claims/c-k1.toml", COUNTER_RAISED_BY_C_E2)

    def test_a_counter_claim_is_reached_and_used(self) -> None:
        self.assertEqual(run_graph_cli("unused", str(self.package)), (0, ""))
        _, brief = run_graph_cli("brief", str(self.package), "f-scenarios")
        self.assertIn("### c-e2 (evidence;", brief)
        _, dependents = run_graph_cli("dependents", str(self.package), "c-e2")
        self.assertEqual(
            dependents.splitlines(), ["claim c-k1", "forecast f-scenarios"]
        )

    def test_a_changed_counter_claim_makes_its_claim_stale(self) -> None:
        advance_to_pass_two(self.package, changed_claims=["c-e2"])
        set_claim_passes(self.package, "c-e2", changed=2, derived=2)
        self.assertEqual(self.stale_pairs(), {("claim", "c-k1", "c-e2")})


MODEL_INDEX = """[[model]]
file = "rent.py"
inputs = ["c-e1"]
premises = ["Rents stay at the index level for a year.", "No new supply arrives."]
outputs = ["c-i1"]
"""


class ModelTests(GraphTestCase):
    def write_models(self, index: str) -> None:
        models = self.package / "models"
        models.mkdir()
        (models / "rent.py").write_text("print(3.57)\n", encoding="utf-8")
        (models / "index.toml").write_text(index, encoding="utf-8")

    def test_brief_and_digest_name_the_script_and_its_premises(self) -> None:
        self.write_models(MODEL_INDEX)
        computed = (
            "Computed by models/rent.py under these premises set by judgment: "
            "Rents stay at the index level for a year. No new supply arrives."
        )
        _, brief = run_graph_cli("brief", str(self.package), "f-scenarios")
        self.assertIn(f"Rests on: c-e1, c-e2\n{computed}\n", brief)
        _, digest = run_graph_cli("digest", str(self.package))
        self.assertIn(f"rental prices.\n  {computed}\n", digest)

    def test_a_model_without_premises_names_only_the_script(self) -> None:
        self.write_models(MODEL_INDEX.replace("premises = [", "premises = []\n#"))
        _, brief = run_graph_cli("brief", str(self.package), "f-scenarios")
        self.assertIn("Rests on: c-e1, c-e2\nComputed by models/rent.py.\n", brief)

    def test_a_model_output_goes_stale_when_an_input_changes(self) -> None:
        self.write_models(MODEL_INDEX)
        self.assertEqual(view_lint.lint_view_package_dir(self.package), [])
        advance_to_pass_two(self.package, changed_claims=["c-e1"])
        set_claim_passes(self.package, "c-e1", changed=2, derived=2)
        self.assertIn(("claim", "c-i1", "c-e1"), self.stale_pairs())


def add_evidence_claim(package: Path, claim_id: str, statement: str) -> None:
    """Add an evidence claim: c-e1's source and quote with a new id and statement."""
    (package / "claims" / f"{claim_id}.toml").write_text(
        (package / "claims" / "c-e1.toml")
        .read_text(encoding="utf-8")
        .replace('id = "c-e1"', f'id = "{claim_id}"')
        .replace(
            'statement = "The GPU rental index stood at 3.57 dollars per hour."',
            f'statement = "{statement}"',
        ),
        encoding="utf-8",
    )


class RecheckTests(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.parent = Path(tempdir.name)
        self.baseline = write_valid_view_package(self.parent, "baseline")
        self.package = write_valid_view_package(self.parent, "base")
        start_pass_two(self.package)

    def recheck(self) -> tuple[int, str, str]:
        return run_graph_cli_with_stderr(
            "recheck", str(self.package), "--baseline", str(self.baseline)
        )

    def test_lists_new_or_reworded_evidence_that_the_view_rests_on(self) -> None:
        # c-e4 is new and c-i1 rests on it; c-e5 is new and nothing reaches it;
        # c-e1 is reworded; c-e2 and c-e3 are unchanged.
        add_evidence_claim(self.package, "c-e4", "The index printed 3.57.")
        add_evidence_claim(self.package, "c-e5", "The index printed 3.57 again.")
        replace_in_file(
            self.package,
            "claims/c-i1.toml",
            'depends_on = ["c-e1", "c-e2"]',
            'depends_on = ["c-e1", "c-e2", "c-e4"]',
        )
        replace_in_file(self.package, "claims/c-e1.toml", "per hour.", "per hour now.")
        code, output, errors = self.recheck()
        self.assertEqual(code, 0)
        headings = [line for line in output.splitlines() if line.startswith("## ")]
        self.assertEqual(headings, ["## c-e1", "## c-e4"])
        self.assertIn(
            "## c-e4\n\nStatement: The index printed 3.57.\n"
            "Source: reports/rental-survey.md, paragraph 2\n"
            "Quote: the rental index printed 3.57 dollars per GPU-hour\n",
            output,
        )
        self.assertIn("recheck: 2 claims", errors)

    def test_a_changed_quote_alone_is_listed(self) -> None:
        replace_in_file(
            self.package,
            "claims/c-e2.toml",
            "quote = '''signed load of 205 GW'''",
            "quote = '''count signed load of 205 GW'''",
        )
        _, output, errors = self.recheck()
        self.assertIn("## c-e2\n", output)
        self.assertIn("recheck: 1 claims", errors)

    def test_an_unchanged_package_lists_nothing(self) -> None:
        _, output, errors = self.recheck()
        self.assertNotIn("## ", output)
        self.assertIn("recheck: 0 claims", errors)


class CloseTests(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.parent = Path(tempdir.name)
        self.baseline = write_valid_view_package(self.parent, "baseline")
        self.package = write_valid_view_package(self.parent, "base")

    def close(self) -> tuple[int, str, str]:
        return run_graph_cli_with_stderr(
            "close", str(self.package), "--baseline", str(self.baseline)
        )

    def test_close_computes_the_pending_pass_fields(self) -> None:
        start_pass_two(self.package)
        fire_c_a1_in_pass_two(self.package)
        replace_in_file(
            self.package,
            "claims/c-a1.toml",
            "changed_pass = 1\nderived_pass = 1",
            "changed_pass = 2\nderived_pass = 2",
        )
        code, output, errors = self.close()
        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads(output),
            {
                "pass": 2,
                "new_sources": [],
                "changed_claims": ["c-a1"],
                "fired_triggers": ["c-a1"],
                "interrupt": True,
            },
        )
        self.assertIn("interrupt because triggers fired: c-a1", errors)

    def test_close_counts_a_new_source_and_a_new_claim(self) -> None:
        start_pass_two(self.package)
        (self.package / "claims" / "c-e4.toml").write_text(
            (self.package / "claims" / "c-e1.toml")
            .read_text(encoding="utf-8")
            .replace('id = "c-e1"', 'id = "c-e4"')
            .replace('id = "corpus:rental-survey"', 'id = "corpus:new-survey"'),
            encoding="utf-8",
        )
        code, output, _ = self.close()
        self.assertEqual(code, 0)
        fields = json.loads(output)
        self.assertEqual(fields["new_sources"], ["corpus:new-survey"])
        self.assertEqual(fields["changed_claims"], ["c-e4"])

    def test_close_correction_interrupts_and_its_line_lints_clean(self) -> None:
        start_pass_two(self.package)
        correction = "VIEW.md said vacancy was 3.1%; the survey it cited says 3.6%."
        code, output, errors = run_graph_cli_with_stderr(
            "close",
            str(self.package),
            "--baseline",
            str(self.baseline),
            "--correction",
            correction,
        )
        self.assertEqual(code, 0)
        fields = json.loads(output)
        self.assertEqual(
            (fields["interrupt"], fields["corrections"]), (True, [correction])
        )
        self.assertIn(
            "interrupt because it corrects 1 statement(s) the owner was told", errors
        )
        append_jsonl(
            self.package,
            "passes.jsonl",
            {
                **fields,
                "date": "2026-12-16",
                "kind": "maintain",
                "outcome": "unchanged",
                "evidence_horizon": "2026-12-16",
                "summary": "Corrected an earlier statement.",
            },
        )
        findings = view_lint.lint_view_package_dir(self.package, self.baseline)
        self.assertEqual([(f.rule, f.file, f.message) for f in findings], [])

    def test_close_refuses_a_blank_correction(self) -> None:
        start_pass_two(self.package)
        for blank in ("", "   "):
            with self.subTest(correction=blank):
                code, output, errors = run_graph_cli_with_stderr(
                    "close",
                    str(self.package),
                    "--baseline",
                    str(self.baseline),
                    "--correction",
                    "A real correction.",
                    "--correction",
                    blank,
                )
                self.assertEqual((code, output), (2, ""))
                self.assertIn("--correction is empty", errors)

    def test_close_refuses_when_no_pass_is_pending(self) -> None:
        code, output, errors = self.close()
        self.assertEqual((code, output), (2, ""))
        self.assertIn("No pending pass", errors)

    def test_close_counts_a_source_first_read_in_this_pass(self) -> None:
        # Only corpus:unread-note is new: corpus:old-note has a pass-1 line,
        # and a baseline claim cites corpus:rental-survey.
        start_pass_two(self.package)
        (self.package / "reading-log.jsonl").write_text("", encoding="utf-8")
        lines = [
            (1, "corpus:old-note"),
            (2, "corpus:old-note"),
            (2, "corpus:rental-survey"),
            (2, "corpus:unread-note"),
        ]
        for number, source in lines:
            append_jsonl(
                self.package,
                "reading-log.jsonl",
                {
                    "pass": number,
                    "source": source,
                    "reader": "r1",
                    "scope": "whole",
                    "claims": 0,
                },
            )
        code, output, _ = self.close()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["new_sources"], ["corpus:unread-note"])


if __name__ == "__main__":
    unittest.main()
