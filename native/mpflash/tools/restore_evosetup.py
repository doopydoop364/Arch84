#!/usr/bin/env python3
"""Put EVOSETUP back in the archive when the Python app says "No programs found".

Opening the Python app MOVES the archived EVOSETUP to RAM; running it archives it again. So opening the
app WITHOUT running EVOSETUP and then rebooting loses it. This stores the program and PY2RAM (the note
that makes the app fetch it), the same way installer/install.py does, and nothing else.
Run it on the calculator screen, before EVOKER is loaded. --store to really do it."""
import os, sys
from pathlib import Path
R = Path(os.environ.get("REVOLUTION_ROOT", Path.home() / "Downloads/rEVOluTIon"))
os.chdir(R)
sys.path[:0] = [str(R), str(R / "installer")]
import install as I
I.init_usb_client()
pkg = I.evopack.load_package(I.JAILBREAK)
res, arch = I.evopack.partition_apps(pkg, [a["id"] for a in pkg["apps"]])
_, mods, src = I.evopack.build_install_payload(I.JAILBREAK, pkg, res, os_version="7.1.0.4421")
text = "".join("#%s\r\n" % n for n in ["EVOSETUP"] + [m.upper() for m, _ in mods])
assert not mods and "idx" in src
print(repr(text), len(src))
if "--store" in sys.argv:
    I.store_archive_container(I._name_tokens("evosetup"), I._source_container("evosetup", src))
    I.store_archive_container(I.PY2RAM_TOKENS, I._source_container("PY2RAM", text, I.PY2RAM_TOKENS))
    print("stored EVOSETUP and PY2RAM")
