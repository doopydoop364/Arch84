"""EVOKER 2 and our loader on the emulated calculator, by the functions of its published installer: evoker2.py LOADER.evapp.
Only for the emulator: it reads the calculator's directory, which our rules forbid on the real one."""
import json, os, sys, time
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
# Not one transfer right after the other: the calculator loses the first packet when it comes within a millisecond of its last answer
# (seen in the emulator, where there is no cable to slow it down)
connect = install.evo_usb.connect
install.evo_usb.connect = lambda *a, **k: (time.sleep(0.1), connect(*a, **k))[1]
install.DEVICE_OS = "7.1.0.4421"
pk = json.load(open("jailbreak/package.json"))
install.install(pk, pk["apps"][:1], UI())
install.install_app(app, None, None, None, "MPLOADER", UI())
