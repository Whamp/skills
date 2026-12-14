"""Load a view package directory into typed records.

A view package holds one reasoned view in plain-text files: view.toml, VIEW.md,
claims/<id>.toml, forecasts.toml, forecast-log.jsonl, questions.toml, passes.jsonl,
sources/index.toml, and the optional models/index.toml and reading-log.jsonl.
The format is specified in references/package-format.md.

Loading never raises on bad input. A missing file, a parse error or a field with
the wrong type becomes a LintFinding that the checker (view_lint.py) reports.
The required fields of every record are declared once, in the *_FIELDS tables
below; to add a required field, add one FieldSpec line there.
"""

from __future__ import annotations

import datetime
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import tomllib

VIEW_FILE = "view.toml"
VIEW_MARKDOWN_FILE = "VIEW.md"
CLAIMS_DIR = "claims"
FORECASTS_FILE = "forecasts.toml"
FORECAST_LOG_FILE = "forecast-log.jsonl"
QUESTIONS_FILE = "questions.toml"
PASSES_FILE = "passes.jsonl"
SOURCES_DIR = "sources"
SOURCES_INDEX_FILE = "sources/index.toml"
MODELS_DIR = "models"
MODELS_INDEX_FILE = "models/index.toml"
READING_LOG_FILE = "reading-log.jsonl"

# Probability as written in forecast-log.jsonl: a number for a binary forecast,
# a table of outcome -> probability for a categorical one, None when malformed.
LogProbability = float | dict[str, float] | None


@dataclass(frozen=True)
class LintFinding:
    """One checker error: a stable rule id, a package-relative file and a fix hint."""

    rule: str
    file: str
    message: str


# ---------------------------------------------------------------------------
# Field schemas: the required-field rules of the package format.
# ---------------------------------------------------------------------------


class FieldType(Enum):
    """The value type a package field must have; the value is the error wording."""

    TEXT = "a string"
    INTEGER = "an integer"
    NUMBER = "a finite number"
    BOOLEAN = "true or false"
    DATE = "a date written YYYY-MM-DD"
    DATE_OR_EMPTY = 'a date written YYYY-MM-DD, or ""'
    CLOCK = 'a date written YYYY-MM-DD, YYYY-MM or YYYY, or "unknown"'
    NUMBER_OR_BOOLEAN = "a number, or true or false"
    TEXT_LIST = "a list of strings"
    NONEMPTY_TEXT_LIST = "a list of non-empty strings"
    PROBABILITY = "a number, or a table of outcome = number"
    PROBABILITY_TABLE = "a table of outcome = number"
    LIST = "a list"
    TABLE = "a table"
    TABLE_LIST = "an array of tables"


# Decides from the enclosing record whether a field is required there.
FieldRequirement = Callable[[Mapping[str, object]], bool]


def always_required(record: Mapping[str, object]) -> bool:
    """Field requirement: the field must always be present."""
    del record
    return True


def optional_field(record: Mapping[str, object]) -> bool:
    """Field requirement: the field may be omitted."""
    del record
    return False


def required_when_field_is(name: str, *values: str) -> FieldRequirement:
    """Field requirement: required when field 'name' has one of 'values'."""

    def requirement(record: Mapping[str, object]) -> bool:
        return record.get(name) in values

    return requirement


@dataclass(frozen=True)
class FieldSpec:
    """One field of a package record: name, type, when it is required, choices.

    Presence is what "required" checks. A required text field may be empty
    unless a named lint rule says otherwise.
    """

    name: str
    field_type: FieldType
    required: FieldRequirement = always_required
    choices: tuple[str, ...] = ()
    fields: tuple[FieldSpec, ...] = ()  # sub-fields of a TABLE or TABLE_LIST


CLAIM_KINDS = ("evidence", "inference", "assumption", "conclusion")
CLAIM_STATUSES = ("holds", "contested", "broken")
EVIDENCE_TYPES = ("measured", "reported", "estimate", "forecast")
DEFEATER_STATUSES = ("open", "answered", "accepted")
DEFEATER_KINDS = (
    "stake",
    "forecast",
    "estimate",
    "denominator",
    "segment",
    "date",
    "secondhand",
    "selection",
    "shared-origin",
    "counter",
    "gap",
)
TRIGGER_OPERATORS = ("<", "<=", ">", ">=", "occurs")
NUMERIC_TRIGGER_OPERATORS = ("<", "<=", ">", ">=")
FORECAST_KINDS = ("binary", "categorical")
FORECAST_STATUSES = ("open", "resolved", "void")
LOG_BASES = ("base-rate", "panel", "analyst", "update")
QUESTION_TAGS = ("acquire", "wait", "forecast")
PASS_KINDS = ("build", "maintain")
PASS_OUTCOMES = ("built", "unchanged", "updated", "blocked")
VIEW_STATUSES = ("active", "retired")

VIEW_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("schema", FieldType.INTEGER),
    FieldSpec("id", FieldType.TEXT),
    FieldSpec("question", FieldType.TEXT),
    FieldSpec("created", FieldType.DATE),
    FieldSpec("status", FieldType.TEXT, choices=VIEW_STATUSES),
    FieldSpec("pass", FieldType.INTEGER),
    FieldSpec("decision_date", FieldType.DATE),
    FieldSpec("corpus_root", FieldType.TEXT, required=optional_field),
    FieldSpec("viewkit", FieldType.TEXT),
    FieldSpec(
        "decision",
        FieldType.TABLE,
        fields=(
            FieldSpec("statement", FieldType.TEXT),
            FieldSpec("actions", FieldType.TEXT_LIST),
            FieldSpec("commit_by", FieldType.DATE),
        ),
    ),
    FieldSpec(
        "base_rate",
        FieldType.TABLE,
        fields=(
            FieldSpec("reference_class", FieldType.TEXT),
            FieldSpec("summary", FieldType.TEXT),
            FieldSpec("claims", FieldType.TEXT_LIST),
            FieldSpec("forecast", FieldType.TEXT),
            FieldSpec("prior", FieldType.PROBABILITY_TABLE),
        ),
    ),
    FieldSpec(
        "interrupt",
        FieldType.TABLE,
        fields=(
            FieldSpec("probability_move", FieldType.NUMBER),
            FieldSpec("triggers", FieldType.BOOLEAN),
        ),
    ),
    FieldSpec(
        "gap",
        FieldType.TABLE_LIST,
        required=optional_field,
        fields=(
            FieldSpec("name", FieldType.TEXT),
            FieldSpec("effect", FieldType.TEXT),
        ),
    ),
)

