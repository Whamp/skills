"""Tests for view_apply.py: checking proposals and applying a pass's decisions."""

from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from view_package_fixture import (
    ACTION_AVOID_REFINANCING,
    append_jsonl,
    load_viewkit_module,
    replace_in_file,
    write_valid_view_package,
)

view_apply = load_viewkit_module("view_apply")
view_graph = load_viewkit_module("view_graph")
view_lint = load_viewkit_module("view_lint")
view_package = load_viewkit_module("view_package")

STAGED_FILE = "market-note.txt"
STAGED_TEXT = (
    "Market note, 15 December 2026.\n"
    "On 14 December the rental index printed 3.10 dollars per GPU-hour.\n"
    "We expect more supply next year.\n"
)
READING_ITEM: dict[str, object] = {
    "id": "c-e4",
    "statement": "The rental index printed 3.10 dollars per GPU-hour on 14 December.",
    "evidence_type": "measured",
    "interested": False,
    "stake": "none known",
    "source_id": "web:market-note",
    "path": f"sources/{STAGED_FILE}",
    "location": "line 2",
    "quote": "On 14 December the rental index printed 3.10 dollars per GPU-hour.",
    "event": "2026-12-14",
    "published": "2026-12-15",
    "retrieved": "2026-12-15",
    "defeaters": [{"kind": "date", "text": "One daily print is not a trend."}],
    "bears_on": [
        {"claim": "c-a1", "relation": "updates a reading", "why": "New value."}
    ],
}
SUPPORT_ITEM: dict[str, object] = {
    **READING_ITEM,
    "id": "c-e5",
    "statement": "The note expects more supply next year.",
    "evidence_type": "forecast",
    "quote": "We expect more supply next year.",
    "location": "line 3",
    "event": "2027",
    "defeaters": [],
    "bears_on": [{"claim": "c-i1", "relation": "supports", "why": "Supply."}],
}
NEW_INFERENCE: dict[str, object] = {
    "id": "c-i2",
    "kind": "inference",
    "statement": "The index fell from 3.57 to 3.10 in two weeks.",
    "depends_on": ["c-e1", "c-e4"],
    "defeaters": [{"kind": "date", "text": "Two prints only."}],
}
STAGED_ENTRY = {
    "file": STAGED_FILE,
    "id": "web:market-note",
    "title": "Market note",
    "url": "https://example.com/market-note",
    "published": "2026-12-15",
    "retrieved": "2026-12-15",
    "stake": "none known",
}


MARKET_NOTE_READ: dict[str, object] = {
    "source_id": "web:market-note",
    "title": "Market note",
    "read": "whole",
    "skipped": "",
}


def proposal(
    *items: dict[str, object], read: dict[str, object] | None = None
) -> dict[str, object]:
    """Return a proposal file object in the shape reader-brief.md gives.

    'read' replaces the one sources_read entry, which is the market note's.
    """
    return {
        "reader": "r1",
        "sources_read": [read or MARKET_NOTE_READ],
        "evidence": list(items),
        "staged_sources": [STAGED_ENTRY],
    }


def run_apply_cli(*args: str) -> tuple[int, str]:
    """Run view_apply.main and return (exit code, stdout)."""
    with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()):
        code = view_apply.main(list(args))
    return code, output.getvalue()


def package_bytes(package: Path) -> dict[str, bytes]:
    """Return every file of a package by relative path."""
    return {
        p.relative_to(package).as_posix(): p.read_bytes()
        for p in sorted(package.rglob("*"))
        if p.is_file()
    }


