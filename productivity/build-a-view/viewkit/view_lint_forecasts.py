"""Checker rules for forecasts.toml, forecast-log.jsonl and questions.toml.

Each check_* function takes a loaded ViewPackage and returns LintFindings. The
rule ids and their one-line requirements are registered in view_lint.py.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Sequence

from view_package import (
    FORECASTS_FILE,
    QUESTIONS_FILE,
    VIEW_FILE,
    Forecast,
    ForecastLogEntry,
    LintFinding,
    LogProbability,
    Question,
    ViewPackage,
)

SUM_TOLERANCE = 0.005  # categorical p sums to 1 within this
PANEL_TOLERANCE = 0.01  # panel p matches the pooled runs within this
COHERENCE_TOLERANCE = 0.03  # question coherence tolerance
BINARY_RUN_CLIP = (0.01, 0.99)  # binary runs are clipped before log-odds pooling
CATEGORICAL_RUN_FLOOR = 0.01  # categorical run probabilities are floored at this
QUESTION_RUNS_MIN_SPREAD = 0.05  # two runs behind a question differ by this much
PANEL_MIN_RUNS = 5  # a panel entry lists at least this many runs
_FLOAT_SLACK = 1e-9


def pool_binary_runs(runs: Sequence[float]) -> float:
    """Mean of the runs in log-odds, each run clipped to [0.01, 0.99] first."""
    low, high = BINARY_RUN_CLIP
    logits = [math.log(p / (1 - p)) for p in (min(max(r, low), high) for r in runs)]
    mean = sum(logits) / len(logits)
    return 1 / (1 + math.exp(-mean))


def pool_categorical_runs(
    runs: Sequence[dict[str, float]], outcomes: Sequence[str]
) -> dict[str, float]:
    """Normalized geometric mean of the runs, each probability floored at 0.01."""
    geometric = {
        outcome: math.exp(
            sum(math.log(max(run[outcome], CATEGORICAL_RUN_FLOOR)) for run in runs)
            / len(runs)
        )
        for outcome in outcomes
    }
    total = sum(geometric.values())
    return {outcome: value / total for outcome, value in geometric.items()}


def question_value(question: Question, scenario_probability: float) -> float:
    """Expected size of the move in the scenario's probability when it resolves."""
    p = question.p_event
    return p * abs(question.p_scenario_if_event - scenario_probability) + (1 - p) * abs(
        question.p_scenario_if_not - scenario_probability
    )


def _check_log_probability(
    value: LogProbability, forecast: Forecast, file: str, label: str
) -> list[LintFinding]:
    """Check one p (or one run) against its forecast's kind and outcomes."""
    if forecast.kind == "binary":
        if not isinstance(value, float) or not 0 <= value <= 1:
            return [
                LintFinding(
                    "probability-out-of-range",
                    file,
                    f"{label} of binary forecast {forecast.id!r} must be a number "
                    "in [0, 1].",
                )
            ]
        return []
    if forecast.kind != "categorical":
        return []
    expected = ", ".join(forecast.outcomes)
    if not isinstance(value, dict) or set(value) != set(forecast.outcomes):
        return [
            LintFinding(
                "scenario-outcomes-mismatch",
                file,
                f"{label} of {forecast.id!r} must have exactly the outcomes "
                f"{expected}.",
            )
        ]
    if any(not 0 <= p <= 1 for p in value.values()):
        return [
            LintFinding(
                "probability-out-of-range",
                file,
                f"{label} of {forecast.id!r} has a probability outside [0, 1].",
            )
        ]
    total = sum(value.values())
    if abs(total - 1) > SUM_TOLERANCE + _FLOAT_SLACK:
        return [
            LintFinding(
                "scenario-sum",
                file,
                f"{label} of {forecast.id!r} sums to {total:.4f}; make it sum to 1 "
                f"(tolerance {SUM_TOLERANCE}).",
            )
        ]
    return []


