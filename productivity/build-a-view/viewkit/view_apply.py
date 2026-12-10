"""Check reader proposals with the checker's rules, then apply a pass's decisions.

Usage:
    python3 view_apply.py check <package> <proposal.json>... [--staged DIR]
    python3 view_apply.py apply <package> <decisions.json> [--proposals <file>...]
                                [--staged DIR]

A proposal file is what one source reader writes; reader-brief.md gives its
shape. check runs the checker's own evidence-claim rules on every proposed
item (quote occurs exactly once, numbers in the quote, stake, clocks, field
types, defeater kinds, source index use, raised_by names claims), and also
reports an id already in the package or proposed twice, a bears_on that names
no claim or uses another relation, a sources_read entry without its
source_id, and an item whose source_id is not in its sources_read. It prints
one line per fault and exits 1 when any.
--staged is the folder that holds source snapshots no corpus holds yet; a
proposed sources/<file> path is read from it until apply copies the file.

apply writes the package. The decisions file is the record of what happened
to every proposal; apply fails, writing nothing, when any proposed evidence id
is neither accepted nor rejected. It takes the pass from view.toml, sets
changed_pass and derived_pass the way package-format.md requires, writes one
reading-log.jsonl line for each source in the proposals' sources_read (its
pass, source, readers, scope, and the number of evidence claims from it that
the pass added or changed), and
writes a file only when its content changes, so a second run changes nothing.
It replaces this pass's reading-log line of each source it writes and keeps
every other line, so give every apply of a pass all of the pass's proposal
files. A pass with no proposal, which only edits or re-derives claims, leaves
--proposals out:

    {
      "accept": ["c-new-fact"],
      "reject": {"c-only-supports": "supports c-x and answers no defeater"},
      "overrides": {"c-new-fact": {"interested": true,
                                   "defeaters": [{"kind": "stake", "text": "..."}]}},
      "sources": ["staged-file.txt"],
      "new_claims": [{"id": "c-inf-x", "kind": "inference", "statement": "...",
                      "depends_on": ["c-new-fact"],
                      "defeaters": [{"kind": "gap", "text": "..."}]}],
      "edits": {"c-old": {"statement": "...", "status": "contested",
                          "add_depends_on": ["c-new-fact"], "remove_depends_on": [],
                          "reading": {"value": 3.58, "claim": "c-new-fact"},
                          "next_reading": "2027-01-15",
                          "add_defeaters": [{"kind": "counter", "text": "...",
                                             "raised_by": ["c-new-fact"]}],
                          "change_defeaters": [{"match": "unique words of its text",
                                                "status": "answered", "answer": "...",
                                                "answered_by": ["c-new-fact"]}]}},
      "rederived": ["c-concl-x"]
    }

- accept / reject: proposed evidence ids; each reject has a reason.
- overrides: replace fields of an accepted proposal (any proposal field but id).
- sources: staged files to copy into sources/, indexed from the proposal's
  staged_sources entry with sha256 and first_pass.
- new_claims: inferences, assumptions and conclusions; defeaters as above.
  A defeater's raised_by lists the claims that carry the evidence for the
  doubt; it may also appear in a proposal's defeaters and in change_defeaters.
- edits: changes to claims already in the package. A defeater is named by
  whole words that occur in its text only. A list field of another shape is an
  error. A reading that meets the trigger sets
  fired_pass and changed_pass to the pass, and status "broken". Every edited claim is re-derived.
- rederived: claims re-checked with no change (derived_pass only).
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import datetime
import hashlib
import json
import math
import re
import shutil
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import tomllib
from view_graph import is_claim_changed, reading_meets_trigger
from view_lint_claims import (
    check_claim_graph,
    check_claim_identity,
    check_defeaters,
    check_evidence_claims,
)
from view_package import (
    CLAIM_FIELDS,
    CLAIMS_DIR,
    READING_LOG_FILE,
    SOURCE_INDEX_FIELDS,
    SOURCES_DIR,
    SOURCES_INDEX_FILE,
    Claim,
    LintFinding,
    SourceIndexEntry,
    ViewPackage,
    build_claim,
    load_view_package,
    validate_record_fields,
)

# A JSON object as read from a proposal or decisions file.
JsonObject = Mapping[str, object]

PROPOSAL_KEYS = frozenset(
    (
        "reader",
        "sources_read",
        "evidence",
        "staged_sources",
        "notes",
    )
)
EVIDENCE_ITEM_KEYS = frozenset(
    (
        "id",
        "statement",
        "evidence_type",
        "interested",
        "stake",
        "source_id",
        "path",
        "location",
        "quote",
        "event",
        "published",
        "retrieved",
        "defeaters",
        "bears_on",
    )
)
STAGED_SOURCE_KEYS = frozenset(
    ("file", "id", "title", "url", "published", "retrieved", "stake")
)
BEARS_ON_RELATIONS = ("supports", "contradicts", "narrows", "updates a reading")
DECISION_KEYS = frozenset(
    ("accept", "reject", "overrides", "sources", "new_claims", "edits", "rederived")
)
NEW_CLAIM_KEYS = frozenset(
    (
        "id",
        "kind",
        "statement",
        "status",
        "depends_on",
        "defeaters",
        "signpost",
        "signpost_source",
        "trigger",
        "trigger_action",
        "next_reading",
        "reading",
    )
)
EDIT_KEYS = frozenset(
    (
        "statement",
        "status",
        "add_depends_on",
        "remove_depends_on",
        "reading",
        "next_reading",
        "add_defeaters",
        "change_defeaters",
    )
)
DEFEATER_INPUT_KEYS = frozenset(
    ("kind", "text", "status", "answer", "answered_by", "raised_by")
)
DEFEATER_CHANGE_KEYS = frozenset(
    ("match", "text", "status", "answer", "answered_by", "raised_by")
)
# The defeater fields a change_defeaters entry may set.
DEFEATER_CHANGED_FIELDS = ("text", "status", "answer", "answered_by", "raised_by")
_STANDARD_TABLES = ("source", "clocks")  # written as [table]; others inline
# Proposal keys of an earlier kit, each with what to do in its place.
RETIRED_PROPOSAL_KEYS = {
    "bears_on_no_claim": (
        "bears_on_no_claim is no longer read; list each of those sources in "
        "sources_read with its source_id"
    ),
}


class DecisionError(ValueError):
    """A proposal or decisions file that apply cannot use as written."""


@dataclass(frozen=True)
class ProposalFault:
    """One fault in a proposal: the file, the item, and what to fix."""

    file: str
    item: str
    message: str


@dataclass(frozen=True)
class ProposalSet:
    """Every proposal file of a pass, read and indexed."""

    evidence: dict[str, tuple[str, JsonObject]]  # id -> (file, item)
    staged: dict[str, JsonObject]  # staged file name -> staged_sources entry
    reads: tuple[tuple[str, JsonObject], ...]  # (reader, sources_read entry)
    faults: tuple[ProposalFault, ...]  # shape faults found while reading


# ---------------------------------------------------------------------------
# Reading proposal files.
# ---------------------------------------------------------------------------


def _object_list(value: object) -> list[JsonObject] | None:
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        return None
    return value


def _unknown_keys(record: JsonObject, allowed: frozenset[str]) -> list[str]:
    return sorted(set(record) - allowed)


def _item_shape_faults(file: str, item: JsonObject) -> list[ProposalFault]:
    item_id = str(item.get("id", "?"))
    faults = [
        ProposalFault(file, item_id, f"unknown field {key!r}; see reader-brief.md")
        for key in _unknown_keys(item, EVIDENCE_ITEM_KEYS)
    ]
    for name, allowed in (
        ("defeaters", frozenset(("kind", "text", "raised_by"))),
        ("bears_on", frozenset(("claim", "relation", "why"))),
    ):
        entries = _object_list(item.get(name, []))
        if entries is None:
            faults.append(ProposalFault(file, item_id, f"{name} must be a list"))
            continue
        faults += [
            ProposalFault(file, item_id, f"{name} entry has unknown field {key!r}")
            for entry in entries
            for key in _unknown_keys(entry, allowed)
        ]
    return faults


def _sources_read(
    file: str, data: JsonObject, items: Sequence[JsonObject]
) -> tuple[list[tuple[str, JsonObject]], list[ProposalFault]]:
    """Return (reader, sources_read entry) pairs and the faults in them.

    Every entry names its source_id, and every item's source_id is among
    them, so that the reading log records each source the reader read.
    """
    entries = _object_list(data.get("sources_read", []))
    if entries is None:
        return [], [ProposalFault(file, "-", "sources_read is a list of objects")]
    reader = str(data.get("reader", ""))
    faults: list[ProposalFault] = []
    read_ids: set[str] = set()
    for entry in entries:
        source_id = entry.get("source_id")
        if isinstance(source_id, str) and source_id.strip():
            read_ids.add(source_id)
        else:
            faults.append(
                ProposalFault(
                    file,
                    str(entry.get("title", "-")),
                    "sources_read entry has no source_id; give the id of the "
                    "source read",
                )
            )
    for item in items:
        source_id = item.get("source_id")
        if isinstance(source_id, str) and source_id and source_id not in read_ids:
            faults.append(
                ProposalFault(
                    file,
                    str(item.get("id", "?")),
                    f"source_id {source_id!r} is not in sources_read; list each "
                    "source you read there",
                )
            )
    pairs = [(reader, e) for e in entries if str(e.get("source_id", "")).strip()]
    return pairs, faults


def read_proposals(paths: Sequence[Path]) -> ProposalSet:
    """Read proposal files; shape faults and repeated ids become faults."""
    evidence: dict[str, tuple[str, JsonObject]] = {}
    staged: dict[str, JsonObject] = {}
    reads: list[tuple[str, JsonObject]] = []
    faults: list[ProposalFault] = []
    for path in paths:
        file = str(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            faults.append(ProposalFault(file, "-", f"cannot read as JSON: {error}"))
            continue
        if not isinstance(data, dict):
            faults.append(ProposalFault(file, "-", "the file must hold one object"))
            continue
        faults += [
            ProposalFault(
                file,
                "-",
                RETIRED_PROPOSAL_KEYS.get(key, f"unknown top-level field {key!r}"),
            )
            for key in _unknown_keys(data, PROPOSAL_KEYS)
        ]
        items = _object_list(data.get("evidence", []))
        entries = _object_list(data.get("staged_sources", []))
        if items is None or entries is None:
            faults.append(
                ProposalFault(file, "-", "evidence and staged_sources are lists")
            )
            continue
        file_reads, read_faults = _sources_read(file, data, items)
        reads += file_reads
        faults += read_faults
        for entry in entries:
            name = str(entry.get("file", ""))
            faults += [
                ProposalFault(file, name, f"staged source has unknown field {key!r}")
                for key in _unknown_keys(entry, STAGED_SOURCE_KEYS)
            ]
            staged[name] = entry
        for item in items:
            faults += _item_shape_faults(file, item)
            item_id = str(item.get("id", ""))
            if item_id in evidence:
                faults.append(
                    ProposalFault(
                        file,
                        item_id,
                        f"id also proposed in {evidence[item_id][0]}; give each "
                        "item its own id",
                    )
                )
                continue
            evidence[item_id] = (file, item)
    return ProposalSet(evidence, staged, tuple(reads), tuple(faults))


# ---------------------------------------------------------------------------
# Building claim records.
# ---------------------------------------------------------------------------


def _defeater_record(entry: JsonObject, pass_number: int) -> dict[str, object]:
    record: dict[str, object] = {
        "kind": entry.get("kind"),
        "text": entry.get("text"),
        "status": entry.get("status", "open"),
        "answer": entry.get("answer", ""),
    }
    for key in ("answered_by", "raised_by"):
        if entry.get(key):
            record[key] = entry[key]
    record["changed_pass"] = pass_number
    return record


def _present(item: JsonObject, *keys: str) -> dict[str, object]:
    """Copy the keys the item has, so a missing one is reported, not invented."""
    return {key: item[key] for key in keys if key in item}


def evidence_claim_record(
    item: JsonObject, source_id: str, pass_number: int
) -> dict[str, object]:
    """Turn one proposed evidence item into a claims/<id>.toml record."""
    record: dict[str, object] = {
        **_present(item, "id"),
        "kind": "evidence",
        **_present(item, "statement"),
        "status": "holds",
        "changed_pass": pass_number,
        "derived_pass": pass_number,
        "depends_on": [],
        **_present(item, "evidence_type", "interested"),
        "source": {
            "id": source_id,
            **_present(item, "path", "location", "quote", "stake"),
        },
        "clocks": _present(item, "event", "published", "retrieved"),
    }
    defeaters = _object_list(item.get("defeaters", [])) or []
    if defeaters:
        record["defeater"] = [_defeater_record(d, pass_number) for d in defeaters]
    return record


def resolve_source_id(
    item: JsonObject, package: ViewPackage, staged: Mapping[str, JsonObject]
) -> str:
    """Return the item's source_id, or the index id of its sources/ file, or ""."""
    given = item.get("source_id")
    if isinstance(given, str) and given:
        return given
    path = item.get("path")
    if not isinstance(path, str) or not path.startswith(f"{SOURCES_DIR}/"):
        return ""
    name = path.removeprefix(f"{SOURCES_DIR}/")
    for entry in package.sources or []:
        if entry.file == name:
            return entry.id
    return str(staged.get(name, {}).get("id", ""))


