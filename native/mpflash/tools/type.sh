#!/usr/bin/env bash
# type.sh NAME TEXT [SECONDS]: type into Arch84 (\n = ENTER; capitals and {} [] too), wait, screenshot $SHOTDIR/NAME.png. Only if Arch84 is on the screen.
. "$(dirname "$0")/device.sh"; need_arch84; export WT
K=$(python3 "$(dirname "$0")/typekeys.py" "$2") || exit 1
# one USB session for all keys (a program for each key took 0.3 s). In pieces: a long command must not lose what follows it
python3 - $K <<'P' || exit 1
import os, sys, time
sys.path[:0] = [os.environ["WT"], os.environ["WT"] + "/tools"]
import evo_usb
from usblock import usb_lock
keys = [int(k) for k in sys.argv[1:]]
with usb_lock():
    i = 0
    while i < len(keys):
        n = next((j + 1 for j in range(i, len(keys)) if keys[j] == 9), len(keys))     # up to the next ENTER
        evo_usb.send_scancodes(keys[i:n], delay=0.02)
        time.sleep(0.6)
        i = n
P
sleep "${3:-2}"; shot "$1"
