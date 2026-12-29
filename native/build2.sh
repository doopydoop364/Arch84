#!/bin/sh
# Build our loader for EVOKER 2.x: one .evapp file. EVOKER2_SDK: a checkout of rEVOluTIon v2.
#   sh native/build2.sh [OUTPUT]
set -eu
SDK=${EVOKER2_SDK:-$HOME/ti84evo-emu-src/evoker2}
HERE=$(cd "$(dirname "$0")" && pwd); out=${1:-$HERE/mploader/mploader.evapp}
T=$(mktemp -d); trap 'rm -rf -- "$T"' EXIT
PYTHONDONTWRITEBYTECODE=1 python3 - "$SDK" "$HERE/mploader/loader.c" "$T" <<'P'
import sys
from pathlib import Path
sdk, src, t = sys.argv[1:]
sys.path.insert(0, sdk)
from evoker.tools import build_app as b, evimg
cc, ld = b.find_cc(), b.find_ld()
b.compile_source(cc, src, t + "/app.o")
entry = evimg.object_entry(Path(t, "app.o").read_bytes())
# Python's stack is the app's. No back buffer: 150 KB more for the heap
data = b.link_app(cc, ld, [t + "/app.o"], t + "/app.elf", entry, heap_min=0x18000, stack_size=0x9000, flags=evimg.FLAG_DIRECT_SCREEN)
Path(t, "app.bin").write_bytes(data)
P
python3 "$SDK/evoker/tools/pack_app.py" "$T/app.bin" "$out" --title ARCH84 --desc "Linux-like shell" --icon "$HERE/mploader/icon.png"
