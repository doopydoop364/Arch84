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


SMALL = "/usr/bin/git /usr/lib/git/look /usr/lib/git/move /usr/lib/git/join /usr/lib/git/other /usr/lib/git/net /usr/lib/git/key".split()
PACKED = {}


class GitTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "git", "git-http", "diffutils")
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
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(d + "/home/evo/p")
        self.there = d, [1798600000]
        self.both_go_on(*cmds)

    def both_go_on(self, *cmds):
            d, last = self.there
            home = d + "/home/evo"
            env = dict(ENV, HOME=home)
            now = last[0]
            for c in cmds:
                now += 60
                last[0] = now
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
                  "git show HEAD~1", "git diff HEAD~2 HEAD", "git diff HEAD~2..HEAD~1", "git show nosuch > /dev/null 2>&1", "echo more >> a; echo z >> n", "git commit -am 'All of it'", "git log -1", "git diff HEAD^ -- n"))

    def test_the_end_of_a_file(self):
        self.both("git init", "printf 'a\\nb' > f; printf '' > e; printf 'def f():\\n  1\\n  2\\n  3\\n  4\\n  5\\n' > p", "git add f e p", "git commit -m 1", "printf 'a\\nb\\n' > f; echo x > e; printf 'def f():\\n  1\\n  2\\n  3\\n  4\\n  6\\n' > p",
                  "git diff", "git commit -am 2", "printf '' > f", "git diff", "git commit -am 3", "chmod +x p", "git status -s", "git diff", "git commit -am 4", "git show")

    def test_umlauts_and_order(self):
        self.both("git init", "echo 'grün ∫' > a; mkdir a-b ab; echo 1 > a-b/x; echo 2 > ab/x; echo 3 > a.txt; echo 4 > ab.c", "git add .", "git commit -m 'größer'", "git log", "echo 'blau' > a", "git diff")

    def test_branches(self):
        self.both(*self.START + ("git branch", "git switch -c new", "echo n > n; echo four >> a", "git add n", "git commit -am 'On new'", "git branch", "git switch main", "ls; cat a", "git log --oneline", "git switch nosuch",
                  "git merge new", "ls; cat a", "git log --oneline", "git merge new", "git branch -d new", "git branch", "git branch main", "git checkout -b x", "git checkout main", "git switch main", "git branch -d main"
                  ) [:-1])

    def test_commits_left_behind_are_named(self):
        # made on a detached HEAD and left: git lists them, so their ids are not lost with them
        c = []
        for k in range(1, 7):
            c += ["echo %d > a" % k, "git commit -am c%d > /dev/null" % k]
        self.both(*self.START + ("git tag v1", "git checkout v1") + tuple(c[:2]) + ("git switch main", "git checkout v1") + tuple(c) + ("git checkout main", "git checkout v1")
                  + tuple(c[:10]) + ("git branch keep HEAD~2", "echo s > a", "git stash", "git checkout v1", "git switch main", "git checkout v1", "git switch keep"))

    def test_rm(self):
        # a folder with -r; and every name is checked before any file goes
        self.both(*self.START + ("echo q > d/q", "git add d", "git commit -m 2 > /dev/null", "git rm d", "git rm -r d", "ls", "git status -s", "git reset --hard > /dev/null", "git rm -r d/e a",
                  "git rm", "git rm nosuch d/b", "ls d", "echo x > a; echo y > d/b; git add d/b; echo z > d/q; git add d/q; echo zz > d/q", "git rm a d/b d/q", "git status -s", "git rm --cached a",
                  "git rm --cached d/q", "rm d/b", "git rm -r -q d", "git status -s", "git rm -rf .", "ls"))

    def test_a_folder_becomes_a_file(self):
        self.both("git init", "echo a > a", "git add a", "git commit -m 1", "git switch -c s", "rm a; mkdir a a/e; echo q > a/q; echo r > a/e/r", "git add -A", "git commit -m dir",
                  "git switch main", "ls; cat a", "git switch s", "ls a; cat a/q", "git checkout main", "cat a", "git checkout s", "echo u > a/u", "git switch main", "ls a", "git status -s")

    def test_what_would_be_lost_stays(self):
        self.both(*self.START + ("git switch -c new", "echo four >> a; echo u > u", "git add u", "git commit -am new", "git switch main", "echo mine >> a", "git switch new", "cat a", "git restore a", "echo mine > u",
                  "git switch new", "cat u", "rm u", "echo other > d/b", "git switch new", "cat d/b", "git status -s", "git merge main", "git switch main", "git merge new", "git status -s"))

    def test_back(self):
        self.both(*self.START + ("echo 2 > a", "git commit -am 2", "echo 3 > a", "git checkout a", "cat a", "echo 3 > a", "git add a", "git restore --staged a", "git status -s", "git restore a", "git checkout HEAD~1 -- a", "git status -s", "cat a",
                  "git reset --hard", "cat a", "git reset --hard HEAD~1", "git log --oneline", "cat a", "git restore nosuch", "git rm a", "git status -s", "ls", "git commit -m gone", "ls d", "git rm d/b", "git reset --hard", "ls d", "git show --stat > /dev/null 2>&1"))

    def test_a_commit_by_its_number(self):
        self.both(*self.START + ("echo 2 > a", "git commit -am 2", "git checkout main~1", "git status", "git branch", "cat a", "git log --oneline", "git switch main", "cat a", "git commit --amend -m better", "git log"))

    def test_ignore(self):
        self.both("git init", "printf '*.o\\nout/\\n# x\\n' > .gitignore; echo 1 > a.o; mkdir out s; echo 2 > out/x; echo 3 > s/y; echo 4 > s/z.o", "git status", "git add .", "git commit -m x", "git status")

    def test_two_histories(self):
        self.both(*self.START + ("git switch -c new", "echo n > n", "git add n", "git commit -m n", "git switch main", "echo m > m", "git add m", "git commit -m m", "git diff main new", "git branch -d nosuch"))
        self.both_go_on("git merge new", "git log", "git log --oneline", "git show", "git log -1 --stat", "ls", "git branch -d new", "git merge new", "git merge-base HEAD HEAD~1")

    def test_merging_the_same_file(self):
        self.both("git init", "seq 30 > a; echo x > b", "git add .", "git commit -m base", "git switch -c new", "sed -i '3s/.*/three/; 20s/.*/twenty/; 30s/$/!/' a; rm b", "git commit -am new", "git switch main",
                  "sed -i '10s/.*/ten/; 25d' a", "git commit -am main", "git merge new", "cat a; ls", "git log", "git status", "git diff HEAD~1", "git blame a", "git log --oneline -- b", "git log --oneline a")

    def test_a_conflict(self):
        self.both("git init", "seq 9 > a; echo k > k", "git add .", "git commit -m base", "git switch -c new", "sed -i '5s/.*/new/; 9s/$/x/' a; echo n > n; echo 1 > k", "git add n", "git commit -am new", "git switch main",
                  "sed -i '5s/.*/main/' a; rm k", "git commit -am main", "git merge new", "cat a k n", "git status", "git status -s", "printf 'done\\n' > a", "git add a", "git status", "git rm --cached -f k > /dev/null 2>&1; rm k",
                  "git add -A", "git status", "git commit -m merged", "git log --oneline", "cat a", "git status")
        self.both_go_on("git reset --hard HEAD~1", "git merge new", "git merge --abort", "git status", "cat a")

    def test_both_add_a_file(self):
        self.both(*self.START + ("git switch -c new", "printf 'a\nb\nc\n' > f", "git add f", "git commit -m n", "git switch main", "printf 'a\nx\nc\n' > f", "git add f", "git commit -m m", "git merge new", "cat f", "git status -s"))

    def test_no_fast_forward_and_messages(self):
        self.both(*self.START + ("git switch -c new", "echo 1 > n", "git add n", "git commit -m n", "git switch main", "git merge --no-ff new", "git log", "git switch -c other HEAD~1", "echo o > o", "git add o", "git commit -m o", "git merge --ff-only new 2>&1 | tail -n 1",
                  "git merge new", "git log --oneline", "git log --all --oneline"))

    def test_cherry_pick_and_revert(self):
        self.both("git init", "seq 9 > a", "git add .", "git commit -m base", "git switch -c new", "sed -i '2s/.*/two/' a", "git commit -am two", "sed -i '8s/.*/eight/' a", "git commit -am 'eight it is'", "git switch main", "echo 10 >> a", "git commit -am ten",
                  "git cherry-pick new~1", "cat a", "git log", "git revert HEAD~1", "cat a", "git log -2", "git revert HEAD~2", "git status", "git cherry-pick new~1 > /dev/null 2>&1")

    def test_rebase(self):
        self.both("git init", "seq 9 > a", "git add .", "git commit -m base", "git switch -c new", "sed -i '2s/.*/two/' a", "git commit -am two", "echo n > n", "git add n", "git commit -m n", "git switch main", "sed -i '8s/.*/eight/' a", "git commit -am eight",
                  "git switch new")
        self.both_go_on("git rebase main > /dev/null 2>&1", "git log", "cat a n", "git status", "git rebase main")
        self.ours("git switch -c clash HEAD~3; echo z > a; git commit -am z")
        self.assertIn("Could not apply", self.ours("git rebase main"))
        self.assertIn("rebasing branch 'clash'", self.ours("git status"))
        self.ours("git rebase --abort")
        self.assertIn("On branch clash\nnothing to commit", self.ours("git status"))
        self.ours("git rebase main; echo both > a; git add a")
        self.assertIn("Successfully rebased", self.ours("git rebase --continue"))
        self.assertEqual(self.ours("cat a; git status -s; git log -1 --oneline | cut -d ' ' -f 2; git merge-base main HEAD > x; git rev-parse main | cmp - x"), "both\nz\n")

    def test_stash(self):
        self.both(*self.START + ("git stash", "echo 2 >> a; echo s > s", "git add s", "echo t > d/b", "git stash", "git status", "cat a", "ls", "git stash list", "git stash show", "git stash pop", "cat a d/b", "git stash list", "git stash -m 'my work'", "git stash list",
                  "echo else > d/e/c", "git stash apply", "git status -s", "git stash drop", "git stash pop"))

    def test_tags(self):
        self.both(*self.START + ("git tag v1", "git tag -a v2 -m 'Second one'", "git tag", "git tag v1", "echo 2 > a", "git commit -am 2", "git diff --stat v2", "git log --oneline v1", "git rev-parse v1 HEAD", "git show v1", "git switch -c old v2", "git tag -d v1", "git tag -l 'v*'", "git show v2:a", "git rev-parse --short HEAD",
                  "git rev-parse --abbrev-ref HEAD"))

    def test_the_smaller_ones(self):
        self.both(*self.START + ("git mv a b", "git status", "git mv b d", "git mv d/e x", "git status -s > /dev/null 2>&1", "git ls-files", "git commit -m moved > /dev/null 2>&1", "git log --oneline -- a", "echo u > u; mkdir w; echo w > w/w", "git clean", "git clean -n", "git clean -nd", "git clean -fd", "ls",
                  "git grep o", "git grep -n x d", "git grep nosuch", "git mv nosuch y", "echo 1 >> d/b; echo q > q", "git add q", "git reset HEAD~1 > /dev/null 2>&1", "git log --oneline", "git log --grep=First --oneline", "git log --author=Bob"))

    def test_blame(self):
        self.both("git init", "printf 'a\\nb\\nc\\n' > f", "git add f", "git commit -m 1", "printf 'a\\nB\\nc\\nd\\n' > f", "git commit -am 2", "printf 'z\\na\\nB\\nd\\n' > f", "git commit -am 3", "git blame f", "git blame HEAD~1 f", "git blame nosuch > /dev/null 2>&1")

    def test_random_merges_as_git_merge_file(self):
        # clean where git is clean, with the same text; and a clash where git sees one
        import random
        rnd = random.Random(84)
        self.ours("git init")
        clashes = shy = 0
        with tempfile.TemporaryDirectory() as d:
            for n in range(300):
                base = [rnd.choice("abcdef") for _ in range(rnd.randrange(0, 14))]
                t = {}
                for side in "oab":
                    x = list(base)
                    for _ in range(0 if side == "o" else rnd.randrange(0, 4)):
                        k = rnd.randrange(len(x) + 1)
                        x[k:k + rnd.randrange(0, 3)] = [rnd.choice("abcxyz") for _ in range(rnd.randrange(0, 3))]
                    t[side] = "\n".join(x) + "\n" * (rnd.random() < .9 and bool(x))
                    self.sh.vfs.write("/tmp/" + side, t[side])
                    with open(d + "/" + side, "w") as f:
                        f.write(t[side])
                r = subprocess.run(["git", "merge-file", "-p", "-L", "HEAD", "-L", "o", "-L", "new", "a", "o", "b"], cwd=d, capture_output=True, text=True)
                self.sh.vfs.write("/tmp/t", """#!/usr/bin/python
import sys
from A84A1 import parts
G = T = ""
s = [""]
for f in "/usr/bin/git", "/usr/lib/git/look", "/usr/lib/git/join":
    for code in parts(sh.lines(f)):
        if "try:" not in code.split("\\n") or f[-1] != "t":
            exec(code, globals())
t, bad = three("/tmp/o", "/tmp/a", "/tmp/b", "HEAD", "new")
sh.vfs.write("/tmp/out", t)
print(bad)
""")
                self.assertIn(self.ours("python /tmp/t"), ("False\n", "True\n"), n)
                bad = self.t.text == "True\n"
                got = self.sh.vfs.read("/tmp/out")
                clashes += bad
                shy += bad and not r.returncode         # (lines that repeat can be matched in two ways: then it rather asks)
                if not bad:
                    self.assertEqual((0, got), (r.returncode, r.stdout), (n, t))
        self.assertGreater(clashes, 20)
        self.assertLess(shy, 12)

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
        self.assertIn("needs a newer Arch84", self.ours("git clone x"))
        self.assertEqual(self.ours("ls -a | grep -v '^[.]'"), "")
        self.assertIn("is not a git command", self.ours("git blah"))
        self.assertIn("usage: git COMMAND", self.ours("git"))


if __name__ == "__main__":
    unittest.main()