def check_forecast_register(package: ViewPackage) -> list[LintFinding]:
    """Resolution fields, outcomes, resolved state and at least one log entry."""
    findings: list[LintFinding] = []
    logged = {entry.forecast for entry in package.forecast_log}
    for forecast in package.forecasts.values():
        subject = f"forecast {forecast.id!r}"
        empty = [
            name
            for name, value in (
                ("resolution_rule", forecast.resolution_rule),
                ("resolution_date", forecast.resolution_date),
                ("resolution_source", forecast.resolution_source),
            )
            if not value.strip()
        ]
        if empty:
            findings.append(
                LintFinding(
                    "forecast-resolution-empty",
                    FORECASTS_FILE,
                    f"{subject} has empty {', '.join(empty)}; say how, when and "
                    "from what source it resolves.",
                )
            )
        outcomes = forecast.outcomes
        if forecast.kind == "categorical" and (
            len(outcomes) < 2
            or len(set(outcomes)) != len(outcomes)
            or not all(o.strip() for o in outcomes)
        ):
            findings.append(
                LintFinding(
                    "forecast-outcomes-invalid",
                    FORECASTS_FILE,
                    f"{subject} needs at least two distinct, non-empty outcomes.",
                )
            )
        if forecast.kind == "binary" and outcomes:
            findings.append(
                LintFinding(
                    "forecast-outcomes-invalid",
                    FORECASTS_FILE,
                    f"{subject} is binary; remove outcomes (binary resolves yes "
                    "or no).",
                )
            )
        if forecast.status == "resolved" and not (
            forecast.outcome and forecast.resolved_on
        ):
            findings.append(
                LintFinding(
                    "forecast-resolved-incomplete",
                    FORECASTS_FILE,
                    f"{subject} is resolved; set both outcome and resolved_on.",
                )
            )
        allowed = ("yes", "no") if forecast.kind == "binary" else outcomes
        if forecast.outcome and forecast.outcome not in allowed:
            findings.append(
                LintFinding(
                    "forecast-outcome-invalid",
                    FORECASTS_FILE,
                    f"{subject} outcome {forecast.outcome!r} must be one of: "
                    f"{', '.join(allowed)}.",
                )
            )
        if forecast.id not in logged:
            findings.append(
                LintFinding(
                    "forecast-log-missing",
                    FORECASTS_FILE,
                    f"{subject} has no forecast-log.jsonl entry; log its first "
                    "probability.",
                )
            )
    return findings


def _outcome_named_in_rule(outcome: str, rule: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(outcome)}(?![\w-])", rule) is not None


def check_scenario_forecast(package: ViewPackage) -> list[LintFinding]:
    """[base_rate]: names a categorical forecast, valid prior, base rate first."""
    view = package.view
    if view is None:
        return []
    forecast = package.scenario_forecast()
    if forecast is None:
        return [
            LintFinding(
                "base-rate-forecast-not-categorical",
                VIEW_FILE,
                f"[base_rate].forecast {view.base_rate.forecast!r} must name a "
                "categorical forecast in forecasts.toml.",
            )
        ]
    findings: list[LintFinding] = []
    unnamed = [
        o
        for o in forecast.outcomes
        if not _outcome_named_in_rule(o, forecast.resolution_rule)
    ]
    if unnamed:
        findings.append(
            LintFinding(
                "scenario-rule-incomplete",
                FORECASTS_FILE,
                f"resolution_rule of {forecast.id!r} does not define "
                f"{', '.join(unnamed)}; define each scenario by a measurable "
                "outcome.",
            )
        )
    prior = view.base_rate.prior
    if (
        set(prior) != set(forecast.outcomes)
        or any(not 0 <= p <= 1 for p in prior.values())
        or abs(sum(prior.values()) - 1) > SUM_TOLERANCE + _FLOAT_SLACK
    ):
        findings.append(
            LintFinding(
                "base-rate-prior-invalid",
                VIEW_FILE,
                "[base_rate].prior must give each of "
                f"{', '.join(forecast.outcomes)} a probability, summing to 1.",
            )
        )
    entries = [e for e in package.forecast_log if e.forecast == forecast.id]
    if entries and entries[0].basis != "base-rate":
        findings.append(
            LintFinding(
                "base-rate-not-first",
                entries[0].file,
                f'The first entry for {forecast.id!r} must have basis "base-rate"; '
                "log the prior before the case argument.",
            )
        )
    first_p = entries[0].p if entries else None
    if entries and not (
        isinstance(first_p, dict)
        and set(first_p) == set(prior)
        and all(abs(first_p[k] - prior[k]) <= _FLOAT_SLACK for k in prior)
    ):
        findings.append(
            LintFinding(
                "base-rate-entry-mismatch",
                entries[0].file,
                f"The first entry for {forecast.id!r} must equal "
                "view.toml [base_rate].prior.",
            )
        )
    return findings


