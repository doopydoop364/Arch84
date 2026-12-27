#!/usr/bin/env python3
"""The programs as they go to the calculator (tools/bundle.py: short names, no comments) must behave like the sources:
the comparisons with bash, GNU tools and awk once more, on them. Names shared by mistake show up here."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
# (the suites put the folder of the sources first: so not by sys.path)
RUN = """
import importlib.util, os, runpy, sys
D, T = sys.argv[1:]
class Built:
    def find_spec(self, name, path=None, target=None):
        p = os.path.join(D, name + ".py")
        if name[:3] == "A84" and os.path.exists(p):
            return importlib.util.spec_from_file_location(name, p)
sys.meta_path.insert(0, Built())
sys.path.insert(0, os.path.dirname(T))
sys.argv = [T]
runpy.run_path(T, run_name="__main__")
"""
SUITES = ("test_shell_vs_bash", "test_text_vs_real", "test_awk", "test_find", "test_shell_lang", "test_packages", "test_pacman",
          "test_links", "test_meta", "test_cmds", "test_proc", "test_pipes", "test_archive", "test_apps", "test_less",
          "test_editor", "test_storage", "test_blobs", "test_bigfiles", "test_net", "test_games", "test_arch84")


def words(name):
    with open(os.path.join(ROOT, name + ".py")) as f:
        text = f.read()
    out = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", text))
    for other in set(re.findall(r"^\s*(?:from|import) (test\w+)", text, re.M)):
        out |= words(other)
    return out


def suite(t):
    import bundle
    import deploy
    with tempfile.TemporaryDirectory() as d:
        known = words(t)                    # what the suite itself reaches into keeps its name
        for m in deploy.MODULES:
            with open(os.path.join(d, m + ".py"), "w") as f:
                f.write(bundle.slim(m, bundle.read_root, known))
        p = subprocess.run([sys.executable, "-B", "-c", RUN, d, os.path.join(ROOT, t + ".py")],
                           capture_output=True, text=True, cwd=ROOT)
        return p.returncode, "\n".join(ln for ln in p.stderr.split("\n") if ln[:4] in ("FAIL", "ERRO") or "Error" in ln)[:3000]


class BuiltTests(unittest.TestCase):
    def test_the_comparisons_with_the_real_commands(self):
        with ProcessPoolExecutor(4) as pool:            # (processes: the building is Python's own work)
            for t, (code, text) in zip(SUITES, pool.map(suite, SUITES)):
                with self.subTest(t):
                    self.assertEqual(code, 0, text)


if __name__ == "__main__":
    unittest.main()
