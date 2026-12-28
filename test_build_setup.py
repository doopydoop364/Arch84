"""native/mpflash/tools/setup_build.sh: a wrong download is refused, and what is not its own stays as it is. (No network, nothing is built.)"""
import os
import platform
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(ROOT, "native", "mpflash", "tools")
SETUP = os.path.join(TOOLS, "setup_build.sh")


def read(path):
    with open(path) as f:
        return f.read()


@unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "the pinned compiler is for x86-64 Linux")
class Setup(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home)
        self.dir = os.path.join(self.home, "arch84-mpflash")
        self.bin = os.path.join(self.home, "bin")
        # a "network" that answers everything with the same wrong text
        self.script(self.bin + "/curl", 'while [ $# -gt 0 ]; do [ "$1" = -o ] && { echo wrong > "$2"; exit; }; shift; done; echo \'{"token": "x"}\'')
        for t in "git make gcc ar tar gzip zstd".split():       # (a small machine may lack some; they are not reached)
            if not shutil.which(t):
                self.script(self.bin + "/" + t, "exit 1")

    def script(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + text + "\n")
        os.chmod(path, 0o755)

    def run_setup(self):
        env = dict(os.environ, HOME=self.home, PATH=self.bin + ":" + os.environ["PATH"])
        return subprocess.run(["bash", SETUP], env=env, capture_output=True, text=True, timeout=60)

    def test_a_wrong_download_is_refused(self):
        r = self.run_setup()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("devkitARM.tgz is not the file it should be (SHA-256)", r.stderr)
        self.assertEqual(os.listdir(self.dir), [])

    def test_a_checkout_of_your_own_is_not_touched(self):
        sums = dict(re.findall(r"^(DK_SHA|GCC_SHA)=(\w{64})$", read(SETUP), re.M))
        self.script(self.dir + "/devkitARM/bin/arm-none-eabi-gcc", "exit 0")
        os.makedirs(self.dir + "/libgcc-v8m")
        for name, key in ("devkitARM", "DK_SHA"), ("libgcc-v8m", "GCC_SHA"):
            with open("%s/%s/.arch84-setup" % (self.dir, name), "w") as f:
                f.write(sums[key] + "\n")
        os.makedirs(self.dir + "/micropython/py")
        with open(self.dir + "/micropython/py/qstr.c", "w") as f:
            f.write("mine\n")
        r = self.run_setup()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("micropython is not from this script", r.stderr)
        self.assertEqual(read(self.dir + "/micropython/py/qstr.c"), "mine\n")
        self.assertEqual(sorted(os.listdir(self.dir)), ["devkitARM", "libgcc-v8m", "micropython"])

    def test_the_build_has_no_path_of_one_pc(self):
        for name in "build_flash.sh", "setup_build.sh":
            self.assertNotIn("/home/", read(os.path.join(TOOLS, name)))


if __name__ == "__main__":
    unittest.main()
