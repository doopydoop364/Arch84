#!/usr/bin/env python3
"""May this commit go to the channel `testing` by itself? Used by .github/workflows/release.yml.

  python3 tools/release_gate.py STABLE [TESTING]    the published versions, TIME.COMMIT. Exit status 0 yes, 1 no (it says why)

The owner's rule (2026-12-29): testing is fully automatic; stable comes after the owner or Claude reviewed the testing build
(tools/release_check.py --stable). So only this stops it: a test is gone since STABLE, the keys or this check itself changed since then, or
there is nothing new for calculators since TESTING."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELD = ("repo/arch84.pub", "repo/arch84-testing.pub", "tools/release_gate.py", ".github/workflows/release.yml")
TESTS = re.compile(r"^test_\w+\.py$")
SYSTEM = re.compile(r"^((A84\w\w|ARCH84)\.py|native/mp\w+/.*|repo/src/.*)$")          # what calculators get


def decide(stable, testing=None):
    """what changed since each, [(letter of git, path)] -> (may it, why)"""
    held = sorted({p for how, p in stable if p in HELD})
    if held:
        return False, "for the owner, with the next stable version: " + ", ".join(held)
    gone = sorted(p for how, p in stable if how == "D" and TESTS.match(p))
    if gone:
        return False, "tests are gone: " + ", ".join(gone)
    new = stable if testing is None else testing
    if not any(SYSTEM.match(p) for how, p in new):
        return False, "nothing new for calculators"
    return True, "%d files changed" % len(new)


def changes(commit, root=ROOT):
    # (no renames: both names count)
    out = subprocess.run(["git", "-C", root, "diff", "--name-status", "--no-renames", "-z", commit, "HEAD"], check=True, capture_output=True, text=True).stdout
    f = out.split("\0")[:-1]
    return list(zip(f[::2], f[1::2]))


def main():
    args = [a for a in sys.argv[1:] if a]
    if not 1 <= len(args) <= 2 or not all(re.match(r"^[0-9]{9,11}\.[0-9a-f]{7,12}$", a) for a in args):
        sys.exit(__doc__)
    commits = [a.split(".")[1] for a in args]
    for a, c in zip(args, commits):
        if subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", c, "HEAD"]).returncode:
            print("no: the published version %s is not in the history of this commit" % a)
            return 1
    ok, why = decide(*[changes(c) for c in commits])
    print(("yes: " if ok else "no: ") + why)
    return not ok


if __name__ == "__main__":
    sys.exit(main())
