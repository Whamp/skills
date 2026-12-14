"""Tests for view_score.py against hand-computed Brier scores."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any

from view_package_fixture import (
    BINARY_PANEL_P,
    BINARY_PANEL_RUNS,
    SCENARIO_PANEL_P,
    SCENARIO_PANEL_RUNS,
    append_jsonl,
    append_to_file,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

view_lint = load_viewkit_module("view_lint")
view_score = load_viewkit_module("view_score")

BINARY_OPEN = 'depends_on = ["c-e1"]\nstatus = "open"\noutcome = ""\nresolved_on = ""'
SCENARIOS_OPEN = (
    'depends_on = ["c-k1"]\nstatus = "open"\noutcome = ""\nresolved_on = ""'
)


def resolve(
    package: Path, open_block: str, forecast_id: str, outcome: str, day: str
) -> None:
    """Mark one fixture forecast resolved with an outcome on a date."""
    replace_in_file(
        package,
        "forecasts.toml",
        open_block,
        open_block.split("\n")[0]
        + f'\nstatus = "resolved"\noutcome = "{outcome}"\nresolved_on = "{day}"',
    )
    del forecast_id


class ScoreTests(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        parent = Path(tempdir.name)
        # Package one: binary resolves yes, scenarios resolve split.
        self.first = write_valid_view_package(parent, "one")
        resolve(self.first, BINARY_OPEN, "f-binary", "yes", "2027-04-01")
        resolve(self.first, SCENARIOS_OPEN, "f-scenarios", "split", "2028-12-31")
        # An entry dated on resolved_on is not "before" it and must be ignored.
        append_jsonl(
            self.first,
            "forecast-log.jsonl",
            {
                "forecast": "f-binary",
                "date": "2027-04-01",
                "pass": 1,
                "basis": "update",
                "p": 0.1,
                "reason": "Too late to count.",
            },
        )
        # Package two: binary resolves no, scenarios stay open.
        self.second = write_valid_view_package(parent, "two")
        resolve(self.second, BINARY_OPEN, "f-binary", "no", "2027-04-01")

    def run_json(self) -> dict[str, Any]:
        with redirect_stdout(io.StringIO()) as output:
            code = view_score.main(
                ["score", str(self.first), str(self.second), "--json"]
            )
        self.assertEqual(code, 0)
        return json.loads(output.getvalue())

    def test_brier_scores_per_forecast_package_and_overall(self) -> None:
        report = self.run_json()
        first, second = report["packages"]
        scores = {f["forecast_id"]: f["brier"] for f in first["forecasts"]}
        # Binary yes with p 0.716: (0.716 - 1)^2 = 0.080656.
        self.assertAlmostEqual(scores["f-binary"], 0.080656)
        # Split with p (0.273, 0.433, 0.294): 0.273^2 + 0.567^2 + 0.294^2.
        self.assertAlmostEqual(scores["f-scenarios"], 0.482454)
        self.assertAlmostEqual(first["mean_brier"], (0.080656 + 0.482454) / 2)
        # Binary no with p 0.716: 0.716^2 = 0.512656.
        second_scores = {f["forecast_id"]: f for f in second["forecasts"]}
        self.assertAlmostEqual(second_scores["f-binary"]["brier"], 0.512656)
        self.assertIsNone(second_scores["f-scenarios"]["brier"])
        self.assertIn("open", second_scores["f-scenarios"]["note"])
        self.assertAlmostEqual(
            report["overall"]["mean_brier"], (0.080656 + 0.482454 + 0.512656) / 3
        )
        self.assertEqual(report["overall"]["scored"], 3)

    def test_analyst_entry_is_scored_with_the_same_brier_rule(self) -> None:
        append_jsonl(
            self.second,
            "forecast-log.jsonl",
            {
                "forecast": "f-binary",
                "date": "2027-03-01",
                "pass": 1,
                "basis": "analyst",
                "p": 0.62,
                "reason": "The supply assumption lowers the estimate before resolution.",
            },
        )
        second = self.run_json()["packages"][1]
        binary = next(f for f in second["forecasts"] if f["forecast_id"] == "f-binary")
        # A no outcome at p = 0.62 has Brier score 0.62 squared.
        self.assertAlmostEqual(binary["brier"], 0.3844)

    def test_calibration_bins_binary_forecasts(self) -> None:
        table = self.run_json()["calibration"]
        self.assertEqual(len(table), 10)
        counts = [row["count"] for row in table]
        self.assertEqual(counts, [0, 0, 0, 0, 0, 0, 0, 2, 0, 0])
        self.assertAlmostEqual(table[7]["mean_p"], 0.716)
        self.assertAlmostEqual(table[7]["observed"], 0.5)

    def test_text_report_lists_unscored_forecasts(self) -> None:
        with redirect_stdout(io.StringIO()) as output:
            view_score.main(["score", str(self.second)])
        self.assertIn(
            "f-scenarios  categorical  unscored (open; not resolved)", output.getvalue()
        )
        self.assertIn("mean brier: 0.5127 (1 scored)", output.getvalue())


def run_score_cli(*args: str) -> tuple[int, str, str]:
    """Run view_score.main and return (exit code, stdout, stderr)."""
    with (
        redirect_stdout(io.StringIO()) as output,
        redirect_stderr(io.StringIO()) as errors,
    ):
        code = view_score.main(list(args))
    return code, output.getvalue(), errors.getvalue()


class PoolTests(unittest.TestCase):
    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.parent = Path(tempdir.name)
        self.package = write_valid_view_package(self.parent)

    def write_runs(self, lines: list[object]) -> Path:
        path = self.parent / "runs.jsonl"
        path.write_text("".join(json.dumps(line) + "\n" for line in lines))
        return path

    def test_pooling_the_logged_binary_runs_reproduces_its_p(self) -> None:
        # The fixture's logged binary entry: runs BINARY_PANEL_RUNS, p 0.716.
        # Each run shape a panel command may write, plus one failed run.
        shapes: list[object] = [
            BINARY_PANEL_RUNS[0],
            {"p": BINARY_PANEL_RUNS[1]},
            {"ok": True, "parsed": {"p": BINARY_PANEL_RUNS[2], "moved_by": []}},
            {"ok": False, "error": "timeout"},
            *BINARY_PANEL_RUNS[3:],
        ]
        code, output, errors = run_score_cli("pool", str(self.write_runs(shapes)))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output), {"p": BINARY_PANEL_P, "runs": 6})
        self.assertIn('skipped 1 lines with "ok": false', errors)

    def test_pooling_the_logged_scenario_runs_reproduces_its_p(self) -> None:
        code, output, _ = run_score_cli(
            "pool", str(self.write_runs(list(SCENARIO_PANEL_RUNS)))
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output)["p"], SCENARIO_PANEL_P)

    def test_forecast_line_appends_cleanly_to_the_log(self) -> None:
        runs = self.write_runs(list(BINARY_PANEL_RUNS))
        code, output, _ = run_score_cli(
            "pool",
            str(runs),
            "--package",
            str(self.package),
            "--forecast",
            "f-binary",
            "--date",
            "2026-12-09",
            "--reason",
            "Re-run after a new reading.",
        )
        self.assertEqual(code, 0)
        line = json.loads(output)
        self.assertEqual(
            (line["forecast"], line["pass"], line["basis"], line["p"]),
            ("f-binary", 1, "panel", BINARY_PANEL_P),
        )
        append_to_file(self.package, "forecast-log.jsonl", output)
        self.assertEqual(view_lint.lint_view_package_dir(self.package), [])

    def pool_line(self, lines: list[object]) -> dict[str, object]:
        code, output, errors = run_score_cli(
            "pool",
            str(self.write_runs(lines)),
            "--package",
            str(self.package),
            "--forecast",
            "f-binary",
            "--date",
            "2026-12-09",
            "--reason",
            "Panel with named seats.",
        )
        self.assertEqual(code, 0, errors)
        return json.loads(output)

    def test_seats_are_logged_when_every_usable_run_names_one(self) -> None:
        seats = ["opus", "opus", "gpt", "gpt", "kimi", "kimi"]
        lines: list[object] = [
            {"p": p, "seat": seat} for p, seat in zip(BINARY_PANEL_RUNS, seats)
        ]
        lines.insert(2, {"ok": False, "error": "timeout", "seat": "glm", "p": 0.9})
        line = self.pool_line(lines)
        self.assertEqual((line["seats"], line["p"]), (seats, BINARY_PANEL_P))
        append_to_file(self.package, "forecast-log.jsonl", json.dumps(line) + "\n")
        self.assertEqual(view_lint.lint_view_package_dir(self.package), [])

    def test_seats_are_left_out_when_no_run_names_one(self) -> None:
        self.assertNotIn("seats", self.pool_line(list(BINARY_PANEL_RUNS)))

    def test_runs_where_only_some_name_a_seat_are_refused(self) -> None:
        named: list[object] = [{"p": p, "seat": "opus"} for p in BINARY_PANEL_RUNS]
        for unnamed in ({"p": BINARY_PANEL_RUNS[-1]}, {"p": 0.8, "seat": " "}):
            with self.subTest(last=unnamed):
                runs = self.write_runs([*named[:-1], unnamed])
                code, output, errors = run_score_cli(
                    "pool",
                    str(runs),
                    "--package",
                    str(self.package),
                    "--forecast",
                    "f-binary",
                    "--reason",
                    "Panel with one unnamed seat.",
                )
                self.assertEqual((code, output), (1, ""))
                self.assertIn(f"line {len(named)} names no seat", errors)

    def test_forecast_line_needs_five_runs(self) -> None:
        runs = self.write_runs(list(BINARY_PANEL_RUNS[:4]))
        code, output, errors = run_score_cli(
            "pool",
            str(runs),
            "--package",
            str(self.package),
            "--forecast",
            "f-binary",
            "--reason",
            "Too few.",
        )
        self.assertEqual((code, output), (1, ""))
        self.assertIn("at least 5 runs", errors)

    def test_a_line_without_a_probability_fails(self) -> None:
        runs = self.write_runs([0.5, {"ok": True, "parsed": {"answer": "yes"}}])
        code, output, errors = run_score_cli("pool", str(runs))
        self.assertEqual((code, output), (1, ""))
        self.assertIn("line 2 holds no probability", errors)

    def test_runs_with_different_outcomes_fail(self) -> None:
        runs = self.write_runs([{"glut": 0.5, "split": 0.5}, {"glut": 0.5, "x": 0.5}])
        code, _, errors = run_score_cli("pool", str(runs))
        self.assertEqual(code, 1)
        self.assertIn("runs name different outcomes", errors)


if __name__ == "__main__":
    unittest.main()
