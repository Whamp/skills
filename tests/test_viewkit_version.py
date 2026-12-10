"""The viewkit's VERSION moves whenever the kit changes.

Copies of the viewkit live beside each project's view packages. A skill
updates a copy only when this VERSION is newer, so a kit change that leaves
VERSION alone never reaches the copies. The test compares the kit with the
merge base of HEAD and origin/main; it is skipped where there is no
origin/main (an installed copy, or a shallow checkout without the branch).
"""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[1]
VIEWKIT = "productivity/build-a-view/viewkit"


def git(*args: str) -> subprocess.CompletedProcess[str]:
    """Run git in the repository and return the finished process."""
    return subprocess.run(
        ["git", *args], cwd=REPOSITORY, capture_output=True, text=True, check=False
    )


class ViewkitVersionTests(unittest.TestCase):
    def test_kit_change_bumps_version(self) -> None:
        base = git("merge-base", "HEAD", "origin/main")
        if base.returncode != 0:
            self.skipTest("no origin/main to compare with")
        merge_base = base.stdout.strip()
        changed = git("diff", "--name-only", merge_base, "--", VIEWKIT).stdout.split()
        changed += git(
            "ls-files", "--others", "--exclude-standard", "--", VIEWKIT
        ).stdout.split()
        if not changed:
            return
        before = git("show", f"{merge_base}:{VIEWKIT}/VERSION").stdout.strip()
        now = (REPOSITORY / VIEWKIT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertNotEqual(
            now,
            before,
            f"{VIEWKIT} changed since origin/main ({', '.join(sorted(changed))}) "
            "but VERSION did not; raise VERSION by one",
        )


if __name__ == "__main__":
    unittest.main()
