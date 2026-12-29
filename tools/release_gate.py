#!/usr/bin/env python3
"""May this commit become a release without the owner looking at it? Used by .github/workflows/release.yml.

  python3 tools/release_gate.py BUILD    BUILD: the published stable version, TIME.COMMIT. Exit status 0 yes, 1 no (it says why)

No, when something changed since BUILD that agents leave open for the owner (AGENTS.md, "Pull Requests by Agents"): the tests cannot show
that it is safe, or it is part of the check itself. Then `python3 tools/release_check.py --stable` on the owner's PC, as before."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNERS = ("ARCH84.py", "A84ST.py", "A84FS.py", "A84KN.py", "A84PU.py", "A84SF.py", "AGENTS.md", "repo/arch84.pub",
          "native/", "tools/", "emu/", ".github/")
TESTS = re.compile(r"^test_\w+\.py$")
SYSTEM = re.compile(r"^(A84\w\w|ARCH84)\.py$")          # what calculators get


def owners(path):
    return any(path == p or p[-1] == "/" and path.startswith(p) for p in OWNERS)


def decide(changed):
    """changed: [(letter of git, path)] -> (may it, why)"""
    held = sorted({p for s, p in changed if owners(p)})
    if held:
        return False, "for the owner: " + ", ".join(held[:8]) + (" ..." if len(held) > 8 else "")
    gone = sorted(p for s, p in changed if s == "D" and TESTS.match(p))
    if gone:
        return False, "tests are gone: " + ", ".join(gone)
    if not any(SYSTEM.match(p) for s, p in changed):
        return False, "nothing new for calculators"
    return True, "%d files changed, none for the owner" % len(changed)


def changes(commit, root=ROOT):
    # (no renames: both names count)
    out = subprocess.run(["git", "-C", root, "diff", "--name-status", "--no-renames", "-z", commit, "HEAD"], check=True, capture_output=True, text=True).stdout
    f = out.split("\0")[:-1]
    return list(zip(f[::2], f[1::2]))


def main():
    if len(sys.argv) != 2 or not re.match(r"^[0-9]{9,11}\.[0-9a-f]{7,12}$", sys.argv[1]):
        sys.exit(__doc__)
    commit = sys.argv[1].split(".")[1]
    if subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", commit, "HEAD"]).returncode:
        print("no: the published version %s is not in the history of this commit" % sys.argv[1])
        return 1
    ok, why = decide(changes(commit))
    print(("yes: " if ok else "no: ") + why)
    return not ok


if __name__ == "__main__":
    sys.exit(main())
