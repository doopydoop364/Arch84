"""git with a server (repo/src/git, lib/git/net and key): the protocol against the real git-http-backend, through the bridge's op_http."""
import base64
import hashlib
import http.server
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(1, os.path.join(HERE, "tools"))
import a84bridge
import A84FS
import A84LO
import A84NT
from test_git import ENV, SMALL, smaller
from test_packages import install
from test_pipes import mk

BACK = os.path.join(subprocess.run(["git", "--exec-path"], capture_output=True, text=True).stdout.strip(), "git-http-backend") if shutil.which("git") else ""
PACKED = {}
TOKEN = "gho_abcDEF123"


class Server(http.server.BaseHTTPRequestHandler):
    # git-http-backend behind it. /secret/... and every push want the token
    def go(self):
        path, _, query = self.path.partition("?")
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.server.seen.append((self.command, self.path, dict(self.headers)))
        want = "Basic " + base64.b64encode(("x-access-token:" + TOKEN).encode()).decode()
        if (path.startswith("/secret") or "receive-pack" in self.path) and self.headers.get("Authorization") != want:
            self.send_response(401)
            self.end_headers()
            return
        env = dict(ENV, GIT_PROJECT_ROOT=self.server.root, GIT_HTTP_EXPORT_ALL="1", PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=self.command, REMOTE_USER="ann", REMOTE_ADDR="1",
                   CONTENT_TYPE=self.headers.get("Content-Type", ""), CONTENT_LENGTH=str(len(body)), HTTP_GIT_PROTOCOL=self.headers.get("Git-Protocol", ""), HOME="/nonexistent")
        r = subprocess.run([BACK], input=body, env=env, capture_output=True)
        head, _, out = r.stdout.partition(b"\r\n\r\n")
        heads = [h.split(": ", 1) for h in head.decode().split("\r\n") if ": " in h]
        code = int(dict(heads).get("Status", "200").split()[0])
        self.send_response(code)
        for k, v in heads:
            if k != "Status":
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(out)
    do_GET = do_POST = go

    def log_message(self, *a):
        pass


