"""Arch84's own parts as packages: the table in A84YS.py and what pacman shows of it"""
import io
import os
import re
import sys
import tokenize
import unittest

import A84CD
import A84YS
import deploy
import test_pacman as T
from A84FS import VERSION

# modules of the core that mention another package's modules, and why that is no dependency
OPTIONAL = {
    ("A84CD", "A84CA"): "loads the command that was typed",
    ("A84CD", "A84CS"): "loads the command that was typed",
    ("A84PX", "A84NC"): "only asks whether it is loaded",
    ("A84CY", "A84AR"): "only asks whether it is loaded",
}
OPTIONAL.update({("A84C7", "A84" + m): "selftest, when it was typed" for m in ("TS", "TX", "T1", "T2", "T3", "T4")})


def mentioned(name):
    """the modules that this one's code names, in strings too (__import__, together, helper), not in comments"""
    with open(name + ".py") as f:
        text = f.read()
    out = set()
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if t.type in (tokenize.NAME, tokenize.STRING):
            out |= set(re.findall(r"A84[A-Z0-9]{2}(?![A-Za-z0-9])", t.string))
    return out


class TableTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(A84YS.rows())
        self.owner = {"A84" + m: n for n, needs, mods, d in self.rows for m in mods}

    def test_the_planner_knows_the_names(self):
        import A84PB
        self.assertEqual(A84PB.OWN.split(), [r[0] for r in A84YS.rows()])

    def test_every_module_is_in_one_package(self):
        every = ["A84" + m for n, needs, mods, d in self.rows for m in mods]
        self.assertEqual(len(every), len(set(every)))
        self.assertEqual([m for m in every if m not in deploy.MODULES], [])
        self.assertEqual([n for n, needs, mods, d in self.rows if not mods], ["arch84"])      # (it has the rest)

    def test_what_a_package_uses_is_in_its_dependencies(self):
        needs = {n: set(d) | {n, "arch84"} for n, d, mods, x in self.rows}
        bad = []
        for m in deploy.MODULES:
            for x in mentioned(m) & set(deploy.MODULES):
                p, q = self.owner.get(m, "arch84"), self.owner.get(x, "arch84")
                if q not in needs[p] and (m, x) not in OPTIONAL:
                    bad.append("%s (%s) uses %s (%s)" % (m, p, x, q))
        self.assertEqual(sorted(bad), [])

    def test_dependencies_exist_and_do_not_go_in_circles(self):
        names = [r[0] for r in self.rows]
        self.assertEqual(names, sorted(names))
        need = {r[0]: r[1] for r in self.rows}

        def walk(n, way):
            self.assertNotIn(n, way)
            for d in need[n]:
                walk(d, way + [n])
        for n in names:
            walk(n, [])

    def test_no_package_of_the_repository_has_the_same_name(self):
        mine = {f.rsplit("-", 1)[0] for f in os.listdir("repo/pkgs") if f.endswith(".ar84")}
        self.assertEqual(mine & {r[0] for r in self.rows}, set())

    def test_packages_say_which_parts_they_use(self):
        import glob
        bad = []
        for info in glob.glob("repo/src/*/PKGINFO"):
            with open(info) as f:
                deps = " ".join(re.findall(r"^depends = (.*)$", f.read(), re.M)).split()
            for base, dirs, files in os.walk(os.path.dirname(info) + "/root"):
                for name in files:
                    with open(os.path.join(base, name)) as f:
                        text = f.read()
                    for m, names in A84CD.mods():
                        part = self.owner.get(m)
                        for c in names:
                            # a command of the shell, or one that a program of ours runs
                            used = re.search(r"""(^|[|;&(]|\brun\(["']|\bcall\(\[["'])\s*%s\b(?! *[=(.])""" % re.escape(c), text, re.M)
                            if part and used and part not in deps:
                                bad.append("%s uses %s: needs %s" % (info.split("/")[2], c, part))
        self.assertEqual(sorted(set(bad)), [])

    def test_the_commands_in_the_descriptions(self):
        for name, needs, mods, desc in self.rows:
            head = desc.split(":")[0].split()
            for m, names in A84CD.mods():
                if m[3:5] in mods:
                    self.assertEqual([c for c in names if c not in head], [], name)
                    self.assertEqual({A84YS.having(c) for c in names}, {name})
        self.assertEqual([A84YS.having(c) for c in ("ls", "rm", "pacman", "selftest", "nothing", ".")],
                         ["arch84", "arch84", "arch84", "selftest", None, "arch84"])


class PacmanTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = T.mk()

    def r(self, line):
        return T.run(self.sh, self.t, line)

    def test_packages_that_came_with_the_build_need_no_cable(self):
        # no index was ever downloaded: the one of the build is used
        import types
        from unittest import mock
        import bundle
        progs, where = bundle.shipped()
        mods = {}
        for name, text in progs:
            mods[name] = types.ModuleType(name)
            exec(text, mods[name].__dict__)
        with mock.patch("A84PM.SHIPPED", where), mock.patch.dict(sys.modules, mods):
            self.assertIn("installed hello", self.r("pacman -S --noconfirm hello"))
            self.assertIn("target not found: nothing", self.r("pacman -S nothing"))
        self.assertIn("installed", self.r("pacman -Qi hello").lower())

    def test_a_prompt_that_does_not_fit_makes_room(self):
        # with a user who is not root the prompt can need another program (A84UA): it was tried again for ever, with the same memory
        from unittest import mock
        import A84SH
        did = []

        def prompt():
            did.append("prompt")
            if len(did) > 9:
                raise KeyboardInterrupt
            if "evict" not in did:
                raise MemoryError
            self.sh.running = False
            return "$ "
        with mock.patch("A84BT.login", return_value=""), mock.patch.object(A84SH, "evict", lambda *a: did.append("evict")), \
                mock.patch.object(self.sh, "prompt", prompt), mock.patch.object(self.sh, "execute", lambda *a: None), \
                mock.patch.object(self.sh, "term", mock.MagicMock(**{"readline.return_value": ""})):
            self.sh.running = True
            self.sh.run()
        self.assertEqual(did, ["prompt", "evict", "prompt"])

    def test_a_prompt_that_never_fits(self):
        # a plain one takes its place; when no line can be read either, the shell saves and leaves
        from unittest import mock
        import A84SH
        asked = []
        ran = []

        def readline(prompt, ed):
            asked.append(prompt)
            if self.full:
                if len(asked) > 99:
                    raise KeyboardInterrupt
                raise MemoryError
            self.sh.running = False
            return "sync"
        for self.full, want in ((False, ["sync"]), (True, ["exit"] * 5)):
            del asked[:], ran[:]
            term = mock.MagicMock()
            term.readline = readline
            with mock.patch("A84BT.login", return_value=""), mock.patch.object(A84SH, "evict", lambda *a: None), \
                    mock.patch.object(self.sh, "prompt", side_effect=MemoryError), mock.patch.object(self.sh, "term", term), \
                    mock.patch.object(self.sh, "execute", lambda line, more: ran.append(line)):
                self.sh.running = True
                self.sh.run()
            self.assertEqual(ran, want)
            self.assertEqual(set(asked), {"$ "})

    def test_the_table_of_names_grows_before_the_first_start_installs(self):
        # it needs 5 KB in one piece: after an installation there may be none, and then no program loads, not even to save
        from unittest import mock
        import A84NM
        did = []

        def execute(line, more=None):
            did.append(line)
            self.sh.running = False
        for line, want in ((". /etc/archinstall", ["grow", ". /etc/archinstall"]), ("", ["exit"])):
            did.clear()
            self.sh.running = True
            with mock.patch("A84BT.login", return_value=line), mock.patch.object(A84NM, "grow", lambda k, now: did.append("grow") or 9999), \
                    mock.patch.object(self.sh, "execute", execute), \
                    mock.patch.object(self.sh, "term", mock.MagicMock(**{"readline.side_effect": EOFError})):
                self.sh.run()
            self.assertEqual(did, want)

    def test_q_lists_the_system_too(self):
        out = self.r("pacman -Q").split("\n")
        self.assertEqual(out[:-1], [r[0] + " " + VERSION for r in A84YS.rows()])
        self.assertEqual(self.r("pacman -Qm"), "")
        self.assertEqual(self.r("pacman -Qe"), "")

    def test_questions_about_one(self):
        self.assertEqual(self.r("pacman -Q bc"), "bc " + VERSION + "\n")
        self.assertEqual(self.r("pacman -Ql bc"), "bc A84BC\nbc A84BX\n")
        out = self.r("pacman -Qi grep")
        self.assertIn("Name        : grep", out)
        self.assertIn("Depends On  : arch84\n", out)
        self.assertEqual(self.r("pacman -Si grep"), out)
        self.assertIn("Depends On  : None", self.r("pacman -Qi arch84"))
        self.assertIn("gawk " + VERSION, self.r("pacman -F awk"))
        self.assertIn("is owned by gawk", self.r("pacman -Qo /usr/bin/awk"))
        self.assertIn("text editor", self.r("pacman -Ss editor"))
        self.assertIn("was not found", self.r("pacman -Qi nope"))

    def test_what_needs_no_change_and_what_cannot_be(self):
        self.assertEqual(self.r("pacman -S --noconfirm bc"), "bc is up to date\n")
        self.assertIn("bc is required by selftest", self.r("pacman -R --noconfirm bc"))
        self.assertIn("on their own, without nope", self.r("pacman -S --noconfirm bc nope"))
        self.assertIn("on their own, without nope", self.r("pacman -R --noconfirm vm nope"))
        self.assertIn("arch84 is the system itself", self.r("pacman -R arch84"))
        for op in "SR":
            self.assertIn("target not found: nope", self.r("pacman -" + op + " --noconfirm nope"))
        self.assertFalse(self.sh.vfs.exists("/var/lib/pacman/pacman.lock"))
        self.assertTrue(self.sh.running)