def check_panel_entry(entry: ForecastLogEntry, forecast: Forecast) -> list[LintFinding]:
    """Check one panel log entry: enough valid runs, and p equals their pool."""
    if len(entry.runs) < PANEL_MIN_RUNS:
        return [
            LintFinding(
                "panel-runs-too-few",
                entry.file,
                f"A panel entry needs at least {PANEL_MIN_RUNS} runs; it has "
                f"{len(entry.runs)}.",
            )
        ]
    findings: list[LintFinding] = []
    if entry.seats is not None and len(entry.seats) != len(entry.runs):
        findings.append(
            LintFinding(
                "panel-seats-mismatch",
                entry.file,
                f"seats names {len(entry.seats)} seats for {len(entry.runs)} runs; "
                "give one seat per run, in the order of runs.",
            )
        )
    for index, run in enumerate(entry.runs):
        findings += _check_log_probability(run, forecast, entry.file, f"runs[{index}]")
    if findings or _check_log_probability(entry.p, forecast, entry.file, "p"):
        return findings
    if forecast.kind == "binary":
        binary_runs = [r for r in entry.runs if isinstance(r, float)]
        pooled = pool_binary_runs(binary_runs)
        matches = isinstance(entry.p, float) and abs(entry.p - pooled) <= (
            PANEL_TOLERANCE + _FLOAT_SLACK
        )
        expected = f"{pooled:.4f}"
    else:
        table_runs = [r for r in entry.runs if isinstance(r, dict)]
        pooled_table = pool_categorical_runs(table_runs, forecast.outcomes)
        matches = isinstance(entry.p, dict) and all(
            abs(entry.p[o] - pooled_table[o]) <= PANEL_TOLERANCE + _FLOAT_SLACK
            for o in forecast.outcomes
        )
        expected = ", ".join(f"{o} = {pooled_table[o]:.4f}" for o in forecast.outcomes)
    if not matches:
        findings.append(
            LintFinding(
                "panel-mean-mismatch",
                entry.file,
                f"p does not match the pooled runs; set p to {expected} "
                f"(tolerance {PANEL_TOLERANCE}).",
            )
        )
    return findings


def check_forecast_log(package: ViewPackage) -> list[LintFinding]:
    """Known forecast, valid p, non-empty reason, order, panel pooling."""
    findings: list[LintFinding] = []
    previous: ForecastLogEntry | None = None
    for entry in package.forecast_log:
        if previous is not None and (
            entry.date < previous.date or entry.pass_number < previous.pass_number
        ):
            findings.append(
                LintFinding(
                    "log-out-of-order",
                    entry.file,
                    f"Date {entry.date} / pass {entry.pass_number} goes down from "
                    f"the line before ({previous.date} / pass "
                    f"{previous.pass_number}); entries are append-only.",
                )
            )
        previous = entry
        if not entry.reason.strip():
            findings.append(
                LintFinding(
                    "log-reason-empty",
                    entry.file,
                    "reason is empty; say why the probability is what it is.",
                )
            )
        forecast = package.forecasts.get(entry.forecast)
        if forecast is None:
            findings.append(
                LintFinding(
                    "log-forecast-unknown",
                    entry.file,
                    f"forecast {entry.forecast!r} is not in forecasts.toml; fix "
                    "the id or register the forecast.",
                )
            )
            continue
        findings += _check_log_probability(entry.p, forecast, entry.file, "p")
        if entry.basis == "analyst" and forecast.kind != "binary":
            findings.append(
                LintFinding(
                    "analyst-not-binary",
                    entry.file,
                    "An analyst entry is only for a binary forecast; use a "
                    "panel for a new categorical judgment.",
                )
            )
        if entry.basis == "panel":
            findings += check_panel_entry(entry, forecast)
    return findings


