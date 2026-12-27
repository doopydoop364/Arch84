#!/usr/bin/env bash
# type.sh NAME TEXT [SECONDS]: type into Arch84 (\n = ENTER; capitals and {} [] too), wait, screenshot $SHOTDIR/NAME.png. Only if Arch84 is on the screen.
. "$(dirname "$0")/device.sh"; need_arch84
K=$(python3 "$(dirname "$0")/typekeys.py" "$2") || exit 1
for k in $K; do key "$k" 0.05; done
sleep "${3:-2}"; shot "$1"
