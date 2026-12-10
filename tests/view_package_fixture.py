"""Build a small valid view package in a temporary directory, and edit it.

The package (id "test-view") has three evidence claims (c-e1, c-e2, c-e3), one
inference (c-i1), one load-bearing vulnerable assumption (c-a1), one
conclusion (c-k1), a categorical scenario forecast (f-scenarios) with a
base-rate and a panel entry, one binary forecast (f-binary), two questions and
one local source snapshot (sources/fund-letter.txt). The other two sources sit
in a corpus directory next to the package's parent, reached by corpus_root.

Hand-computed values used by the tests:
- A panel needs five runs, so each panel lists three runs twice (six runs);
  repeating every run leaves both means unchanged.
- Scenario panel runs (0.4, 0.4, 0.2), (0.1, 0.4, 0.5), (0.4, 0.4, 0.2):
  geometric means cbrt(0.016) = 0.2520, 0.4, cbrt(0.02) = 0.2714; normalized
  by 0.9234 they give glut 0.273, split 0.433, shortage 0.294.
- Binary panel runs 0.5, 0.8, 0.8: log-odds 0, ln 4, ln 4; mean ln(4) * 2/3;
  p = 1 / (1 + 4 ** (-2/3)) = 0.716. The plain mean would be 0.700.
- Question q-prices-hold: 0.5 * 0.5 + 0.5 * 0.088 = 0.294 (shortage);
  value 0.5 * 0.206 + 0.5 * 0.206 = 0.206.
- Question q-supply-pipeline: 0.2 * 0.473 + 0.8 * 0.223 = 0.273 (glut);
  value 0.2 * 0.2 + 0.8 * 0.05 = 0.08.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

VIEWKIT_DIR = (
    Path(__file__).resolve().parents[1] / "productivity" / "build-a-view" / "viewkit"
)
PACKAGE_ID = "test-view"
ACTION_AMORTIZE = "Prefer amortizing debt inside an investment-grade lease"
ACTION_AVOID_REFINANCING = "Avoid debt that needs refinancing after 2030"


def load_viewkit_module(name: str) -> ModuleType:
    """Import one viewkit module the way its CLI does: from its own directory."""
    if str(VIEWKIT_DIR) not in sys.path:
        sys.path.insert(0, str(VIEWKIT_DIR))
    return importlib.import_module(name)


VIEW_TOML = f"""schema = 1
id = "{PACKAGE_ID}"
question = "Does AI datacenter capacity end in a glut or a shortage?"
created = "2026-12-09"
status = "active"
pass = 1
decision_date = "2028-12-31"
corpus_root = "../../corpus"
viewkit = "../viewkit"

[decision]
statement = "How much refinancing risk to accept."
actions = ["{ACTION_AMORTIZE}", "{ACTION_AVOID_REFINANCING}"]
commit_by = "2027-06-30"

[base_rate]
reference_class = "Capital-spending booms since 1990"
summary = "In 4 of 6 cases capacity exceeded demand."
claims = ["c-e3"]
forecast = "f-scenarios"
prior = {{ glut = 0.45, split = 0.35, shortage = 0.20 }}

[interrupt]
probability_move = 0.10
triggers = true

[[gap]]
name = "Paid price series"
effect = "The public index is used instead."
"""

CLAIM_E1 = """id = "c-e1"
kind = "evidence"
statement = "The GPU rental index stood at 3.57 dollars per hour."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = []
evidence_type = "measured"
interested = false

[source]
id = "corpus:rental-survey"
path = "reports/rental-survey.md"
location = "paragraph 2"
quote = '''the rental index
printed 3.57 dollars per GPU-hour'''
stake = "none known"

[clocks]
event = "2026-12-01"
published = "2026-12-02"
retrieved = "2026-12-09"
"""

CLAIM_E2 = """id = "c-e2"
kind = "evidence"
statement = "The fund says 205 GW of load is signed."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = []
evidence_type = "reported"
interested = true

[source]
id = "web:fund-letter"
path = "sources/fund-letter.txt"
location = "page 1"
quote = '''signed load of 205 GW'''
stake = "The fund owns datacenter assets."

[clocks]
event = "2026-11"
published = "2026-12-01"
retrieved = "2026-12-09"

[[defeater]]
kind = "stake"
text = "The fund gains if readers believe demand is strong."
status = "open"
changed_pass = 1
"""

CLAIM_E3 = """id = "c-e3"
kind = "evidence"
statement = "Capacity exceeded demand in 4 of 6 past booms within 5 years."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = []
evidence_type = "measured"
interested = false

[source]
id = "corpus:boom-history"
path = "reports/boom-history.md"
location = "table 1"
quote = '''In 4 of 6 cases capacity exceeded demand within 5 years'''
stake = "none known"

