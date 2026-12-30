#!/usr/bin/env python3
"""Put known defects into the code, one at a time, and see whether a check notices.

    known_bad.py VARIANTS.json [--timeout SECONDS] -- COMMAND [ARG ...]

VARIANTS.json holds a list of objects with five texts:

    name     what is broken
    file     path from the current directory
    old      text to replace; it must occur exactly once
    new      the replacement that holds the defect
    expect   regular expression that only the predicted failure prints

The command must pass on the untouched code. Then each variant is applied, judged
and taken back:

    CAUGHT        the command failed and printed what you expected
    WRONG REASON  it failed differently: a build error, another test, a time-out
    SURVIVED      it passed, so the check cannot see this defect
    NOT JUDGED    "file", "old" or "expect" does not fit

The end of the output is printed for the untouched code and for each variant that is
not caught, so that you can compare how much ran.

A run that hits the time limit prints "timed out", which "expect" can match.
Files are edited in place. Use a scratch copy when something else reads the tree.
Requires POSIX (Linux/macOS) process-group signaling.
Exit status: 0 all caught, 1 at least one not caught, 2 nothing could be judged.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

FIELDS = ("name", "file", "old", "new", "expect")
TAIL_LINES = 12


class UnusableError(Exception):
    """The variants or the untouched code allow no judgement."""


def clear_pycache(path: Path) -> None:
    """Remove cached Python bytecode for path so same-second edits take effect."""
    if path.suffix != ".py":
        return
    cache_dir = path.parent / "__pycache__"
    if not cache_dir.is_dir():
        return
    for cached in cache_dir.glob(f"{path.stem}.*.pyc"):
        with contextlib.suppress(OSError):
            cached.unlink()


def run(command: list[str], timeout: float) -> tuple[bool, str]:
    """Run command in its own process group and return (passed, combined_output)."""
    # Python keeps stale bytecode when two variants have the same size and second.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    with tempfile.TemporaryFile() as capture:
        process = subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=capture,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        note = ""
        timed_out = False
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            note = f"\ntimed out after {timeout:g} s"
            stop(process)
            process.wait()
        finally:
            stop(process)
        capture.seek(0)
        output = capture.read()
    passed = not timed_out and process.returncode == 0
    return passed, output.decode(errors="replace") + note


def stop(process: subprocess.Popen[bytes]) -> None:
    """Terminate the process group started by run()."""
    # The check can exit while a process that it started still holds open descriptors.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)


def tail(output: str) -> str:
    """Return the final TAIL_LINES lines of output."""
    return "\n".join(output.rstrip().splitlines()[-TAIL_LINES:])


def show(verdict: str, name: str, detail: str) -> None:
    """Print one variant verdict and any indented detail lines."""
    print(f"{verdict:<13} {name}", flush=True)
    if detail:
        print(textwrap.indent(detail, "    "), flush=True)


def load(path: Path) -> list[dict[str, str]]:
    """Load and validate variant definitions from a JSON file."""
    variants = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(variants, list) or not variants:
        raise UnusableError(f"{path} must hold a list with at least one variant")
    for number, variant in enumerate(variants, 1):
        if not isinstance(variant, dict):
            raise UnusableError(f"variant {number} must be a JSON object")
        missing = [name for name in FIELDS if not isinstance(variant.get(name), str)]
        if missing:
            raise UnusableError(f"variant {number} lacks {', '.join(missing)}")
        try:
            re.compile(variant["expect"])
        except re.error as error:
            raise UnusableError(
                f"variant {number} has an invalid expect regex: {error}"
            ) from error
    return variants


def judge(
    variant: dict[str, str], command: list[str], timeout: float, green_output: str
) -> tuple[str, str]:
    """Apply one defect, run command, restore the file, and classify the result."""
    path = Path(variant["file"])
    if not path.is_file():
        return "NOT JUDGED", f"{path} does not exist"
    original = path.read_bytes()
    old, new = variant["old"].encode(), variant["new"].encode()
    found = original.count(old)
    if found != 1:
        return "NOT JUDGED", f'"old" occurs {found} times in {path}'
    if old == new:
        return "NOT JUDGED", '"old" and "new" are equal'
    if re.search(variant["expect"], green_output):
        return "NOT JUDGED", '"expect" also matches the run on the untouched code'
    broken = original.replace(old, new)
    written = False
    try:
        path.write_bytes(broken)
        written = True
        clear_pycache(path)
        passed, output = run(command, timeout)
    finally:
        if written:
            if path.read_bytes() != broken:
                raise UnusableError(
                    f"{path} was edited during the run and may still hold the defect"
                    f" {variant['name']!r}; it was left as it is"
                )
            # A new time stamp makes build tools compile the restored file again.
            path.write_bytes(original)
            clear_pycache(path)
        else:
            with contextlib.suppress(OSError):
                if path.read_bytes() != original:
                    path.write_bytes(original)
                    clear_pycache(path)
    if passed:
        return "SURVIVED", tail(output)
    if re.search(variant["expect"], output):
        return "CAUGHT", ""
    return "WRONG REASON", f"expected /{variant['expect']}/, got:\n{tail(output)}"


def main() -> int:
    """Parse arguments, run the untouched check, and judge every variant."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("variants", type=Path)
    parser.add_argument("--timeout", type=float, default=600)
    arguments = [*sys.argv[1:], "--"]
    dashes = arguments.index("--")
    options = parser.parse_args(arguments[:dashes])
    command = arguments[dashes + 1 : -1]
    if not command:
        parser.error("give the command after --")

    for number in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, lambda received, _: sys.exit(128 + received))
    variants = load(options.variants)
    passed, green_output = run(command, options.timeout)
    if not passed:
        print(green_output)
        raise UnusableError("the untouched code does not pass, so nothing was judged")
    show("PASSED", "untouched code", tail(green_output))

    caught = 0
    for variant in variants:
        verdict, detail = judge(variant, command, options.timeout, green_output)
        caught += verdict == "CAUGHT"
        show(verdict, variant["name"], detail)

    passed, output = run(command, options.timeout)
    if not passed:
        print(output)
        raise UnusableError("the restored code no longer passes: state survives a run")
    print(f"{caught} of {len(variants)} variants caught for the expected reason")
    return 0 if caught == len(variants) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (UnusableError, OSError, ValueError, re.error) as error:
        print(f"known_bad.py: {error}", file=sys.stderr)
        sys.exit(2)
