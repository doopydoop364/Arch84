"""EVOKER 2 and our loader on the emulated calculator, by the functions of its published installer: evoker2.py LOADER.evapp.
Only for the emulator: it reads the calculator's directory, which our rules forbid on the real one."""
import json, os, sys
if "EVO_USB_SERIAL" not in os.environ:
    sys.exit("STOPPED: only through tools/evoemu.sh DIR run")
R = os.environ.get("EVOKER2_SDK") or os.path.expanduser("~/ti84evo-emu-src/evoker2")
app = os.path.abspath(sys.argv[1])
os.chdir(R)
sys.dont_write_bytecode = True
sys.path[:0] = [R, R + "/installer"]
import install


class UI:
    def begin(self, m): print("..", m, flush=True)
    def done(self, m): print("ok", m, flush=True)
    def ask(self, m): return ""


install.init_usb_client()
install.DEVICE_OS = "7.1.0.4421"
pk = json.load(open("jailbreak/package.json"))
install.install(pk, pk["apps"][:1], UI())
install.install_app(app, None, None, None, "MPLOADER", UI())