def _staged_index_entry(entry: JsonObject, pass_number: int) -> SourceIndexEntry:
    return SourceIndexEntry(
        id=str(entry.get("id", "")),
        file=str(entry.get("file", "")),
        title=str(entry.get("title", "")),
        url=str(entry.get("url", "")),
        published=str(entry.get("published", "")),
        retrieved=str(entry.get("retrieved", "")),
        sha256="",
        stake=str(entry.get("stake", "")),
        first_pass=pass_number,
    )


# ---------------------------------------------------------------------------
# check: the checker's evidence rules on proposed items.
# ---------------------------------------------------------------------------


def _bears_on_faults(
    file: str, item: JsonObject, package: ViewPackage
) -> list[ProposalFault]:
    item_id = str(item.get("id", "?"))
    faults: list[ProposalFault] = []
    for entry in _object_list(item.get("bears_on", [])) or []:
        claim_id = entry.get("claim")
        if claim_id not in package.claims:
            faults.append(
                ProposalFault(
                    file, item_id, f"bears_on names {claim_id!r}, which is not a claim"
                )
            )
        if entry.get("relation") not in BEARS_ON_RELATIONS:
            faults.append(
                ProposalFault(
                    file,
                    item_id,
                    f"bears_on relation {entry.get('relation')!r} must be one of: "
                    f"{', '.join(BEARS_ON_RELATIONS)}",
                )
            )
    return faults


