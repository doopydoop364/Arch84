#!/usr/bin/env bash
# Steps on the calculator, for other scripts: source it. Screenshots go to $SHOTDIR.
# Send files ONLY after a fresh reboot and BEFORE EVOSETUP: sending while EVOKER is in RAM
# scrambled the calculator's menu texts (2026-12-26, twice; a reboot cleared it).
WT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
SHOTDIR=${SHOTDIR:-/tmp}
usb() { (cd "$WT" && flock "${ARCH84_USB_LOCK:-/tmp/arch84-usb.lock}" timeout "${T:-20}" python3 evo_usb.py "$@" 2>&1 | tail -1); }
key() { usb --key "$1"; sleep "${2:-1}"; }
shot() { T=30 usb --screenshot "$SHOTDIR/$1.png" >/dev/null; [ -s "$SHOTDIR/$1.png" ]; }
is() {  # is NAME calc|cleared|grid|arch84 : what does that screenshot show?
  python3 - "$SHOTDIR/$1.png" "$2" <<'P'
import sys
from PIL import Image
i = Image.open(sys.argv[1]).convert("RGB")
p = i.getpixel
bar = 20 < max(p((300, 27))) < 110      # (grey; all black is the charging screen of a calculator that is off)
green = sum(1 for x in range(100, 220) for y in range(150, 170) if p((x, y))[1] > 120 and p((x, y))[0] < 60)
kind = "arch84" if bar and max(p((318, 236))) < 20 and max(p((2, 33))) < 250 else \
       "grid" if p((30, 40))[2] > 200 and p((30, 40))[0] < 60 and not bar else \
       "cleared" if bar and green > 100 else \
       "defrag" if bar and sum(1 for x in range(90, 230) if max(p((x, 85))) < 60) > 15 and all(min(p((x, 60))) > 240 for x in range(0, 320, 5)) else \
       "calc" if bar and all(min(p((x, 130))) > 240 for x in range(0, 320, 5)) else "other"   # defrag: TI cleans the Archive; never reboot then
print("screen:", kind)
sys.exit(kind != sys.argv[2])
P
}
wait_for() { for _ in $(seq "${TRIES:-12}"); do rm -f "$SHOTDIR/w.png"; shot w && is w "$1" >/dev/null 2>&1 && return 0; sleep 1; done; echo "never saw: $1"; return 1; }
# Type only after this: another screen takes the keys for its own (2026-12-26: ENTER said yes to the loader's question)
need_arch84() { TRIES=${TRIES:-6} wait_for arch84 || { echo "NOT TYPED: Arch84 is not on the screen"; exit 1; }; }
fresh_calc_screen() { usb --reboot; sleep 5; TRIES=25 wait_for cleared && key 15 && wait_for grid && key 9 && wait_for calc; }
