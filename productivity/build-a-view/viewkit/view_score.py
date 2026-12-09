"""Score resolved forecasts of one or more view packages with the Brier score.

Usage:
    python3 view_score.py score <package>... [--json]

Each resolved forecast is scored with the last forecast-log.jsonl entry dated
strictly before its resolved_on. Binary: (p - outcome)^2 with yes = 1, no = 0.
Categorical: the sum over outcomes of (p_i - o_i)^2. Prints each forecast, the
mean Brier score per package and overall, and a ten-bin calibration table for
binary forecasts. Open and void forecasts are listed as unscored.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from view_package import Forecast, ForecastLogEntry, ViewPackage, load_view_package

CALIBRATION_BIN_COUNT = 10


@dataclass(frozen=True)
class ForecastScore:
    """One forecast's Brier score, or why it is unscored (brier is None)."""

    package: str
    forecast_id: str
    kind: str
    status: str
    outcome: str
    brier: float | None
    p: float | dict[str, float] | None  # the scored probability
    entry_date: str  # date of the scored log entry
    note: str  # why the forecast is unscored, or ""


@dataclass(frozen=True)
class CalibrationBin:
    """Binary forecasts whose scored p fell in [low, high); the last bin has 1."""

    low: float
    high: float
    count: int
    mean_p: float | None
    observed: float | None  # fraction that resolved yes


def brier_score_binary(p: float, resolved_yes: bool) -> float:
    """Brier score of a binary forecast: (p - outcome)^2 with yes = 1, no = 0."""
    return (p - (1.0 if resolved_yes else 0.0)) ** 2


def brier_score_categorical(
    p: Mapping[str, float], outcome: str, outcomes: Sequence[str]
) -> float:
    """Brier score of a categorical forecast: sum over outcomes of (p_i - o_i)^2."""
    return sum(
        (p.get(name, 0.0) - (1.0 if name == outcome else 0.0)) ** 2 for name in outcomes
    )


def _last_entry_before(
    package: ViewPackage, forecast_id: str, resolved_on: str
) -> ForecastLogEntry | None:
    entries = [
        e
        for e in package.forecast_log
        if e.forecast == forecast_id and e.date and e.date < resolved_on
    ]
    return entries[-1] if entries else None


def _score_forecast(package: ViewPackage, forecast: Forecast) -> ForecastScore:
    unscored = ForecastScore(
        package=package.root.name,
        forecast_id=forecast.id,
        kind=forecast.kind,
        status=forecast.status,
        outcome=forecast.outcome,
        brier=None,
        p=None,
        entry_date="",
        note="",
    )
    if forecast.status != "resolved":
        return _with_note(unscored, f"{forecast.status}; not resolved")
    entry = _last_entry_before(package, forecast.id, forecast.resolved_on)
    if entry is None:
        return _with_note(unscored, "no log entry dated before resolved_on")
    p = entry.p
    brier: float | None = None
    if isinstance(p, float) and forecast.kind == "binary":
        if forecast.outcome in ("yes", "no"):
            brier = brier_score_binary(p, forecast.outcome == "yes")
    elif (
        isinstance(p, dict)
        and forecast.kind == "categorical"
        and forecast.outcome in forecast.outcomes
    ):
        brier = brier_score_categorical(p, forecast.outcome, forecast.outcomes)
    if brier is None:
        return _with_note(unscored, "outcome or p does not fit the forecast kind")
    return replace(unscored, brier=brier, p=p, entry_date=entry.date)


def _with_note(score: ForecastScore, note: str) -> ForecastScore:
    return replace(score, note=note)


def score_view_package(package: ViewPackage) -> list[ForecastScore]:
    """Score every forecast in a package; unscored ones carry a note."""
    return [_score_forecast(package, f) for f in package.forecasts.values()]


def mean_brier_score(scores: Sequence[ForecastScore]) -> float | None:
    """Mean Brier score over scored forecasts; None when none are scored."""
    values = [s.brier for s in scores if s.brier is not None]
    return sum(values) / len(values) if values else None


def build_calibration_table(scores: Sequence[ForecastScore]) -> list[CalibrationBin]:
    """Ten equal-width bins of scored binary p: count, mean p, observed yes rate."""
    members: list[list[ForecastScore]] = [[] for _ in range(CALIBRATION_BIN_COUNT)]
    for score in scores:
        if (
            score.kind == "binary"
            and isinstance(score.p, float)
            and score.brier is not None
        ):
            index = math.floor(round(score.p * CALIBRATION_BIN_COUNT, 9))
            members[min(index, CALIBRATION_BIN_COUNT - 1)].append(score)
    table: list[CalibrationBin] = []
    for index, group in enumerate(members):
        probabilities = [s.p for s in group if isinstance(s.p, float)]
        yes = [s for s in group if s.outcome == "yes"]
        table.append(
            CalibrationBin(
                low=index / CALIBRATION_BIN_COUNT,
                high=(index + 1) / CALIBRATION_BIN_COUNT,
                count=len(group),
                mean_p=sum(probabilities) / len(group) if group else None,
                observed=len(yes) / len(group) if group else None,
            )
        )
    return table


def _format_optional(value: float | None) -> str:
    return "-" if value is None else f"{value:.4f}"


def _print_text_report(
    per_package: Sequence[tuple[str, list[ForecastScore]]],
    overall: Sequence[ForecastScore],
    table: Sequence[CalibrationBin],
) -> None:
    for name, scores in per_package:
        print(f"package {name}")
        for s in scores:
            if s.brier is None:
                print(f"  {s.forecast_id}  {s.kind}  unscored ({s.note})")
            else:
                print(
                    f"  {s.forecast_id}  {s.kind}  outcome={s.outcome}  "
                    f"entry={s.entry_date}  brier={s.brier:.4f}"
                )
        scored = sum(1 for s in scores if s.brier is not None)
        mean = _format_optional(mean_brier_score(scores))
        print(f"  mean brier: {mean} ({scored} scored)")
    scored = sum(1 for s in overall if s.brier is not None)
    overall_mean = _format_optional(mean_brier_score(overall))
    print(f"overall mean brier: {overall_mean} ({scored} scored)")
    print("calibration (binary forecasts): bin, count, mean p, observed yes rate")
    for row in table:
        print(
            f"  {row.low:.1f}-{row.high:.1f}  {row.count}  "
            f"{_format_optional(row.mean_p)}  {_format_optional(row.observed)}"
        )


def main(argv: list[str] | None = None) -> int:
    """Run the view_score CLI; return the process exit code."""
    parser = argparse.ArgumentParser(description="Brier-score resolved forecasts.")
    commands = parser.add_subparsers(dest="command", required=True)
    score_parser = commands.add_parser("score", help="score one or more packages")
    score_parser.add_argument("packages", type=Path, nargs="+")
    score_parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)

    per_package = [
        (path.name, score_view_package(load_view_package(path)))
        for path in args.packages
    ]
    overall = [s for _, scores in per_package for s in scores]
    table = build_calibration_table(overall)
    if not args.json:
        _print_text_report(per_package, overall, table)
        return 0
    payload = {
        "packages": [
            {
                "package": name,
                "mean_brier": mean_brier_score(scores),
                "scored": sum(1 for s in scores if s.brier is not None),
                "forecasts": [asdict(s) for s in scores],
            }
            for name, scores in per_package
        ],
        "overall": {
            "mean_brier": mean_brier_score(overall),
            "scored": sum(1 for s in overall if s.brier is not None),
        },
        "calibration": [asdict(row) for row in table],
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