def find_evidence_faults(
    package: ViewPackage,
    items: Mapping[str, tuple[str, JsonObject]],
    staged: Mapping[str, JsonObject],
    staged_dir: Path | None,
) -> list[ProposalFault]:
    """Run the checker's evidence-claim rules on proposed items.

    Each item becomes the claim record apply would write, and goes through
    the field schema, check_claim_identity, check_evidence_claims and
    check_defeaters, as if it were already in the package. Staged sources
    count as indexed, and their files are read from staged_dir.
    """
    if package.view is None:
        return [ProposalFault(str(package.root), "-", "view.toml does not load")]
    pass_number = package.view.pass_number
    faults: list[ProposalFault] = []
    claims: dict[str, Claim] = {}
    files: dict[str, tuple[str, str]] = {}  # claim file -> (proposal file, id)
    for item_id, (file, item) in items.items():
        source_id = resolve_source_id(item, package, staged)
        if not source_id:
            faults.append(
                ProposalFault(file, item_id, "source_id is empty; give the source id")
            )
        record = evidence_claim_record(item, source_id, pass_number)
        claim_file = f"{CLAIMS_DIR}/{item_id}.toml"
        files[claim_file] = (file, item_id)
        faults += [
            ProposalFault(file, item_id, f"{f.rule}: {f.message}")
            for f in validate_record_fields(record, CLAIM_FIELDS, claim_file, "item")
        ]
        claims[item_id] = build_claim(claim_file, record)
    staged_entries = [_staged_index_entry(e, pass_number) for e in staged.values()]
    proposed = dataclasses.replace(
        package,
        claims=claims,
        sources=[*(package.sources or []), *staged_entries],
    )
    merged = dataclasses.replace(proposed, claims={**package.claims, **claims})
    findings: list[LintFinding] = [
        *check_claim_identity(proposed),
        *check_evidence_claims(proposed, staged_dir),
        *check_defeaters(merged),
        *check_claim_graph(merged),
    ]
    for finding in findings:
        if finding.file in files:
            file, item_id = files[finding.file]
            faults.append(
                ProposalFault(file, item_id, f"{finding.rule}: {finding.message}")
            )
    return faults


