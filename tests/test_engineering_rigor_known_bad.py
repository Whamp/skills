"""Tests for the runner that puts known defects into code."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "engineering/engineering-rigor/scripts/known_bad.py"
)
RULE = "def limit(n):\n    return min(n, 10)\n"
CHECK = """import rule
assert rule.limit(5) == 5, "small value changed"
assert rule.limit(50) == 10, "limit not kept"
print("2 checks ran")
"""


def is_running(process: int) -> bool:
    for _ in range(100):
        try:
            os.kill(process, 0)
        except ProcessLookupError:
            return False
        time.sleep(0.02)
    return True


class KnownBadTest(unittest.TestCase):
    def setUp(self) -> None:
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.rule = self.root / "rule.py"
        self.rule.write_text(RULE, encoding="utf-8")
        (self.root / "check.py").write_text(CHECK, encoding="utf-8")

    def variant(self, **changes: str) -> dict[str, str]:
        return {
            "name": "no limit",
            "file": "rule.py",
            "old": "min(n, 10)",
            "new": "n",
            "expect": "AssertionError: limit not kept",
            **changes,
        }

    def command(self, *variants: dict[str, str], timeout: str = "20") -> list[str]:
        (self.root / "variants.json").write_text(json.dumps(variants), encoding="utf-8")
        # The shell stays alive, so the check is a grandchild of the runner.
        check = ["sh", "-c", f"'{sys.executable}' check.py && echo end"]
        return [
            *(sys.executable, str(SCRIPT), "variants.json"),
            *("--timeout", timeout, "--", *check),
        ]

    def judge(
        self, *variants: dict[str, str], timeout: str = "20"
    ) -> subprocess.CompletedProcess[str]:
        # The runner has to protect itself even when its caller does not.
        inherited = {
            key: value
            for key, value in os.environ.items()
            if key != "PYTHONDONTWRITEBYTECODE"
        }
        result = subprocess.run(
            self.command(*variants, timeout=timeout),
            cwd=self.root,
            env=inherited,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(self.rule.read_text(encoding="utf-8"), RULE)
        return result

    def test_a_defect_that_fails_as_predicted_is_caught(self) -> None:
        result = self.judge(self.variant())
        self.assertIn("CAUGHT        no limit", result.stdout)
        self.assertIn("1 of 1 variants caught", result.stdout)
        self.assertEqual(result.returncode, 0)

    def test_a_defect_that_no_check_sees_survives(self) -> None:
        result = self.judge(self.variant(new="min(n, 10) if n != 7 else 0"))
        self.assertIn("SURVIVED      no limit", result.stdout)
        self.assertEqual(result.stdout.count("2 checks ran"), 2)
        self.assertEqual(result.returncode, 1)

    def test_a_failure_for_another_reason_is_shown_and_not_counted(self) -> None:
        result = self.judge(self.variant(new="min(n, 10"))
        self.assertIn("WRONG REASON  no limit", result.stdout)
        self.assertIn("SyntaxError", result.stdout)
        self.assertIn("0 of 1 variants caught", result.stdout)
        self.assertEqual(result.returncode, 1)

    def test_text_that_is_absent_or_repeated_is_not_judged(self) -> None:
        result = self.judge(
            self.variant(name="absent", old="max(n, 10)"),
            self.variant(name="repeated", old="n", new="m"),
        )
        self.assertIn("NOT JUDGED    absent", result.stdout)
        self.assertIn("occurs 0 times", result.stdout)
        self.assertIn("NOT JUDGED    repeated", result.stdout)
        self.assertEqual(result.returncode, 1)

    def test_an_unchanged_file_is_not_judged(self) -> None:
        result = self.judge(self.variant(new="min(n, 10)"))
        self.assertIn("NOT JUDGED", result.stdout)

    def test_an_expectation_that_a_passing_run_prints_is_not_judged(self) -> None:
        result = self.judge(self.variant(expect="checks ran|limit not kept"))
        self.assertIn("NOT JUDGED", result.stdout)
        self.assertIn("untouched code", result.stdout)
        self.assertEqual(result.returncode, 1)

    def test_nothing_is_judged_when_the_untouched_code_fails(self) -> None:
        (self.root / "check.py").write_text("raise SystemExit('red')", encoding="utf-8")
        result = self.judge(self.variant())
        self.assertNotIn("CAUGHT", result.stdout)
        self.assertIn("untouched code does not pass", result.stderr)
        self.assertEqual(result.returncode, 2)

    def test_state_that_survives_a_run_is_reported(self) -> None:
        check = CHECK + "import pathlib\npathlib.Path('ran').touch(exist_ok=False)\n"
        (self.root / "check.py").write_text(check, encoding="utf-8")
        result = self.judge(self.variant())
        self.assertIn("state survives a run", result.stderr)
        self.assertEqual(result.returncode, 2)

    def test_a_hanging_variant_ends_at_the_time_limit(self) -> None:
        hang = "__import__('time').sleep(60)"
        started = time.monotonic()
        result = self.judge(self.variant(new=hang, expect="timed out"), timeout="5")
        self.assertIn("CAUGHT        no limit", result.stdout)
        self.assertLess(time.monotonic() - started, 40)

    def test_a_process_that_the_check_leaves_behind_is_ended(self) -> None:
        leave = "__import__('subprocess').Popen(['sleep', '60']) and n"
        started = time.monotonic()
        result = self.judge(self.variant(new=leave), timeout="5")
        self.assertIn("CAUGHT        no limit", result.stdout)
        self.assertLess(time.monotonic() - started, 4)

    def test_a_passing_variant_that_leaks_a_child_does_not_wait_for_timeout(
        self,
    ) -> None:
        leave = "__import__('subprocess').Popen(['sleep', '60']) and min(n, 10)"
        started = time.monotonic()
        result = self.judge(self.variant(new=leave, expect="timed out"), timeout="15")
        self.assertIn("SURVIVED      no limit", result.stdout)
        self.assertNotIn("timed out", result.stdout)
        self.assertLess(time.monotonic() - started, 5)

    def test_variants_of_equal_size_do_not_reuse_stale_bytecode(self) -> None:
        # Pre-generate bytecode and run with -I (which ignores PYTHONDONTWRITEBYTECODE).
        subprocess.run(
            [sys.executable, "-c", "import rule"],
            cwd=self.root,
            check=True,
        )
        (self.root / "variants.json").write_text(
            json.dumps(
                [
                    self.variant(name="limit 11", new="min(n, 11)"),
                    self.variant(
                        name="limit 04", new="min(n,  4)", expect="small value"
                    ),
                ]
            ),
            encoding="utf-8",
        )
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "variants.json",
                "--timeout",
                "20",
                "--",
                sys.executable,
                "-I",
                "-c",
                "import sys; sys.path.insert(0, '.'); import check",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(self.rule.read_text(encoding="utf-8"), RULE)
        self.assertIn("2 of 2 variants caught", result.stdout)
        self.assertEqual(result.returncode, 0)

    def test_read_only_file_reports_write_error_not_concurrent_edit(self) -> None:
        self.rule.chmod(0o444)
        self.addCleanup(self.rule.chmod, 0o644)
        result = self.judge(self.variant())
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("was edited during the run", result.stderr)
        self.assertIn("Permission denied", result.stderr)

    def test_non_object_variant_invalid_regex_and_missing_file_are_handled(
        self,
    ) -> None:
        (self.root / "variants.json").write_text("[123]", encoding="utf-8")
        bad_item = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "variants.json",
                "--",
                sys.executable,
                "check.py",
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(bad_item.returncode, 2)
        self.assertIn("must be a JSON object", bad_item.stderr)

        bad_regex = self.judge(self.variant(expect="[unclosed"))
        self.assertEqual(bad_regex.returncode, 2)
        self.assertIn("invalid expect regex", bad_regex.stderr)

        missing = self.judge(self.variant(name="missing file", file="nope.py"))
        self.assertEqual(missing.returncode, 1)
        self.assertIn("NOT JUDGED    missing file", missing.stdout)
        self.assertIn("does not exist", missing.stdout)

    def test_a_variant_without_an_expectation_is_refused(self) -> None:
        variant = self.variant()
        del variant["expect"]
        result = self.judge(variant)
        self.assertIn("variant 1 lacks expect", result.stderr)
        self.assertEqual(result.returncode, 2)

    def start_a_variant_that_hangs(self) -> tuple[subprocess.Popen[str], int]:
        """Return the runner and the process number of the check that it waits for."""
        started = self.root / "started"
        started.unlink(missing_ok=True)
        hang = "[open('started', 'w').write(str(os.getpid())), time.sleep(30)]"
        variant = self.variant(old=RULE, new=f"import os, time\n{hang}\n")
        runner = subprocess.Popen(
            self.command(variant, timeout="25"),
            cwd=self.root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 20
        while not (started.exists() and started.read_text(encoding="utf-8")):
            self.assertLess(time.monotonic(), deadline, "variant was never applied")
            time.sleep(0.02)
        return runner, int(started.read_text(encoding="utf-8"))

    def test_a_stopped_runner_restores_the_file_and_ends_the_check(self) -> None:
        for number in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=number.name):
                runner, check = self.start_a_variant_that_hangs()
                runner.send_signal(number)
                runner.communicate(timeout=20)
                self.assertEqual(runner.returncode, 128 + number)
                self.assertEqual(self.rule.read_text(encoding="utf-8"), RULE)
                self.assertFalse(is_running(check), "the check was left running")

    def test_an_edit_made_during_a_run_is_kept(self) -> None:
        runner, check = self.start_a_variant_that_hangs()
        self.rule.write_text("# somebody else's work\n", encoding="utf-8")
        os.killpg(os.getpgid(check), signal.SIGKILL)
        _, errors = runner.communicate(timeout=20)
        self.assertIn("was edited during the run", errors)
        self.assertEqual(runner.returncode, 2)
        self.assertIn("somebody else", self.rule.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