def _find_panel_runs(
    package: ViewPackage, forecast: Forecast, question: Question
) -> tuple[LogProbability, LogProbability] | None:
    runs = question.runs
    if runs is None:
        return None
    panels = [
        e
        for e in package.forecast_log
        if e.forecast == forecast.id
        and e.basis == "panel"
        and e.pass_number == runs.pass_number
    ]
    if not panels:
        return None
    count = len(panels[-1].runs)
    if runs.low == runs.high or not (0 <= runs.low < count and 0 <= runs.high < count):
        return None
    return panels[-1].runs[runs.low], panels[-1].runs[runs.high]


def _check_question_origin(
    package: ViewPackage, forecast: Forecast, question: Question
) -> list[LintFinding]:
    subject = f"question {question.id!r}"
    if (question.assumption is None) == (question.runs is None):
        return [
            LintFinding(
                "question-origin-missing",
                QUESTIONS_FILE,
                f"{subject} needs exactly one of assumption and runs; name the "
                "vulnerable assumption or the disagreeing runs it comes from.",
            )
        ]
    if question.assumption is not None:
        claim = package.claims.get(question.assumption)
        if claim is None or claim.kind != "assumption":
            return [
                LintFinding(
                    "question-assumption-unknown",
                    QUESTIONS_FILE,
                    f"{subject} assumption {question.assumption!r} is not an "
                    "assumption claim.",
                )
            ]
        return []
    pair = _find_panel_runs(package, forecast, question)
    if pair is None:
        return [
            LintFinding(
                "question-runs-invalid",
                QUESTIONS_FILE,
                f"{subject} runs must name two different run positions in the "
                f"{forecast.id!r} panel entry of that pass.",
            )
        ]
    low, high = pair
    if not (
        isinstance(low, dict)
        and isinstance(high, dict)
        and question.scenario in low
        and question.scenario in high
    ):
        return []
    spread = abs(low[question.scenario] - high[question.scenario])
    if spread < QUESTION_RUNS_MIN_SPREAD - _FLOAT_SLACK:
        return [
            LintFinding(
                "question-runs-agree",
                QUESTIONS_FILE,
                f"{subject} runs differ by {spread:.3f} on {question.scenario}; "
                f"pick runs that differ by at least {QUESTION_RUNS_MIN_SPREAD}.",
            )
        ]
    return []


def _check_question_tag(package: ViewPackage, question: Question) -> list[LintFinding]:
    subject = f"question {question.id!r}"
    if question.tag == "acquire":
        if not question.how.strip():
            return [
                LintFinding(
                    "question-how-empty",
                    QUESTIONS_FILE,
                    f"{subject} is acquire; say in how where the answer can be "
                    "found now.",
                )
            ]
        return []
    if question.tag not in ("wait", "forecast"):
        return []
    forecast = package.forecasts.get(question.forecast)
    if forecast is None:
        return [
            LintFinding(
                "question-forecast-unknown",
                QUESTIONS_FILE,
                f"{subject} forecast {question.forecast!r} is not in "
                "forecasts.toml; register the event's forecast.",
            )
        ]
    if forecast.status != "open":
        return [
            LintFinding(
                "question-forecast-not-open",
                QUESTIONS_FILE,
                f"{subject} names {forecast.id!r}, which is {forecast.status}; "
                "log the update on the scenario forecast and delete the question.",
            )
        ]
    commit_by = package.view.decision_commit_by if package.view else ""
    if commit_by and forecast.resolution_date:
        expected = "wait" if forecast.resolution_date <= commit_by else "forecast"
        if question.tag != expected:
            return [
                LintFinding(
                    "question-tag-mismatch",
                    QUESTIONS_FILE,
                    f"{subject} resolves on {forecast.resolution_date} and the "
                    f"decision commits by {commit_by}; set tag = {expected!r}.",
                )
            ]
    return []