@unittest.skipUnless(BACK and os.path.isfile(BACK), "needs the real git with its server")
class NetTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
        self.web.root, self.web.seen = self.d + "/srv", []
        threading.Thread(target=self.web.serve_forever, daemon=True).start()
        self.addCleanup(self.web.server_close)
        self.addCleanup(self.web.shutdown)
        self.host = "127.0.0.1:%d" % self.web.server_port
        self.url = "http://" + self.host
        for r in ("ann/one.git", "secret/two.git"):
            self.real("git init -q --bare -b main %s/srv/%s; git -C %s/srv/%s config uploadpack.allowFilter true; git -C %s/srv/%s config http.receivepack true" % ((self.d, r) * 3), self.d)
        self.real("git clone -q srv/ann/one.git w 2> /dev/null; cd w; git switch -q -c main 2> /dev/null; seq 100 > a; mkdir -p d/e; echo x > d/e/x; echo 'grün' > d/u; printf '#!/bin/sh\\n' > run; chmod +x run; git add .; "
                  "git commit -qm 'First'; for i in 1 2 3; do echo line $i >> a; git commit -qam \"Nr $i\"; done; git tag v1; git tag -a v2 -m Second; git push -q origin main --tags", self.d)
        self.w = self.d + "/w"
        self.bridge = a84bridge.Bridge(None, None)
        self.bridge.plain, self.bridge.git_hosts = True, {self.host}
        self.sizes = []

        def request(sh, op, args, sink, *a, **kw):
            self.assertLessEqual(len(args) + 1, A84NT.MAXDENSE)
            self.sizes.append(len(args))
            ans = self.bridge.handle(op, args)
            for k in range(0, len(ans), 1200):
                sink(ans[k:k + 1200])
        self.words = []

        class TI:
            @staticmethod
            def inflate(b, at, size):
                z = zlib.decompressobj()
                try:
                    out = z.decompress(bytes(b[at:]))
                except zlib.error:
                    raise ValueError
                if len(out) != size or not z.eof:
                    raise ValueError
                return out, len(b) - len(z.unused_data)

            @staticmethod
            def adler(a, b, data):
                x = zlib.adler32(data, b << 16 | a)
                return x & 65535, x >> 16
        for q in (mock.patch.object(A84NT, "request", request), mock.patch.object(A84FS, "TI", TI), mock.patch.object(A84LO, "ask", lambda sh, p: self.words.pop(0)),
                  mock.patch.object(time, "sha1", lambda b: hashlib.sha1(b).digest(), create=True), mock.patch.object(time, "urandom", os.urandom, create=True),
                  mock.patch.object(time, "kdf", lambda w, s, n: hashlib.pbkdf2_hmac("sha256", w, s, min(n, 5)), create=True)):
            q.start()
            self.addCleanup(q.stop)
        self.sh, self.t = mk()
        install(self.sh, "git", "git-http", "diffutils")
        for f in SMALL:             # (as it is shipped)
            if f not in PACKED:
                PACKED[f] = smaller(self.sh.vfs.read(f))
            self.sh.vfs.write(f, PACKED[f])
        for k in ENV:
            if k[:7] in ("GIT_AUT", "GIT_COM"):
                self.sh.k.env[k] = ENV[k]

    def real(self, line, cwd=None):
        r = subprocess.run(["bash", "-c", line], cwd=cwd or self.w, env=dict(ENV, HOME=self.d), capture_output=True, text=True)
        self.assertEqual(r.stderr, "", line)
        return r.stdout

    def ours(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def login(self):
        self.words[:] = [TOKEN, "pass word", "pass word"]
        self.assertIn("Logged in", self.ours("git login --token"))
        self.assertEqual(self.words, [])

    def clone(self, r="ann/one.git", more=""):
        out = self.ours("git clone " + more + self.url + "/" + r + "; cd " + r.split("/")[1][:-4])
        self.assertIn("Cloning into", out)
        return out

    def test_clone(self):
        out = self.clone()
        self.assertIn("4 files", out)
        self.assertEqual(self.ours("cat a d/e/x d/u run"), self.real("cat a d/e/x d/u run"))
        for c in ("git log", "git status -s", "git rev-parse HEAD v1 v2 origin/main", "git blame a", "git tag", "git show v1", "git show v2", "git diff v1~2 HEAD", "git ls-files", "git branch"):
            self.assertEqual(self.ours(c), self.real("git -c diff.indentHeuristic=false " + c[4:]), c)
        self.assertEqual(self.ours("git remote -v"), ("origin\t%s/ann/one.git (fetch)\norigin\t%s/ann/one.git (push)\n" % ((self.url,) * 2)))
        self.assertEqual(self.ours("ls -l run | cut -c 1-10"), "-rwxr-xr-x\n")
        self.assertFalse([1 for m, p, h in self.web.seen if "Authorization" in h])

    def test_only_the_newest(self):
        out = self.clone(more="--depth 2 ")
        self.assertIn("the newest 2 versions", out)
        self.assertEqual(self.ours("git log --oneline"), self.real("git log --oneline -2"))
        self.real("echo more > m; git add m; git commit -qm M; git push -q")
        self.assertIn("main       -> origin/main", self.ours("git pull"))
        self.assertEqual(self.ours("git log --oneline"), self.real("git log --oneline -3"))
        self.ours("git fetch --depth 50")
        self.assertEqual(self.ours("git log"), self.real("git log"))

    def test_deltas_large_histories_and_what_is_no_text(self):
        rnd = random.Random(3)
        with open(self.w + "/big", "w") as f:
            f.write("".join("%d %s\n" % (i, rnd.random()) for i in range(900)))
        with open(self.w + "/pic", "wb") as f:
            f.write(rnd.randbytes(3000))
        with open(self.w + "/huge", "w") as f:
            f.write("0123456789\n" * 9000)
        self.real("git add .; git commit -qm big; for i in 5 300 700; do sed -i \"${i}s/.*/changed $i/\" big; printf $i >> pic; git commit -qam $i; done; git gc -q --aggressive; git push -q; git -C ../srv/ann/one.git gc -q --aggressive")
        out = self.clone()
        self.assertIn("Not here (no text, or over 60 KB): huge, pic", out)
        self.assertEqual(self.ours("cat big"), self.real("cat big"))
        self.assertEqual(self.ours("git log"), self.real("git log"))
        self.assertEqual(self.ours("git status -s; git show HEAD~1:big"), self.real("git show HEAD~1:big"))
        # and what is not here is still there after a push
        self.login()
        self.assertIn("main -> main", self.ours("echo z > z; git add .; git commit -m z; git push"))
        self.assertEqual(self.real("cp pic ../p1; git pull -q; cmp pic ../p1; cat z; git fsck; git status -s"), "z\n")

    def test_push(self):
        self.clone()
        self.login()
        self.assertIn("Everything up-to-date", self.ours("git push"))
        self.ours("echo mine >> a; mkdir n; echo 'ß' > n/f; git add .; git commit -m Mine; git switch -c feature/x; rm d/u; git commit -am Gone; git switch main")
        out = self.ours("git push")
        self.assertRegex(out, r"^To http.*\n   [0-9a-f]{7}\.\.[0-9a-f]{7}  main -> main\n$")
        self.assertRegex(self.ours("git push -u origin feature/x"), r"\* \[new branch\]      feature/x -> feature/x\nbranch 'feature/x' set up to track 'origin/feature/x'")
        self.real("git fetch -q; git merge -q --ff-only origin/main; git fsck --strict")
        self.assertEqual(self.real("git log origin/feature/x"), self.ours("git log feature/x"))
        self.assertEqual(self.real("cat n/f; tail -n 1 a"), "ß\nmine\n")
        self.ours("git tag -a v3 -m Third; git tag v4")
        self.assertIn(" * [new tag]         v3 -> v3", self.ours("git push --tags"))
        self.assertEqual(self.real("git fetch -q --tags; git rev-parse v3 v4"), self.ours("git tag > /dev/null; cat .git/refs/tags/v3; git rev-parse v4"))
        self.assertIn(" - [deleted]         feature/x", self.ours("git push -d origin feature/x"))
        self.assertEqual(self.real("git ls-remote --heads origin | cut -f 2"), "refs/heads/main\n")

    def test_plain_dots_when_the_fine_ones_do_not_arrive(self):
        self.clone()
        self.login()
        self.ours("seq 1500 > s; git add s; git commit -m s; git push")
        self.assertGreater(max(self.sizes), 2000)
        real = A84NT.request
        lost = []

        def request(sh, op, args, *a, **kw):
            if len(args) > A84NT.MAXFASTREQ:
                lost.append(1)
                raise A84NT.NetError("no answer from the bridge")
            return real(sh, op, args, *a, **kw)
        with mock.patch.object(A84NT, "request", request):
            self.assertIn("main -> main", self.ours("seq 1900 > s; git commit -am t; git push"))
        self.assertGreater(len(lost), 0)
        self.real("git pull -q; seq 1900 | cmp - s")

    def test_two_sides(self):
        self.clone()
        self.login()
        self.real("sed -i 1s/.*/PC/ a; git commit -qam PC; git push -q")
        self.ours("echo end >> a; git commit -am Calc")
        out = self.ours("git push; echo $?")
        self.assertIn(" ! [rejected]        main -> main (fetch first)", out)
        self.assertTrue(out.endswith("\n1\n"))
        self.assertIn("Merge made by", self.ours("git pull"))
        self.assertIn("(non-fast-forward)", self.ours("git switch -q -c old HEAD~2 2> /dev/null; git switch -c old HEAD~2; echo k > k; git add k; git commit -m k; git push origin old:main"))
        self.ours("git switch main")
        self.assertIn("main -> main", self.ours("git push"))
        self.assertEqual(self.real("git pull -q; head -n 1 a; tail -n 1 a; git log -1 --format=%s"), "PC\nend\nMerge branch 'main' of %s/ann/one.git\n" % self.url)
        self.assertIn("(forced update)", self.ours("git push -f origin old:main"))

    def test_the_key(self):
        self.assertIn("Authentication failed", self.ours("git clone " + self.url + "/secret/two.git"))
        self.assertEqual(self.ours("ls"), "")
        self.login()
        f = self.sh.vfs.read("/home/evo/.config/git-key")
        self.assertNotIn(TOKEN, f)
        self.assertNotIn(TOKEN[4:].encode().hex(), f)
        self.assertEqual(self.ours("ls -l ~/.config/git-key | cut -c 1-10"), "-rw-------\n")
        self.assertIn("empty repository", self.clone("secret/two.git"))
        self.ours("echo hi > h; git add h; git commit -m Secret; git push")
        self.assertEqual(self.real("git -C ../srv/secret/two.git log --format=%s main"), "Secret\n")
        # a new session: the passphrase once, a wrong one first
        self.sh.k.git_key = None
        self.words[:] = ["wrong", "pass word"]
        self.assertIn("Wrong passphrase.\n", self.ours("echo 2 > h; git commit -am 2; git push"))
        self.assertEqual(self.words, [])
        self.ours("git fetch")
        # somebody changed the file
        self.sh.k.git_key = None
        self.sh.vfs.write("/home/evo/.config/git-key", " ".join(w[:4] + ("00" if w[4:6] != "00" else "01") + w[6:] if k == 4 else w for k, w in enumerate(f.split())))
        self.words[:] = ["pass word"] * 3
        self.assertIn("stays locked", self.ours("git push"))
        self.assertIn("gone from the calculator", self.ours("git logout; ls ~/.config"))
        self.assertIn("git login first", self.ours("echo 3 > h; git commit -am 3; git push"))

    def test_the_bridge_is_only_for_git(self):
        def ask(text):
            self.assertEqual(self.bridge.handle(A84NT.OP_HTTP, b"N" + text), b"\0ok dense")
            return self.bridge.handle(A84NT.OP_HTTP, b"G")
        for t in (b"GET http://example.org/a/b/info/refs\n\n", b"GET " + self.url.encode() + b"/ann/one.git/config\n\n", b"DELETE " + self.url.encode() + b"/a/b/info/refs\n\n",
                  b"GET " + self.url.encode() + b"/a/b/info/refs\nCookie: x\n\n", b"GET http://x@" + self.host.encode() + b"/a/b/info/refs\n\n", b"GET file:///a/b/info/refs\n\n"):
            self.assertEqual(ask(t)[0], a84bridge.DENIED, t)
        self.bridge.plain = False
        self.assertEqual(ask(b"GET " + self.url.encode() + b"/a/b/info/refs\n\n")[0], a84bridge.DENIED)
        self.assertEqual(self.bridge.handle(A84NT.OP_HTTP, b"G")[0], a84bridge.BAD_REQUEST)
        self.assertEqual(self.bridge.handle(A84NT.OP_HTTP, b"D00000009x")[0], a84bridge.BAD_REQUEST)

    def test_login_with_the_phone(self):
        asked = []

        def http_(method, url, heads, body=b""):
            asked.append((url, body))
            a = '{"device_code":"DEV","user_code":"AB12-CD34","verification_uri":"https:\\/\\/github.com\\/login\\/device","expires_in":899,"interval":0}' if "code" in url.split("/")[-1] else \
                '{"error":"authorization_pending","error_description":"x"}' if len(asked) < 4 else '{"access_token":"' + TOKEN + '","token_type":"bearer","scope":"repo"}'
            return bytes((0,)) + b"200 application/json\n" + a.encode()
        real = self.bridge.handle

        def handle(op, args):
            if op == A84NT.OP_HTTP and args[:1] == b"G":
                head, _, body = bytes(self.bridge.out).partition(b"\n\n")
                return http_("POST", head.split()[1].decode(), [], body)
            return real(op, args)
        self.bridge.handle = handle
        self.words[:] = ["pw", "other", "pw", "pw"]
        out = self.ours("git login")
        self.assertIn("AB12-CD34", out)
        self.assertIn("Page: github.com/login/device", out)
        self.assertIn("They are not the same.", out)
        self.assertIn("Logged in", out)
        self.assertEqual(asked[0], ("https://github.com/login/device/code", b"client_id=Ov23li4Ejr01JMxcZ85H&scope=repo"))
        self.assertIn(b"device_code=DEV&grant_type=urn:ietf:params:oauth:grant-type:device_code", asked[1][1])
        self.assertEqual(len(asked), 4)
        self.assertEqual(self.sh.k.git_key, TOKEN)


if __name__ == "__main__":
    unittest.main()
