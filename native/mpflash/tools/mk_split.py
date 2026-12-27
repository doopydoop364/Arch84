#!/usr/bin/env python3
"""mk_split.py LD OUT: the linker's own script for shared objects, with the code of these files in .text2 (tools/mk_mpimage2.py)."""
import re, subprocess, sys
# what Python itself rarely calls while a program runs: the compiler, big numbers, mathematics
FILES = ("parse compile scope emitbc mpz modmath modurandom "
         "libm_*").split()
t = subprocess.run([sys.argv[1], "-shared", "--verbose"], capture_output=True, text=True, check=True).stdout
t = t.split("=" * 50)[1]
i = t.index("  .text           :")
one = "    *%s.o(.text .text.*)\n"
j = t.index("  .rodata         :")
assert i < j
second = "  .text2 : ALIGN(4)\n  {\n" + "".join(one % f for f in FILES) + "  }\n"
# (a section goes to the first place that takes it, and .text comes first: all of its patterns have to leave these files out)
ex = "EXCLUDE_FILE(" + " ".join("*%s.o" % f for f in FILES) + ") "
k = t.index("}", i)
body = t[i:k].replace("*(SORT(.text.sorted.*))", "")
body = re.sub(r"\*\(([^)]*)\)", lambda m: "*(" + " ".join(ex + w for w in m.group(1).split()) + ")", body)
t = t[:i] + body + t[k:j] + second + t[j:]
open(sys.argv[2], "w").write(t)
