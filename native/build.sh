#!/bin/sh
# Build a native Evo app to an .ev2i image with the EVOKER SDK (Clang or ARM GCC).
# Set EVOKER_SDK to the rEVOluTIon checkout (default: ~/Downloads/rEVOluTIon).
set -eu
SDK=${EVOKER_SDK:-$HOME/Downloads/rEVOluTIon}
src=$1; out=${2:-${1%.c}.ev2i}
exec python3 "$SDK/evoker/tools/build_app.py" "$src" "$out"
