#!/usr/bin/env python3
"""Does this version still install and work? On an empty emulated calculator: deploy.py, TI's Python App, some commands, a save.

  python3 tools/check_emulated.py MAIN [FLASH]

MAIN: a checkout of `main` with the emulator built (tools/evoemu.sh, native/evoemu/README.md). FLASH: a calculator with only TI's OS."""
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
main = os.path.abspath(sys.argv[1])
flash = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else "~/ti84evo-emu-src/os/fresh.flash")
sys.path.insert(0, main + "/tools")
import release_check

DEV = ". native/mpflash/tools/device.sh; "
c = release_check.Calc("older", start=False)
c.env["SPEED"] = "8"
try:
    c.tool("start", flash)
    c.tool("run", "bash", "-c", DEV + "wait_for any && fresh_calc_screen")
    c.tool("run", sys.executable, HERE + "/deploy.py", "--archive-modules", "--bundle")
    c.tool("run", "bash", "-c", DEV + "key 31 2; key 26 4; key 53 5; wait_for prompt")
    c.learn()
    # (70 KB right after the start; each command used stays loaded, so this comes first)
    c.ask("more than 45000 bytes free", "[ \"$(free | tail -n 1 | tr -s ' ' | cut -d ' ' -f 4)\" -gt 45000 ]", 60)
    c.ask("starts in TI's Python App", '[ "$(uname -s)" = Arch84 ]', 60)
    c.ask("a loop and arithmetic", 's=0; for i in 1 2 3; do s=$((s+i)); done; [ $s = 6 ]', 60)
    c.ask("saves, and the files are whole", "echo kept > a && sync && fsck > /dev/null", 120)
    c.ask("Python", '[ "$(python -c "print(2**40)")" = 1099511627776 ]', 90)
finally:
    c.close()
print("ALL OK")
