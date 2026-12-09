"""Tests for view_score.py against hand-computed Brier scores."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

from view_package_fixture import (
    append_jsonl,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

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


if __name__ == "__main__":
    unittest.main()
