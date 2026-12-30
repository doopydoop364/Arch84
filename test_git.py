"""git (repo/src/git): the same commands here and in the real git give the same output, and so the same ids."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_packages import install
from test_pipes import mk
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
from mkrepo import smaller

DATES = "export GIT_AUTHOR_DATE='%d -0500' GIT_COMMITTER_DATE='%d -0500'"
ENV = dict(PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="Ann B", GIT_AUTHOR_EMAIL="ann@example.org", GIT_COMMITTER_NAME="Ann B",
           GIT_COMMITTER_EMAIL="ann@example.org", LC_ALL="C.UTF-8", GIT_PAGER="cat", GIT_DISCOVERY_ACROSS_FILESYSTEM="1")
HINTS = ["-c", "advice.statusHints=false", "-c", "init.defaultBranch=main", "-c", "advice.detachedHead=false", "-c", "diff.indentHeuristic=false"]


SMALL = "/usr/bin/git /usr/lib/git/look /usr/lib/git/move".split()
PACKED = {}


class GitTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "git", "diffutils")
        for f in SMALL:             # (as it is shipped: with short names, in pieces)
            if f not in PACKED:
                PACKED[f] = smaller(self.sh.vfs.read(f))
            self.sh.vfs.write(f, PACKED[f])
        for k in ENV:
            if k[:7] in ("GIT_AUT", "GIT_COM"):
                self.sh.k.env[k] = ENV[k]
        self.sh.execute("mkdir p; cd p")

    def ours(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def both(self, *cmds):
        # every line in both; a `git` line must say the same
        with tempfile.TemporaryDirectory() as d:
            home = d + "/home/evo"
            os.makedirs(home + "/p")
            env = dict(ENV, HOME=home)
            now = 1798600000
            for c in cmds:
                now += 60
                for k in ("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"):
                    env[k] = self.sh.k.env[k] = "%d -0500" % now
                real = c.replace("git ", "git " + " ".join(HINTS) + " ") if shutil.which("git") else c
                r = subprocess.run(["bash", "-c", real], cwd=home + "/p", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                want = r.stdout.replace(d, "")
                got = self.ours(c + " 2>&1" if c[:4] == "git " else "{ " + c.replace("ls", "ls -1") + "; } | tr -d /" if c[:2] == "ls" else c)
                if " switch " in c or " checkout " in c:        # (the list of changed files goes another way than the message)
                    got, want = sorted(got.split("\n")), sorted(want.split("\n"))
                self.assertEqual(got, want, c)
                if c[:4] == "git ":
                    self.assertEqual(self.sh.status, r.returncode, c)

    START = ("git init", "printf 'one\\ntwo\\nthree\\n' > a; mkdir d d/e; echo x > d/b; echo y > d/e/c", "git add .", "git commit -m 'First one'")

    def test_first_steps(self):
        self.both("git status", "git log", "git init", "git status", "git log", "echo hi > a", "git status", "git commit -m x", "git add a", "git status", "git commit -m 'My first'",
                  "git status", "git log", "git log --oneline", "git commit -m y", "git init")

    def test_changes(self):
        self.both(*self.START + ("printf 'one\\n2\\nthree\\nfour\\n' > a; rm d/b; echo new > n", "git status", "git status -s", "git diff", "git diff --stat", "git diff a", "git add a n", "git status",
                  "git status -s", "git diff --staged", "git diff --cached --stat", "git commit -m second", "git status -s", "git add -A", "git commit -m third", "git log", "git log --oneline -2", "git show",
                  "git show HEAD~1", "git diff HEAD~2 HEAD", "git diff HEAD~2..HEAD~1", "git show nosuch 2>&1 | head -n 0", "echo more >> a; echo z >> n", "git commit -am 'All of it'", "git log -1", "git diff HEAD^ -- n"))

    def test_the_end_of_a_file(self):
        self.both("git init", "printf 'a\\nb' > f; printf '' > e; printf 'def f():\\n  1\\n  2\\n  3\\n  4\\n  5\\n' > p", "git add f e p", "git commit -m 1", "printf 'a\\nb\\n' > f; echo x > e; printf 'def f():\\n  1\\n  2\\n  3\\n  4\\n  6\\n' > p",
                  "git diff", "git commit -am 2", "printf '' > f", "git diff", "git commit -am 3", "chmod +x p", "git status -s", "git diff", "git commit -am 4", "git show")

    def test_umlauts_and_order(self):
        self.both("git init", "echo 'grün ∫' > a; mkdir a-b ab; echo 1 > a-b/x; echo 2 > ab/x; echo 3 > a.txt; echo 4 > ab.c", "git add .", "git commit -m 'größer'", "git log", "echo 'blau' > a", "git diff")

    def test_branches(self):
        self.both(*self.START + ("git branch", "git switch -c new", "echo n > n; echo four >> a", "git add n", "git commit -am 'On new'", "git branch", "git switch main", "ls; cat a", "git log --oneline", "git switch nosuch",
                  "git merge new", "ls; cat a", "git log --oneline", "git merge new", "git branch -d new", "git branch", "git branch main", "git checkout -b x", "git checkout main", "git switch main", "git branch -d main"
                  ) [:-1])

    def test_what_would_be_lost_stays(self):
        self.both(*self.START + ("git switch -c new", "echo four >> a; echo u > u", "git add u", "git commit -am new", "git switch main", "echo mine >> a", "git switch new", "cat a", "git restore a", "echo mine > u",
                  "git switch new", "cat u", "rm u", "echo other > d/b", "git switch new", "cat d/b", "git status -s", "git merge main", "git switch main", "git merge new", "git status -s"))

    def test_back(self):
        self.both(*self.START + ("echo 2 > a", "git commit -am 2", "echo 3 > a", "git checkout a", "cat a", "echo 3 > a", "git add a", "git restore --staged a", "git status -s", "git restore a", "git checkout HEAD~1 -- a", "git status -s", "cat a",
                  "git reset --hard", "cat a", "git reset --hard HEAD~1", "git log --oneline", "cat a", "git restore nosuch", "git rm a", "git status -s", "ls", "git commit -m gone", "ls d", "git rm d/b", "git reset --hard", "ls d", "git show --stat 2>&1 | head -n 0"))

    def test_a_commit_by_its_number(self):
        self.both(*self.START + ("echo 2 > a", "git commit -am 2", "git checkout main~1", "git status", "git branch", "cat a", "git log --oneline", "git switch main", "cat a", "git commit --amend -m better", "git log"))

    def test_ignore(self):
        self.both("git init", "printf '*.o\\nout/\\n# x\\n' > .gitignore; echo 1 > a.o; mkdir out s; echo 2 > out/x; echo 3 > s/y; echo 4 > s/z.o", "git status", "git add .", "git commit -m x", "git status")

    def test_two_histories(self):
        self.both(*self.START + ("git switch -c new", "echo n > n", "git add n", "git commit -m n", "git switch main", "echo m > m", "git add m", "git commit -m m", "git diff main new", "git branch -d nosuch"))
        self.assertIn("Not possible to fast-forward", self.ours("git merge new"))
        self.assertIn("not fully merged", self.ours("git branch -d new"))
        self.assertEqual(self.ours("ls -1"), "a\nd/\nm\n")

    def test_who_and_when(self):
        for k in list(self.sh.k.env):
            if k[:4] == "GIT_":
                del self.sh.k.env[k]
        self.ours("git init; echo 1 > a; git add .; git config --global user.name 'Eve X'; git config user.email e@x.org; git commit -m 1")
        self.assertIn("Author: Eve X <e@x.org>\nDate:   ", self.ours("git log"))
        self.assertEqual(self.ours("git config user.name; cat ~/.gitconfig; git config user.name Bob; git config user.name; git config a.b; echo $?"), "Eve X\n[user]\n\tname = Eve X\nBob\n1\n")

    def test_a_diff_that_fails_is_no_empty_diff(self):
        self.ours("git init; echo 1 > a; git add a; git commit -m 1; echo 2 > a")
        self.sh.vfs.write("/usr/bin/diff", "#!/usr/bin/python\nexit(1)\n")
        for c in ("git diff", "git diff --stat"):
            self.assertIn("fatal: diff failed for a", self.ours(c))

    def test_what_it_has_not(self):
        self.assertIn("no network", self.ours("git clone x"))
        self.assertIn("is not a git command", self.ours("git blah"))
        self.assertIn("usage: git COMMAND", self.ours("git"))


if __name__ == "__main__":
    unittest.main()