_EVIDENCE_ONLY = required_when_field_is("kind", "evidence")
_ASSUMPTION_ONLY = required_when_field_is("kind", "assumption")

CLAIM_FIELDS: tuple[FieldSpec, ...] = (
    # Fields that every claim has.
    FieldSpec("id", FieldType.TEXT),
    FieldSpec("kind", FieldType.TEXT, choices=CLAIM_KINDS),
    FieldSpec("statement", FieldType.TEXT),
    FieldSpec("status", FieldType.TEXT, choices=CLAIM_STATUSES),
    FieldSpec("changed_pass", FieldType.INTEGER),
    FieldSpec("derived_pass", FieldType.INTEGER),
    FieldSpec("depends_on", FieldType.TEXT_LIST),
    FieldSpec(
        "defeater",
        FieldType.TABLE_LIST,
        required=optional_field,
        fields=(
            FieldSpec("kind", FieldType.TEXT, choices=DEFEATER_KINDS),
            FieldSpec("text", FieldType.TEXT),
            FieldSpec("status", FieldType.TEXT, choices=DEFEATER_STATUSES),
            FieldSpec(
                "answer",
                FieldType.TEXT,
                required=required_when_field_is("status", "answered", "accepted"),
            ),
            FieldSpec(
                "answered_by",
                FieldType.TEXT_LIST,
                required=required_when_field_is("status", "answered"),
            ),
            FieldSpec("raised_by", FieldType.TEXT_LIST, required=optional_field),
            FieldSpec("changed_pass", FieldType.INTEGER),
        ),
    ),
    # Evidence claims.
    FieldSpec(
        "evidence_type",
        FieldType.TEXT,
        required=_EVIDENCE_ONLY,
        choices=EVIDENCE_TYPES,
    ),
    FieldSpec("interested", FieldType.BOOLEAN, required=_EVIDENCE_ONLY),
    FieldSpec(
        "source",
        FieldType.TABLE,
        required=_EVIDENCE_ONLY,
        fields=(
            FieldSpec("id", FieldType.TEXT),
            FieldSpec("path", FieldType.TEXT),
            FieldSpec("location", FieldType.TEXT),
            FieldSpec("quote", FieldType.TEXT),
            FieldSpec("stake", FieldType.TEXT),
        ),
    ),
    FieldSpec(
        "clocks",
        FieldType.TABLE,
        required=_EVIDENCE_ONLY,
        fields=(
            FieldSpec("event", FieldType.CLOCK),
            FieldSpec("published", FieldType.CLOCK),
            FieldSpec("retrieved", FieldType.CLOCK),
        ),
    ),
    # Assumptions.
    FieldSpec("signpost", FieldType.TEXT, required=_ASSUMPTION_ONLY),
    FieldSpec("signpost_source", FieldType.TEXT, required=_ASSUMPTION_ONLY),
    FieldSpec(
        "trigger",
        FieldType.TABLE,
        required=_ASSUMPTION_ONLY,
        fields=(
            FieldSpec("op", FieldType.TEXT, choices=TRIGGER_OPERATORS),
            FieldSpec(
                "value",
                FieldType.NUMBER,
                required=required_when_field_is("op", *NUMERIC_TRIGGER_OPERATORS),
            ),
        ),
    ),
    FieldSpec("trigger_action", FieldType.TEXT, required=_ASSUMPTION_ONLY),
    FieldSpec("next_reading", FieldType.DATE, required=_ASSUMPTION_ONLY),
    FieldSpec("fired_pass", FieldType.INTEGER, required=_ASSUMPTION_ONLY),
    FieldSpec(
        "reading",
        FieldType.TABLE,
        required=optional_field,
        fields=(
            FieldSpec("value", FieldType.NUMBER_OR_BOOLEAN),
            FieldSpec("claim", FieldType.TEXT),
        ),
    ),
)

FORECAST_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("id", FieldType.TEXT),
    FieldSpec("kind", FieldType.TEXT, choices=FORECAST_KINDS),
    FieldSpec("question", FieldType.TEXT),
    FieldSpec(
        "outcomes",
        FieldType.TEXT_LIST,
        required=required_when_field_is("kind", "categorical"),
    ),
    FieldSpec("resolution_rule", FieldType.TEXT),
    FieldSpec("resolution_date", FieldType.DATE_OR_EMPTY),
    FieldSpec("resolution_source", FieldType.TEXT),
    FieldSpec("depends_on", FieldType.TEXT_LIST),
    FieldSpec("status", FieldType.TEXT, choices=FORECAST_STATUSES),
    FieldSpec("outcome", FieldType.TEXT),
    FieldSpec("resolved_on", FieldType.DATE_OR_EMPTY),
)

