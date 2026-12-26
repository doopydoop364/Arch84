#!/usr/bin/env bash
# From the calculator screen: EVOSETUP, EVOKER, down to MPLOADER (the last of the list). Does not run it: look at r5 first.
. "$(dirname "$0")/device.sh"
fail() { echo "STOPPED: $1 (see $SHOTDIR)"; exit 1; }
key 31 1.5; key 26 3; shot r1
# the first program must be highlighted (blue row), else there is no EVOSETUP: tools/restore_evosetup.py
python3 -c "
from PIL import Image
p=Image.open('$SHOTDIR/r1.png').convert('RGB').getpixel((280,40)); raise SystemExit(not (p[2]>200 and p[0]<60))" || fail "no program in the Python app"
key 53 7
for i in $(seq 40) done; do     # until its last line, "evosetup wrote=41416"; 5 s, once over a minute (a key while it runs is refused)
  [ $i = done ] && fail "EVOSETUP did not finish"
  shot r2; python3 -c "
from PIL import Image
i=Image.open('$SHOTDIR/r2.png').convert('RGB'); raise SystemExit(not any(max(i.getpixel((x,y)))<90 for x in range(60,200) for y in range(169,182)))" && break
  sleep 1
done
key 54; key 55; shot r3; key 9 2; wait_for grid || fail "not on the home grid"
key 4 1.5; shot r4; key 9 2
for _ in $(seq "${DOWNS:-13}"); do key 1 0.2; done
shot r5
