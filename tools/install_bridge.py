#!/usr/bin/env python3
"""Install the network bridge in its own folder and run it as a user service (Linux, systemd).

  python3 tools/install_bridge.py [--no-start]

Copies what the bridge needs from this tree to ~/.local/share/arch84/bridge, so that work in progress in a git checkout never
changes the running bridge, and points ~/.config/systemd/user/arch84-bridge.service there. An older unit file is kept beside it
as arch84-bridge.service.old. Run it again to update."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEST = os.path.expanduser("~/.local/share/arch84/bridge")
UNIT = os.path.expanduser("~/.config/systemd/user/arch84-bridge.service")
FILES = ["evo_usb.py", "deploy.py", "A84NT.py", "A84NS.py", "A84ST.py", "A84FS.py", "A84CZ.py", "A84CM.py", "A84CV.py", "A84CY.py",
         "A84BL.py", "A84BT.py", "A84CD.py", "A84CG.py", "A84KN.py", "A84MS.py", "tools/a84backup.py", "tools/a84rescue.py", "tools/a84uninstall.py", "tools/a84native.py",
         "repo/arch84.pub", *(["repo/arch84-testing.pub"] if os.path.isfile(os.path.join(ROOT, "repo", "arch84-testing.pub")) else []), "tools/a84bridge.py", "tools/a84link.py", "tools/a84pair.py", "tools/a84nat.py", "tools/a84web.py", "tools/a84update.py", "tools/a84screen.py", "tools/glyphs.json",
         "tools/csc.py", "tools/usblock.py"]
SERVICE = """[Unit]
Description=Arch84 network bridge for the TI-84 Evo (screen in, key presses out)
# the calculator is a USB device: the bridge simply retries until it is plugged in

[Service]
Type=simple
WorkingDirectory=%h/.local/share/arch84/bridge
ExecStart=/usr/bin/python3 %h/.local/share/arch84/bridge/tools/a84bridge.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=5
# allow more hosts in ~/.config/arch84/bridge.conf ("allow = host host"), then: systemctl --user restart arch84-bridge

[Install]
WantedBy=default.target
"""


def copy(dest=DEST):
    new = dest + ".new"
    shutil.rmtree(new, ignore_errors=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(new, f)), exist_ok=True)
        shutil.copy(os.path.join(ROOT, f), os.path.join(new, f))
    # it must start on its own, before it replaces the one that works
    r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path[:0] = [%r, %r]; import a84bridge, a84link, a84nat, a84pair, a84web, a84update, a84screen, deploy, "
                        "csc, usblock, a84backup, a84rescue, a84uninstall, a84native, A84BL, A84BT, A84CG, A84KN, A84MS; from A84CZ import lz_decompress" % (new + "/tools", new)], capture_output=True, text=True)
    if r.returncode:
        sys.exit("a file is missing in FILES:\n" + r.stderr)
    old = dest + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(dest):
        os.rename(dest, old)
    os.rename(new, dest)


def main():
    copy()
    os.makedirs(os.path.dirname(UNIT), exist_ok=True)
    if os.path.isfile(UNIT):
        with open(UNIT) as f:
            now = f.read()
        if now != SERVICE:
            shutil.copy(UNIT, UNIT + ".old")
    with open(UNIT, "w") as f:
        f.write(SERVICE)
    print("installed in " + DEST)
    if "--no-start" not in sys.argv:
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(["systemctl", "--user", "enable", "arch84-bridge"], check=True)
        subprocess.run(["systemctl", "--user", "restart", "arch84-bridge"], check=True)
        print(subprocess.run(["systemctl", "--user", "is-active", "arch84-bridge"], capture_output=True, text=True).stdout.strip())


if __name__ == "__main__":
    main()