class ArchiveTests(unittest.TestCase):
    # programs of the packages that came with Arch84 stay in its Archive programs (A84PI.stub, A84A1.archived)
    def setUp(self):
        import shutil
        import tempfile
        from unittest import mock
        self.sh, self.t = T.mk()
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        p = mock.patch.object(sys, "path", [self.dir] + sys.path)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(sys, "dont_write_bytecode", True)
        p.start()
        self.addCleanup(p.stop)
        self.ship("repo/pkgs")

    def ship(self, folder, order=None):
        # a build with the packages of that folder; order: the slots in another order
        import importlib
        from unittest import mock
        import bundle
        for f in os.listdir(self.dir):
            os.remove(os.path.join(self.dir, f))
        progs, where = bundle.shipped(folder)
        if order:
            ch = {p[0][4]: order(p[0][4]) for p in progs}
            progs = [("A84K" + ch[n[4]], t) for n, t in progs]
            where = "".join(" ".join([l.split()[0], ch[l.split()[1]]] + l.split()[2:]) + "\n" for l in where.splitlines())
        for name, text in progs:
            with open(os.path.join(self.dir, name + ".py"), "w", encoding="utf-8") as f:
                f.write(text)
            sys.modules.pop(name, None)
        importlib.invalidate_caches()
        for p in getattr(self, "now", ()):
            p.stop()
        self.now = [mock.patch("A84PM.SHIPPED", where), mock.patch("A84A1.PACKS", bundle.packs_of(where)), mock.patch("A84FS.BUILD", str(id(where)))]
        for p in self.now:
            p.start()
            self.addCleanup(lambda p=p: p in self.now and p.stop())
        return where

    def folder(self, version, text):
        # a repository of one package, `app`
        import shutil
        import tempfile
        import mkrepo
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base)
        root = os.path.join(base, "src", "app", "root", "usr", "bin")
        os.makedirs(root)
        with open(os.path.join(base, "src", "app", "PKGINFO"), "w") as f:
            f.write("name = app\nversion = " + version + "\ndesc = a test\n")
        with open(os.path.join(root, "app"), "w") as f:
            f.write(text)
        out = os.path.join(base, "pkgs")
        mkrepo.build_all(os.path.join(base, "src"), out)
        return out

    def app(self, word, fill=60):
        return "#!/usr/bin/python\n# app\n" + "".join("x%d = 'some text \\\\ \\t %d'\n" % (i, i) for i in range(fill)) + "print(%r)\n" % word

    def r(self, line):
        return T.run(self.sh, self.t, line)

    def test_every_program_reads_back(self):
        import glob
        import A84A1
        import bundle
        import mkrepo
        n = 0
        for path in glob.glob("repo/src/*/root/usr/bin/*"):
            if path.split("/")[2] in bundle.NATIVE:
                continue
            with open(path, encoding="utf-8", newline="") as f:
                text = mkrepo.smaller(f.read())
            if len(text) >= 1000 and text.startswith("#!/usr/bin/python"):
                p = path.split("/")
                self.assertEqual(list(A84A1.flash_lines(p[2], "/" + "/".join(p[4:]))), text.rstrip("\n").split("\n"), path)
                n += 1
        self.assertGreater(n, 15)

    def test_a_program_stays_in_the_archive(self):
        self.ship(self.folder("1.0", self.app("one")))
        self.assertIn("installed app 1.0", self.r("pacman -S --noconfirm app"))
        self.assertEqual(self.sh.vfs.read("/usr/bin/app").split("\n")[1][:33], "# in the Archive: app /usr/bin/ap")
        self.assertEqual(self.r("app").strip(), "one")
        self.assertNotIn("FAILED", self.r("pacman -Qk app").upper().replace("0 FAILED", ""))
        self.assertIn("removed app", self.r("pacman -R --noconfirm app"))
        self.assertFalse(self.sh.vfs.exists("/usr/bin/app"))

    def test_small_ones_and_other_files_do_not(self):
        self.ship(self.folder("1.0", self.app("one", 3)))
        self.r("pacman -S --noconfirm app")
        self.assertNotIn("Archive", self.sh.vfs.read("/usr/bin/app"))
        self.assertEqual(self.r("app").strip(), "one")

    def test_another_build(self):
        self.ship(self.folder("1.0", self.app("one")))
        self.r("pacman -S --noconfirm app")
        self.ship(self.folder("1.0", self.app("one")), lambda c: "CDEFGH"[int(c)])       # in another program
        self.assertEqual(self.r("app").strip(), "one")
        self.ship(self.folder("1.1", self.app("two")))                      # newer: runs at once, -Su brings the rest
        self.assertEqual(self.r("app").strip(), "two")
        self.assertIn("upgraded app 1.0 -> 1.1", self.r("pacman -Su --noconfirm"))
        self.assertEqual(self.r("app").strip(), "two")
        self.ship("repo/pkgs")                                              # not in the build any more
        self.assertIn("package app is not in this Arch84", self.r("app"))
        self.assertIn("removed app", self.r("pacman -R --noconfirm app"))

    def test_one_that_the_user_changed(self):
        # programs are replaced by a newer version, as always (only /etc and /home are kept); until then the change counts
        self.ship(self.folder("1.0", self.app("one")))
        self.r("pacman -S --noconfirm app")
        self.sh.vfs.write("/usr/bin/app", "#!/usr/bin/python\nprint('mine')\n")
        self.ship(self.folder("1.1", self.app("two")))
        self.assertEqual(self.r("app").strip(), "mine")
        self.assertIn("upgraded app 1.0 -> 1.1", self.r("pacman -Su --noconfirm"))
        self.assertEqual(self.r("app").strip(), "two")

    def goes_on(self, line):
        # as the prompt does: what sh.then says comes next -> what was run, all that was printed
        ran = []
        out = ""
        while line and len(ran) < 20:
            self.sh.then = ""
            self.sh.line = line
            ran.append(line)
            out += self.r(line)
            line = self.sh.then
        self.sh.line = ";"
        return ran, out

    def test_the_prompt_installs_them_one_part_at_a_time(self):
        ran, out = self.goes_on("pacman -S --noconfirm cowfortune calc clock chem")
        self.assertEqual([r.split()[0] for r in ran], ["pacman"] + ["pkginst"] * (len(ran) - 1))
        self.assertIn("+cowsay-", ran[1])
        self.assertIn("=calc-", ran[1])
        self.assertIn(" more to go", out)
        for n in ("cowfortune", "cowsay", "fortune", "calc", "clock", "chem"):
            self.assertIn("installed " + n + " ", out)
        self.assertEqual(self.r("pacman -Qdt"), "")
        self.assertIn("dependency", self.r("pacman -Qi cowsay").lower())
        self.assertEqual([f for f in self.sh.vfs.listdir("/var/cache/pacman/pkg")], [])

    def test_sudo_alone_on_the_line(self):
        # the second half comes when sudo is over: "pkginst: pacman -S uses this", and nothing was installed
        v = self.sh.vfs
        v.write("/etc/passwd", "root:x:0:0::/root:/bin/ash\nevo:x:1000:1000::/home/evo:/bin/ash\n")
        self.sh.k.env["USER"] = "evo"
        self.r("sudo true")
        self.assertEqual(v.uid, 1000)
        ran, out = self.goes_on("sudo pacman -S --noconfirm hello calc")
        self.assertIn("installed hello", out)
        self.assertIn("installed calc", out)
        self.assertTrue(ran[1].startswith(" sudo pkginst "), ran)
        self.assertEqual(v.uid, 1000)
        ran, out = self.goes_on("pacman -S --noconfirm cowsay")
        self.assertNotIn("installed", out)

    def test_a_shortage_is_not_for_ever(self):
        from unittest import mock
        import A84PI
        real = A84PI.install

        def install(vfs, path, *a):
            if "calc" in path:
                raise MemoryError("allocation")
            return real(vfs, path, *a)
        with mock.patch.object(A84PI, "install", install):
            ran, out = self.goes_on("pacman -S --noconfirm calc hello cowsay")
        self.assertIn("error: calc-1.3: out of memory", out)
        self.assertIn("installed hello", out)
        self.assertIn("installed cowsay", out)
        self.assertEqual(len(ran), 6)           # three tries for calc, then one at a time
        self.assertFalse(self.sh.vfs.exists("/var/lib/pacman/local/calc"))

    def test_not_when_something_follows_on_the_line(self):
        ran, out = self.goes_on("pacman -S --noconfirm hello && hello")
        self.assertEqual(len(ran), 1)
        self.assertIn("installed hello", out)
        ran, out = self.goes_on("pacman -S --noconfirm cowsay; startx -k")
        self.assertEqual(len(ran), 2)

    def test_an_installation_that_fails_leaves_nothing(self):
        from unittest import mock
        self.ship(self.folder("1.0", self.app("one")))
        with mock.patch("A84PI.db_write", side_effect=MemoryError("allocation")):
            self.r("pacman -S --noconfirm app")
        self.assertFalse(self.sh.vfs.exists("/usr/bin/app"))


