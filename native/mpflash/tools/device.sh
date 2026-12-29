#!/usr/bin/env bash
# Steps on the calculator, for other scripts: source it. Screenshots go to $SHOTDIR.
# Send files ONLY after a fresh reboot and BEFORE EVOSETUP: sending while EVOKER is in RAM
# scrambled the calculator's menu texts (2026-12-26, twice; a reboot cleared it).
WT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
SHOTDIR=${SHOTDIR:-/tmp}
usb() { (cd "$WT" && flock "${ARCH84_USB_LOCK:-/tmp/arch84-usb.lock}" timeout "${T:-20}" python3 evo_usb.py "$@" 2>&1 | tail -1); }
key() { usb --key "$1"; sleep "${2:-1}"; }
shot() { rm -f "$SHOTDIR/$1.png"; SAID=$(T=30 usb --screenshot "$SHOTDIR/$1.png"); [ -s "$SHOTDIR/$1.png" ]; }
is() {  # is NAME calc|cleared|grid|arch84|prompt : what does that screenshot show?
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
if kind == "arch84" and sys.argv[2] == "prompt" and any(
        all(min(p((x + a, y + b))) > 180 for a in range(10) for b in range(16)) and all(max(p((x - a, y + b))) < 40 for a in range(1, 10) for b in range(16))
        for x in range(10, 311) for y in range(34, 224)):
    kind = "prompt"     # a cursor, a whole light cell after an empty one: it takes keys (while it starts there is none)
print("screen:", kind)
sys.exit(kind != sys.argv[2])
P
}
# wait_for SCREEN|any: looks up to TRIES times (12), or with LIMIT for that many seconds. any: whatever it shows, but it answers
wait_for() {
  local n=0 calm=0 t=$SECONDS
  while if [ -n "$LIMIT" ]; then [ $((SECONDS - t)) -lt "$LIMIT" ]; else [ $((n++)) -lt "${TRIES:-12}" ]; fi; do
    rm -f "$SHOTDIR/w.png"
    if shot w && { [ "$1" = any ] || is w "$1" >/dev/null 2>&1; }; then return 0; fi
    # Refused: it still waits for the end of a transfer that a tool left. Asked again at once it goes on so for ever; after 4 to 6 s
    # of its time without a word it gives up. More each time, an emulated one can be slower than the clock
    case $SAID in *"NAK'd"*) calm=$((calm < 28 ? calm + 7 : calm)); sleep $calm;; *) sleep 1;; esac
  done
  echo "never saw: $1 ($SAID)"; return 1
}
# Type only after this: another screen takes the keys for its own (2026-12-26: ENTER said yes to the loader's question)
need_arch84() { TRIES=${TRIES:-6} wait_for arch84 || { echo "NOT TYPED: Arch84 is not on the screen"; exit 1; }; }
fresh_calc_screen() { usb --reboot; sleep 5; TRIES=25 wait_for cleared && key 15 && wait_for grid && key 9 && wait_for calc; }