def _staged_file_faults(
    staged: Mapping[str, JsonObject], staged_dir: Path | None
) -> list[ProposalFault]:
    faults: list[ProposalFault] = []
    for name, entry in staged.items():
        where = str(entry.get("id", name))
        if staged_dir is None:
            faults.append(ProposalFault("--staged", where, "pass --staged DIR"))
        elif not (staged_dir / name).is_file():
            faults.append(
                ProposalFault(str(staged_dir), where, f"staged file {name!r} missing")
            )
    return faults


def check_proposals(
    package_dir: Path, proposal_paths: Sequence[Path], staged_dir: Path | None
) -> list[ProposalFault]:
    """Return every fault in the proposal files, checked against the package."""
    package = load_view_package(package_dir)
    proposals = read_proposals(proposal_paths)
    faults = list(proposals.faults)
    faults += _staged_file_faults(proposals.staged, staged_dir)
    for item_id, (file, item) in proposals.evidence.items():
        if item_id in package.claims:
            faults.append(ProposalFault(file, item_id, "id already in the package"))
        faults += _bears_on_faults(file, item, package)
    faults += find_evidence_faults(
        package, proposals.evidence, proposals.staged, staged_dir
    )
    return faults


# ---------------------------------------------------------------------------
# TOML writing: claim files and source index entries.
# ---------------------------------------------------------------------------

_BARE_KEY_CHARACTERS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
)


def _toml_key(key: str) -> str:
    bare = key and set(key) <= _BARE_KEY_CHARACTERS
    return key if bare else json.dumps(key, ensure_ascii=False)


def _toml_value(value: object) -> str:
    """Write one TOML value; raise DecisionError for a value TOML cannot hold."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise DecisionError(f"{value} is not a finite number")
        return repr(value)
    if isinstance(value, str):
        # JSON string escapes are TOML basic-string escapes; TOML also wants DEL.
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")
    if isinstance(value, datetime.date):
        return value.isoformat()
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        pairs = ", ".join(
            f"{_toml_key(k)} = {_toml_value(v)}" for k, v in value.items()
        )
        return "{ " + pairs + " }"
    raise DecisionError(f"cannot write {value!r} as TOML")


def _toml_lines(record: JsonObject) -> list[str]:
    return [f"{_toml_key(key)} = {_toml_value(value)}" for key, value in record.items()]


def format_claim_toml(record: JsonObject) -> str:
    """Write a claim record as claims/<id>.toml text that tomllib reads back."""
    order = [spec.name for spec in CLAIM_FIELDS]
    keys = sorted(record, key=lambda k: order.index(k) if k in order else len(order))
    scalars = {k: record[k] for k in keys if k not in (*_STANDARD_TABLES, "defeater")}
    lines = _toml_lines(scalars)
    for name in _STANDARD_TABLES:
        table = record.get(name)
        if isinstance(table, dict):
            lines += ["", f"[{name}]", *_toml_lines(table)]
    for defeater in _object_list(record.get("defeater", [])) or []:
        lines += ["", "[[defeater]]", *_toml_lines(defeater)]
    return "\n".join(lines) + "\n"


def format_source_entry(entry: SourceIndexEntry) -> str:
    """Write one sources/index.toml [[source]] entry."""
    record = {spec.name: getattr(entry, spec.name) for spec in SOURCE_INDEX_FIELDS}
    return "\n".join(["[[source]]", *_toml_lines(record)]) + "\n"


# ---------------------------------------------------------------------------
# apply: decisions into planned file writes.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PlannedWrite:
    """One file apply writes: new text, or a copy of a staged source."""

    path: Path
    text: str | None  # None for a copy
    copy_from: Path | None = None


@dataclass
class ApplyPlan:
    """Everything apply will write, and the errors that stop it."""

    writes: list[PlannedWrite] = dataclasses.field(default_factory=list)
    fired: list[str] = dataclasses.field(default_factory=list)
    errors: list[str] = dataclasses.field(default_factory=list)


def _string_list(value: object) -> list[str] | None:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        return None
    return value


def _is_plain_file_name(name: str) -> bool:
    """True for one file name: no folder part, so it stays in its folder."""
    return bool(name) and name not in (".", "..") and Path(name).name == name


def read_decisions(path: Path) -> JsonObject:
    """Read a decisions file; raise DecisionError when it is not usable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise DecisionError(f"cannot read {path} as JSON: {error}") from error
    if not isinstance(data, dict):
        raise DecisionError(f"{path} must hold one object")
    unknown = _unknown_keys(data, DECISION_KEYS)
    if unknown:
        raise DecisionError(f"{path} has unknown fields {unknown}")
    return data


