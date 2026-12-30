#!/usr/bin/env python3
"""test_part.py FILE I N: every Nth test of FILE, from the Ith on (0 to N-1). tools/run_tests.sh runs the parts of the slowest files at the same time."""
import importlib
import sys
import unittest


def tests(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from tests(t)
        else:
            yield t


if __name__ == "__main__":
    name, i, n = sys.argv[1].removesuffix(".py"), int(sys.argv[2]), int(sys.argv[3])
    sys.path.insert(0, ".")
    sys.argv[1:] = []
    todo = list(tests(unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(name))))[i::n]
    ok = unittest.TextTestRunner().run(unittest.TestSuite(todo)).wasSuccessful()       # (a file that cannot be loaded raised above)
    sys.exit(0 if ok and todo else 1)
