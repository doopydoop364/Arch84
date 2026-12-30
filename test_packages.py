"""The commands in repo/src compared with the real ones on this PC: same output, same status.
Run: python3 test_packages.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

from test_pipes import mk

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "repo", "src")
FILES = {
    "f": "apple pie\nbanana\nCherry 12\n\napple 3 apple\nfoo.bar\nend of file\n",
    "g": "one\ntwo\nthree\nfour\nfive\nsix\nseven\neight\nnine\nten\n",
    "g2": "one\n2\nthree\nfour\nfive\nfive and a half\nsix\nseven\neight\nten\neleven\n",
    "n": "no newline at the end",
    "e": "",
    "t": "a\tb\tc\nlonger\tx\n\ty\n",
    "s1": "a 1\nb 2\nc 3\nc 4\ne 5\n",
    "s2": "b x\nc y\nd z\ne w q\n",
    "long": "the quick brown fox jumps over the lazy dog and runs away\n" * 3 + "x" * 90 + "\n",
    "rep": "x" * 200 + "\n",
    "u": "h\u00e9llo \u20ac\n",
    "p": "shirt tie\ntie jacket\npants shoes\npants belt\nbelt jacket\nshirt belt\nsocks shoes\n",
    "blk1": "a\nb\nc\na\nb\nb\na\n",
    "blk2": "c\nb\na\nb\na\nc\n",
}
CASES = r'''
tac g
tac f g
tac nosuch g
seq 5 | tac
paste g g2
paste -d: g f
paste -d ',;' g g2 f
paste -s g
paste -s -d+ g g2
seq 6 | paste - -
seq 7 | paste - - -
paste -d '\n' g g2
join s1 s2
join -a1 s1 s2
join -a 2 s1 s2
join -v1 s1 s2
join -t ' ' -1 1 -2 1 s1 s2
comm s1 s2
comm -12 s1 s2
comm -3 s1 s2
comm -23 s1 s2
fold -w 20 long
fold -s -w 20 long
fold long
fold -w3 t
expand t
expand -t4 t
factor 1 2 12 97 360 1001 65536 999983
factor 0
factor x
echo 12 15 | factor
tsort p
shuf -i 5-5
shuf -n0 g
shuf g | sort
shuf -e a b c | sort
truncate -s 5 f; cksum f
truncate -s 60 f; cksum f
truncate -s 0 f new; cksum f new
split -l 4 g; cat xaa; echo; cat xab; echo; cat xac
split -l 5 g part.; cat part.ab
printf 'a\nb\nc' > w; split -l 1 w p; cat pa? > all; cmp w all; echo $? $(wc -c < pac); split -l 2 - q < w; cat qab; cat w | split -l 3; cat xaa; split -l 2 g r; cat raa rab | wc -c
printf 'a\nb' > w; tac w; echo; tac w g w; tac < w | tac; echo; cat w | tac | wc -c; printf '\n\nb' | tac; printf 'b' | tac
printf 'ab\tc\n\td e' > w; expand w; echo; expand -t4 w w; echo; expand < w | wc -c; expand g w | tail -c 3
printf 'abcd\nefg' > w; fold -w 2 w; echo; fold -w3 w w; echo; fold -w 2 < w | wc -c; printf 'ab cd ef' | fold -s -w 4; printf 'abcd' | fold -w 4; fold g | wc -c
base64 f
base64 n
base64 u
base64 -w 20 g
base64 e
base64 f | base64 -d
echo aGk= | base64 -d
echo 'a!b' | base64 -d
cksum f
cksum e n u
cksum < g
md5sum f n e u
md5sum < f
sha256sum f n e u long
sha256sum < rep
md5sum f g > sums; md5sum -c sums
md5sum f > sums; echo x >> f; md5sum -c sums
cmp f f
cmp f g
cmp -s f g
cmp g g2
cmp e f
cmp f nosuch
seq 5 > a; seq 3 > b; cmp a b
diff f f
diff g g2
diff g2 g
diff f g
diff e g
diff g e
diff -q g g2
diff f nosuch
seq 20 > a; seq 20 | sed '3d;15s/$/x/' > b; diff a b
printf '{\n a\n}\n{\n b\n}\n' > a; printf '{\n a\n}\n{\n new\n}\n{\n b\n}\n' > b; diff a b
printf 'a\na\na\n' > a; printf 'a\na\na\na\n' > b; diff a b; diff b a
printf 'a\nb' > a; printf 'a\nb\n' > b; diff a b; diff b a; diff a a; diff -q a b; echo $?; diff -u a b | tail -n +3; diff - b < a; cat b | diff a -; cmp a b; cmp b a
printf 'a\nb' > a; printf 'a\nc' > b; diff a b; diff -u a b | tail -n +3; printf 'x\na\nb' > c; diff -u a c | tail -n +3; diff a c; diff e a; printf '\n' > n1; diff e n1; diff n1 a
diff -u g g2 | tail -n +3
diff -u e g | tail -n +3
diff -U1 g g2 | tail -n +3
seq 40 > a; seq 40 | sed '3d;30s/$/x/' > b; diff -u a b | tail -n +3
column -t s2
column -t -s: h
column -t f
hexdump -C f
hexdump -C rep
hexdump -C e
hexdump f
hexdump n
hexdump -C -n 5 f
look fi sorted
look zz sorted
cal 12 2026
cal 2 2024
cal 1 2027
cal -m 5 2026
cal 9 2030
cal 13 2026
tac -x f
for s in +3 -3 '<3' '>3' '<900' '>90' /4 %4 %1 +0 -999 1K 1KB +1K 7; do cp f a; truncate -s "$s" a; echo $? $(cat a | cksum); done; truncate -s +3 new; wc -c new; truncate -s -3 new2; wc -c new2
for s in x +x 3x /0 %0 +-3; do truncate -s "$s" f; echo $?; done; cksum f
join -a1 -a2 s1 s2; join -a 2 -a 1 s1 s2; join -v1 -v 2 s1 s2; join -a1 -a2 s1 e; join -a1 -a2 e s2; join -a1 -v2 s1 s2; join s1 -a1 s2; join -a2 -- s1 s2
'''.strip("\n").split("\n")
FILES["h"] = "a:bb:c\nlong:x:yy\nq\n"
FILES["sorted"] = "eight\nfifteen\nfifty\nfive\nfour\n"


def real(code):
    d = tempfile.mkdtemp()
    try:
        for n, t in FILES.items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        p = subprocess.run(["bash", "--norc", "-c", code], cwd=d, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"PATH": os.environ["PATH"], "HOME": d, "LC_ALL": "C", "TZ": "UTC"}, timeout=10)
        return p.stdout, p.returncode
    finally:
        shutil.rmtree(d)


def install(sh, *names):
    for name in names or sorted(os.listdir(SRC)):
        root = os.path.join(SRC, name, "root")
        for d, dirs, files in os.walk(root):
            rel = d[len(root):] or "/"
            if not sh.vfs.isdir(rel):
                sh.vfs.mkdir(rel)
            for f in files:
                with open(os.path.join(d, f), encoding="utf-8") as h:
                    sh.vfs.write(rel.rstrip("/") + "/" + f, h.read())


def ours(code):
    sh, t = mk()
    install(sh)
    for n, x in FILES.items():
        sh.vfs.write("/home/evo/" + n, x)
    sh._sink = out = [""]
    sh._esink = err = [""]
    sh.execute(code)
    sh.flush_out()
    from A84FS import dpieces
    return "".join(dpieces(out[0])), sh.status, "".join(dpieces(err[0]))


class RealTests(unittest.TestCase):
    def test_the_same_as_the_real_commands(self):
        for code in CASES:
            with self.subTest(code):
                self.maxDiff = None
                o, st, err = ours(code)
                ro, rst = real(code)
                if code.startswith("cal"):       # (trailing spaces differ between versions of cal)
                    o, ro = ("\n".join(x.rstrip() for x in t.split("\n")).rstrip() for t in (o, ro))
                ro = ro.replace(" char ", " byte ") if code.startswith("cmp") else ro    # (the word depends on the language)
                self.assertEqual((o, st), (ro, rst), err)
                self.assertNotIn("Error", err)

    def test_the_real_patch_takes_our_diff(self):
        import random
        rnd = random.Random(84)
        with tempfile.TemporaryDirectory() as d:
            for i in range(60):
                a = [rnd.choice("abcd") for i in range(rnd.randint(1, 25))]
                b = list(a) if i % 3 else [rnd.choice("abcd") for i in range(rnd.randint(1, 25))]
                for k in range(rnd.randint(1, 5)):
                    b[rnd.randrange(len(b))] = rnd.choice("abcdX")
                    b.insert(rnd.randrange(len(b)), rnd.choice("abcdY"))
                FILES["ra"], FILES["rb"] = "\n".join(a) + "\n" * (i % 4 > 1), "\n".join(b) + "\n" * (i % 5 > 1)     # (some without the last newline)
                for opt in ("", "-u ", "-U0 "):
                    o, st, err = ours("diff " + opt + "ra rb")
                    self.assertEqual((st, err), (1, ""))
                    f = os.path.join(d, "x")
                    with open(f, "w") as h:
                        h.write(FILES["ra"])
                    p = subprocess.run(["patch", "-s", f], input=o, text=True, capture_output=True)
                    self.assertEqual(p.returncode, 0, p.stdout + p.stderr + o)
                    with open(f) as h:
                        self.assertEqual(h.read(), FILES["rb"], (a, b, o))
                # and no longer than the shortest one
                o = ours("diff ra rb")[0]
                ro = real("diff -d ra rb")[0]
                n = lambda t: sum(x[:1] in "<>" for x in t.split("\n") if x)
                self.assertEqual(n(o), n(ro))
        del FILES["ra"], FILES["rb"]

    def test_tree(self):
        o, st, err = ours("mkdir -p a/b/c; touch a/x a/b/y a/.h; tree a")
        self.assertEqual(o, "a\n|-- b\n|   |-- c\n|   `-- y\n`-- x\n\n2 directories, 2 files\n")
        o, st, err = ours("mkdir -p a/b; touch a/x; tree -d a; tree -L 1 a; tree zz")
        self.assertIn("a\n`-- b\n\n1 directory\n", o)
        self.assertIn("zz  [error opening dir]", o)

    def test_names_that_change(self):
        o, st, err = ours("f=$(mktemp); test -f $f && echo yes; d=$(mktemp -d); test -d $d && echo yes; realpath f /")
        self.assertEqual(o, "yes\nyes\n/home/evo/f\n/\n")

    def test_long_programs_run_in_pieces(self):
        import A84A1
        src = "\n".join("def f%d():\n    # %s\n    return %d\n\n" % (i, "x" * 200, i) for i in range(20))
        src += '\nT = """\n' + "y" * 900 + '\n\nnot code\n"""\nif f3() == 3:\n    print(sum([f1(), f19()]), len(T))\n\nelse:\n    print("no")\n'
        a = list(A84A1.parts(src.split("\n")))
        self.assertGreater(len(a), 3)
        self.assertEqual("\n".join(x.rstrip("\n") for x in a).replace("\n", ""), src.replace("\n", ""))
        sh, t = mk()
        sh.vfs.write("/home/evo/p.py", src)
        sh._sink = out = [""]
        sh.execute("python p.py")
        sh.flush_out()
        self.assertEqual((out[0] if isinstance(out[0], str) else "".join(out[0]), sh.status), ("20 912\n", 0))

    def test_every_package_has_what_mkrepo_needs(self):
        import tools.mkrepo as M
        for n in os.listdir(SRC):
            info = M.read_info(os.path.join(SRC, n, "PKGINFO"))
            self.assertTrue(info["version"] and info["desc"], n)


if __name__ == "__main__":
    unittest.main()