def _decided_evidence(
    decisions: JsonObject, proposals: ProposalSet, plan: ApplyPlan
) -> list[str]:
    """Return accepted ids; every proposed id is accepted or rejected once."""
    accepted = _string_list(decisions.get("accept", []))
    rejected = decisions.get("reject", {})
    if accepted is None or not isinstance(rejected, dict):
        plan.errors.append("accept is a list of ids; reject maps each id to a reason")
        return []
    for item_id, reason in rejected.items():
        if not isinstance(reason, str) or not reason.strip():
            plan.errors.append(f"reject {item_id}: give the reason")
    both = sorted(set(accepted) & set(rejected))
    unknown = sorted((set(accepted) | set(rejected)) - set(proposals.evidence))
    undecided = sorted(set(proposals.evidence) - set(accepted) - set(rejected))
    if both:
        plan.errors.append(f"both accepted and rejected: {', '.join(both)}")
    if unknown:
        plan.errors.append(f"decided but not proposed: {', '.join(unknown)}")
    if undecided:
        plan.errors.append(
            f"neither accepted nor rejected: {', '.join(undecided)}; decide each "
            "proposed item"
        )
    return accepted


def _claim_text_write(
    package: ViewPackage, record: JsonObject, plan: ApplyPlan
) -> bool:
    """Plan a claim file write when its text differs; True when one is planned."""
    claim_id = str(record["id"])
    if not _is_plain_file_name(claim_id):
        plan.errors.append(
            f"{claim_id}: a claim id is one file name, with no folder part"
        )
        return False
    path = package.root / CLAIMS_DIR / f"{claim_id}.toml"
    try:
        text = format_claim_toml(record)
    except DecisionError as error:
        plan.errors.append(f"{claim_id}: {error}")
        return False
    current = path.read_text(encoding="utf-8") if path.is_file() else None
    if text == current:
        return False
    plan.writes.append(PlannedWrite(path, text))
    return True


def _new_in_this_pass(package: ViewPackage, claim_id: str, plan: ApplyPlan) -> bool:
    """True unless the id belongs to a claim an earlier pass wrote."""
    existing = package.claims.get(claim_id)
    pass_number = package.view.pass_number if package.view else 0
    if existing is not None and existing.changed_pass != pass_number:
        plan.errors.append(
            f"{claim_id} is already in the package from pass "
            f"{existing.changed_pass}; change it under edits"
        )
        return False
    return True


def _plan_sources(
    package: ViewPackage,
    decisions: JsonObject,
    proposals: ProposalSet,
    staged_dir: Path | None,
    plan: ApplyPlan,
) -> dict[str, JsonObject]:
    """Plan source copies and index entries; return the staged entries added."""
    names = _string_list(decisions.get("sources", []))
    if names is None:
        plan.errors.append("sources is a list of staged file names")
        return {}
    assert package.view is not None
    pass_number = package.view.pass_number
    indexed = {entry.file: entry for entry in package.sources or []}
    added: dict[str, JsonObject] = {}
    new_entries: list[str] = []
    for name in names:
        if not _is_plain_file_name(name):
            plan.errors.append(
                f"source {name}: a source is one file name, with no folder part"
            )
            continue
        staged = proposals.staged.get(name)
        source = staged_dir / name if staged_dir else None
        if staged is None or source is None or not source.is_file():
            plan.errors.append(
                f"source {name}: needs a staged_sources entry in a proposal and the "
                "file in --staged"
            )
            continue
        added[name] = staged
        entry = dataclasses.replace(
            _staged_index_entry(staged, pass_number),
            sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        )
        record = {spec.name: getattr(entry, spec.name) for spec in SOURCE_INDEX_FIELDS}
        plan.errors += [
            f"source {name}: {f.message}"
            for f in validate_record_fields(record, SOURCE_INDEX_FIELDS, name, "source")
        ]
        target = package.root / SOURCES_DIR / name
        if not target.is_file() or target.read_bytes() != source.read_bytes():
            plan.writes.append(PlannedWrite(target, None, source))
        if name not in indexed:
            new_entries.append(format_source_entry(entry))
        elif indexed[name] != entry:
            plan.errors.append(
                f"source {name}: sources/index.toml already lists it with other "
                "values; fix that entry by hand"
            )
    if new_entries:
        index = package.root / SOURCES_INDEX_FILE
        current = index.read_text(encoding="utf-8") if index.is_file() else ""
        blocks = [current.rstrip("\n")] if current.strip() else []
        plan.writes.append(PlannedWrite(index, "\n\n".join(blocks + new_entries)))
    return added


