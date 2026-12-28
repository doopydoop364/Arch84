#!/usr/bin/env bash
# Reboot (clears RAM!), then store the interpreter, all packs and the loader. Then: EVOSETUP, EVOKER, MPLOADER.
set -e -o pipefail       # a failed send must stop here
. "$(dirname "$0")/device.sh"
fresh_calc_screen
cd "$WT"
flock "${ARCH84_USB_LOCK:-/tmp/arch84-usb.lock}" timeout 200 python3 native/mpflash/tools/store_mpvars.py --store | grep -v tokens
MPLOADER_EV2I=$WT/native/mploader/mploader.ev2i flock "${ARCH84_USB_LOCK:-/tmp/arch84-usb.lock}" timeout 60 python3 native/mpflash/tools/install_loader.py --install
shot installed