FORECAST_LOG_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("forecast", FieldType.TEXT),
    FieldSpec("date", FieldType.DATE),
    FieldSpec("pass", FieldType.INTEGER),
    FieldSpec("basis", FieldType.TEXT, choices=LOG_BASES),
    FieldSpec("p", FieldType.PROBABILITY),
    FieldSpec(
        "runs", FieldType.LIST, required=required_when_field_is("basis", "panel")
    ),
    FieldSpec("reason", FieldType.TEXT),
    FieldSpec("seats", FieldType.NONEMPTY_TEXT_LIST, required=optional_field),
)

QUESTION_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("id", FieldType.TEXT),
    FieldSpec("text", FieldType.TEXT),
    FieldSpec("scenario", FieldType.TEXT),
    FieldSpec("p_event", FieldType.NUMBER),
    FieldSpec("p_scenario_if_event", FieldType.NUMBER),
    FieldSpec("p_scenario_if_not", FieldType.NUMBER),
    FieldSpec("changes_action", FieldType.TEXT),
    FieldSpec("assumption", FieldType.TEXT, required=optional_field),
    FieldSpec(
        "runs",
        FieldType.TABLE,
        required=optional_field,
        fields=(
            FieldSpec("pass", FieldType.INTEGER),
            FieldSpec("low", FieldType.INTEGER),
            FieldSpec("high", FieldType.INTEGER),
        ),
    ),
    FieldSpec("tag", FieldType.TEXT, choices=QUESTION_TAGS),
    FieldSpec(
        "forecast",
        FieldType.TEXT,
        required=required_when_field_is("tag", "wait", "forecast"),
    ),
    FieldSpec("how", FieldType.TEXT, required=required_when_field_is("tag", "acquire")),
)

PASS_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("pass", FieldType.INTEGER),
    FieldSpec("date", FieldType.DATE),
    FieldSpec("kind", FieldType.TEXT, choices=PASS_KINDS),
    FieldSpec("outcome", FieldType.TEXT, choices=PASS_OUTCOMES),
    FieldSpec("evidence_horizon", FieldType.DATE),
    FieldSpec("summary", FieldType.TEXT),
    FieldSpec("new_sources", FieldType.TEXT_LIST),
    FieldSpec("changed_claims", FieldType.TEXT_LIST),
    FieldSpec("fired_triggers", FieldType.TEXT_LIST),
    FieldSpec("interrupt", FieldType.BOOLEAN),
    FieldSpec("corrections", FieldType.NONEMPTY_TEXT_LIST, required=optional_field),
)

SOURCE_INDEX_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("id", FieldType.TEXT),
    FieldSpec("file", FieldType.TEXT),
    FieldSpec("title", FieldType.TEXT),
    FieldSpec("url", FieldType.TEXT),
    FieldSpec("published", FieldType.CLOCK),
    FieldSpec("retrieved", FieldType.DATE),
    FieldSpec("sha256", FieldType.TEXT),
    FieldSpec("stake", FieldType.TEXT),
    FieldSpec("first_pass", FieldType.INTEGER),
)

MODEL_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("file", FieldType.TEXT),
    FieldSpec("inputs", FieldType.TEXT_LIST),
    FieldSpec("premises", FieldType.TEXT_LIST),
    FieldSpec("outputs", FieldType.TEXT_LIST),
)

READING_LOG_FIELDS: tuple[FieldSpec, ...] = (
    FieldSpec("pass", FieldType.INTEGER),
    FieldSpec("source", FieldType.TEXT),
    FieldSpec("reader", FieldType.TEXT),
    FieldSpec("scope", FieldType.TEXT),
    FieldSpec("claims", FieldType.INTEGER),
)


def is_partial_date(value: object) -> bool:
    """Return True for a clock date written YYYY-MM-DD, YYYY-MM or YYYY."""
    return parse_clock_end(value) is not None


