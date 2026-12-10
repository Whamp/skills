"""Score resolved forecasts with the Brier score, and pool panel runs.

Usage:
    python3 view_score.py score <package>... [--json]
    python3 view_score.py pool <runs.jsonl> [--package DIR --forecast ID
                                              [--date DATE] --reason TEXT]

pool combines one panel's runs the way the checker recomputes a panel entry
(view_lint_forecasts.py): binary runs by the mean in log-odds, categorical
runs by the normalized geometric mean. Each line of runs.jsonl is one run: a
number, an object of outcome -> probability, or an object holding that value
under "p" (at the top or under "parsed"). Lines with "ok": false are skipped
and counted. With --forecast it prints a complete forecast-log.jsonl panel
line for the pass in view.toml, ready to append. When every usable line
names its model in a non-empty string "seat", the line also carries "seats",
one per run in the order of runs. A file where only some usable lines name a
seat is refused.

Each resolved forecast is scored with the last forecast-log.jsonl entry dated
strictly before its resolved_on. Binary: (p - outcome)^2 with yes = 1, no = 0.
Categorical: the sum over outcomes of (p_i - o_i)^2. Prints each forecast, the
mean Brier score per package and overall, and a ten-bin calibration table for
binary forecasts. Open and void forecasts are listed as unscored.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from view_lint_forecasts import (
    PANEL_MIN_RUNS,
    check_panel_entry,
    pool_binary_runs,
    pool_categorical_runs,
)
from view_package import (
    FORECAST_LOG_FILE,
    Forecast,
    ForecastLogEntry,
    ViewPackage,
    load_view_package,
    read_log_probability,
)

CALIBRATION_BIN_COUNT = 10
POOLED_DECIMALS = 3  # a pooled p is rounded to this many decimals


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


class PanelRunsError(ValueError):
    """A runs.jsonl line cannot be read as one panel run."""


@dataclass(frozen=True)
class PanelRuns:
    """The usable runs of one panel, in file order, and how many were skipped."""

    runs: tuple[float | dict[str, float], ...]
    skipped: int  # lines with "ok": false
    seats: tuple[str, ...] | None = None  # None unless every usable run names one


def _run_value(record: object) -> object:
    """Return the probability a runs.jsonl record holds, before type checks."""
    if not isinstance(record, dict):
        return record
    parsed = record.get("parsed")
    if "p" not in record and isinstance(parsed, dict) and "p" in parsed:
        return parsed["p"]
    return record.get("p", record)


def read_panel_runs(text: str) -> PanelRuns:
    """Read runs.jsonl text; raise PanelRunsError naming the first bad line."""
    runs: list[float | dict[str, float]] = []
    seats: list[str | None] = []
    numbers: list[int] = []
    skipped = 0
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise PanelRunsError(f"line {number} is not JSON ({error})") from error
        if isinstance(record, dict) and record.get("ok") is False:
            skipped += 1
            continue
        run = read_log_probability(_run_value(record))
        if run is None:
            raise PanelRunsError(
                f"line {number} holds no probability: give a number, an object of "
                'outcome -> probability, or put it under "p"'
            )
        runs.append(run)
        seat = record.get("seat") if isinstance(record, dict) else None
        seats.append(seat if isinstance(seat, str) and seat.strip() else None)
        numbers.append(number)
    named = [seat for seat in seats if seat is not None]
    if named and len(named) != len(runs):
        unnamed = next(n for n, seat in zip(numbers, seats) if seat is None)
        raise PanelRunsError(
            f"line {unnamed} names no seat, but other runs do; give every run a "
            "seat, or none"
        )
    return PanelRuns(tuple(runs), skipped, tuple(named) if named else None)


def pool_panel_runs(
    runs: Sequence[float | dict[str, float]],
) -> float | dict[str, float]:
    """Pool runs the way the checker recomputes a panel entry, rounded.

    Raise PanelRunsError when there are no runs, or the runs mix numbers and
    tables, or the tables name different outcomes.
    """
    if not runs:
        raise PanelRunsError("no usable runs")
    numbers = [r for r in runs if isinstance(r, float)]
    tables = [r for r in runs if isinstance(r, dict)]
    if numbers and tables:
        raise PanelRunsError("runs mix single numbers and outcome tables")
    if numbers:
        return round(pool_binary_runs(numbers), POOLED_DECIMALS)
    outcomes = list(tables[0])
    if any(set(table) != set(outcomes) for table in tables):
        raise PanelRunsError("runs name different outcomes")
    pooled = pool_categorical_runs(tables, outcomes)
    return {o: round(p, POOLED_DECIMALS) for o, p in pooled.items()}


def build_panel_log_line(
    package: ViewPackage,
    forecast_id: str,
    runs: Sequence[float | dict[str, float]],
    date: str,
    reason: str,
    seats: Sequence[str] | None = None,
) -> dict[str, object]:
    """Build one forecast-log.jsonl panel line; raise PanelRunsError if invalid.

    The line carries view.toml's pass, and 'seats' when given. It must pass
    the checker's own panel rule (check_panel_entry): enough runs, each valid
    for the forecast, one seat per run, and p equal to their pool.
    """
    forecast = package.forecasts.get(forecast_id)
    if forecast is None or package.view is None:
        raise PanelRunsError(f"forecast {forecast_id!r} is not in the package")
    if not reason.strip():
        raise PanelRunsError("--reason is empty; say what the panel saw")
    pooled = pool_panel_runs(runs)
    if isinstance(pooled, dict) and set(pooled) == set(forecast.outcomes):
        pooled = {outcome: pooled[outcome] for outcome in forecast.outcomes}
    line: dict[str, object] = {
        "forecast": forecast_id,
        "date": date,
        "pass": package.view.pass_number,
        "basis": "panel",
        "runs": list(runs),
        **({"seats": list(seats)} if seats is not None else {}),
        "p": pooled,
        "reason": reason,
    }
    entry = ForecastLogEntry(
        file=FORECAST_LOG_FILE,
        forecast=forecast_id,
        date=date,
        pass_number=package.view.pass_number,
        basis="panel",
        p=pooled,
        runs=tuple(runs),
        reason=reason,
        seats=tuple(seats) if seats is not None else None,
    )
    problems = check_panel_entry(entry, forecast)
    if problems:
        raise PanelRunsError("; ".join(f.message for f in problems))
    return line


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


def _run_score(packages: Sequence[Path], as_json: bool) -> int:
    per_package = [
        (path.name, score_view_package(load_view_package(path))) for path in packages
    ]
    overall = [s for _, scores in per_package for s in scores]
    table = build_calibration_table(overall)
    if not as_json:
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


def _run_pool(args: argparse.Namespace) -> int:
    try:
        panel = read_panel_runs(args.runs.read_text(encoding="utf-8"))
        if args.forecast is None:
            pooled = pool_panel_runs(panel.runs)
            print(json.dumps({"p": pooled, "runs": len(panel.runs)}))
        else:
            if args.package is None:
                raise PanelRunsError("--forecast needs --package")
            line = build_panel_log_line(
                load_view_package(args.package),
                args.forecast,
                panel.runs,
                args.date.isoformat(),
                args.reason or "",
                panel.seats,
            )
            print(json.dumps(line))
    except (OSError, UnicodeDecodeError, PanelRunsError) as error:
        print(f"Cannot pool {args.runs}: {error}", file=sys.stderr)
        return 1
    print(
        f"pooled {len(panel.runs)} runs; skipped {panel.skipped} lines with "
        f'"ok": false; a panel entry needs at least {PANEL_MIN_RUNS} runs',
        file=sys.stderr,
    )
    return 0


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Brier-score resolved forecasts, or pool one panel's runs."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    score_parser = commands.add_parser("score", help="score one or more packages")
    score_parser.add_argument("packages", type=Path, nargs="+")
    score_parser.add_argument("--json", action="store_true", help="print JSON")
    pool_parser = commands.add_parser(
        "pool", help="pool one panel's runs the way the checker does"
    )
    pool_parser.add_argument("runs", type=Path, help="runs.jsonl, one run per line")
    pool_parser.add_argument("--package", type=Path, help="the view package")
    pool_parser.add_argument("--forecast", help="print a log line for this forecast")
    pool_parser.add_argument(
        "--date",
        type=datetime.date.fromisoformat,
        default=datetime.datetime.now(datetime.UTC).date(),
        help="the log line's date (default: today in UTC)",
    )
    pool_parser.add_argument("--reason", help="the log line's reason")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the view_score CLI; return the process exit code."""
    args = _build_argument_parser().parse_args(argv)
    if args.command == "pool":
        return _run_pool(args)
    return _run_score(args.packages, args.json)


if __name__ == "__main__":
    sys.exit(main())