def _plan_evidence(
    package: ViewPackage,
    decisions: JsonObject,
    proposals: ProposalSet,
    added: Mapping[str, JsonObject],
    staged_dir: Path | None,
    plan: ApplyPlan,
) -> dict[str, str]:
    """Plan the accepted evidence claims; return each one's source id."""
    accepted = _decided_evidence(decisions, proposals, plan)
    overrides = decisions.get("overrides", {})
    if not isinstance(overrides, dict):
        plan.errors.append("overrides maps an accepted id to the fields it replaces")
        overrides = {}
    for item_id in sorted(set(overrides) - set(accepted)):
        plan.errors.append(f"overrides {item_id}: only accepted items take overrides")
    items: dict[str, tuple[str, JsonObject]] = {}
    for item_id in accepted:
        if item_id not in proposals.evidence or not _new_in_this_pass(
            package, item_id, plan
        ):
            continue
        file, item = proposals.evidence[item_id]
        change = overrides.get(item_id, {})
        if not isinstance(change, dict) or "id" in change:
            plan.errors.append(f"overrides {item_id}: an object without id")
            continue
        items[item_id] = (file, {**item, **change})
    # The checker's rules, with only the sources this decision adds as staged.
    plan.errors += [
        f"{f.item} ({f.file}): {f.message}"
        for f in find_evidence_faults(package, items, added, staged_dir)
    ]
    assert package.view is not None
    source_ids: dict[str, str] = {}
    for item_id, (_, item) in items.items():
        source_id = resolve_source_id(item, package, added)
        source_ids[item_id] = source_id
        record = evidence_claim_record(item, source_id, package.view.pass_number)
        _claim_text_write(package, record, plan)
    return source_ids


def _stamp_fired_trigger(record: dict[str, object], pass_number: int) -> bool:
    """A reading that meets its trigger fires it: fired_pass, broken, changed.

    Return True when this call fired the trigger.
    """
    claim = build_claim(f"{CLAIMS_DIR}/{record.get('id')}.toml", record)
    if (
        claim.kind != "assumption"
        or claim.fired_pass != 0
        or not reading_meets_trigger(claim)
    ):
        return False
    record["fired_pass"] = pass_number
    record["status"] = "broken"
    record["changed_pass"] = pass_number
    return True


def _plan_new_claims(
    package: ViewPackage, decisions: JsonObject, plan: ApplyPlan
) -> list[str]:
    entries = _object_list(decisions.get("new_claims", []))
    if entries is None:
        plan.errors.append("new_claims is a list of claim objects")
        return []
    assert package.view is not None
    pass_number = package.view.pass_number
    written: list[str] = []
    for entry in entries:
        claim_id = str(entry.get("id", ""))
        unknown = _unknown_keys(entry, NEW_CLAIM_KEYS)
        if unknown or entry.get("kind") == "evidence":
            plan.errors.append(
                f"new claim {claim_id}: unknown fields {unknown}, or kind evidence "
                "(evidence comes from a proposal)"
            )
            continue
        if not _new_in_this_pass(package, claim_id, plan):
            continue
        defeaters = _object_list(entry.get("defeaters", []))
        if defeaters is None:
            plan.errors.append(f"new claim {claim_id}: defeaters must be a list")
            continue
        record: dict[str, object] = {
            **{k: v for k, v in entry.items() if k != "defeaters"},
            "status": entry.get("status", "holds"),
            "changed_pass": pass_number,
            "derived_pass": pass_number,
            "depends_on": entry.get("depends_on", []),
        }
        if entry.get("kind") == "assumption":
            record["fired_pass"] = 0
        if defeaters:
            record["defeater"] = [_defeater_record(d, pass_number) for d in defeaters]
        fired = _stamp_fired_trigger(record, pass_number)
        plan.errors += [
            f"new claim {claim_id}: {f.message}"
            for f in validate_record_fields(record, CLAIM_FIELDS, claim_id, "claim")
        ]
        if _claim_text_write(package, record, plan) and fired:
            plan.fired.append(claim_id)
        written.append(claim_id)
    return written


def _change_defeater(
    defeaters: list[dict[str, object]],
    change: JsonObject,
    pass_number: int,
) -> str | None:
    """Apply one change_defeaters entry; return an error or None."""
    match = change.get("match")
    unknown = _unknown_keys(change, DEFEATER_CHANGE_KEYS)
    if unknown or not isinstance(match, str) or not match:
        return f"change_defeaters needs a non-empty match; unknown fields {unknown}"
    whole_words = re.compile(rf"(?<!\w){re.escape(match)}(?!\w)")
    hits = [d for d in defeaters if whole_words.search(str(d.get("text", "")))]
    if len(hits) != 1:
        return f"change_defeaters match {match!r} names {len(hits)} defeaters, not 1"
    defeater = hits[0]
    before = dict(defeater)
    for key in DEFEATER_CHANGED_FIELDS:
        if key in change:
            defeater[key] = change[key]
    if defeater != before:
        defeater["changed_pass"] = pass_number
    return None