def parse_clock_end(value: object) -> datetime.date | None:
    """Return the last day a clock date can mean ("2026-09" -> 2026-09-30).

    Accepts YYYY-MM-DD, YYYY-MM and YYYY; returns None for anything else,
    including "unknown".
    """
    if type(value) is datetime.date:
        return value
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return datetime.date.fromisoformat(value)
        if len(value) == 7 and value[4] == "-":
            year, month = int(value[:4]), int(value[5:])
            following = datetime.date(year + month // 12, month % 12 + 1, 1)
            return following - datetime.timedelta(days=1)
        if len(value) == 4 and value.isdigit():
            return datetime.date(int(value), 12, 31)
    except ValueError:
        return None
    return None


def parse_clock_start(value: object) -> datetime.date | None:
    """Return the first day a clock date can mean ("2026-09" -> 2026-09-01).

    Accepts YYYY-MM-DD, YYYY-MM and YYYY; returns None for anything else.
    """
    end = parse_clock_end(value)
    if end is None or not isinstance(value, str) or len(value) == 10:
        return end
    if len(value) == 7:
        return end.replace(day=1)
    return end.replace(month=1, day=1)


def _is_iso_date(value: object) -> bool:
    if type(value) is datetime.date:
        return True
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _as_number(value: object) -> float | None:
    """Return a finite int or float as a float; None for anything else."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _as_probability_table(value: object) -> dict[str, float] | None:
    """Return a table of outcome -> finite number; None for anything else."""
    if not isinstance(value, dict):
        return None
    table: dict[str, float] = {}
    for key, item in value.items():
        number = _as_number(item)
        if not isinstance(key, str) or number is None:
            return None
        table[key] = number
    return table


def _matches_field_type(value: object, field_type: FieldType) -> bool:
    match field_type:
        case FieldType.TEXT:
            return isinstance(value, str)
        case FieldType.INTEGER:
            return isinstance(value, int) and not isinstance(value, bool)
        case FieldType.NUMBER:
            return _as_number(value) is not None
        case FieldType.BOOLEAN:
            return isinstance(value, bool)
        case FieldType.DATE:
            return _is_iso_date(value)
        case FieldType.DATE_OR_EMPTY:
            return value == "" or _is_iso_date(value)
        case FieldType.CLOCK:
            return value == "unknown" or is_partial_date(value)
        case FieldType.NUMBER_OR_BOOLEAN:
            return isinstance(value, bool) or _as_number(value) is not None
        case FieldType.TEXT_LIST:
            return isinstance(value, list) and all(isinstance(v, str) for v in value)
        case FieldType.NONEMPTY_TEXT_LIST:
            return isinstance(value, list) and all(
                isinstance(v, str) and v.strip() for v in value
            )
        case FieldType.PROBABILITY:
            return read_log_probability(value) is not None
        case FieldType.PROBABILITY_TABLE:
            return _as_probability_table(value) is not None
        case FieldType.LIST:
            return isinstance(value, list)
        case FieldType.TABLE:
            return isinstance(value, dict)
        case FieldType.TABLE_LIST:
            return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _short_repr(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def validate_record_fields(
    record: Mapping[str, object],
    fields: Sequence[FieldSpec],
    file: str,
    subject: str,
    prefix: str = "",
) -> list[LintFinding]:
    """Check one record against its field schema: presence, type and choices.

    'subject' names the record in messages ("claim", "forecast 'f-x'");
    'prefix' is the dotted path of an enclosing table ("source.").
    """
    findings: list[LintFinding] = []
    for spec in fields:
        label = prefix + spec.name
        if spec.name not in record:
            if spec.required(record):
                findings.append(
                    LintFinding(
                        "field-missing",
                        file,
                        f"{subject} is missing required field {label}; add it.",
                    )
                )
            continue
        value = record[spec.name]
        if not _matches_field_type(value, spec.field_type):
            findings.append(
                LintFinding(
                    "field-type",
                    file,
                    f"{subject} field {label} must be {spec.field_type.value}; "
                    f"it is {_short_repr(value)}.",
                )
            )
            continue
        if spec.choices and value not in spec.choices:
            findings.append(
                LintFinding(
                    "field-value",
                    file,
                    f"{subject} field {label} is {_short_repr(value)}; "
                    f"use one of: {', '.join(spec.choices)}.",
                )
            )
        if spec.field_type is FieldType.TABLE and isinstance(value, dict):
            findings += validate_record_fields(
                value, spec.fields, file, subject, f"{label}."
            )
        elif spec.field_type is FieldType.TABLE_LIST and isinstance(value, list):
            for index, item in enumerate(value):
                findings += validate_record_fields(
                    item, spec.fields, file, subject, f"{label}[{index}]."
                )
    return findings


# ---------------------------------------------------------------------------
# Typed records.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BaseRate:
    """The view's reference class and the prior it gives the scenario forecast."""

    reference_class: str
    summary: str
    claims: tuple[str, ...]
    forecast: str
    prior: dict[str, float]


@dataclass(frozen=True)
class ViewConfig:
    """view.toml: identity, decision, base rate, interrupt rules and gaps."""

    schema: int
    id: str
    question: str
    created: str
    status: str
    pass_number: int  # the current pass, written "pass" in the file
    decision_date: str
    corpus_root: str | None  # base for claim source paths, relative to the package
    viewkit: str
    decision_statement: str
    decision_actions: tuple[str, ...]
    decision_commit_by: str  # the date the decision must be made
    base_rate: BaseRate
    probability_move: float
    triggers: bool
    gaps: tuple[tuple[str, str], ...]  # (name, effect)


@dataclass(frozen=True)
class ClaimSource:
    """The [source] table of an evidence claim."""

    id: str
    path: str  # relative to corpus_root, or "sources/<file>" inside the package
    location: str
    quote: str
    stake: str


@dataclass(frozen=True)
class ClaimClocks:
    """The [clocks] table of an evidence claim: YYYY-MM-DD, YYYY-MM, YYYY or unknown."""

    event: str
    published: str
    retrieved: str


@dataclass(frozen=True)
class Defeater:
    """One [[defeater]]: a known reason the claim could be false, and its status."""

    kind: str
    text: str
    status: str
    answer: str
    answered_by: tuple[str, ...]  # claims that answer it; graph dependencies
    # Claims that carry the evidence for the doubt. Graph dependencies, but not
    # premises: a broken one does not break the claim it doubts.
    raised_by: tuple[str, ...]
    changed_pass: int


@dataclass(frozen=True)
class AssumptionTrigger:
    """An assumption's trigger: op is <, <=, >, >= or occurs; no value for occurs."""

    op: str
    value: float | None


@dataclass(frozen=True)
class AssumptionReading:
    """An assumption's latest signpost reading and the evidence claim behind it."""

    value: float | bool | None  # a number, or true/false for an "occurs" trigger
    claim: str
    has_value: bool  # False when the value key is absent


@dataclass(frozen=True)
class Claim:
    """One claims/<id>.toml file."""

    file: str  # package-relative path, "claims/<name>.toml"
    id: str
    kind: str
    statement: str
    status: str
    changed_pass: int  # pass that last changed statement, status or defeaters
    derived_pass: int  # pass that last checked this claim against its dependencies
    depends_on: tuple[str, ...]
    defeaters: tuple[Defeater, ...]
    evidence_type: str
    interested: bool
    source: ClaimSource | None
    clocks: ClaimClocks | None
    signpost: str
    signpost_source: str
    trigger: AssumptionTrigger | None
    trigger_action: str
    next_reading: str
    fired_pass: int  # 0 until the trigger fires; then the pass in which it fired
    reading: AssumptionReading | None

    def graph_dependencies(self) -> tuple[str, ...]:
        """Return depends_on and every defeater's answered_by and raised_by, once each."""
        found = list(self.support_dependencies())
        for defeater in self.defeaters:
            found += [c for c in defeater.raised_by if c not in found]
        return tuple(found)

    def support_dependencies(self) -> tuple[str, ...]:
        """Return depends_on plus every defeater's answered_by, without repeats.

        These are the claims this one needs; raised_by claims are left out.
        """
        found = list(self.depends_on)
        for defeater in self.defeaters:
            found += [c for c in defeater.answered_by if c not in found]
        return tuple(found)


@dataclass(frozen=True)
class Forecast:
    """One [[forecast]] in forecasts.toml."""

    id: str
    kind: str
    question: str
    outcomes: tuple[str, ...]
    resolution_rule: str
    resolution_date: str
    resolution_source: str
    depends_on: tuple[str, ...]
    status: str
    outcome: str
    resolved_on: str


@dataclass(frozen=True)
class ForecastLogEntry:
    """One line of forecast-log.jsonl: a dated probability for one forecast."""

    file: str  # "forecast-log.jsonl:<line>"
    forecast: str
    date: str
    pass_number: int
    basis: str
    p: LogProbability
    runs: tuple[LogProbability, ...]
    reason: str
    seats: tuple[str, ...] | None = None  # the model seat of each run, when named


@dataclass(frozen=True)
class QuestionRuns:
    """Positions of two runs in one pass's scenario panel entry that disagreed."""

    pass_number: int
    low: int
    high: int


@dataclass(frozen=True)
class Question:
    """One [[question]] in questions.toml."""

    id: str
    text: str
    scenario: str
    p_event: float
    p_scenario_if_event: float
    p_scenario_if_not: float
    changes_action: str
    assumption: str | None  # None when the key is absent
    runs: QuestionRuns | None  # None when the key is absent
    tag: str
    forecast: str
    how: str


@dataclass(frozen=True)
class PassRecord:
    """One line of passes.jsonl: a build or maintain pass."""

    file: str  # "passes.jsonl:<line>"
    pass_number: int
    date: str
    kind: str
    outcome: str
    evidence_horizon: str
    summary: str
    new_sources: tuple[str, ...]
    changed_claims: tuple[str, ...]
    fired_triggers: tuple[str, ...]
    interrupt: bool
    # Statements the owner was told earlier that this pass found wrong.
    corrections: tuple[str, ...]


@dataclass(frozen=True)
class SourceIndexEntry:
    """One [[source]] in sources/index.toml: a snapshot kept inside the package."""

    id: str
    file: str  # file name inside sources/
    title: str
    url: str
    published: str
    retrieved: str
    sha256: str
    stake: str
    first_pass: int


@dataclass(frozen=True)
class ModelEntry:
    """One [[model]] in models/index.toml: a script and the claims it links."""

    file: str  # file name inside models/
    inputs: tuple[str, ...]  # claims whose values the script reads
    premises: tuple[str, ...]  # values or links the script sets by judgment
    outputs: tuple[str, ...]  # claims whose statements carry the script's results


@dataclass(frozen=True)
class ReadingLogEntry:
    """One line of reading-log.jsonl: one source that one pass read."""

    file: str  # "reading-log.jsonl:<line>"
    pass_number: int
    source: str
    reader: str
    scope: str
    claims: int  # accepted evidence items from the source in that pass


@dataclass
class ViewPackage:
    """A loaded view package; records that failed to parse are left out."""

    root: Path
    view: ViewConfig | None
    claims: dict[str, Claim]
    forecasts: dict[str, Forecast]
    forecast_log: list[ForecastLogEntry]
    questions: list[Question]
    passes: list[PassRecord]
    sources: list[SourceIndexEntry] | None  # None when the package has no sources/
    view_markdown: str | None
    load_findings: list[LintFinding]
    models: list[ModelEntry] | None = None  # None when the package has no models/
    reading_log: list[ReadingLogEntry] = field(default_factory=list)

    def latest_log_entry(self, forecast_id: str) -> ForecastLogEntry | None:
        """Return the last forecast-log.jsonl line for a forecast, or None."""
        entries = [e for e in self.forecast_log if e.forecast == forecast_id]
        return entries[-1] if entries else None

    def scenario_forecast(self) -> Forecast | None:
        """Return the categorical forecast named by view.toml [base_rate].forecast."""
        if self.view is None:
            return None
        forecast = self.forecasts.get(self.view.base_rate.forecast)
        if forecast is None or forecast.kind != "categorical":
            return None
        return forecast

    def current_scenario_probabilities(self) -> dict[str, float] | None:
        """Return the scenario forecast's latest probabilities, or None."""
        forecast = self.scenario_forecast()
        if forecast is None:
            return None
        entry = self.latest_log_entry(forecast.id)
        if entry is None or not isinstance(entry.p, dict):
            return None
        return entry.p


# ---------------------------------------------------------------------------
# Lenient readers: a value of the wrong type reads as an empty default, because
# validate_record_fields has already reported it.
# ---------------------------------------------------------------------------


def _text(record: Mapping[str, object], name: str) -> str:
    value = record.get(name)
    if isinstance(value, str):
        return value
    if isinstance(value, datetime.date):
        return value.isoformat()
    return ""


def _integer(record: Mapping[str, object], name: str) -> int:
    value = record.get(name)
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _number(record: Mapping[str, object], name: str) -> float:
    number = _as_number(record.get(name))
    return 0.0 if number is None else number


def _flag(record: Mapping[str, object], name: str) -> bool:
    return record.get(name) is True


def _text_list(record: Mapping[str, object], name: str) -> tuple[str, ...]:
    value = record.get(name)
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _table(record: Mapping[str, object], name: str) -> Mapping[str, object]:
    value = record.get(name)
    return value if isinstance(value, dict) else {}


def _table_list(record: Mapping[str, object], name: str) -> list[Mapping[str, object]]:
    value = record.get(name)
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def read_log_probability(value: object) -> LogProbability:
    """Read a forecast-log probability: a number, or outcome -> number, else None."""
    number = _as_number(value)
    if number is not None:
        return number
    return _as_probability_table(value)


# ---------------------------------------------------------------------------
# File readers.
# ---------------------------------------------------------------------------


def _file_missing_finding(relative: str) -> LintFinding:
    return LintFinding(
        "file-missing",
        relative,
        f"Required file {relative} is missing; create it as "
        "references/package-format.md describes.",
    )


def _read_toml(
    root: Path, relative: str, findings: list[LintFinding]
) -> dict[str, object] | None:
    path = root / relative
    if not path.is_file():
        findings.append(_file_missing_finding(relative))
        return None
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        findings.append(
            LintFinding(
                "toml-invalid", relative, f"TOML does not parse ({error}); fix it."
            )
        )
        return None


def _read_jsonl(
    root: Path, relative: str, findings: list[LintFinding]
) -> list[tuple[str, dict[str, object]]]:
    """Read a JSON Lines file as (file:line, object) pairs."""
    path = root / relative
    if not path.is_file():
        findings.append(_file_missing_finding(relative))
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append(
            LintFinding("jsonl-invalid", relative, "File is not UTF-8; rewrite it.")
        )
        return []
    records: list[tuple[str, dict[str, object]]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        location = f"{relative}:{number}"
        try:
            value = json.loads(line)
        except json.JSONDecodeError as error:
            findings.append(
                LintFinding(
                    "jsonl-invalid",
                    location,
                    f"Line is not valid JSON ({error}); write one JSON object "
                    "per line with no blank lines.",
                )
            )
            continue
        if not isinstance(value, dict):
            findings.append(
                LintFinding(
                    "jsonl-invalid",
                    location,
                    "Line is not a JSON object; write one object per line.",
                )
            )
            continue
        records.append((location, value))
    return records


# ---------------------------------------------------------------------------
# Record builders.
# ---------------------------------------------------------------------------


def _build_view(record: Mapping[str, object]) -> ViewConfig:
    decision = _table(record, "decision")
    base_rate = _table(record, "base_rate")
    interrupt = _table(record, "interrupt")
    corpus_root = record.get("corpus_root")
    return ViewConfig(
        schema=_integer(record, "schema"),
        id=_text(record, "id"),
        question=_text(record, "question"),
        created=_text(record, "created"),
        status=_text(record, "status"),
        pass_number=_integer(record, "pass"),
        decision_date=_text(record, "decision_date"),
        corpus_root=corpus_root if isinstance(corpus_root, str) else None,
        viewkit=_text(record, "viewkit"),
        decision_statement=_text(decision, "statement"),
        decision_actions=_text_list(decision, "actions"),
        decision_commit_by=_text(decision, "commit_by"),
        base_rate=BaseRate(
            reference_class=_text(base_rate, "reference_class"),
            summary=_text(base_rate, "summary"),
            claims=_text_list(base_rate, "claims"),
            forecast=_text(base_rate, "forecast"),
            prior=_as_probability_table(base_rate.get("prior")) or {},
        ),
        probability_move=_number(interrupt, "probability_move"),
        triggers=_flag(interrupt, "triggers"),
        gaps=tuple(
            (_text(gap, "name"), _text(gap, "effect"))
            for gap in _table_list(record, "gap")
        ),
    )


def _build_defeater(record: Mapping[str, object]) -> Defeater:
    return Defeater(
        kind=_text(record, "kind"),
        text=_text(record, "text"),
        status=_text(record, "status"),
        answer=_text(record, "answer"),
        answered_by=_text_list(record, "answered_by"),
        raised_by=_text_list(record, "raised_by"),
        changed_pass=_integer(record, "changed_pass"),
    )


def _build_claim_source(record: Mapping[str, object]) -> ClaimSource | None:
    if "source" not in record:
        return None
    source = _table(record, "source")
    return ClaimSource(
        id=_text(source, "id"),
        path=_text(source, "path"),
        location=_text(source, "location"),
        quote=_text(source, "quote"),
        stake=_text(source, "stake"),
    )


def _build_claim_clocks(record: Mapping[str, object]) -> ClaimClocks | None:
    if "clocks" not in record:
        return None
    clocks = _table(record, "clocks")
    return ClaimClocks(
        event=_text(clocks, "event"),
        published=_text(clocks, "published"),
        retrieved=_text(clocks, "retrieved"),
    )


def _build_trigger(record: Mapping[str, object]) -> AssumptionTrigger | None:
    if "trigger" not in record:
        return None
    trigger = _table(record, "trigger")
    return AssumptionTrigger(
        op=_text(trigger, "op"), value=_as_number(trigger.get("value"))
    )


def _build_reading(record: Mapping[str, object]) -> AssumptionReading | None:
    if "reading" not in record:
        return None
    reading = _table(record, "reading")
    raw_value = reading.get("value")
    value = raw_value if isinstance(raw_value, bool) else _as_number(raw_value)
    return AssumptionReading(
        value=value, claim=_text(reading, "claim"), has_value="value" in reading
    )


def build_claim(file: str, record: Mapping[str, object]) -> Claim:
    """Build a Claim from one parsed claim record; bad values read as defaults."""
    return Claim(
        file=file,
        id=_text(record, "id"),
        kind=_text(record, "kind"),
        statement=_text(record, "statement"),
        status=_text(record, "status"),
        changed_pass=_integer(record, "changed_pass"),
        derived_pass=_integer(record, "derived_pass"),
        depends_on=_text_list(record, "depends_on"),
        defeaters=tuple(
            _build_defeater(item) for item in _table_list(record, "defeater")
        ),
        evidence_type=_text(record, "evidence_type"),
        interested=_flag(record, "interested"),
        source=_build_claim_source(record),
        clocks=_build_claim_clocks(record),
        signpost=_text(record, "signpost"),
        signpost_source=_text(record, "signpost_source"),
        trigger=_build_trigger(record),
        trigger_action=_text(record, "trigger_action"),
        next_reading=_text(record, "next_reading"),
        fired_pass=_integer(record, "fired_pass"),
        reading=_build_reading(record),
    )


def _build_forecast(record: Mapping[str, object]) -> Forecast:
    return Forecast(
        id=_text(record, "id"),
        kind=_text(record, "kind"),
        question=_text(record, "question"),
        outcomes=_text_list(record, "outcomes"),
        resolution_rule=_text(record, "resolution_rule"),
        resolution_date=_text(record, "resolution_date"),
        resolution_source=_text(record, "resolution_source"),
        depends_on=_text_list(record, "depends_on"),
        status=_text(record, "status"),
        outcome=_text(record, "outcome"),
        resolved_on=_text(record, "resolved_on"),
    )


def _build_log_entry(file: str, record: Mapping[str, object]) -> ForecastLogEntry:
    runs = record.get("runs")
    seats = record.get("seats")
    return ForecastLogEntry(
        file=file,
        forecast=_text(record, "forecast"),
        date=_text(record, "date"),
        pass_number=_integer(record, "pass"),
        basis=_text(record, "basis"),
        p=read_log_probability(record.get("p")),
        runs=tuple(read_log_probability(run) for run in runs)
        if isinstance(runs, list)
        else (),
        reason=_text(record, "reason"),
        seats=_text_list(record, "seats") if isinstance(seats, list) else None,
    )


def _build_question_runs(record: Mapping[str, object]) -> QuestionRuns | None:
    if "runs" not in record:
        return None
    runs = _table(record, "runs")
    return QuestionRuns(
        pass_number=_integer(runs, "pass"),
        low=_integer(runs, "low"),
        high=_integer(runs, "high"),
    )


def _build_question(record: Mapping[str, object]) -> Question:
    assumption = record.get("assumption")
    return Question(
        id=_text(record, "id"),
        text=_text(record, "text"),
        scenario=_text(record, "scenario"),
        p_event=_number(record, "p_event"),
        p_scenario_if_event=_number(record, "p_scenario_if_event"),
        p_scenario_if_not=_number(record, "p_scenario_if_not"),
        changes_action=_text(record, "changes_action"),
        assumption=assumption if isinstance(assumption, str) else None,
        runs=_build_question_runs(record),
        tag=_text(record, "tag"),
        forecast=_text(record, "forecast"),
        how=_text(record, "how"),
    )


def _build_pass(file: str, record: Mapping[str, object]) -> PassRecord:
    return PassRecord(
        file=file,
        pass_number=_integer(record, "pass"),
        date=_text(record, "date"),
        kind=_text(record, "kind"),
        outcome=_text(record, "outcome"),
        evidence_horizon=_text(record, "evidence_horizon"),
        summary=_text(record, "summary"),
        new_sources=_text_list(record, "new_sources"),
        changed_claims=_text_list(record, "changed_claims"),
        fired_triggers=_text_list(record, "fired_triggers"),
        interrupt=_flag(record, "interrupt"),
        corrections=_text_list(record, "corrections"),
    )


def _build_source_entry(record: Mapping[str, object]) -> SourceIndexEntry:
    return SourceIndexEntry(
        id=_text(record, "id"),
        file=_text(record, "file"),
        title=_text(record, "title"),
        url=_text(record, "url"),
        published=_text(record, "published"),
        retrieved=_text(record, "retrieved"),
        sha256=_text(record, "sha256"),
        stake=_text(record, "stake"),
        first_pass=_integer(record, "first_pass"),
    )


# ---------------------------------------------------------------------------
# Section loaders.
# ---------------------------------------------------------------------------


def _duplicate_id_finding(file: str, kind: str, record_id: str) -> LintFinding:
    return LintFinding(
        "duplicate-id",
        file,
        f"{kind} id {record_id!r} is used more than once; give each a unique id.",
    )


def _load_view(root: Path, findings: list[LintFinding]) -> ViewConfig | None:
    record = _read_toml(root, VIEW_FILE, findings)
    if record is None:
        return None
    findings += validate_record_fields(record, VIEW_FIELDS, VIEW_FILE, "view.toml")
    return _build_view(record)


def _load_claims(root: Path, findings: list[LintFinding]) -> dict[str, Claim]:
    claims_dir = root / CLAIMS_DIR
    if not claims_dir.is_dir():
        findings.append(
            LintFinding(
                "file-missing",
                CLAIMS_DIR,
                "Required directory claims/ is missing; add one TOML file per claim.",
            )
        )
        return {}
    claims: dict[str, Claim] = {}
    for path in sorted(claims_dir.glob("*.toml")):
        relative = f"{CLAIMS_DIR}/{path.name}"
        record = _read_toml(root, relative, findings)
        if record is None:
            continue
        findings += validate_record_fields(record, CLAIM_FIELDS, relative, "claim")
        claim = build_claim(relative, record)
        if claim.id in claims:
            findings.append(_duplicate_id_finding(relative, "claim", claim.id))
            continue
        claims[claim.id] = claim
    return claims


def _load_table_list(
    root: Path,
    relative: str,
    table_name: str,
    fields: Sequence[FieldSpec],
    findings: list[LintFinding],
    name_key: str = "id",
) -> list[Mapping[str, object]]:
    """Read a TOML file holding one array of tables and validate every item.

    'name_key' is the field that names an item in messages.
    """
    record = _read_toml(root, relative, findings)
    if record is None:
        return []
    findings += validate_record_fields(
        record, (FieldSpec(table_name, FieldType.TABLE_LIST),), relative, relative
    )
    items = _table_list(record, table_name)
    for item in items:
        subject = f"{table_name} {_text(item, name_key)!r}"
        findings += validate_record_fields(item, fields, relative, subject)
    return items


def _load_forecasts(root: Path, findings: list[LintFinding]) -> dict[str, Forecast]:
    forecasts: dict[str, Forecast] = {}
    items = _load_table_list(
        root, FORECASTS_FILE, "forecast", FORECAST_FIELDS, findings
    )
    for item in items:
        forecast = _build_forecast(item)
        if forecast.id in forecasts:
            findings.append(
                _duplicate_id_finding(FORECASTS_FILE, "forecast", forecast.id)
            )
            continue
        forecasts[forecast.id] = forecast
    return forecasts


def _load_questions(root: Path, findings: list[LintFinding]) -> list[Question]:
    questions: list[Question] = []
    items = _load_table_list(
        root, QUESTIONS_FILE, "question", QUESTION_FIELDS, findings
    )
    for item in items:
        question = _build_question(item)
        if any(q.id == question.id for q in questions):
            findings.append(
                _duplicate_id_finding(QUESTIONS_FILE, "question", question.id)
            )
        questions.append(question)
    return questions


def _load_forecast_log(
    root: Path, findings: list[LintFinding]
) -> list[ForecastLogEntry]:
    entries: list[ForecastLogEntry] = []
    for location, record in _read_jsonl(root, FORECAST_LOG_FILE, findings):
        findings += validate_record_fields(
            record, FORECAST_LOG_FIELDS, location, "log entry"
        )
        if record.get("basis") == "analyst" and any(
            key in record for key in ("runs", "seats")
        ):
            findings.append(
                LintFinding(
                    "analyst-panel-fields",
                    location,
                    "An analyst entry has no runs or seats; omit both fields "
                    "and give the analyst's reasoning in reason.",
                )
            )
        entries.append(_build_log_entry(location, record))
    return entries


def _load_passes(root: Path, findings: list[LintFinding]) -> list[PassRecord]:
    passes: list[PassRecord] = []
    for location, record in _read_jsonl(root, PASSES_FILE, findings):
        findings += validate_record_fields(record, PASS_FIELDS, location, "pass")
        passes.append(_build_pass(location, record))
    return passes


def _load_sources(
    root: Path, findings: list[LintFinding]
) -> list[SourceIndexEntry] | None:
    if not (root / SOURCES_DIR).is_dir():
        return None
    entries: list[SourceIndexEntry] = []
    items = _load_table_list(
        root, SOURCES_INDEX_FILE, "source", SOURCE_INDEX_FIELDS, findings
    )
    for item in items:
        entry = _build_source_entry(item)
        if any(e.id == entry.id for e in entries):
            findings.append(
                _duplicate_id_finding(SOURCES_INDEX_FILE, "source", entry.id)
            )
            continue
        entries.append(entry)
    return entries


def _load_models(root: Path, findings: list[LintFinding]) -> list[ModelEntry] | None:
    """Read models/index.toml; None without models/, [] when the index is absent.

    An absent index is not a load error: the models/ lint rule then reports
    each script in models/ as having no entry.
    """
    if not (root / MODELS_DIR).is_dir():
        return None
    if not (root / MODELS_INDEX_FILE).is_file():
        return []
    items = _load_table_list(
        root, MODELS_INDEX_FILE, "model", MODEL_FIELDS, findings, name_key="file"
    )
    return [
        ModelEntry(
            file=_text(item, "file"),
            inputs=_text_list(item, "inputs"),
            premises=_text_list(item, "premises"),
            outputs=_text_list(item, "outputs"),
        )
        for item in items
    ]


def _load_reading_log(root: Path, findings: list[LintFinding]) -> list[ReadingLogEntry]:
    """Read reading-log.jsonl, an optional file; [] when it is absent."""
    if not (root / READING_LOG_FILE).is_file():
        return []
    entries: list[ReadingLogEntry] = []
    for location, record in _read_jsonl(root, READING_LOG_FILE, findings):
        findings += validate_record_fields(
            record, READING_LOG_FIELDS, location, "reading-log line"
        )
        entries.append(
            ReadingLogEntry(
                file=location,
                pass_number=_integer(record, "pass"),
                source=_text(record, "source"),
                reader=_text(record, "reader"),
                scope=_text(record, "scope"),
                claims=_integer(record, "claims"),
            )
        )
    return entries


def _load_view_markdown(root: Path, findings: list[LintFinding]) -> str | None:
    path = root / VIEW_MARKDOWN_FILE
    if not path.is_file():
        findings.append(_file_missing_finding(VIEW_MARKDOWN_FILE))
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def load_view_package(root: Path) -> ViewPackage:
    """Load every file of a view package; problems land in 'load_findings'."""
    findings: list[LintFinding] = []
    return ViewPackage(
        root=root,
        view=_load_view(root, findings),
        claims=_load_claims(root, findings),
        forecasts=_load_forecasts(root, findings),
        forecast_log=_load_forecast_log(root, findings),
        questions=_load_questions(root, findings),
        passes=_load_passes(root, findings),
        sources=_load_sources(root, findings),
        view_markdown=_load_view_markdown(root, findings),
        load_findings=findings,
        models=_load_models(root, findings),
        reading_log=_load_reading_log(root, findings),
    )
