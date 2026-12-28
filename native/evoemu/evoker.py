"""EVOKER on the calculator, by the functions of its published installer (~/Downloads/rEVOluTIon); for evoemu.sh DIR install."""
import json, os, sys
R = os.path.expanduser("~/Downloads/rEVOluTIon"); os.chdir(R); sys.path[:0] = [R, R + "/installer"]
import install
install.init_usb_client()
print(install.evo_usb.get_device_info().get("pkg-version"))
class UI:
    def begin(self, m): print("..", m, flush=True)
    def done(self, m): print("ok", m, flush=True)
    def ask(self, m): print("??", m); return ""
from pathlib import Path
for p in ("jailbreak/package.json",):
    pk = json.loads(Path(p).read_text())
print({k: (v if len(str(v)) < 200 else type(v).__name__) for k, v in pk.items()})
install.DEVICE_OS = "7.1.0.4421"
install.install(pk, pk["apps"][:1], UI())
