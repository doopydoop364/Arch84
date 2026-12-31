"""mkdir -p, cp -r, ls -l, cut, tr, nl, seq, test, [, expr."""
import unittest
from A84FS import DEFAULT_DIRS

from testutil import *
from A84SH import Shell
from A84KN import Kernel
from A84MS import MemStorage


class T:
    def __init__(self):
        self.text = ""

    def write(self, s):
        self.text += s.replace("\x01", "E:")

    def post(self, s, pending=False):
        pass

    def busy(self):
        pass

    def clear(self):
        pass


def mk():
    t = T()
    return Shell(Kernel(MemStorage()), t), t


class CmdTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    # -- mkdir -p / cp -r / ls -l
    def test_mkdir_p(self):
        self.assertEqual(self.r("mkdir -p a/b/c"), "")
        self.assertTrue(self.sh.vfs.isdir("/home/evo/a/b/c"))
        self.assertEqual(self.r("mkdir -p a/b/c a/x"), "")                 # existing is fine
        self.assertIn("File exists", self.r("mkdir a"))
        self.r("echo 1 > f")
        self.assertIn("Not a directory", self.r("mkdir -p f/x"))
        self.assertEqual(self.r("mkdir -p /tmp/p/q /tmp/r"), "")
        self.assertIn("missing operand", self.r("mkdir -p"))

    def test_cp_r(self):
        self.r("mkdir -p a/b; echo hi > a/b/f; echo top > a/t")
        self.assertEqual(self.r("cp -r a a2"), "")
        self.assertEqual(self.r("cat a2/b/f a2/t"), "hi\ntop\n")
        self.r("echo changed > a/t")
        self.assertEqual(self.r("cat a2/t"), "top\n")                      # independent copies
        self.assertEqual(self.r("cp -r a /tmp"), "")
        self.assertEqual(self.r("cat /tmp/a/b/f"), "hi\n")
        self.assertIn("omitting directory", self.r("cp a a3"))
        self.assertIn("into itself", self.r("cp -r a a/b/in"))
        self.assertIn("into itself", self.r("cp -r a a"))
        self.r("mkdir sub")
        self.assertIn("into itself", self.r("cp -r / sub"))                # the root is inside everything
        self.assertIn("into itself", self.r("cp -r / /tmp"))
        self.assertIn("into itself", self.r("cp -r /home sub"))
        self.assertIn("into itself", self.r("cp -r ../.. ."))
        self.assertEqual(self.r("ls sub"), "")
        self.r("cp -R a2 a4")
        self.assertTrue(self.sh.vfs.isfile("/home/evo/a4/b/f"))
        self.assertEqual(self.r("cp -r a2/t a2/b"), "")                    # files still work with -r
        self.assertTrue(self.sh.vfs.isfile("/home/evo/a2/b/t"))

    def test_head_tail_dash_number(self):
        self.r("seq 5 > n")
        self.assertEqual(self.r("head -2 n"), "1\n2\n")
        self.assertEqual(self.r("tail -2 n"), "4\n5\n")
        self.assertEqual(self.r("cat n | head -1"), "1\n")
        self.assertIn("No such file", self.r("head -x n"))
        self.r("echo a > m")
        self.assertEqual(self.r("head -q -n 1 n m"), "1\na\n")
        self.assertEqual(self.r("tail -v -n 1 m"), "==> m <==\na\n")

    def test_unset_functions(self):
        # -f did nothing, and said nothing
        gone = "E:ash: command not found: f\n"
        self.r("f(){ echo F; }")
        self.r("f=1")
        self.r("unset f")                   # both: the variable goes first
        self.assertEqual(self.r("echo [$f]; f"), "[]\nF\n")
        self.r("unset f")
        self.assertEqual(self.r("f"), gone)
        self.r("f(){ echo F; }")
        self.r("f=1; unset -f f")
        self.assertEqual(self.r("echo $f"), "1\n")
        self.assertEqual(self.r("f"), gone)
        self.r("f(){ echo F; }")
        self.r("unset -v f; unset -v f")
        self.assertEqual(self.r("f"), "F\n")
        self.assertIn("-x: invalid option", self.r("unset -x f"))

    def test_help_goes_straight_to_man(self):
        import sys
        sys.modules.pop("A84C2", None)
        page = self.r("man cd")
        self.assertEqual(self.r("help cd"), page)
        self.assertNotIn("A84C2", sys.modules)
        self.r("help(){ echo mine $1; }")
        self.assertEqual(self.r("help cd"), "mine cd\n")

    def test_a_mistyped_command_into_dev_null(self):
        # there is nothing to put back there: it raised VFSError
        self.assertEqual(self.r("rm -r > /dev/null"), "E:rm: missing operand\n")
        self.r("echo keep > f")
        self.assertIn("f kept", self.r("rm -r > f"))
        self.assertEqual(self.r("cat f"), "keep\n")

    def test_ls_l(self):
        self.r("mkdir d; echo hello > f")
        out = self.r("ls -l")
        self.assertRegex(out, "drwxr-xr-x     0 ..... d/\n")
        self.assertRegex(out, "-rw-r--r--     6 ..... f\n")
        self.assertNotIn(".ashrc", out)
        self.assertIn(".ashrc", self.r("ls -la"))
        self.assertIn(".ashrc", self.r("ls -al"))
        self.assertEqual(self.r("ls"), "d/  f\n")

    # -- cut / tr / nl / seq
    def test_cut(self):
        self.r("echo a:b:c > f; echo d:e >> f; echo nocolon >> f")
        self.assertEqual(self.r("cut -d : -f 2 f"), "b\ne\nnocolon\n")
        self.assertEqual(self.r("cut -d: -f1,3 f"), "a:c\nd\nnocolon\n")
        self.assertEqual(self.r("cut -d : -f 2- f"), "b:c\ne\nnocolon\n")
        self.assertEqual(self.r("cat f | cut -c 1-3"), "a:b\nd:e\nnoc\n")
        self.assertEqual(self.r("cut -c2 f"), ":\n:\no\n")
        self.assertIn("must specify", self.r("cut f"))
        self.assertIn("single character", self.r("cut -d ab -f 1 f"))
        self.assertIn("must specify", self.r("cut -f 0 f"))
        self.assertIn("No such file", self.r("cut -f1 nosuch"))

    def test_tr(self):
        self.assertEqual(self.r("echo hello | tr a-z A-Z"), "HELLO\n")
        self.assertEqual(self.r("echo hello | tr el ip"), "hippo\n")
        self.assertEqual(self.r("echo hello | tr -d l"), "heo\n")
        self.assertEqual(self.r("echo a-b | tr - _"), "a_b\n")
        self.assertEqual(self.r("echo abc | tr abc x"), "xxx\n")                 # SET2 is padded
        self.r("echo a b > f")
        self.assertEqual(self.r("tr ' ' '\\n' < f"), "a\nb\n")
        self.assertIn("usage", self.r("tr a"))
        self.assertIn("usage", self.r("tr a b c"))

    def test_nl_and_seq(self):
        self.assertEqual(self.r("echo x | nl"), "     1\tx\n")
        self.assertEqual(self.r("seq 3"), "1\n2\n3\n")
        self.assertEqual(self.r("seq 2 4"), "2\n3\n4\n")
        self.assertEqual(self.r("seq 10 -3 1"), "10\n7\n4\n1\n")
        self.assertEqual(self.r("seq 5 1"), "")
        self.assertIn("zero increment", self.r("seq 1 0 5"))
        self.assertIn("invalid", self.r("seq a"))
        self.assertIn("too many", self.r("seq 100000"))
        self.assertEqual(self.r("seq 3 | nl | tail -n 1"), "     3\t3\n")

    # -- test / [ / expr
    def test_test_and_brackets(self):
        self.r("mkdir d; echo x > f")
        for line, want in (("test -f f", 0), ("test -f d", 1), ("test -d d", 0), ("test -e nosuch", 1),
                           ("test -e f", 0), ("[ -d d ]", 0), ("[ ! -d d ]", 1), ("test -z ''", 0),
                           ("test -n ''", 1), ("test -n abc", 0), ("test a = a", 0), ("test a = b", 1),
                           ("test a != b", 0), ("test 3 -lt 10", 0), ("test 10 -lt 3", 1), ("test 5 -ge 5", 0),
                           ("test 5 -ne 5", 1), ("[ 2 -eq 2 ]", 0), ("test", 1), ("test abc", 0), ("test ''", 1)):
            self.r(line)
            self.assertEqual(self.sh.status, want, line)
        self.assertIn("missing ]", self.r("[ -f f"))
        self.assertIn("integer expression expected", self.r("test a -lt 3"))
        self.assertEqual(self.sh.status, 2)
        self.assertIn("unknown operator", self.r("test -q f"))

    def test_expr(self):
        for line, out in (("expr 2 + 3", "5\n"), ("expr 10 - 4", "6\n"), ("expr 6 '*' 7", "42\n"),
                          ("expr 7 / 2", "3\n"), ("expr 7 % 4", "3\n"), ("expr abc", "abc\n")):
            self.assertEqual(self.r(line), out, line)
        self.assertEqual(self.r("expr 1 - 1"), "0\n")
        self.assertEqual(self.sh.status, 1)
        self.assertIn("division by zero", self.r("expr 1 / 0"))
        self.assertIn("non-integer argument", self.r("expr a + 1"))
        self.assertIn("unexpected argument", self.r("expr 1 2"))

    def test_scripting_with_lists(self):
        self.sh.vfs.write("/usr/bin/chk", "test -f $1 && echo yes $1 || echo no $1\n")
        self.r("echo x > here")
        self.assertEqual(self.r("chk here"), "yes here\n")
        self.assertEqual(self.r("chk gone"), "no gone\n")
        self.sh.vfs.write("/usr/bin/count", "seq $1 | wc -l\n")
        self.assertEqual(self.r("count 7"), "7\n")

    def test_registered_lazily(self):
        from A84CD import LAZY
        for c in "cut tr nl seq test [ expr".split():
            self.assertIn(c, LAZY)