[clocks]
event = "2025"
published = "2026-01-15"
retrieved = "2026-12-09"
"""

CLAIM_I1 = """id = "c-i1"
kind = "inference"
statement = "Signed demand is large next to current rental prices."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = ["c-e1", "c-e2"]

[[defeater]]
kind = "denominator"
text = "Signed load is not built load."
status = "open"
changed_pass = 1
"""

CLAIM_A1 = f"""id = "c-a1"
kind = "assumption"
statement = "Rental prices stay above the refinancing threshold."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = []
signpost = "GPU rental index, dollars per hour"
signpost_source = "https://example.com/rental-index"
trigger = {{ op = "<", value = 2.80 }}
trigger_action = "{ACTION_AVOID_REFINANCING}"
next_reading = "2027-01-15"
fired_pass = 0
reading = {{ value = 3.57, claim = "c-e1" }}

[[defeater]]
kind = "counter"
text = "New supply could push prices down fast."
status = "open"
changed_pass = 1
"""

CLAIM_K1 = """id = "c-k1"
kind = "conclusion"
statement = "Accept refinancing risk only inside investment-grade leases."
status = "holds"
changed_pass = 1
derived_pass = 1
depends_on = ["c-i1", "c-a1"]

[[defeater]]
kind = "segment"
text = "The pattern may not hold for this boom."
status = "answered"
answer = "Past booms show the same pattern."
answered_by = ["c-e3"]
changed_pass = 1
"""

FORECASTS_TOML = """[[forecast]]
id = "f-scenarios"
kind = "categorical"
question = "Which scenario describes AI compute on 2028-12-31?"
outcomes = ["glut", "split", "shortage"]
resolution_rule = "glut: the index is below 1.50 on the resolution date; shortage: above 4.00; split: otherwise"
resolution_date = "2028-12-31"
resolution_source = "Public GPU rental index"
depends_on = ["c-k1"]
status = "open"
outcome = ""
resolved_on = ""

