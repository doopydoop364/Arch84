#!/usr/bin/env bash
# From the calculator screen: EVOSETUP, EVOKER, to ARCH84 (EVOKER 1: MPLOADER, the last of the list). Does not run it: look at r5 first.
. "$(dirname "$0")/device.sh"
# a picture can be refused for some seconds after a transfer (wait_for in device.sh): once was not enough, 2026-12-30 on GitHub
look() { for _ in 1 2 3; do shot "$1" && return; sleep 7; done; fail "no picture: $SAID"; }
fail() { echo "STOPPED: $1 (see $SHOTDIR)"; exit 1; }
key 31 1.5; key 26 3; look r1
# the first program must be highlighted (blue row), else there is no EVOSETUP: tools/restore_evosetup.py
python3 -c "
from PIL import Image
p=Image.open('$SHOTDIR/r1.png').convert('RGB').getpixel((280,40)); raise SystemExit(not (p[2]>200 and p[0]<60))" || fail "no program in the Python app"
key 53 7
for i in $(seq 40) done; do     # until its last line, "evosetup wrote=41416"; 5 s, once over a minute (a key while it runs is refused)
  [ $i = done ] && fail "EVOSETUP did not finish"
  look r2; python3 -c "
from PIL import Image
i=Image.open('$SHOTDIR/r2.png').convert('RGB'); raise SystemExit(not any(max(i.getpixel((x,y)))<90 for x in range(60,200) for y in range(169,182)))" && break
  sleep 1
done
key 54; key 55; look r3
# No "Quit Python App?" window but TI's copyright line: the weird mode. EVOKER's block of memory has moved by 8 bytes, its text table with it;
# happens with an odd number of variables on the calculator (NATIVE_PLAN, update 13). Reboot, make it even, once more.
if ! python3 -c "
from PIL import Image
i=Image.open('$SHOTDIR/r3.png').convert('RGB'); raise SystemExit(max(i.getpixel((5,200)))>200)"; then
  [ -n "$PADDED" ] && fail "weird mode again, with an even count too"
  echo "weird mode: once more with one variable more or less"
  fresh_calc_screen && (cd "$WT" && timeout 60 python3 native/mpflash/tools/slots.py --pad) || fail "no filler"
  PADDED=1 exec bash "$0"
fi
key 9 2; wait_for grid || fail "not on the home grid"
key 4 1.5; look r4; key 9 2
# EVOKER 1: MPLOADER is the last. EVOKER 2 sorts by title and shows the icon of the chosen one, twice as large, on the right: until it is ours
ours() {
  look r5; python3 - "$SHOTDIR/r5.png" "$WT/native/mploader/icon.png" <<'P'
import sys
from PIL import Image
s = Image.open(sys.argv[1]).convert("RGB")
if sum(1 for x in range(208, 312) for y in range(30, 220) if s.getpixel((x, y))[0] > 150 and s.getpixel((x, y))[2] < 80) > 1000:
    sys.exit(2)                 # the bar goes over the whole width: EVOKER 1
i = Image.open(sys.argv[2]).convert("RGBA")
want = [(x, y, i.getpixel((x, y))) for x in range(16) for y in range(16) if i.getpixel((x, y))[3]]
sys.exit(not any(all(sum(abs(a - b) for a, b in zip(s.getpixel((X + 2 * x, Y + 2 * y)), c)) < 40 for x, y, c in want)
                 for X in range(206, 222) for Y in range(28, 46)))
P
}
for k in 1 4; do            # down, then up
  for _ in $(seq 25); do
    ours; case $? in 0) exit 0;; 2) for _ in $(seq 10); do key 1 0.2; done; look r5; exit 0;; esac
    cp "$SHOTDIR/r5.png" "$SHOTDIR/r4b.png"; key $k 0.3; look r5; cmp -s "$SHOTDIR/r5.png" "$SHOTDIR/r4b.png" && break
  done
done
fail "ARCH84 is not in the list"