class TextOptions(unittest.TestCase):
    # expected: what GNU coreutils print (LC_ALL=C, TZ=UTC)
    def setUp(self):
        CmdTests.setUp(self)

    def r(self, line):
        return CmdTests.r(self, line)

    def same(self, *cases):
        for line, want in cases:
            self.assertEqual(self.r(line), want, line)

    def test_sort_options(self):
        self.r("printf 'b:10\\na:9\\nC:1.5\\na:-2\\n' > f; printf 'x 2K\\ny 1M\\nz 30\\n' > h; printf 'v1.10\\nv1.9\\nv1.2\\n' > v")
        self.same(("sort -t: -k2n f", "a:-2\nC:1.5\na:9\nb:10\n"), ("sort -t : -k 2,2nr f", "b:10\na:9\nC:1.5\na:-2\n"),
                  ("sort -t: -k1,1 -k2,2nr f", "C:1.5\na:9\na:-2\nb:10\n"), ("sort -f f", "a:-2\na:9\nb:10\nC:1.5\n"),
                  ("sort -t: -k1,1 -u f", "C:1.5\na:9\nb:10\n"), ("sort -k2h h", "z 30\nx 2K\ny 1M\n"),
                  ("sort -V v", "v1.2\nv1.9\nv1.10\n"), ("sort -k1.4 v", "v1.10\nv1.2\nv1.9\n"), ("sort -o v v; cat v", "v1.10\nv1.2\nv1.9\n"),
                  ("sort -c v; echo $?", "0\n"))
        self.assertIn("sort: f:2: disorder: a:9", self.r("sort -c f"))
        self.assertIn("invalid key 'x'", self.r("sort -k x f"))

    def test_tr_options(self):
        self.same(("echo aabbcc | tr -s ab", "abcc\n"), ("echo aabb | tr -s a-z A-Z", "AB\n"), ("echo 'Hi 84!' | tr -cd '[:digit:]'", "84"),
                  ("echo Hi | tr '[:lower:]' '[:upper:]'", "HI\n"), ("echo 'a1 b2' | tr -cs a-z '\\n'", "a\nb\n"), ("echo abc | tr -t abc x", "xbc\n"),
                  ("echo aXbb | tr -ds X b", "ab\n"), ("echo a-b | tr -- - _", "a_b\n"), ("echo ab | tr -ct a X", "ab\n"), ("echo a | tr a '\\102'", "B\n"))
        self.assertIn("reverse order", self.r("echo a | tr z-a x"))
        self.assertIn("invalid character class 'x'", self.r("echo a | tr '[:x:]' x"))

    def test_uniq_skips_and_compares(self):
        self.r("printf 'a 1 x\\nb 1 x\\nb 2 x\\nB 2 y\\n' > f")
        self.same(("uniq -f1 f", "a 1 x\nb 2 x\nB 2 y\n"), ("uniq -w 1 -i f", "a 1 x\nb 1 x\n"), ("uniq -s 2 -c f", "      2 a 1 x\n      1 b 2 x\n      1 B 2 y\n"))
        self.assertIn("invalid number 'x'", self.r("uniq -f x f"))

    def test_expr_match(self):
        self.same(("expr abc : 'a.'", "2\n"), ("expr match a.txt '.*\\.\\(.*\\)'", "txt\n"), ("expr abc : x; echo $?", "0\n1\n"), ("expr 1 + abc : 'a*'", "2\n"))

    def test_help_everywhere(self):
        for c in ("ls", "seq", "poweroff", "cd"):
            self.assertIn("usage: " + c, self.r(c + " --help"))
        self.same(("echo --help", "--help\n"), ("f() { echo mine $1; }; f --help", "mine --help\n"))

    def test_sizes(self):
        self.r("seq 900 > f")
        self.assertIn("K", self.r("df -h /").split("\n")[1])
        self.assertIn("No such file", self.r("df /nix"))
        self.assertIn("invalid option -- 'x'", self.r("df -x"))
        self.assertIn("up ", self.r("uptime -p"))

    def test_small_ones(self):
        self.r("echo hi > t; echo '#!/usr/bin/python' > p; ln -s t l; mkdir d; touch e; echo h\u00e9 > u; echo x > /usr/bin/zz")
        self.assertEqual(self.r("file t p l d e u no"), "t: ASCII text\np: Python script, text executable\nl: symbolic link to t\nd: directory\ne: empty\n"
                         "u: Unicode text, UTF-8 text\nno: cannot open 'no' (No such file or directory)\n")
        self.same(("arch", "evo\n"), ("whereis ls zz no", "ls: built-in\nzz: /usr/bin/zz\nno:\n"), ("tty", "/dev/tty\n"),
                  ("echo() { :; }; builtin echo yes", "yes\n"))
        self.assertIn("not a shell builtin", self.r("builtin zz"))

    def test_date_formats(self):
        self.same(("date -d 2026-12-24 '+%A %-d %B %Y, %j'", "Thursday 24 December 2026, 358\n"),
                  ("date -d '2026-07-04 13:05' '+%I:%M %p %s'", "01:05 PM 1783170300\n"), ("date -Iseconds -d @0", "1970-01-01T00:00:00+00:00\n"),
                  ("date +%F -d '2026-12-31 tomorrow'", "2027-01-01\n"), ("date +%F -d '2026-03-01 2 days ago'", "2026-02-27\n"),
                  ("date -u -d '2024-02-29 1 year'", "Sat Mar  1 00:00:00 2025\n"))
        self.r("date -s '2026-12-23 22:00'; touch f")
        self.assertIn("invalid date 'rubbish x'", self.r("date -d 'rubbish x'"))
        self.same(("date -r f '+%F %H'", "2026-12-23 22\n"), ("date +%Y", "2026\n"))

    def test_expr_seq_du(self):
        self.r("mkdir d d/e; printf %02000d 1 > d/f; printf 12345 > d/e/g")
        self.same(("expr 7 - 2 - 1", "4\n"), ("expr 2 + 3 '*' 4", "14\n"), ("expr '(' 2 + 3 ')' '*' 4", "20\n"), ("expr -7 / 2", "-3\n"),
                  ("expr 10 '>' 9", "1\n"), ("expr abc '<' b", "1\n"), ("expr length hello", "5\n"), ("expr substr hello 2 3", "ell\n"),
                  ("expr '' '|' x", "x\n"), ("expr 3 '&' 0; echo $?", "0\n1\n"), ("seq 1 0.5 2", "1.0\n1.5\n2.0\n"), ("seq 0.1 0.1 0.3", "0.1\n0.2\n0.3\n"),
                  ("seq -w 8 10", "08\n09\n10\n"), ("seq -s, 3", "1,2,3\n"), ("seq 3 1", ""), ("seq -w -1 1", "-1\n00\n01\n"))
        self.assertEqual(self.r("du -h d").split(), ["5", "d/e", "1.9K", "d"])
        self.assertEqual(self.r("du -a d/e").split(), ["5", "d/e/g", "5", "d/e"])
        self.assertEqual(self.r("du -d0 -c d").split(), ["2005", "d", "2005", "total"])

    def test_names_history_alias(self):
        self.same(("hostname box-1; hostname", "box-1\n"), ("alias ls='ls -F'; which -a ls", "ls: aliased to ls -F\nls: shell built-in command\n"),
                  ("unalias -a; alias", ""))
        self.assertIn("invalid", self.r("hostname a_b"))
        self.sh.k.history[:] = ["one", "two", "three"]
        self.same(("history 2", "2  two\n3  three\n"))

    def test_a_carriage_return_stays(self):
        # (HTTP wants its lines to end with both; some servers refuse others)
        self.r("printf 'a\\r\\nb' > f; echo -e 'c\\r' >> f")
        self.assertEqual(self.sh.vfs.read(self.sh.resolve("f")), "a\r\nbc\r\n")

    def test_cut_uniq_wc_uname_and_names(self):
        self.r("printf 'a:b:c\\nplain\\n' > f; printf 'x\\nX\\ny\\n' > u")
        self.same(("cut -d: -f2 -s f", "b\n"), ("cut -d: --complement -f2 f", "a:c\nplain\n"), ("cut -d: -f1,3 --output-delimiter=- f", "a-c\nplain\n"),
                  ("uniq -i u", "x\ny\n"), ("uniq -iu u", "y\n"), ("wc -L f", "5 f\n"), ("wc -m u", "6 u\n"),
                  ("basename -s .py /a/b.py c.py", "b\nc\n"), ("dirname /a/b c", "/a\n.\n"), ("uname -m", "evo\n"), ("uname -sm", "Arch84 evo\n"))


class GrepTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        v = self.sh.vfs
        v.mkdir("/home/evo/d")
        v.mkdir("/home/evo/d/e")
        v.write("/home/evo/d/a", "alpha\nneedle\n")
        v.write("/home/evo/d/e/b", "beta\nneedle two\n")
        v.write("/home/evo/d/e/c", "gamma\n")
        v.write("/home/evo/f", "needle\n")

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    def test_patterns_from_a_file_and_only_some_names(self):
        self.r("printf 'alpha\\ntwo\\n' > /tmp/p")
        self.assertEqual(self.r("grep -rf /tmp/p d"), "d/a:alpha\nd/e/b:needle two\n")
        self.assertEqual(self.r("grep -r -f /tmp/p -e gam d/e"), "d/e/b:needle two\nd/e/c:gamma\n")
        self.r("> /tmp/p")
        self.assertEqual(self.r("grep -f /tmp/p f; echo $?"), "1\n")
        self.assertIn("No such file", self.r("grep -f /tmp/none f"))
        self.assertEqual(self.r("grep -r '--include=[ab]' '--exclude=a' e d"), "d/e/b:beta\nd/e/b:needle two\n")
        self.assertEqual(self.r("grep -r --include=a e f d"), "f:needle\nd/a:needle\n")

    def test_color_marks_the_matches_on_the_colour_screen_only(self):
        self.r("echo a needle, needles > n")
        self.assertEqual(self.r("grep --color needle n"), "a needle, needles\n")
        self.t.palette = ()
        out = []
        self.sh.out, was = out.append, self.sh.out
        self.r("grep --color 'needles*' n")
        self.r("grep --color=never needle n")
        self.r("grep --color -v x n")
        self.sh.out = was
        self.assertEqual(out, ["a \x03rneedle\x03w, \x03rneedles\x03w\n", "a needle, needles\n", "a needle, needles\n"])
        self.r("grep --color needle n > o")
        self.assertEqual(self.sh.vfs.read("/home/evo/o"), "a needle, needles\n")
        self.assertEqual(self.r("grep --color needle n | wc -c"), "18\n")

    def test_recursive(self):
        self.assertEqual(self.r("grep -r needle d"), "d/a:needle\nd/e/b:needle two\n")
        self.assertEqual(self.r("grep -rn needle d"), "d/a:2:needle\nd/e/b:2:needle two\n")
        self.assertEqual(self.r("grep -rc needle d"), "d/a:1\nd/e/b:1\nd/e/c:0\n")
        self.assertEqual(self.r("grep -rl needle d"), "d/a\nd/e/b\n")
        self.assertEqual(self.r("grep -r needle f d/e"), "f:needle\nd/e/b:needle two\n")
        self.assertEqual(self.r("grep -r nothing d; echo $?"), "1\n")
        self.assertEqual(self.r("cd d; grep -r needle"), "a:needle\ne/b:needle two\n")

    def test_list_files(self):
        self.assertEqual(self.r("grep -l needle f d/a d/e/c"), "f\nd/a\n")

    def test_plain_unchanged(self):
        self.assertEqual(self.r("grep needle f"), "needle\n")
        self.assertEqual(self.r("grep needle f f"), "f:needle\nf:needle\n")


class SedTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.sh.vfs.write("/home/evo/f", "one\ntwo\nthree two\nfour\n")

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    def test_last_line_address(self):
        self.assertEqual(self.r("sed -n '$p' f"), "four\n")
        self.assertEqual(self.r("sed '$d' f"), "one\ntwo\nthree two\n")
        self.assertEqual(self.r("sed -n '3,$p' f"), "three two\nfour\n")
        self.assertEqual(self.r("sed -n '4,$p' f"), "four\n")
        self.assertEqual(self.r("sed -n '5,$p' f"), "")
        self.assertEqual(self.r("sed '$s/four/4/' f"), "one\ntwo\nthree two\n4\n")
        self.assertEqual(self.r("echo x | sed -n '$p'"), "x\n")
        self.assertEqual(self.r("echo -n | sed -n '$p'"), "")
        self.assertEqual(self.r("sed -n '$,3p' f"), "four\n")           # as the real sed

    def test_substitute(self):
        self.assertEqual(self.r("sed 's/two/2/' f"), "one\n2\nthree 2\nfour\n")
        self.assertEqual(self.r("echo aaa | sed 's/a/b/'"), "baa\n")
        self.assertEqual(self.r("echo aaa | sed 's/a/b/g'"), "bbb\n")
        self.assertEqual(self.r("echo abc | sed 's/b/[&]/'"), "a[b]c\n")
        self.assertEqual(self.r("echo abc | sed 's/b/\\&/'"), "a&c\n")
        self.assertEqual(self.r("echo a/b | sed 's|/|-|'"), "a-b\n")
        self.assertEqual(self.r("echo a/b | sed 's/\\//-/'"), "a-b\n")
        self.assertEqual(self.r("echo abc | sed 's/x/y/'"), "abc\n")
        self.assertEqual(self.r("echo abc | sed 's/abc//'"), "\n")

    def test_addresses_and_commands(self):
        self.assertEqual(self.r("sed 2d f"), "one\nthree two\nfour\n")
        self.assertEqual(self.r("sed 2,3d f"), "one\nfour\n")
        self.assertEqual(self.r("sed '/two/d' f"), "one\nfour\n")
        self.assertEqual(self.r("sed -n 2p f"), "two\n")
        self.assertEqual(self.r("sed -n '/o/p' f"), "one\ntwo\nthree two\nfour\n")
        self.assertEqual(self.r("sed 2p f").count("two"), 3)             # printed twice + the other line
        self.assertEqual(self.r("sed -n 's/two/2/p' f"), "2\nthree 2\n")
        self.assertEqual(self.r("sed '2,3s/e/E/g' f"), "one\ntwo\nthrEE two\nfour\n")
        self.assertEqual(self.r("sed '$,2d' f"), "one\ntwo\nthree two\n")
        self.assertEqual(self.r("sed '/one/s/o/0/;3d' f"), "0ne\ntwo\nfour\n")

    def test_errors(self):
        for bad, msg in (("sed", "usage"), ("sed 'k' f", "unknown command"), ("sed 's/a/b' f", "unterminated"),
                         ("sed 's//b/' f", "no previous regular expression"), ("sed 's/a/b/q' f", "unknown option to"),
                         ("sed '2,d' f", "unexpected `,'"), ("sed 'd d' f", "extra characters"), ("sed 2 f", "missing command"),
                         ("sed d nosuch", "No such file")):
            self.assertIn(msg, self.r(bad), bad)

    def test_rev_and_pipes(self):
        self.assertEqual(self.r("echo abc | rev"), "cba\n")
        self.assertEqual(self.r("rev f").split("\n")[0], "eno")
        self.assertEqual(self.r("cat f | sed 's/o/0/g' | rev | head -n 1"), "en0\n")
        self.assertEqual(self.r("echo 5 | sed 's/5/&&/'"), "55\n")