def apply_claim_edit(
    record: JsonObject, edit: JsonObject, pass_number: int
) -> tuple[dict[str, object], list[str]]:
    """Return the edited claim record and any errors; never changes 'record'.

    changed_pass moves to the pass when the statement, status or defeaters
    changed (is_claim_changed, the checker's own test); derived_pass always
    does, because the edit re-checked the claim.
    """
    new = copy.deepcopy(dict(record))
    errors = [f"unknown edit field {key!r}" for key in _unknown_keys(edit, EDIT_KEYS)]
    for key in ("statement", "status", "reading", "next_reading"):
        if key in edit:
            new[key] = edit[key]
    depends_on = _string_list(new.get("depends_on", [])) or []
    added = _string_list(edit.get("add_depends_on", []))
    removed = _string_list(edit.get("remove_depends_on", []))
    new_defeaters = _object_list(edit.get("add_defeaters", []))
    changes = _object_list(edit.get("change_defeaters", []))
    # A list field of another shape is an error: read as empty, the edit
    # would be dropped while the claim was still stamped as re-derived.
    errors += [
        f"{key} must be a list of {members}"
        for key, value, members in (
            ("add_depends_on", added, "claim ids"),
            ("remove_depends_on", removed, "claim ids"),
            ("add_defeaters", new_defeaters, "defeater objects"),
            ("change_defeaters", changes, "change objects"),
        )
        if value is None
    ]
    added, removed = added or [], removed or []
    new["depends_on"] = [d for d in depends_on if d not in removed] + [
        d for d in added if d not in depends_on
    ]
    defeaters: list[dict[str, object]] = [
        dict(d) for d in _object_list(new.get("defeater", [])) or []
    ]
    for entry in new_defeaters or []:
        if not any(d.get("text") == entry.get("text") for d in defeaters):
            defeaters.append(_defeater_record(entry, pass_number))
    for change in changes or []:
        error = _change_defeater(defeaters, change, pass_number)
        if error:
            errors.append(error)
    if defeaters:
        new["defeater"] = defeaters
    file = f"{CLAIMS_DIR}/{record.get('id')}.toml"
    if is_claim_changed(build_claim(file, new), build_claim(file, record)):
        new["changed_pass"] = pass_number
    new["derived_pass"] = pass_number
    return new, errors


def _read_claim_record(package: ViewPackage, claim_id: str) -> dict[str, object]:
    path = package.root / package.claims[claim_id].file
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _plan_edits(
    package: ViewPackage,
    decisions: JsonObject,
    written_here: set[str],
    plan: ApplyPlan,
) -> None:
    edits = decisions.get("edits", {})
    rederived = _string_list(decisions.get("rederived", []))
    if not isinstance(edits, dict) or rederived is None:
        plan.errors.append("edits maps a claim id to its edit; rederived is a list")
        return
    assert package.view is not None
    pass_number = package.view.pass_number
    for claim_id in [*edits, *rederived]:
        if claim_id not in package.claims or claim_id in written_here:
            plan.errors.append(
                f"edit {claim_id}: not a claim from an earlier pass (change a new "
                "claim or an accepted proposal in its own entry)"
            )
    for claim_id, edit in edits.items():
        if claim_id not in package.claims or claim_id in written_here:
            continue
        if not isinstance(edit, dict):
            plan.errors.append(f"edit {claim_id}: must be an object")
            continue
        new, errors = apply_claim_edit(
            _read_claim_record(package, claim_id), edit, pass_number
        )
        fired = _stamp_fired_trigger(new, pass_number)
        if new.get("fired_pass") and new.get("status") != "broken":
            errors.append(
                "a fired assumption stays broken; its status cannot be "
                f"{new.get('status')!r}"
            )
        plan.errors += [f"edit {claim_id}: {e}" for e in errors]
        plan.errors += [
            f"edit {claim_id}: {f.message}"
            for f in validate_record_fields(new, CLAIM_FIELDS, claim_id, "claim")
        ]
        if _claim_text_write(package, new, plan) and fired:
            plan.fired.append(claim_id)
    for claim_id in rederived:
        if claim_id in package.claims and claim_id not in edits:
            record = _read_claim_record(package, claim_id)
            record["derived_pass"] = pass_number
            _claim_text_write(package, record, plan)


def _read_scope(entry: JsonObject) -> str:
    """Return what a reader read of one source, from its sources_read entry."""
    read = str(entry.get("read", "")).strip()
    skipped = str(entry.get("skipped", "")).strip()
    return f"{read}; skipped: {skipped}" if skipped else read


def _reading_log_key(line: str) -> tuple[int, str] | None:
    """Return (pass, source) of a reading-log line, or None when unreadable."""
    try:
        record = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(record, dict):
        return None
    pass_number, source = record.get("pass"), record.get("source")
    if not isinstance(pass_number, int) or not isinstance(source, str):
        return None
    return pass_number, source


