#!/usr/bin/env python3
"""mk_split.py LD OUT: the linker's own script for shared objects, with the code of these files in .text2 and .text3 (tools/mk_mpimage2.py)."""
import re, subprocess, sys
# what Python itself rarely calls while a program runs: the compiler, big numbers, mathematics
FILES = "parse parsenumbase compile scope emitbc emitcommon reader mpz arch84_job formatfloat builtinimport persistentcode".split()
# what is put in its place by Arch84 itself (port/pack.c), not by the loader: nothing that runs before that
THIRD = "libm_* modmath modurandom objset arch84_evapp arch84_front arch84_net arch84_chip8 arch84_cvm arch84_crypt arch84_inflate arch84_mod arch84_keys".split()
t = subprocess.run([sys.argv[1], "-shared", "--verbose"], capture_output=True, text=True, check=True).stdout
t = t.split("=" * 50)[1]
i = t.index("  .text           :")
one = "    *%s.o(.text .text.*)\n"
j = t.index("  .rodata         :")
assert i < j
second = "".join("  %s : ALIGN(4)\n  {\n%s  }\n" % (n, "".join(one % f for f in x)) for n, x in ((".text3", THIRD), (".text2", FILES)))
# (a section goes to the first place that takes it, and .text comes first: all of its patterns have to leave these files out)
ex = "EXCLUDE_FILE(" + " ".join("*%s.o" % f for f in FILES + THIRD) + ") "
k = t.index("}", i)
body = t[i:k].replace("*(SORT(.text.sorted.*))", "")
body = re.sub(r"\*\(([^)]*)\)", lambda m: "*(" + " ".join(ex + w for w in m.group(1).split()) + ")", body)
t = t[:i] + body + t[k:j] + second + t[j:]
# room for the slots of mk_mpimage2.py at the end of .data: behind .bss they would bring its zeros into the file
i = t.index("  .data           :")
i = t.index("}", i)
t = t[:i] + "  . = ALIGN(4); HIDDEN(arch84_third = .); . += 8 + 760;\n  " + t[i:]
open(sys.argv[2], "w").write(t)