class LeftOutTests(unittest.TestCase):
    """an Arch84 without some of its parts"""
    LEFT = " gawk AK AT AV AW AO AU AG man-db MN M1 M2 M3 selftest T1 T2 T3 T4 TS TX vm VM "

    def setUp(self):
        import A84BO
        import A84FS
        self.was = A84CD.MODS, dict(A84CD.COMMANDS)
        self.sh, self.t = T.mk()
        A84FS.LEFT = self.LEFT
        A84BO.leave(A84CD, self.LEFT)
        for n in ("awk", "man"):
            A84CD.COMMANDS.pop(n, None)
        self.addCleanup(self.back)

    def back(self):
        import A84FS
        A84FS.LEFT = A84CD.AWAY = ""
        A84CD.MODS = self.was[0]
        A84CD.COMMANDS.update(self.was[1])

    def r(self, line):
        from unittest import mock
        with mock.patch.object(A84CD, "evict"):         # (the tests hold references to the modules)
            return T.run(self.sh, self.t, line)

    def next_prompt(self):
        # an update starts there (A84YS.later)
        from unittest import mock
        if "prompt" in vars(self.sh):
            with mock.patch.object(A84CD, "evict"):
                self.sh.prompt()

    def test_their_commands(self):
        self.assertIn("awk is not installed: pacman -S gawk\n", self.r("awk 1 /etc/hostname"))
        self.assertEqual(self.sh.status, 127)
        self.assertIn("man is not installed: pacman -S man-db\n", self.r("man ls"))
        self.assertIn("man is not installed: pacman -S man-db\n", self.r("help ls"))
        self.assertIn("awk is not installed", self.r("command awk"))
        self.assertIn("command not found: gawk", self.r("gawk"))
        self.assertIn("command not found: nope", self.r("nope"))
        words = self.r("help").split()
        self.assertNotIn("awk", words)
        self.assertIn("grep", words)
        self.assertEqual(sorted(A84CD.MODS + A84CD.AWAY.replace("gawk ", "AK ").replace("man-db ", "MN ")), sorted(self.was[0]))

    def test_pacman(self):
        names = [l.split()[0] for l in self.r("pacman -Q").split("\n")[:-1]]
        self.assertEqual(names, [r[0] for r in A84YS.rows() if r[0] not in ("gawk", "man-db", "selftest", "vm")])
        self.assertIn("was not found", self.r("pacman -Qi gawk"))
        self.assertIn("No package owns", self.r("pacman -Qo /usr/bin/awk"))
        self.assertIn("Name        : gawk", self.r("pacman -Si gawk"))
        self.assertIn("gawk " + VERSION, self.r("pacman -F awk"))
        self.assertIn("gawk " + VERSION + "\n", self.r("pacman -Ss awk"))
        self.assertIn("grep " + VERSION + " [installed]\n", self.r("pacman -Ss grep"))
        self.assertIn("target not found: vm", self.r("pacman -R --noconfirm vm"))

    def test_a_package_that_needs_parts(self):
        for part, ok in (("bc", True), ("gawk", False)):
            self.r("mkdir -p pk/usr/bin; echo echo hi > pk/usr/bin/hi" + part)
            self.r("makepkg -d " + part + " pk hi" + part + " 1.0 demo")
            for op in ("-U /var/cache/pacman/pkg/hi" + part + "-1.0.ar84", "-S hi" + part):
                out = self.r("pacman " + op + " --noconfirm")
                self.assertIn("installed hi" + part + " 1.0" if ok else "gawk", out)
                self.assertEqual("error" in out, not ok, out)
                self.r("pacman -R --noconfirm hi" + part)
            self.r("rm -r pk")

    def test_a_part_that_a_package_needs_stays(self):
        from A84PD import db_write
        db_write(self.sh.vfs, {"name": "notes", "version": "1.3", "desc": "", "depends": ["arch84>=0.0.8", "edit", "less"], "dirs": [],
                               "files": [], "reason": "explicit"})
        self.assertIn("edit is required by notes", self.r("pacman -R --noconfirm edit"))

    def test_the_new_choice(self):
        import A84PU
        from unittest import mock
        for line, left in (("-S gawk", ["man-db", "selftest", "vm"]), ("-S selftest", []), ("-R bc", ["bc", "gawk", "man-db", "selftest", "vm"]),
                           ("-R grep sed", ["gawk", "grep", "man-db", "sed", "selftest", "vm"])):
            with mock.patch.object(A84PU, "follow") as f:
                self.r("pacman " + line + " --noconfirm")
            self.assertEqual(sorted(f.call_args[0][3]), left, line)
            self.assertIs(f.call_args[0][1], True)
        with mock.patch.object(A84PU, "follow") as f:
            self.r("echo pacman -S --noconfirm gawk > /tmp/x")
            self.assertIn("only be changed from the prompt", self.r("sh /tmp/x"))
        self.assertFalse(f.called)

    def test_pacstrap_is_exactly_what_it_says(self):
        import A84PU
        from A84PD import db_write
        from unittest import mock
        every = sorted(n for n in (r[0] for r in A84YS.rows()) if n != "arch84")
        for line, there in (("base", []), ("/mnt base gawk", ["gawk"]), ("base bc bc", ["bc"]), ("base selftest", [n for n in every if n not in ("curl", "desktop", "openssh")])):
            with mock.patch.object(A84PU, "follow") as f:
                self.r("pacstrap " + line)
            self.assertEqual(sorted(f.call_args[0][3]), [n for n in every if n not in there], line)
        with mock.patch.object(A84PU, "follow") as f:
            self.assertIn("nothing to do", self.r("pacstrap base " + " ".join(n for n in every if A84YS.here(n))))
            self.assertIn("target not found: nope", self.r("pacstrap base nope"))
            self.assertIn("usage", self.r("pacstrap gawk"))
            self.assertIn("usage", self.r("archinstall | cat"))
        self.assertFalse(f.called)
        db_write(self.sh.vfs, {"name": "notes", "version": "1.3", "desc": "", "depends": ["arch84>=0.0.8", "edit", "less"], "dirs": [],
                               "files": [], "reason": "explicit"})
        self.assertEqual(A84YS.closed(self.sh.vfs, []), ["edit", "less"])

    def test_the_extra_packages(self):
        import A84IN
        want = []
        for name in sorted(os.listdir("repo/src")):
            with open("repo/src/" + name + "/PKGINFO") as f:
                deps = " ".join(re.findall(r"^depends = (.*)$", f.read(), re.M)).split()
            want.append(":".join([name] + [d for d in deps if d in [r[0] for r in A84YS.rows()]]))
        self.assertEqual(A84IN.EXTRA.split(), want)

    def test_the_menus(self):
        import A84IN
        import A84PU
        import A84TK
        from unittest import mock

        class Menus(A84TK.App):
            def __init__(self, sh, title):
                self.sh, self.msg = sh, ""

            def close(self):
                pass

            def choose(self, rows, i=0, foot="", keys="clear"):
                return steps.pop(0)

            def ask(self, prompt, text=""):
                return steps.pop(0)

        ent = lambda i: ("enter", i)
        out = ("clear", 0)
        names = [r[0] for r in A84YS.rows() if r[0] != "arch84"]
        full = len(names)
        # (what is chosen, the answer at the end, the host name then, the parts without; None: nothing is asked of the computer)
        for steps, answer, host, left in (
                ([ent(0), "my-evo", ent(1), ent(0), ent(3)], "y", "my-evo", names),
                ([ent(1), ent(1), ent(3)], "y", "arch84", [n for n in names if n not in A84IN.STANDARD.split()]),
                ([ent(1), ent(2), ent(3)], "y", "arch84", []),
                ([ent(1), ent(3), ent(names.index("gawk")), ent(names.index("bc")), ent(full), ent(3)], "y", "arch84",
                 ["bc", "man-db", "selftest", "vm"]),
                ([ent(1), ent(3), ent(0), out, ent(3)], "y", "arch84", None),       # CLEAR forgets the ticks
                ([ent(0), "no good", ent(0), "-x", ent(3)], "y", "arch84", None),
                ([ent(0), "other", ent(1), ent(0), ent(3)], "", "arch84", None),
                ([ent(0), "other", ent(4)], "y", "arch84", None), ([out], "y", "arch84", None)):
            self.sh.vfs.write("/etc/hostname", "arch84\n")
            with mock.patch.object(A84PU, "follow") as f, mock.patch.object(A84TK, "App", Menus), \
                    mock.patch.object(self.sh, "ask", lambda q: answer), \
                    mock.patch.object(self.sh.term, "translate", None, create=True):
                A84IN.cmd_archinstall(self.sh, [])
                self.next_prompt()
            self.assertEqual(steps, [])
            self.assertEqual(self.sh.k.hostname(), host)
            self.assertEqual(f.called, left is not None)
            if f.called:
                self.assertEqual(f.call_args[0][3], left)
                self.assertIs(f.call_args[0][1], True)


if __name__ == "__main__":
    unittest.main()