def _plan_reading_log(
    package: ViewPackage,
    proposals: ProposalSet,
    accepted_sources: Mapping[str, str],
    plan: ApplyPlan,
) -> None:
    """Plan this pass's reading-log.jsonl line for each source the readers read.

    A line counts the evidence claims from its source that this pass added
    or changed: those in the package already, from an earlier apply of the
    pass, and those accepted now. It replaces this pass's earlier line for
    the same source; every other line stays.
    """
    assert package.view is not None
    pass_number = package.view.pass_number
    readers: dict[str, list[str]] = {}
    scopes: dict[str, list[str]] = {}
    for reader, entry in proposals.reads:
        source = str(entry.get("source_id"))
        scope = _read_scope(entry)
        for found, value in ((readers, reader), (scopes, scope)):
            values = found.setdefault(source, [])
            if value and value not in values:
                values.append(value)
    if not readers:
        return
    used: dict[str, set[str]] = {}
    for claim in package.claims.values():
        if claim.source is not None and claim.changed_pass == pass_number:
            used.setdefault(claim.source.id, set()).add(claim.id)
    for claim_id, source in accepted_sources.items():
        used.setdefault(source, set()).add(claim_id)
    new_lines = {
        source: json.dumps(
            {
                "pass": pass_number,
                "source": source,
                "reader": "; ".join(readers[source]),
                "scope": "; ".join(scopes[source]),
                "claims": len(used.get(source, ())),
            },
            ensure_ascii=False,
        )
        for source in readers
    }
    path = package.root / READING_LOG_FILE
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    kept: list[str] = []
    this_pass = dict(new_lines)
    for line in current.splitlines():
        key = _reading_log_key(line)
        if key is not None and key[0] == pass_number:
            this_pass.setdefault(key[1], line)
        else:
            kept.append(line)
    lines = kept + [this_pass[source] for source in sorted(this_pass)]
    text = "".join(line + "\n" for line in lines)
    if text != current:
        plan.writes.append(PlannedWrite(path, text))


def _pass_already_logged(package: ViewPackage) -> str | None:
    if package.view is None:
        return "view.toml does not load; fix it first"
    current = package.view.pass_number
    if package.passes and package.passes[-1].pass_number >= current:
        return (
            f"view.toml pass {current} already has its passes.jsonl line; set pass "
            f"to {current + 1} before applying (if this pass is closed, remove its "
            "line, apply, and run view_graph.py close again)"
        )
    return None


def plan_decisions(
    package_dir: Path,
    decisions_path: Path,
    proposal_paths: Sequence[Path],
    staged_dir: Path | None,
) -> ApplyPlan:
    """Work out every write the decisions ask for, and every error."""
    package = load_view_package(package_dir)
    plan = ApplyPlan()
    logged = _pass_already_logged(package)
    if logged:
        plan.errors.append(logged)
        return plan
    try:
        decisions = read_decisions(decisions_path)
    except DecisionError as error:
        plan.errors.append(str(error))
        return plan
    proposals = read_proposals(proposal_paths)
    plan.errors += [f"{f.file} {f.item}: {f.message}" for f in proposals.faults]
    added = _plan_sources(package, decisions, proposals, staged_dir, plan)
    accepted_sources = _plan_evidence(
        package, decisions, proposals, added, staged_dir, plan
    )
    _plan_reading_log(package, proposals, accepted_sources, plan)
    new_ids = _plan_new_claims(package, decisions, plan)
    accepted = _string_list(decisions.get("accept", [])) or []
    _plan_edits(package, decisions, {*accepted, *new_ids}, plan)
    return plan


def write_planned_files(plan: ApplyPlan) -> None:
    """Write every planned file; call only when the plan has no errors."""
    for write in plan.writes:
        write.path.parent.mkdir(parents=True, exist_ok=True)
        if write.copy_from is not None:
            shutil.copyfile(write.copy_from, write.path)
        elif write.text is not None:
            write.path.write_text(write.text, encoding="utf-8")


# ---------------------------------------------------------------------------
# CLI.
# ---------------------------------------------------------------------------


def _run_check(args: argparse.Namespace) -> int:
    faults = check_proposals(args.package, args.proposals, args.staged)
    for fault in faults:
        print(f"{fault.file}: {fault.item}: {fault.message}")
    if faults:
        print(f"{len(faults)} fault(s)")
        return 1
    print("0 faults: every proposed item passes the checker's evidence rules")
    return 0


def _run_apply(args: argparse.Namespace) -> int:
    plan = plan_decisions(args.package, args.decisions, args.proposals, args.staged)
    if plan.errors:
        for error in plan.errors:
            print(error)
        print(f"{len(plan.errors)} error(s); nothing was written")
        return 1
    write_planned_files(plan)
    for write in plan.writes:
        print(f"wrote {write.path}")
    for claim_id in plan.fired:
        print(f"trigger fired: {claim_id} (fired_pass set, status broken)")
    print(f"{len(plan.writes)} file(s) written; run view_lint.py next")
    return 0


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    check_parser = commands.add_parser("check", help="check proposal files")
    check_parser.add_argument("package", type=Path)
    check_parser.add_argument("proposals", type=Path, nargs="+")
    check_parser.add_argument("--staged", type=Path, help="staged source folder")
    apply_parser = commands.add_parser("apply", help="apply a decisions file")
    apply_parser.add_argument("package", type=Path)
    apply_parser.add_argument("decisions", type=Path)
    apply_parser.add_argument(
        "--proposals",
        type=Path,
        nargs="*",
        default=[],
        help="every proposal file of the pass; none when the pass has no proposal",
    )
    apply_parser.add_argument("--staged", type=Path, help="staged source folder")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the view_apply CLI; return the process exit code."""
    args = _build_argument_parser().parse_args(argv)
    if not args.package.is_dir():
        print(f"Not a directory: {args.package}", file=sys.stderr)
        return 2
    return _run_check(args) if args.command == "check" else _run_apply(args)


if __name__ == "__main__":
    sys.exit(main())