class ApplyTestCase(unittest.TestCase):
    """A pass-2 package, its baseline, a staged source and a proposal file."""

    def setUp(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        self.parent = Path(tempdir.name)
        self.baseline = write_valid_view_package(self.parent, "baseline")
        self.package = write_valid_view_package(self.parent, "base")
        replace_in_file(self.package, "view.toml", "pass = 1", "pass = 2")
        self.staged = self.parent / "staged"
        self.staged.mkdir()
        (self.staged / STAGED_FILE).write_text(STAGED_TEXT, encoding="utf-8")
        self.proposal = self.write_json(
            "r1.json", proposal(copy.deepcopy(READING_ITEM), SUPPORT_ITEM)
        )

    def write_json(self, name: str, data: object) -> Path:
        path = self.parent / name
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
        return path

    def check(self, *proposals: Path) -> list[str]:
        faults = view_apply.check_proposals(
            self.package, proposals or [self.proposal], self.staged
        )
        return [f"{f.item}: {f.message}" for f in faults]

    def apply(self, decisions: dict[str, object]) -> tuple[int, str]:
        path = self.write_json("decisions.json", decisions)
        return run_apply_cli(
            "apply",
            str(self.package),
            str(path),
            "--proposals",
            str(self.proposal),
            "--staged",
            str(self.staged),
        )


class CheckTests(ApplyTestCase):
    def test_valid_proposal_has_no_faults(self) -> None:
        self.assertEqual(self.check(), [])
        code, output = run_apply_cli(
            "check", str(self.package), str(self.proposal), "--staged", str(self.staged)
        )
        self.assertEqual(code, 0, output)

    def test_check_reports_each_rule_it_runs(self) -> None:
        # (field to change, new value, words the fault must contain)
        cases: list[tuple[str, object, str]] = [
            ("quote", "On 14 December the index printed 3.10", "quote-not-in-source"),
            ("quote", "December", "quote-not-unique"),
            ("statement", "The index printed 3.20 on 14 December.", "statement-number"),
            ("stake", "", "stake-empty"),
            ("interested", True, "stake-defeater-missing"),
            ("event", "2026-12-16", "clocks-event-after-published"),
            ("interested", "no", "field-type"),
            ("evidence_type", "rumour", "field-value"),
            ("defeaters", [{"kind": "vibes", "text": "x"}], "field-value"),
            ("published", "December", "field-type"),
            ("id", "c-e1", "id already in the package"),
            ("id", "e4", "claim-id-prefix"),
            ("source_id", "web:other", "source-id-unknown"),
            ("bears_on", [{"claim": "c-x", "relation": "supports"}], "not a claim"),
            ("bears_on", [{"claim": "c-a1", "relation": "agrees"}], "must be one of"),
            ("colour", "red", "unknown field 'colour'"),
        ]
        for field, value, expected in cases:
            with self.subTest(field=field, expected=expected):
                item = {**READING_ITEM, field: value}
                path = self.write_json("case.json", proposal(item))
                faults = self.check(path)
                self.assertTrue(any(expected in f for f in faults), faults)

    def test_missing_field_is_reported(self) -> None:
        item = {k: v for k, v in READING_ITEM.items() if k != "quote"}
        faults = self.check(self.write_json("case.json", proposal(item)))
        self.assertTrue(any("source.quote" in f for f in faults), faults)

    def test_corpus_path_needs_a_source_id(self) -> None:
        item = {
            **READING_ITEM,
            "source_id": "",
            "path": "reports/rental-survey.md",
            "quote": "GPU-hour, the survey said",
            "statement": "The survey reported the index.",
        }
        faults = self.check(self.write_json("case.json", proposal(item)))
        self.assertEqual(faults, ["c-e4: source_id is empty; give the source id"])

    def test_same_id_in_two_proposals_is_reported(self) -> None:
        other = self.write_json("r2.json", proposal(READING_ITEM))
        faults = self.check(self.proposal, other)
        self.assertTrue(any("also proposed in" in f for f in faults), faults)

    def test_each_source_read_needs_its_id(self) -> None:
        data = proposal(READING_ITEM, read={"title": "Market note", "read": "whole"})
        faults = self.check(self.write_json("case.json", data))
        self.assertIn(
            "Market note: sources_read entry has no source_id; give the id of the "
            "source read",
            faults,
        )

    def test_an_item_from_a_source_not_in_sources_read_is_reported(self) -> None:
        data = proposal(
            READING_ITEM, read={**MARKET_NOTE_READ, "source_id": "web:other-note"}
        )
        faults = self.check(self.write_json("case.json", data))
        self.assertIn(
            "c-e4: source_id 'web:market-note' is not in sources_read; list each "
            "source you read there",
            faults,
        )

    def test_a_proposed_defeater_may_name_the_claims_that_raise_it(self) -> None:
        item = {
            **READING_ITEM,
            "defeaters": [
                {
                    "kind": "counter",
                    "text": "Other prints differ.",
                    "raised_by": ["c-e1"],
                }
            ],
        }
        self.assertEqual(self.check(self.write_json("ok.json", proposal(item))), [])
        item["defeaters"][0]["raised_by"] = ["c-missing"]
        faults = self.check(self.write_json("bad.json", proposal(item)))
        self.assertTrue(any("dependency-unknown" in f for f in faults), faults)

    def test_a_proposal_with_the_retired_no_claim_list_is_reported(self) -> None:
        data = proposal(copy.deepcopy(READING_ITEM), SUPPORT_ITEM)
        data["bears_on_no_claim"] = ["A note that changed nothing"]
        faults = self.check(self.write_json("old.json", data))
        self.assertEqual(len(faults), 1, faults)
        self.assertIn("list each of those sources in sources_read", faults[0])

    def test_missing_staged_file_is_reported(self) -> None:
        (self.staged / STAGED_FILE).unlink()
        faults = self.check()
        self.assertTrue(any("missing" in f for f in faults), faults)


class ApplyTests(ApplyTestCase):
    def decisions(self) -> dict[str, object]:
        """A full pass: one reading, a rejected item, a new inference, edits."""
        return {
            "accept": ["c-e4"],
            "reject": {"c-e5": "Supports c-i1 and answers no defeater."},
            "sources": [STAGED_FILE],
            "new_claims": [NEW_INFERENCE],
            "edits": {
                "c-a1": {
                    "reading": {"value": 3.10, "claim": "c-e4"},
                    "next_reading": "2027-02-15",
                },
                "c-i1": {
                    "add_defeaters": [
                        {"kind": "counter", "text": "c-e4: the index fell to 3.10."}
                    ]
                },
            },
            "rederived": ["c-k1"],
        }

    def test_a_pass_made_with_shipped_tools_lints_clean(self) -> None:
        code, output = self.apply(self.decisions())
        self.assertEqual(code, 0, output)
        close = view_graph.compute_pass_close(
            view_package.load_view_package(self.package),
            view_package.load_view_package(self.baseline),
        )
        self.assertEqual(
            (close.new_sources, close.changed_claims, close.interrupt.expected),
            (("web:market-note",), ("c-e4", "c-i1", "c-i2"), False),
        )
        append_jsonl(
            self.package,
            "passes.jsonl",
            {
                "pass": close.pass_number,
                "date": "2026-12-16",
                "kind": "maintain",
                "outcome": "updated",
                "evidence_horizon": "2026-12-15",
                "new_sources": list(close.new_sources),
                "changed_claims": list(close.changed_claims),
                "fired_triggers": list(close.fired_triggers),
                "interrupt": close.interrupt.expected,
                "summary": "New index reading.",
            },
        )
        findings = view_lint.lint_view_package_dir(self.package, self.baseline)
        self.assertEqual([(f.rule, f.file, f.message) for f in findings], [])

    def test_second_apply_changes_nothing(self) -> None:
        self.assertEqual(self.apply(self.decisions())[0], 0)
        before = package_bytes(self.package)
        code, output = self.apply(self.decisions())
        self.assertEqual(code, 0, output)
        self.assertIn("0 file(s) written", output)
        self.assertEqual(package_bytes(self.package), before)

    def test_undecided_proposal_fails_and_writes_nothing(self) -> None:
        decisions = self.decisions()
        decisions["reject"] = {}
        before = package_bytes(self.package)
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("neither accepted nor rejected: c-e5", output)
        self.assertEqual(package_bytes(self.package), before)

    def test_rejection_needs_a_reason(self) -> None:
        decisions = {**self.decisions(), "reject": {"c-e5": " "}}
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("reject c-e5: give the reason", output)

    def test_accepted_item_still_has_to_pass_the_evidence_rules(self) -> None:
        decisions = {
            **self.decisions(),
            "overrides": {"c-e4": {"statement": "The index printed 3.99."}},
        }
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("statement-number-not-in-quote", output)

    def test_apply_refuses_before_the_pass_number_moves(self) -> None:
        replace_in_file(self.package, "view.toml", "pass = 2", "pass = 1")
        code, output = self.apply(self.decisions())
        self.assertEqual(code, 1)
        self.assertIn("already has its passes.jsonl line", output)

    def test_reading_that_meets_the_trigger_fires_it(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {"c-a1": {"reading": {"value": 2.5, "claim": "c-e4"}}}
        code, output = self.apply(decisions)
        self.assertEqual(code, 0, output)
        self.assertIn("trigger fired: c-a1", output)
        claim = view_package.load_view_package(self.package).claims["c-a1"]
        self.assertEqual(
            (claim.fired_pass, claim.status, claim.changed_pass), (2, "broken", 2)
        )

    def test_answering_a_defeater_records_the_pass(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {
            "c-i1": {
                "change_defeaters": [
                    {
                        "match": "not built",
                        "status": "answered",
                        "answer": "The new reading shows demand.",
                        "answered_by": ["c-e4"],
                    }
                ]
            }
        }
        self.assertEqual(self.apply(decisions)[0], 0)
        claim = view_package.load_view_package(self.package).claims["c-i1"]
        defeater = claim.defeaters[0]
        self.assertEqual(
            (defeater.status, defeater.answered_by, defeater.changed_pass),
            ("answered", ("c-e4",), 2),
        )
        self.assertEqual((claim.changed_pass, claim.derived_pass), (2, 2))

    def test_unmatched_defeater_fails(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {
            "c-i1": {"change_defeaters": [{"match": "absent", "status": "accepted"}]}
        }
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("names 0 defeaters, not 1", output)

    def test_every_claim_kind_round_trips_through_the_loader(self) -> None:
        assumption = {
            "id": "c-a2",
            "kind": "assumption",
            "statement": "Power stays scarce through 2027.",
            "signpost": "Interconnection queue, GW",
            "signpost_source": "https://example.com/queue",
            "trigger": {"op": "<", "value": 100.0},
            "trigger_action": ACTION_AVOID_REFINANCING,
            "next_reading": "2027-03-31",
            "reading": {"value": 120.5, "claim": "c-e4"},
            "defeaters": [{"kind": "counter", "text": "Gas turbines add supply."}],
        }
        conclusion = {
            "id": "c-k2",
            "kind": "conclusion",
            "statement": "Refinancing risk stays low while power is scarce.",
            "depends_on": ["c-a2", "c-i1"],
            "defeaters": [
                {
                    "kind": "segment",
                    "text": "Only large sites.",
                    "status": "accepted",
                    "answer": "Narrowed to large sites.",
                }
            ],
        }
        decisions = self.decisions()
        decisions["new_claims"] = [NEW_INFERENCE, assumption, conclusion]
        self.assertEqual(self.apply(decisions)[0], 0)
        claims = view_package.load_view_package(self.package).claims
        evidence = claims["c-e4"]
        self.assertEqual(
            (evidence.source.quote, evidence.clocks.event, evidence.interested),
            (READING_ITEM["quote"], "2026-12-14", False),
        )
        loaded = claims["c-a2"]
        self.assertEqual(
            (loaded.trigger.op, loaded.trigger.value, loaded.reading.value),
            ("<", 100.0, 120.5),
        )
        self.assertEqual((loaded.fired_pass, loaded.changed_pass), (0, 2))
        self.assertEqual(claims["c-i2"].depends_on, ("c-e1", "c-e4"))
        accepted = claims["c-k2"].defeaters[0]
        self.assertEqual((accepted.status, accepted.changed_pass), ("accepted", 2))
        for claim_id in ("c-e4", "c-i2", "c-a2", "c-k2"):
            path = self.package / "claims" / f"{claim_id}.toml"
            record = view_package.tomllib.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(
                view_package.tomllib.loads(view_apply.format_claim_toml(record)),
                record,
            )

    def test_an_edit_field_of_the_wrong_shape_fails_and_writes_nothing(self) -> None:
        cases: list[tuple[str, object]] = [
            ("add_depends_on", "c-e4"),
            ("remove_depends_on", "c-e1"),
            ("add_defeaters", {"kind": "counter", "text": "One object."}),
            ("change_defeaters", {"match": "not built", "status": "accepted"}),
        ]
        before = package_bytes(self.package)
        for field, value in cases:
            with self.subTest(field=field):
                decisions = self.decisions()
                decisions["edits"] = {"c-i1": {field: value}}
                code, output = self.apply(decisions)
                self.assertEqual(code, 1)
                self.assertIn(f"edit c-i1: {field} must be a list", output)
                self.assertEqual(package_bytes(self.package), before)

    def test_a_name_with_a_folder_part_is_refused(self) -> None:
        before = package_bytes(self.package)
        decisions = self.decisions()
        decisions["sources"] = ["../escaped.txt"]
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("source ../escaped.txt: a source is one file name", output)
        decisions = self.decisions()
        decisions["new_claims"] = [{**NEW_INFERENCE, "id": "c-../../escaped"}]
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("c-../../escaped: a claim id is one file name", output)
        self.assertEqual(package_bytes(self.package), before)
        self.assertFalse((self.parent / "escaped.toml").exists())

    def test_a_defeater_match_is_whole_words(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {
            "c-i1": {"change_defeaters": [{"match": "buil", "status": "accepted"}]}
        }
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("names 0 defeaters, not 1", output)

    def test_a_trigger_fire_is_reported_only_when_it_is_written(self) -> None:
        fired_at_birth = {
            "id": "c-a2",
            "kind": "assumption",
            "statement": "Power stays scarce through 2027.",
            "signpost": "Interconnection queue, GW",
            "signpost_source": "https://example.com/queue",
            "trigger": {"op": "<", "value": 100.0},
            "trigger_action": ACTION_AVOID_REFINANCING,
            "next_reading": "2027-03-31",
            "reading": {"value": 90.0, "claim": "c-e4"},
            "defeaters": [{"kind": "counter", "text": "Gas turbines add supply."}],
        }
        decisions = self.decisions()
        decisions["new_claims"] = [NEW_INFERENCE, fired_at_birth]
        code, output = self.apply(decisions)
        self.assertEqual(code, 0, output)
        self.assertIn("trigger fired: c-a2", output)
        code, output = self.apply(decisions)
        self.assertEqual(code, 0, output)
        self.assertNotIn("trigger fired", output)

    def test_a_fired_assumption_cannot_be_set_to_hold(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {"c-a1": {"reading": {"value": 2.5, "claim": "c-e4"}}}
        self.assertEqual(self.apply(decisions)[0], 0)
        before = package_bytes(self.package)
        decisions["edits"] = {"c-a1": {"status": "holds"}}
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("edit c-a1: a fired assumption stays broken", output)
        self.assertEqual(package_bytes(self.package), before)

    def reading_log(self) -> list[dict[str, object]]:
        text = (self.package / "reading-log.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]

    def test_apply_logs_each_source_read_with_its_accepted_items(self) -> None:
        self.assertEqual(self.apply(self.decisions())[0], 0)
        self.assertEqual(
            self.reading_log(),
            [
                {
                    "pass": 2,
                    "source": "web:market-note",
                    "reader": "r1",
                    "scope": "whole",
                    "claims": 1,
                }
            ],
        )

    def test_apply_rewrites_only_this_passs_line_of_each_source_it_read(
        self,
    ) -> None:
        earlier = {
            "pass": 1,
            "source": "web:market-note",
            "reader": "r0",
            "scope": "whole",
            "claims": 2,
        }
        other = {**earlier, "pass": 2, "source": "corpus:other", "claims": 0}
        (self.package / "reading-log.jsonl").write_text(
            json.dumps(earlier) + "\n" + json.dumps(other) + "\n", encoding="utf-8"
        )
        rejected: dict[str, object] = {
            "reject": {"c-e4": "Superseded.", "c-e5": "Answers no defeater."},
            "sources": [STAGED_FILE],
        }
        self.assertEqual(self.apply(rejected)[0], 0)
        self.assertEqual(self.reading_log()[-1]["claims"], 0)
        # The same pass again: the reader skipped a part, and one item is taken.
        skipped = "the appendix, which is charts only"
        data = proposal(
            copy.deepcopy(READING_ITEM),
            SUPPORT_ITEM,
            read={**MARKET_NOTE_READ, "skipped": skipped},
        )
        self.proposal = self.write_json("r1.json", data)
        self.assertEqual(self.apply(self.decisions())[0], 0)
        self.assertEqual(
            self.reading_log(),
            [
                earlier,
                other,
                {
                    "pass": 2,
                    "source": "web:market-note",
                    "reader": "r1",
                    "scope": "whole; skipped: the appendix, which is charts only",
                    "claims": 1,
                },
            ],
        )

    def test_a_later_apply_still_counts_the_claims_the_pass_already_wrote(
        self,
    ) -> None:
        self.assertEqual(self.apply(self.decisions())[0], 0)
        # c-e4 is in the package now. A later apply that no longer accepts it
        # does not delete it, so the source still has one claim in this pass.
        rejected: dict[str, object] = {
            "reject": {"c-e4": "Superseded.", "c-e5": "Answers no defeater."},
            "sources": [STAGED_FILE],
        }
        self.assertEqual(self.apply(rejected)[0], 0)
        self.assertEqual(self.reading_log()[-1]["claims"], 1)

    def test_a_pass_with_no_proposal_applies_edits_alone(self) -> None:
        path = self.write_json("decisions.json", {"rederived": ["c-k1"]})
        code, output = run_apply_cli("apply", str(self.package), str(path))
        self.assertEqual(code, 0, output)
        claims = view_package.load_view_package(self.package).claims
        self.assertEqual(claims["c-k1"].derived_pass, 2)
        self.assertFalse((self.package / "reading-log.jsonl").exists())

    def test_a_defeater_can_name_the_claims_that_raise_it(self) -> None:
        decisions = self.decisions()
        decisions["edits"] = {
            "c-k1": {
                "add_defeaters": [
                    {
                        "kind": "counter",
                        "text": "The note's print.",
                        "raised_by": ["c-e4"],
                    }
                ]
            },
            "c-i1": {
                "change_defeaters": [{"match": "not built", "raised_by": ["c-e4"]}]
            },
        }
        code, output = self.apply(decisions)
        self.assertEqual(code, 0, output)
        claims = view_package.load_view_package(self.package).claims
        added = claims["c-k1"].defeaters[-1]
        changed = claims["c-i1"].defeaters[0]
        self.assertEqual((added.raised_by, added.changed_pass), (("c-e4",), 2))
        self.assertEqual((changed.raised_by, changed.changed_pass), (("c-e4",), 2))
        self.assertEqual(claims["c-i1"].changed_pass, 2)

    def test_an_id_from_an_earlier_pass_is_not_overwritten(self) -> None:
        decisions = self.decisions()
        decisions["new_claims"] = [{**NEW_INFERENCE, "id": "c-i1"}]  # from pass 1
        code, output = self.apply(decisions)
        self.assertEqual(code, 1)
        self.assertIn("c-i1 is already in the package from pass 1", output)


class TomlWriterTests(unittest.TestCase):
    def test_strings_with_quotes_newlines_and_control_characters(self) -> None:
        record = {
            "id": "c-x",
            "statement": 'He said "no".\nThen\ttab \\ back \x7f del ' + "'''",
            "depends_on": [],
            "reading": {"value": True, "claim": "c-y"},
        }
        text = view_apply.format_claim_toml(record)
        self.assertEqual(view_package.tomllib.loads(text), record)


if __name__ == "__main__":
    unittest.main()