def _check_question_order(
    questions: Sequence[Question], probabilities: dict[str, float]
) -> list[LintFinding]:
    def rank(question: Question) -> tuple[int, float]:
        group = 0 if question.changes_action else 1
        probability = probabilities.get(question.scenario, 0.0)
        return group, -question_value(question, probability)

    findings: list[LintFinding] = []
    for earlier, later in itertools.pairwise(questions):
        earlier_rank, later_rank = rank(earlier), rank(later)
        if later_rank[0] < earlier_rank[0] or (
            later_rank[0] == earlier_rank[0]
            and later_rank[1] < earlier_rank[1] - _FLOAT_SLACK
        ):
            findings.append(
                LintFinding(
                    "question-order",
                    QUESTIONS_FILE,
                    f"question {later.id!r} must come before {earlier.id!r}: "
                    "questions with changes_action first, then by value, "
                    "highest first.",
                )
            )
    return findings


def check_questions(package: ViewPackage) -> list[LintFinding]:
    """Scenario, coherence, origin, action, order, tag and forecast of questions."""
    forecast = package.scenario_forecast()
    probabilities = package.current_scenario_probabilities()
    actions = package.view.decision_actions if package.view else ()
    findings: list[LintFinding] = []
    for question in package.questions:
        subject = f"question {question.id!r}"
        if forecast is not None and question.scenario not in forecast.outcomes:
            findings.append(
                LintFinding(
                    "question-scenario-unknown",
                    QUESTIONS_FILE,
                    f"{subject} scenario {question.scenario!r} must be one of: "
                    f"{', '.join(forecast.outcomes)}.",
                )
            )
        if not 0 < question.p_event < 1:
            findings.append(
                LintFinding(
                    "question-p-event-invalid",
                    QUESTIONS_FILE,
                    f"{subject} p_event must be strictly between 0 and 1.",
                )
            )
        if not (
            0 <= question.p_scenario_if_event <= 1
            and 0 <= question.p_scenario_if_not <= 1
        ):
            findings.append(
                LintFinding(
                    "probability-out-of-range",
                    QUESTIONS_FILE,
                    f"{subject} p_scenario_if_event and p_scenario_if_not must be "
                    "in [0, 1].",
                )
            )
        scenario_p = (probabilities or {}).get(question.scenario)
        if scenario_p is not None:
            implied = (
                question.p_event * question.p_scenario_if_event
                + (1 - question.p_event) * question.p_scenario_if_not
            )
            if abs(implied - scenario_p) > COHERENCE_TOLERANCE + _FLOAT_SLACK:
                findings.append(
                    LintFinding(
                        "question-incoherent",
                        QUESTIONS_FILE,
                        f"{subject} implies P({question.scenario}) = {implied:.3f} "
                        f"but the latest scenario entry says {scenario_p:.3f}; "
                        "adjust p_event or the conditional probabilities.",
                    )
                )
        if forecast is not None:
            findings += _check_question_origin(package, forecast, question)
        if question.changes_action and question.changes_action not in actions:
            findings.append(
                LintFinding(
                    "question-action-unknown",
                    QUESTIONS_FILE,
                    f"{subject} changes_action must be empty or one entry of "
                    "view.toml [decision].actions.",
                )
            )
        findings += _check_question_tag(package, question)
    if probabilities is not None:
        findings += _check_question_order(package.questions, probabilities)
    return findings