[[forecast]]
id = "f-binary"
kind = "binary"
question = "Is the rental index above 3.00 on 2027-03-31?"
resolution_rule = "yes when the index is above 3.00 on 2027-03-31"
resolution_date = "2027-03-31"
resolution_source = "Public GPU rental index"
depends_on = ["c-e1"]
status = "open"
outcome = ""
resolved_on = ""
"""

SCENARIO_PRIOR = {"glut": 0.45, "split": 0.35, "shortage": 0.20}
SCENARIO_PANEL_RUNS = [
    {"glut": 0.4, "split": 0.4, "shortage": 0.2},
    {"glut": 0.1, "split": 0.4, "shortage": 0.5},
    {"glut": 0.4, "split": 0.4, "shortage": 0.2},
] * 2
SCENARIO_PANEL_P = {"glut": 0.273, "split": 0.433, "shortage": 0.294}
BINARY_PANEL_RUNS = [0.5, 0.8, 0.8] * 2
BINARY_PANEL_P = 0.716

FORECAST_LOG_ENTRIES: list[dict[str, object]] = [
    {
        "forecast": "f-scenarios",
        "date": "2026-12-09",
        "pass": 1,
        "basis": "base-rate",
        "p": SCENARIO_PRIOR,
        "reason": "Prior from the reference class.",
    },
    {
        "forecast": "f-scenarios",
        "date": "2026-12-09",
        "pass": 1,
        "basis": "panel",
        "runs": SCENARIO_PANEL_RUNS,
        "p": SCENARIO_PANEL_P,
        "reason": "Six independent runs, pooled.",
    },
    {
        "forecast": "f-binary",
        "date": "2026-12-09",
        "pass": 1,
        "basis": "panel",
        "runs": BINARY_PANEL_RUNS,
        "p": BINARY_PANEL_P,
        "reason": "Six independent runs, pooled in log-odds.",
    },
]

QUESTION_PRICES_HOLD = f"""[[question]]
id = "q-prices-hold"
text = "Is the rental index above 3.00 on 2027-03-31?"
scenario = "shortage"
p_event = 0.5
p_scenario_if_event = 0.5
p_scenario_if_not = 0.088
changes_action = "{ACTION_AVOID_REFINANCING}"
assumption = "c-a1"
tag = "wait"
forecast = "f-binary"
how = ""
"""

QUESTION_SUPPLY_PIPELINE = """[[question]]
id = "q-supply-pipeline"
text = "How much new supply is under construction?"
scenario = "glut"
p_event = 0.2
p_scenario_if_event = 0.473
p_scenario_if_not = 0.223
changes_action = ""
runs = { pass = 1, low = 0, high = 1 }
tag = "acquire"
forecast = ""
how = "Read the utility interconnection filings."
"""

PASS_BUILD: dict[str, object] = {
    "pass": 1,
    "date": "2026-12-09",
    "kind": "build",
    "outcome": "built",
    "evidence_horizon": "2026-12-09",
    "new_sources": [],
    "changed_claims": [],
    "fired_triggers": [],
    "interrupt": True,
    "summary": "First build.",
}

FUND_LETTER = "Fund letter.\nWe count signed load of 205 GW across our markets.\n"
RENTAL_SURVEY = (
    "Survey notes.\n\nOn 1 December the rental   index printed 3.57 dollars per\n"
    "GPU-hour, the survey said.\n"
)
BOOM_HISTORY = (
    "Boom history.\nIn 4 of 6 cases capacity exceeded demand within 5 years of "
    "peak spending.\n"
)
VIEW_MD = "# Test view\n\n## What changed\n\nFirst build.\n"


def jsonl_text(records: list[dict[str, object]]) -> str:
    """Return records as JSON Lines text, one object per line."""
    return "".join(json.dumps(record) + "\n" for record in records)


def source_index_entry(
    source_id: str, file_name: str, content: str, pass_number: int
) -> str:
    """Return one sources/index.toml [[source]] entry for a snapshot file."""
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return f"""[[source]]
id = "{source_id}"
file = "{file_name}"
title = "{file_name}"
url = "https://example.com/{file_name}"
published = "2026-12-01"
retrieved = "2026-12-09"
sha256 = "{digest}"
stake = "none known"
first_pass = {pass_number}
"""


def write_valid_view_package(parent: Path, slot: str = "base") -> Path:
    """Write the valid package to parent/slot/test-view; return its path.

    The corpus lives at parent/corpus so that corpus_root "../../corpus"
    resolves from every slot.
    """
    corpus = parent / "corpus" / "reports"
    corpus.mkdir(parents=True, exist_ok=True)
    (corpus / "rental-survey.md").write_text(RENTAL_SURVEY, encoding="utf-8")
    (corpus / "boom-history.md").write_text(BOOM_HISTORY, encoding="utf-8")
    package = parent / slot / PACKAGE_ID
    files = {
        "view.toml": VIEW_TOML,
        "VIEW.md": VIEW_MD,
        "claims/c-e1.toml": CLAIM_E1,
        "claims/c-e2.toml": CLAIM_E2,
        "claims/c-e3.toml": CLAIM_E3,
        "claims/c-i1.toml": CLAIM_I1,
        "claims/c-a1.toml": CLAIM_A1,
        "claims/c-k1.toml": CLAIM_K1,
        "forecasts.toml": FORECASTS_TOML,
        "forecast-log.jsonl": jsonl_text(FORECAST_LOG_ENTRIES),
        "questions.toml": QUESTION_PRICES_HOLD + "\n" + QUESTION_SUPPLY_PIPELINE,
        "passes.jsonl": jsonl_text([PASS_BUILD]),
        "sources/fund-letter.txt": FUND_LETTER,
        "sources/index.toml": source_index_entry(
            "web:fund-letter", "fund-letter.txt", FUND_LETTER, 1
        ),
    }
    for relative, content in files.items():
        path = package / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return package


def replace_in_file(package: Path, relative: str, old: str, new: str) -> None:
    """Replace the single occurrence of old with new in one package file."""
    path = package / relative
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise AssertionError(f"Expected one {old!r} in {relative}, found {count}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def append_to_file(package: Path, relative: str, text: str) -> None:
    """Append text to one package file."""
    path = package / relative
    path.write_text(path.read_text(encoding="utf-8") + text, encoding="utf-8")


def edit_jsonl_line(
    package: Path,
    relative: str,
    line_number: int,
    change: Callable[[dict[str, object]], None],
) -> None:
    """Apply change to the JSON object on one line (1-based) of a JSONL file."""
    path = package / relative
    lines = path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[line_number - 1])
    change(record)
    lines[line_number - 1] = json.dumps(record)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def append_jsonl(package: Path, relative: str, record: dict[str, object]) -> None:
    """Append one JSON object as a new line of a JSONL file."""
    append_to_file(package, relative, json.dumps(record) + "\n")


PASS_TWO_DATE = "2026-12-16"


def advance_to_pass_two(
    package: Path,
    outcome: str = "updated",
    changed_claims: list[str] | None = None,
    new_sources: list[str] | None = None,
) -> None:
    """Start maintain pass 2: set view.toml pass = 2 and log the pass line."""
    replace_in_file(package, "view.toml", "pass = 1", "pass = 2")
    append_jsonl(
        package,
        "passes.jsonl",
        {
            "pass": 2,
            "date": PASS_TWO_DATE,
            "kind": "maintain",
            "outcome": outcome,
            "evidence_horizon": PASS_TWO_DATE,
            "new_sources": new_sources or [],
            "changed_claims": changed_claims or [],
            "fired_triggers": [],
            "interrupt": False,
            "summary": "Maintain pass.",
        },
    )