class Options(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.r("cd /tmp")

    def r(self, line, answer=None):
        self.t.text = ""
        self.asked = []
        self.sh.ask = lambda q: self.asked.append(q) or answer
        self.sh.execute(line)
        return self.t.text

    def test_mkdir(self):
        self.assertEqual(self.r("mkdir -v a"), "mkdir: created directory 'a'\n")
        self.assertEqual(self.r("ls"), "a/\n")
        self.assertEqual(self.r("mkdir -pv a/b/c"), "mkdir: created directory 'a/b'\nmkdir: created directory 'a/b/c'\n")
        self.assertEqual(self.r("mkdir -p -v /tmp/a/b"), "")
        self.assertIn("invalid option -- 'x'", self.r("mkdir -x"))
        self.assertIn("exists", self.r("mkdir -v a"))
        self.r("mkdir -- -v")
        self.assertIn("-v", self.r("ls"))

    def test_cp(self):
        self.r("echo one > f; echo two > g; mkdir d")
        self.assertIn("not a directory", self.r("cp f nodir/"))
        self.assertIn("not a directory", self.r("mv f nodir/"))
        self.assertIn("No such file", self.r("cat nodir"))
        self.assertEqual(self.r("cp -n f g; cat g"), "two\n")
        self.assertEqual(self.r("cp -i f g; cat g", "n"), "two\n")
        self.assertEqual(self.asked, ["cp: overwrite '/tmp/g'? "])
        self.assertEqual(self.r("cp -i f g; cat g", "y"), "one\n")
        self.assertEqual(self.r("cp -v f d"), "'f' -> '/tmp/d/f'\n")
        self.assertEqual(self.r("cp -if f d", None), "")
        self.assertEqual(self.asked, [])
        self.r("mkdir x m; echo 1 > x/f; echo 2 > d/f")
        self.assertEqual(self.r("cp -i x/f d/f m; cat m/f", "n"), "1\n")   # asked first, then skipped: no error
        self.assertEqual(self.asked, ["cp: overwrite '/tmp/m/f'? "])
        self.assertIn("just-created", self.r("rm m/f; cp -i x/f d/f m; cat m/f", "y"))
        self.assertIn("invalid option", self.r("cp -z f g"))
        self.assertIn("omitting directory", self.r("cp d e"))
        self.assertEqual(self.r("cp -r d new/; ls new"), "f\n")
        self.assertIn("after 'f'", self.r("cp f"))

    def test_update_and_times(self):
        self.r("echo old > f; echo newer > g")
        self.sh.vfs.get("/tmp/f").t = 5
        self.sh.vfs.get("/tmp/g").t = 9
        self.assertEqual(self.r("cp -u f g; cat g"), "newer\n")
        self.r("cp -p f h; cp -u g f")
        self.assertEqual(self.sh.vfs.get("/tmp/h").t, 5)
        self.assertEqual(self.r("cat f"), "newer\n")

    def test_mv(self):
        self.r("echo one > f; echo two > g")
        self.assertEqual(self.r("mv -n f g; cat f g"), "one\ntwo\n")
        self.assertEqual(self.r("mv -i f g; cat f g", "n"), "one\ntwo\n")
        self.assertEqual(self.r("mv -v f g; cat g"), "renamed 'f' -> '/tmp/g'\none\n")

    def test_rm(self):
        self.r("echo one > f; mkdir d e; echo x > e/x")
        self.assertEqual(self.r("rm -i f; cat f", "n"), "one\n")
        self.assertEqual(self.r("rm -v f"), "removed 'f'\n")
        self.assertEqual(self.r("rm -d d; ls"), "e/\n")
        self.assertIn("not empty", self.r("rm -d e"))
        self.assertEqual(self.r("rm -ri e; ls", "y"), "")
        self.assertIn("invalid option", self.r("rm -x f"))
        self.assertEqual(self.r("rm -f nothing"), "")

    def test_rm_leaves_what_the_system_needs(self):
        self.r("echo x > /etc/mine; mkdir -p /games/a; mkdir -p /var/lib/mine")
        for line in ("rm -rf /etc", "rm -r /home", "rm -rf /home/evo", "rm -rf /usr/bin", "rm -rf /var/lib/", "rm -rf ../../etc", "rm -rf /*"):
            self.assertIn("the system needs it", self.r("cd /games/a; " + line), line)
        for d in DEFAULT_DIRS:
            self.assertTrue(self.sh.vfs.isdir(d), d)
        self.assertTrue(self.sh.vfs.isfile("/etc/mine"))
        self.r("cd /tmp")
        self.assertEqual(self.r("rm -r /games /var/lib/mine; ls /var/lib | grep mine"), "")
        self.assertFalse(self.sh.vfs.exists("/games"))
        self.assertEqual(self.r("rm -r --no-preserve-root /usr/share; ls /usr | grep share"), "")
        self.assertIn("refusing", self.r("rm -rf --no-preserve-root /"))

    def test_rm_asks_once(self):
        self.r("touch a b c d; mkdir -p e/f")
        self.assertEqual(self.r("rm -I a b c d; ls", "n"), "a  b  c  d  e/\n")
        self.assertEqual(self.r("rm -I a; ls", "n"), "b  c  d  e/\n")
        self.assertEqual(self.r("rm -rI e; ls", "n"), "b  c  d  e/\n")
        self.assertEqual(self.r("rm -rI e; ls", "y"), "b  c  d\n")
        self.assertEqual(self.r("rm -If b c d; ls", "n"), "")

    def test_the_directory_first_or_never(self):
        self.r("mkdir d e; echo 1 > a; echo 2 > b; echo 3 > e/x")
        self.assertEqual(self.r("cp -t d a b; ls d"), "a  b\n")
        self.assertEqual(self.r("cp -vt d a"), "'a' -> '/home/evo/d/a'\n".replace("/home/evo", self.sh.cwd))
        self.assertEqual(self.r("mv -ft d a; ls; echo 1 > a"), "b  d/  e/\n")
        self.assertEqual(self.r("mv -td a; ls"), "b  d/  e/\n")
        self.assertIn("invalid option", self.r("cp b -t"))
        self.assertEqual(self.r("ls | cat; cp --target-directory=d b; echo $?"), "b\nd\ne\n0\n")
        self.assertIn("target directory 'nope'", self.r("cp -t nope b"))
        self.assertIn("missing", self.r("cp -t d"))
        self.assertIn("Is a directory", self.r("cp -T b d"))
        self.assertEqual(self.r("cp -rT e d; ls d"), "a  b  x\n")
        self.assertIn("not empty", self.r("mv -T e d"))
        self.assertEqual(self.r("mkdir g; mv -T e g; ls g; ls"), "x\nb  d/  g/\n")
        self.assertIn("is not a directory", self.r("cp -T a b d"))

    def test_rmdir(self):
        self.r("mkdir -p a/b/c")
        self.assertEqual(self.r("rmdir -p a/b/c; ls"), "")
        self.r("mkdir -p a/b/c; echo x > a/f")
        self.assertIn("'a': Directory not empty", self.r("rmdir -p a/b/c/"))

    def test_cat_and_nl(self):
        self.r("printf 'a\\n\\n\\nb\\n' > f")
        self.assertEqual(self.r("cat -n f"), "     1\ta\n     2\t\n     3\t\n     4\tb\n")
        self.assertEqual(self.r("cat -b f"), "     1\ta\n\n\n     2\tb\n")
        self.assertEqual(self.r("cat -sE f"), "a$\n$\nb$\n")
        self.assertEqual(self.r("cat f | cat -n | tail -n 1"), "     4\tb\n")
        self.assertIn("invalid option", self.r("cat -q f"))
        self.assertEqual(self.r("nl f"), "     1\ta\n       \n       \n     2\tb\n")
        self.assertEqual(self.r("nl -ba f | tail -n 1"), "     4\tb\n")


class LikeLinuxTests(unittest.TestCase):
    # from "Broken things to fix" in docs/CATALOGUE.md
    def setUp(self):
        self.sh, self.t = mk()

    r = CmdTests.r

    def test_a_file_is_not_a_directory(self):
        self.r("echo 1 > f")
        for c in ("cat f/", "wc f/", "head f/"):
            self.assertIn("Not a directory", self.r(c), c)
        self.assertEqual(self.r("cat f"), "1\n")

    def test_refused(self):
        self.assertIn("cannot touch ''", self.r('touch ""'))
        self.r("mkdir d")
        self.assertIn("too many arguments", self.r("cd d s"))
        self.assertEqual(self.r("pwd"), "/home/evo\n")

    def test_wc_c_counts_bytes(self):
        self.r("echo \u00e9a > f; echo b >> f")
        self.assertEqual(self.r("wc -c f"), "6 f\n")
        self.assertEqual(self.r("wc -m f"), "5 f\n")
        self.assertEqual(self.r("cat f | wc -c"), "6\n")

    def test_ls_a_has_both_dots(self):
        self.r("mkdir d; touch d/.x d/y")
        self.assertEqual(self.r("ls -a d | cat"), ".\n..\n.x\ny\n")
        self.assertEqual(self.r("ls -A d | cat"), ".x\ny\n")
        self.assertEqual([l.split()[-1] for l in self.r("ls -la d | cat").split("\n")[:-1]], [".", "..", ".x", "y"])
        self.assertEqual(self.r("ls -aR d | cat").count("d:"), 1)       # (not into . and ..)

    def test_user_is_not_what_the_variable_says(self):
        from A84BT import run_startup
        self.sh.vfs.write("/etc/environment", "Q=\"a b\"\nR='c'\nS=\"\n")
        run_startup(self.sh)
        self.r("export USER=root")
        self.assertEqual(self.r("whoami"), "evo\n")
        self.assertEqual(self.sh.prompt(), "[evo@arch84 ~]$ ")
        self.assertEqual(self.r("echo $Q$R$S"), 'a bc"\n')          # the quotes around a value are not part of it

    def test_tmp_and_run_are_empty_after_a_start(self):
        self.r("mkdir /tmp/d; echo x > /tmp/d/f; echo x > /run/g; echo x > keep")
        self.sh.k.sync()
        k = Kernel(self.sh.k.storage)
        self.assertEqual((k.vfs.listdir("/tmp"), k.vfs.listdir("/run"), k.vfs.read("/home/evo/keep")), ([], [], "x\n"))

    def test_pacman_queries(self):
        self.assertIn("invalid option", self.r("pacman -Qz"))
        self.r("pacman -Ss nosuchthing")
        self.assertEqual(self.sh.status, 1)
        self.assertEqual((self.r("pacman -Qs nosuchthing"), self.sh.status), ("", 1))
        self.assertIn("arch84", self.r("pacman -Qs"))

    def test_wc_columns(self):
        self.r("echo a b > f; seq 1 9 > g")
        self.assertEqual(self.r("wc f"), "1 2 4 f\n")
        self.assertEqual(self.r("wc f g"), " 1  2  4 f\n 9  9 18 g\n10 11 22 total\n")
        self.assertEqual(self.r("wc -l f g"), " 1 f\n 9 g\n10 total\n")
        self.assertEqual(self.r("cat f | wc"), "      1       2       4\n")
        self.assertEqual(self.r("wc -l < f"), "1\n")

    def test_result_numbers(self):
        for line, want in (("cut", 1), ("cut -z", 1), ("tr", 1), ("tr -z a b", 1), ("wc -z", 1), ("unalias", 2), ("unalias zz", 1),
                           ("man nosuch", 16), ("man", 1), ("neofetch --anything", 1), ("neofetch", 0), ("whatis nosuch", 16)):
            self.r(line)
            self.assertEqual(self.sh.status, want, line)

    def test_man_of_a_package(self):
        self.r("mkdir -p /var/lib/pacman/local /usr/bin; touch /usr/bin/worm")
        self.r("printf 'name worm\\nversion 1\\ndesc A worm\\n%%files\\nf\\t/usr/bin/worm\\t0\\t0\\n' > /var/lib/pacman/local/worm")
        self.assertEqual(self.r("man worm"), "worm - A worm (package worm)\n")
        self.assertEqual(self.r("whatis worm"), "worm (1) - A worm (package worm)\n")

    def test_whatis_and_apropos(self):
        self.assertEqual(self.r("whatis whoami"), "whoami (1) - show the user name\n")
        self.assertEqual(self.r("apropos 'user name'"), self.r("man -k 'user name'"))
        self.assertIn("whoami - ", self.r("apropos 'user name'"))

    def test_pacman_refuses_what_it_does_not_know(self):
        for line in ("pacman -Sw cowsay", "pacman -S --asdeps cowsay", "pacman -Rq x", "pacman -Uz x"):
            self.assertIn("option", self.r(line), line)
            self.assertEqual(self.sh.status, 1, line)
        self.assertIn("target not found: nope", self.r("pacman -S --needed nope"))


if __name__ == "__main__":
    unittest.main()

