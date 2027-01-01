"""The apps in repo/src (files, notes, todo, calc) driven with key presses."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "emu"), os.path.join(HERE, "tools")]
from emu import BS, CLEAR, DOWN, ENTER, LEFT, RIGHT, SECOND, UP, keys_for_text as T
from test_editor import shell
from test_packages import install


PACKAGES = ("files", "notes", "calc", "write", "clock", "chem", "solve", "stats", "settings", "convert", "cards", "calendar")


def play(line, *keys, setup=(), gfx=True):
    # -> (shell, terminal); every frame that was painted is in term.frames
    flat = []
    for k in keys:
        flat += T(k) if isinstance(k, str) else [k]
    sh, term, ti = shell(flat, gfx)
    install(sh, *PACKAGES)
    frames = []
    old = term.paint

    def paint(rows):
        frames.append("\n".join(r if isinstance(r, str) else "".join(x[0] for x in r) for r in rows))
        old(rows)
    term.paint = paint
    term.frames = frames
    for s in setup:
        sh.execute(s)
    sh._esink = sh.errors = [""]
    sh.execute(line)
    sh.flush_out()
    term.left = len(getattr(ti, "keys", ()))
    return sh, term


SETUP = ["mkdir -p d/sub", "echo one > d/a.txt", "echo two > d/b.txt", "cd d"]


class FilesTests(unittest.TestCase):
    def test_looks_around_and_leaves(self):
        for gfx in (True, False):
            sh, t = play("files", DOWN, LEFT, CLEAR, setup=SETUP, gfx=gfx)
            self.assertEqual((sh.status, sh.errors), (0, [""]))
            self.assertIn("/home/evo/d", t.frames[-3 if gfx else 0] + t.frames[0])
            self.assertIn("> sub/", t.frames[0])
            self.assertIn("a.txt", t.frames[0])
            self.assertIn("> a.txt", t.frames[1])
            self.assertIn("> d/", t.frames[2])

    def test_opens_a_folder(self):
        sh, t = play("files", ENTER, CLEAR, setup=SETUP)
        self.assertIn("(nothing here)", t.frames[1])
        self.assertIn("/home/evo/d/sub", t.frames[1])

    def test_copy_rename_delete(self):
        sh, t = play("files", "a", RIGHT, DOWN, ENTER, BS, BS, BS, BS, BS, "c.txt", ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/c.txt"), "one\n", t.frames[-3:])
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, ENTER, "2", ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "b.txt2", "sub"])
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, DOWN, ENTER, DOWN, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "sub"])
        # "No" is the first answer
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, DOWN, ENTER, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "b.txt", "sub"])

    def test_asks_before_it_replaces(self):
        keys = ["a", RIGHT, DOWN, ENTER, BS, BS, BS, BS, BS, "b.txt", ENTER]
        sh, t = play("files", *keys, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/b.txt"), "two\n")
        sh, t = play("files", *keys, DOWN, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/b.txt"), "one\n")

    def test_not_a_folder_and_a_pipe(self):
        self.assertIn("Not a directory", play("files a.txt", setup=SETUP)[0].errors[0])


    def test_picks_up_and_puts_down(self):
        pick = ["a", RIGHT, DOWN, DOWN, DOWN, DOWN, ENTER]
        sh, t = play("files", *pick, "s", ENTER, RIGHT, ENTER, CLEAR, setup=SETUP)
        self.assertEqual((sh.vfs.listdir("/home/evo/d"), sh.vfs.listdir("/home/evo/d/sub")), (["b.txt", "sub"], ["a.txt"]), t.frames[-3:])
        sh, t = play("files", *pick, "s", ENTER, RIGHT, DOWN, ENTER, CLEAR, setup=SETUP)
        self.assertEqual((sh.vfs.listdir("/home/evo/d"), sh.vfs.listdir("/home/evo/d/sub")), (["a.txt", "b.txt", "sub"], ["a.txt"]))
        # a folder into itself: no
        sh, t = play("files", "s", RIGHT, DOWN, DOWN, DOWN, ENTER, ENTER, RIGHT, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "b.txt", "sub"])
        self.assertIn("it is there already", t.frames[-1])

    def test_find_and_info(self):
        sh, t = play("files", RIGHT, UP, UP, UP, ENTER, "deep", ENTER, ENTER, CLEAR, setup=SETUP + ["echo x > sub/deeper"])
        self.assertIn("/home/evo/d/sub", t.frames[-1])
        self.assertIn("> deeper", t.frames[-1])
        sh, t = play("files", "a", RIGHT, DOWN, DOWN, DOWN, DOWN, DOWN, ENTER, CLEAR, CLEAR, setup=SETUP)
        self.assertIn("4 characters", t.frames[-2])
        self.assertIn("1 lines", t.frames[-2])


class MoreAppsTests(unittest.TestCase):
    def test_convert(self):
        for q, want in (("5 km mi", "5 km = 3.106856 mi"), ("100 C F", "100 C = 212 F"), ("0 K C", "0 K = -273.15 C"), ("1 gal L", "1 gal = 3.7854118 L"),
                        ("1 MB bit", "1 MB = 8000000 bit"), ("12 in to cm", "12 in = 30.48 cm"), ("180 deg rad", "180 deg = 3.1415927 rad")):
            self.assertIn(want, "\n".join(play("convert " + q)[1].lines))
        self.assertIn("usage", play("convert 5 km kg")[0].errors[0])
        sh, t = play("convert", ENTER, DOWN, ENTER, "2", ENTER, CLEAR, CLEAR)
        self.assertIn("m      2000", t.frames[-2])

    def test_cards(self):
        put = ["mkdir cards", "echo 'dog = Hund' > cards/de"]
        sh, t = play("cards", DOWN, ENTER, ENTER, LEFT, ENTER, RIGHT, ENTER, CLEAR, setup=put)
        text = "\n".join(t.frames)
        self.assertIn("Hund", text)
        self.assertIn("0 of 1 right at once", text)
        sh, t = play("cards", ENTER, "fr", ENTER, "chat", ENTER, "cat", ENTER, ENTER, CLEAR)
        self.assertEqual(sh.vfs.read("/home/evo/cards/fr"), "chat = cat\n")

    def test_calendar(self):
        import calendar
        with open(os.path.join(HERE, "repo/src/calendar/root/usr/bin/calendar")) as f:
            src = f.read()
        space = {}
        exec(src[src.index("def "):src.index("\nnow = today()")], space)
        for y in range(2000, 2101):
            for m in range(1, 13):
                self.assertEqual((space["first"](y, m), space["days"](y, m)), calendar.monthrange(y, m))
        put = ["date -s '2026-12-24 10:00' > /dev/null"]
        sh, t = play("calendar", RIGHT, ENTER, ENTER, "party", ENTER, CLEAR, CLEAR, setup=put)
        self.assertEqual(sh.vfs.read("/home/evo/.calendar"), "2026-12-25 party\n")
        self.assertIn("December 2026", t.frames[0])
        self.assertIn("[24]", t.frames[0])
        self.assertIn("party", t.frames[-1])
        sh, t = play("calendar", *[DOWN] * 2, CLEAR, setup=put)
        self.assertIn("January 2027", t.frames[-1])
        self.assertIn("[ 7]", t.frames[-1])

    def test_settings(self):
        sh, t = play("settings", ENTER, *[BS] * 6, "bob", ENTER, UP, ENTER, CLEAR)
        self.assertEqual(sh.k.hostname(), "bob")
        self.assertIn("startx\n", sh.vfs.read("/home/evo/.ashrc"))
        sh, t = play("settings", UP, ENTER, ENTER, CLEAR)
        self.assertNotIn("startx", sh.vfs.read("/home/evo/.ashrc"))
        sh, t = play("settings", *[DOWN] * 4, ENTER, DOWN, ENTER, CLEAR)
        self.assertEqual(sh.prompt(), "~ $ ")
        sh, t = play("settings", DOWN, ENTER, DOWN, ENTER, "2026-12-24 18:30", ENTER, CLEAR)
        self.assertIsNotNone(sh.vfs.clk, t.frames[-1])
        sh, t = play("settings", *[DOWN] * 3, ENTER, DOWN, ENTER, CLEAR)
        self.assertEqual(sh.vfs.read("/etc/theme"), "dracula\n")
        self.assertIn("Colours           dracula", t.frames[-1])
        play("theme arch")

    def test_settings_of_the_flash_build(self):
        import test_editor
        off = []
        test_editor.FakeTI.power = lambda ti, *n: off.append(n) and None
        self.addCleanup(delattr, test_editor.FakeTI, "power")
        sh, t = play("settings", UP, UP, UP, ENTER, DOWN, ENTER, CLEAR)
        self.assertEqual(sh.vfs.read("/etc/systemd/logind.conf"), "IdleActionSec=10min\n")
        self.assertIn((10,), off)
        self.assertIn("Switch off after  10 min", t.frames[-1])
        sh, t = play("settings", *[UP] * 5, ENTER, CLEAR)
        self.assertIn("Save by itself    yes", t.frames[-1])
        self.assertIsNotNone(sh.vfs.get("/etc/systemd/system/multi-user.target.wants/autosave.service", False))
        sh, t = play("settings", *[UP] * 5, ENTER, ENTER, CLEAR)
        self.assertIn("Save by itself    no", t.frames[-1])

    def test_desktop_at_start(self):
        sh, t = play("echo ok")
        sh._starting = True
        sh.execute("startx")
        self.assertEqual(sh.then, "startx")


class NotesTests(unittest.TestCase):
    def test_todo(self):
        sh, t = play("todo", ENTER, "milk", ENTER, UP, ENTER, CLEAR)
        self.assertEqual(sh.vfs.read("/home/evo/.todo"), "x milk\n", t.frames)
        sh, t = play("todo add buy eggs; todo add x; todo done 2; todo rm 1; todo | cat")
        self.assertEqual(sh.vfs.read("/home/evo/.todo"), "x x\n")
        self.assertIn(" 1 [x] x", "\n".join(t.lines))
        self.assertIn("no number 9", play("todo done 9")[0].errors[0])

    def test_notes(self):
        two = ["mkdir notes", "echo hello > notes/greet", "echo milk > notes/shop"]
        sh, t = play("notes", CLEAR, setup=two)
        self.assertIn("> greet         hello", t.frames[0])
        self.assertIn("+ new note", t.frames[0])
        sh, t = play("notes MILK", CLEAR, setup=two)
        self.assertNotIn("greet", t.frames[0])
        sh, t = play("notes", RIGHT, DOWN, DOWN, ENTER, DOWN, ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/notes"), ["shop"])
        sh, t = play("notes", RIGHT, DOWN, ENTER, "2", ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/notes"), ["greet2", "shop"])
        sh, t = play("notes | cat", setup=two)
        self.assertIn("shop: milk", "\n".join(t.lines))


INDEX = "/var/lib/pacman/sync/remote.db"


class SoftwareTests(unittest.TestCase):
    def put(self):
        rows = ["ARCH84-REPO 2", "calc\t1.2\tcalc-1.2.ar84\t6257\t354d-af35\t\tapps\t25000\tcalc\tcalc: exact fractions, variables, 2pi, 5!, sin 30",
                "snake\t1.0\tsnake-1.0.ar84\t900\tab-cd\t\tgames\t20000\tsnake\tthe game"]
        return ["mkdir -p /var/lib/pacman/sync /var/lib/pacman/local/snake"] + [
            "printf '%s\\n' '" + r + "' >> " + INDEX for r in rows]

    def shop(self, *keys):
        return play("software", *keys, setup=self.put())

    def test_the_list(self):
        sh, t = self.shop(CLEAR)
        self.assertEqual(sh.errors, [""])
        for w in ("> calc", "  snake             installed", "+ get the newest list", "+ update everything"):
            self.assertIn(w, t.frames[1])
        self.assertEqual(sh.then, "")

    def test_in_flash_the_downloaded_list_counts_after_an_update_too(self):
        from unittest import mock
        import types
        import A84PO
        with mock.patch.object(A84PO, "BUILD", "1.new"), mock.patch.object(A84PO, "TI", types.SimpleNamespace(part=None)):
            sh, t = self.shop(CLEAR)
        self.assertEqual(sh.errors, [""])
        self.assertIn("> calc", t.frames[1])

    def test_what_it_asks_the_shell_to_do(self):
        # pacman runs when the program is gone: it needs the memory
        sh, t = self.shop("c", ENTER, ENTER)
        self.assertEqual(sh.then, "pacman -S --noconfirm calc")
        self.assertIn("not installed, 6257 bytes", t.frames[-1])
        self.assertIn("exact fractions", t.frames[-1])
        self.assertEqual(self.shop("s", ENTER, ENTER, DOWN, ENTER)[0].then, "pacman -R --noconfirm snake")
        self.assertEqual(self.shop(DOWN, ENTER, ENTER, ENTER, CLEAR)[0].then, "")       # "No" is the first answer
        self.assertEqual(self.shop(UP, UP, ENTER)[0].then, "pacman -Sy")
        self.assertEqual(self.shop(UP, ENTER)[0].then, "pacman -Syu")

    def test_from_the_desktop_it_comes_back(self):
        import A84A2
        from unittest import mock
        with mock.patch.object(A84A2, "pick", lambda sh, i: ("software", 3)):
            sh, t = play("startx", UP, ENTER)
        self.assertEqual((sh.then, sh.desktop), ("pacman -Syu; startx -k", 3))
        # what pacman said stays a moment, then the desktop is there without a key
        with mock.patch("time.sleep") as nap:
            sh, t = play("echo said; startx -k", CLEAR)
            self.assertEqual((sh.status, sh.errors), (0, [""]))
            nap.reset_mock()
            sh, t = play("echo said; false; startx -k", ENTER, CLEAR)       # an error: until a key is pressed
            self.assertEqual((sh.status, t.left, nap.call_count), (0, 0, 0))
        self.assertIn("(any key: back)", "".join(t.frames))

    def after(self, first, *keys):
        # the desktop with the program `first` chosen, then what the prompt does with sh.then ("done" stands for pacman)
        from unittest import mock
        import A84A2
        picks = []

        def pick(sh, i):
            picks.append(i)
            return (first, 3) if len(picks) == 1 else (None, i)
        with mock.patch.object(A84A2, "pick", pick), mock.patch("time.sleep"):
            sh, t = play("startx", *keys, setup=self.put())
            ran, sh.then = sh.then, ""
            del t.frames[:]
            if ran:
                t.ti.keys = [CLEAR]
                sh.execute("echo done; startx -k")
        self.assertEqual((sh.status, sh.errors), (0, [""]))
        return ran, picks, t

    def test_the_store_is_back_after_an_install(self):
        ran, picks, t = self.after("software", "c", ENTER, ENTER)
        self.assertEqual(ran, "pacman -S --noconfirm calc; startx -k")
        self.assertEqual(picks, [0, 3])
        self.assertIn("> calc", "".join(t.frames))      # (the Store came first, then CLEAR led to the desktop)
        ran, picks, t = self.after("software", "s", ENTER, ENTER, DOWN, ENTER)
        self.assertIn("> snake", "".join(t.frames))     # the line it was on


class WriteTests(unittest.TestCase):
    def saved(self, *keys, setup=(), name="t"):
        sh, t = play("write " + name, *keys, setup=setup)
        self.assertEqual(sh.errors, [""], t.frames[-1:])
        return (sh.vfs.read("/home/evo/" + name) if sh.vfs.isfile("/home/evo/" + name) else None), t

    def test_types_and_saves(self):
        self.assertEqual(self.saved("one two", ENTER, "three", CLEAR)[0], "one two\nthree\n")
        self.assertEqual(self.saved("abc", BS, "d", ENTER, BS, "e", CLEAR)[0], "abde\n")
        self.assertEqual(self.saved("abc", LEFT, LEFT, "x", ENTER, "y", CLEAR)[0], "ax\nybc\n")
        self.assertEqual(self.saved(CLEAR)[0], None)        # nothing typed, nothing saved

    def test_breaks_between_words(self):
        line = "the quick brown fox jumps over the lazy dog again and again"
        text, t = self.saved(line, CLEAR)
        self.assertEqual(text, line + "\n")
        rows = [r.rstrip() for r in t.frames[-1].split("\n")[1:-1] if r.strip()]
        self.assertGreater(len(rows), 1)
        self.assertEqual(" ".join(rows).split(), line.split())
        self.assertIn("12 words", t.frames[-1])

    def test_changes_a_long_text(self):
        put = ["seq 40 > t"]
        want = "".join("%d\n" % n for n in range(1, 41))
        self.assertEqual(self.saved("x", CLEAR, setup=put)[0], want[:-1] + "x\n")
        text, t = self.saved(UP, UP, UP, "x", CLEAR, setup=put)
        self.assertEqual(text, want.replace("\n37\n", "\n37x\n"))
        self.assertIn("37x", t.frames[-1])
        self.assertNotIn("t~", "".join(play("write t", "x", CLEAR, setup=put)[0].vfs.listdir("/home/evo")))

    def test_every_key_every_width(self):
        # random typing against a simple model: a list of characters
        import random
        from emu import BS as B
        rnd = random.Random(84)
        for n in range(12):
            keys, model, at = [], [], 0
            for i in range(120):
                k = rnd.choice(["a", "b", " ", "word", ENTER, B, LEFT, RIGHT])
                keys.append(k)
                if k == B:
                    if at:
                        at -= 1
                        del model[at]
                elif k == LEFT:
                    at = max(0, at - 1)
                elif k == RIGHT:
                    at = min(len(model), at + 1)
                else:
                    for c in "\n" if k == ENTER else k:
                        model.insert(at, c)
                        at += 1
            got = self.saved(*keys, CLEAR)[0]
            self.assertEqual(got or "", "".join(model) + ("" if not model or model[-1] == "\n" else "\n"), n)

    def test_the_list_of_texts(self):
        two = ["mkdir texts", "echo hello > texts/a", "echo milk > texts/b"]
        sh, t = play("write", ENTER, "essay", ENTER, "hi", CLEAR, CLEAR)
        self.assertEqual(sh.vfs.read("/home/evo/texts/essay"), "hi\n")
        sh, t = play("write", DOWN, RIGHT, DOWN, ENTER, DOWN, ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/texts"), ["b"])
        sh, t = play("write", DOWN, RIGHT, ENTER, "2", ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/texts"), ["a2", "b"])


class ScreenTests(unittest.TestCase):
    """clock and table draw by themselves"""
    def words(self, line, *keys, setup=()):
        from test_editor import FakeTD, FakeTI
        said = []
        gap = [0]

        def get_key(ti, w):
            # without waiting: every key once, let go in between
            gap[0] ^= 1
            if w == 0 and gap[0]:
                return 0
            if not ti.keys:
                raise EOFError()
            return ti.keys.pop(0)
        wait = FakeTI.get_key
        if line == "clock":
            FakeTI.get_key = get_key
        old = FakeTD.draw_text
        FakeTD.draw_text = lambda s, x, y, t: said.append(t)
        try:
            sh, t = play(line, *keys, setup=setup)
        finally:
            FakeTD.draw_text = old
            FakeTI.get_key = wait
        self.assertEqual(sh.errors, [""], said[-5:])
        return said, sh, t

    def test_table(self):
        said, sh, t = self.words("table", RIGHT, DOWN, CLEAR)
        for w in ("1  H  Hydrogen", "2  He  Helium", "10  Ne  Neon", "period 2  group 18"):
            self.assertIn(w, said)
        said, sh, t = self.words("table", ENTER, "gold", ENTER, "m", "", CLEAR, CLEAR)
        self.assertIn("79  Au  Gold", said)
        said, sh, t = self.words("table", *[RIGHT] * 117, UP, UP, CLEAR)
        self.assertIn("118  Og  Oganesson", said)

    def test_clock(self):
        said, sh, t = self.words("clock", CLEAR)
        self.assertIn("Clock", said)
        self.assertIn("not set: ntpdate sets it", said)
        said, sh, t = self.words("clock", RIGHT, ENTER, ENTER, RIGHT, UP, CLEAR)
        self.assertIn("up/down minutes  ENTER start", said)

    def test_the_hands(self):
        import types
        lines = []

        class TD:
            def set_color(self, *c): self.c = c
            def fill_rect(self, *a): pass
            def draw_line(self, *a): lines.append((self.c, a))
        with open(os.path.join(HERE, "repo/src/clock/root/usr/bin/clock")) as f:
            src = f.read()
        space = {"td": TD()}
        exec("from math import cos, sin\n" + src[src.index("def hand("):src.index("def hms")], space)
        space["hands"](3 * 3600, None)              # three o'clock: hour to the right, the others up
        ends = {c: a[2:] for c, a in lines[-7:]}
        self.assertEqual(ends[(235, 60, 60)], (160, 44))
        self.assertTrue(192 <= ends[(255, 255, 255)][0] <= 196 and 98 <= ends[(255, 255, 255)][1] <= 104, ends)
        for t in range(0, 43200, 61):
            space["hands"](t, 0)
        self.assertTrue(all(90 <= a[i] <= 230 and 30 <= a[i + 1] <= 171 for c, a in lines for i in (0, 2)))
        said, sh, t = self.words("clock", ENTER, RIGHT, LEFT, ENTER, CLEAR)
        self.assertIn("ENTER hands/digits  < > change", said)

    def test_the_date(self):
        import datetime
        with open(os.path.join(HERE, "repo/src/clock/root/usr/bin/clock")) as f:
            src = f.read()
        part = src[src.index("def date"):src.index("mode = 0")]
        space = {}
        exec(part, space)
        for d in range(0, 9000, 7):
            day = datetime.date(2020, 1, 1) + datetime.timedelta(d)
            self.assertEqual(space["date"](d * 86400 + 5), day.strftime("%a ") + str(day.day) + day.strftime(" %B %Y"))


class TypedTests(unittest.TestCase):
    def test_stats_and_solve_ask(self):
        t = play("stats", ENTER, "1 2 3 4", ENTER, ENTER, CLEAR, CLEAR)[1]
        self.assertIn("median  2.5", t.frames[-2])
        t = play("stats", ENTER, "0,1 1,3", ENTER, UP, ENTER, "2,5", ENTER, ENTER, CLEAR, CLEAR)[1]
        self.assertIn("y = 2 x + 1", t.frames[-2])
        t = play("solve", ENTER, "2x+3=7", ENTER, ENTER, CLEAR, CLEAR)[1]
        self.assertIn("x = 2", t.frames[-2])


SUMS = r"""
1/3+1/6 | 1/2 = 0.5
2pi | 6.283185307
3(4+5) | 27
5! | 120
2^-3 | 1/8 = 0.125
-2^2 | -4
x=7/2 | x = 7/2 = 3.5
x x | 49/4 = 12.25
sqrt 2 | 1.414213562
sqrt(9/4) | 3/2 = 1.5
sqrt(16)! | 24
sqrt(4)% | 1/50 = 0.02
abs(-3)! | 6
deg | angles in degrees
sin(30) | 0.5
cos 90 | 0
200*15% | 30
0.1+0.2 | 3/10 = 0.3
1e3+1 | 1001
2^3^2 | 512
2/3 | 2/3 ~ 0.6666666667
ans*3 | 2
(2+3 | 5
log 1000 | 3
30! | 265252859812191058636308480000000
atan 1 | 45
rad | angles in radians
sin(pi) | 0
floor(-2.5) | -3
round 2.5 | 3
abs(-3/4) | 3/4 = 0.75
1/0 | ! divide by zero
sqrt(-1) | ! not a real number
foo | ! unknown: foo
3+ | ! unfinished
9^9^9 | ! too large
1.5.2 | ! bad number
sin=3 | ! not a name for a variable: sin
2)3 | ! unexpected )
""".strip().split("\n")


class CalcTests(unittest.TestCase):
    def test_sums(self):
        sh, t = play("true")
        for line in SUMS:
            q, want = line.split(" | ")
            sh._sink = out = [""]
            sh._esink = err = [""]
            sh.execute("calc '" + q + "'")
            sh.flush_out()
            got = "".join(out[0]).strip() or "! " + "".join(err[0]).strip().replace("calc: ", "")
            self.assertEqual(got, want, q)

    def test_typed_and_piped(self):
        sh, t = play("calc", "1/4", ENTER, "+1", ENTER, CLEAR)
        self.assertIn("1/4 = 0.25", t.frames[-1])
        self.assertIn("5/4 = 1.25", t.frames[-1])
        self.assertEqual(sh.vfs.read("/home/evo/.calc"), "ans 5 4\n")
        sh, t = play("printf '1+1\\n2^10\\n' | calc | cat")
        self.assertIn("2\n1024", "\n".join(t.lines))


class SmallerTests(unittest.TestCase):
    """tools/mkrepo.py packs programs without comments and spaces"""
    def test_no_part_to_compile_gets_longer(self):
        import A84A1
        import mkrepo
        n = 0
        for d, _, names in os.walk(os.path.join(HERE, "repo/src")):
            for name in names:
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    old = f.read()
                new = mkrepo.smaller(old)
                if new == old:
                    continue
                n += 1
                longest = [max(len(x) for x in A84A1.parts(t.split("\n"))) for t in (new, old)]
                self.assertLess(len(new), len(old), name)
                self.assertLess(longest[0], longest[1], name)
                self.assertLessEqual(max(map(len, new.split("\n"))), 500, name)
        self.assertGreater(n, 20)

    def test_other_files_stay_as_they_are(self):
        import mkrepo
        for t in ("#!/bin/sh\n# a  comment\necho  a\n", "a = 1  # text\n", ""):
            self.assertEqual(mkrepo.smaller(t), t)


if __name__ == "__main__":
    unittest.main()
