"""native/mpflash/tools/device.sh waits until the calculator answers, and leaves one alone that refuses: a made-up calculator and clock."""
import os
import subprocess
import tempfile
import unittest

try:
    from PIL import Image
except ImportError:
    Image = None

ROOT = os.path.dirname(os.path.abspath(__file__))
# usb: at second $SECONDS the calculator says what `now` says; a picture is a file with the name of its screen in it
FAKE = r'''
. native/mpflash/tools/device.sh
sleep() { SECONDS=$((SECONDS + $1)); }
is() { [ "$(cat "$SHOTDIR/$1.png")" = "$2" ]; }
usb() {
  echo "$SECONDS" >> "$SHOTDIR/asked"
  local a; a=$(now)
  case $a in screen*) echo "${a#screen }" > "$2"; echo "screenshot saved to $2";; *) echo "$a";; esac
}
unset SECONDS       # (bash's own one also goes on by itself: on a busy PC a second passed between two lines)
SECONDS=0
'''
REFUSED = "RuntimeError: packet S seq 0 NAK'd after 3 retries"


class Wait(unittest.TestCase):
    def sh(self, now, command, **env):
        with tempfile.TemporaryDirectory() as d:
            e = {k: v for k, v in os.environ.items() if k not in ("TRIES", "LIMIT")}
            r = subprocess.run(["bash", "-c", FAKE + "now() {\n" + now + "\n}\n" + command + '; s=$?; echo "at $SECONDS"; exit $s'],
                               cwd=ROOT, env=dict(e, SHOTDIR=d, **env), capture_output=True, text=True, timeout=60)
            with open(d + "/asked") as f:
                asked = [int(x) for x in f]
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout, asked

    def test_goes_on_as_soon_as_the_screen_is_there(self):
        code, out, asked = self.sh('[ $SECONDS -ge 40 ] && echo screen calc || echo screen other', "wait_for calc", LIMIT="180")
        self.assertEqual(code, 0, out)
        self.assertIn(asked[-1], (40, 41))

    def test_gives_up_at_the_limit(self):
        code, out, asked = self.sh("echo TransportTimeout", "wait_for calc", LIMIT="60")
        self.assertEqual(code, 1)
        self.assertIn("never saw: calc (TransportTimeout)", out)
        self.assertIn(asked[-1], (58, 59))

    def test_any_is_the_first_answer(self):
        code, out, asked = self.sh('[ $SECONDS -ge 20 ] && echo screen other || echo TransportTimeout', "wait_for any", LIMIT="180")
        self.assertEqual(code, 0, out)
        self.assertIn(asked[-1], (20, 21))

    def test_a_refusing_calculator_is_left_alone(self):
        # it refuses until it was left alone for so many seconds: 6 at its own speed, 24 at a quarter of it
        for need in (6, 24):
            now = '''local last; last=$(tail -n 2 "$SHOTDIR/asked" | head -n 1)
              [ $((SECONDS - last)) -ge %d ] && : > "$SHOTDIR/well"
              [ -e "$SHOTDIR/well" ] && echo screen calc || echo "%s"''' % (need, REFUSED)
            code, out, asked = self.sh(now, "wait_for calc")
            self.assertEqual(code, 0, (need, out, asked))

    def test_without_a_limit_it_counts_its_looks(self):
        for env, n in (({}, 12), ({"TRIES": "3"}, 3)):
            code, out, asked = self.sh("echo screen other", "wait_for calc", **env)
            self.assertEqual((code, len(asked)), (1, n), out)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_the_prompt_is_the_cursor_not_the_start(self):
        def screen(d, *cells):
            i = Image.new("RGB", (320, 240))
            i.paste((80, 80, 80), (0, 0, 320, 31))
            for x, y, color in cells:
                i.paste(color, (x, y, x + 10, y + 16))
            i.save(d + "/x.png")
            r = subprocess.run(["bash", "-c", '. native/mpflash/tools/device.sh; is x prompt; echo $?; is x arch84; echo $?'],
                               cwd=ROOT, env=dict(os.environ, SHOTDIR=d), capture_output=True, text=True, timeout=60)
            return r.stdout.split("\n")[1:4:2]
        light, cyan = (224, 224, 224), (72, 216, 216)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(screen(d, (160, 174, light)), ["0", "0"])
            self.assertEqual(screen(d), ["1", "0"])                                         # it starts
            self.assertEqual(screen(d, (260, 122, cyan), (270, 122, light)), ["1", "0"])    # the color bar of neofetch


if __name__ == "__main__":
    unittest.main()
