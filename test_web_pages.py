"""tools/a84web.py: pages for the browser, from public addresses only."""
import gzip
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import a84web as W

HOSTS = {"site.org": ["93.184.215.14"], "home.lan": ["192.168.1.1"], "both.org": ["93.184.215.14", "10.0.0.68"], "me.org": ["127.0.0.1"], "six.org": ["2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
         "tricky.org": ["::ffff:10.0.0.1"], "link.org": ["fe80::1%eth0"], "meta.org": ["169.254.169.254"], "cg.org": ["100.64.0.1"], "nat.org": ["64:ff9b::a00:1"]}


def lookup(host, port, type=0):
    if host not in HOSTS:
        raise OSError("Name or service not known")
    return [(0, 0, 0, "", (a, port)) for a in HOSTS[host]]


class Answer:
    def __init__(self, status, heads, body):
        self.status, self.heads, self.body = status, heads, body

    def getheader(self, n):
        return self.heads.get(n)

    def read(self, n):
        return self.body[:n]


class WebTests(unittest.TestCase):
    def get(self, url, pages):
        self.went = went = []

        class C:
            def __init__(self, ip, host, port, tls):
                self.at = ("https" if tls else "http") + "://" + host
                went.append((ip, host, port, tls))

            def request(self, how, path, headers):
                went.append(path)
                self.r = Answer(*pages[self.at + path])

            def getresponse(self):
                return self.r

            def close(self):
                pass
        return W.page(url, lookup, C)

    def test_a_page(self):
        self.assertEqual(self.get("https://site.org/a b?q=ü#x", {"https://site.org/a%20b?q=%C3%BC": (200, {"Content-Type": "text/html; charset=latin-1"}, b"gr\xfcn")}),
                         "200 https://site.org/a b?q=ü\ntext/html\ngrün".encode())
        self.assertEqual(self.went[0], ("93.184.215.14", "site.org", 443, True))
        self.assertEqual(self.get("http://six.org", {"http://six.org/": (404, {"Content-Encoding": "gzip"}, gzip.compress(b"no"))}), b"404 http://six.org\ntext/html\nno")
        self.assertEqual(self.get("http://site.org/m", {"http://site.org/m": (200, {}, b"<meta charset='windows-1252'>\x80")})[-3:], "€".encode())

    def test_only_what_is_shown_is_sent(self):
        self.assertEqual(W.slim("""<!DOCTYPE html><html lang=en><!-- <p>x --><head><title>T</title><style>a>b{}</style></head><body class="x>y"><div role="main" id=c><p style='a"b'>Some  <b>bold</b>
text<a class=q href="/x?a=1" title="<no>">l</a><SCRIPT src=x>if (a < b) "</p>";</SCRIPT><pre class=c>a  b\n c</pre><img src=x alt='A cat'><input type="search" name=q disabled></div>"""),
                         '<head><title>T</title></head><main><p>Some bold text<a href="/x?a=1">l</a><pre>a  b\n c</pre><img alt=\'A cat\'><input type="search" name=q></div>')

    def test_links_on_the_same_site_are_short(self):
        # "//x" would be another host, and a name that only begins the same is another site
        t = "".join("<a href='https://site.org%s'>l</a>" % x for x in ("/a?b", "", "//x/y", ".evil.net/z", ":8443/p")) + "<a href=\"http://site.org/h\">https://site.org/text</a>"
        got = self.get("https://site.org/q/", {"https://site.org/q/": (200, {}, t.encode())}).decode().split("\n", 2)[2]
        self.assertEqual(got, t.replace("https://site.org/a?b", "/a?b"))

    def test_nothing_at_home(self):
        for h in ("home.lan", "both.org", "me.org", "tricky.org", "link.org", "meta.org", "cg.org", "nat.org"):
            with self.assertRaises(W.Refused, msg=h):
                self.get("http://" + h + "/", {})
            self.assertEqual(self.went, [], h)
        for a in ("127.0.0.1", "10.0.0.68", "::1", "0.0.0.0", "224.0.0.1", "172.16.0.1", "fd00::1", "2002:0a00:0001::"):
            self.assertFalse(W.public(a), a)

    def test_what_the_owner_allows_at_home(self):
        seen = []

        class C:
            def __init__(self, *a):
                seen.append(a)
                raise OSError("enough")
        for u, ok in (("http://home.lan:8080/", True), ("http://me.org/", False), ("http://192.168.1.1/", False)):
            with self.assertRaises(OSError if ok else W.Refused):
                W.page(u, lambda h, p, type=0: lookup(h, p) if h in HOSTS else [(0, 0, 0, "", (h, p))], C, {"home.lan"})
        self.assertEqual(seen, [("192.168.1.1", "home.lan", 8080, False)])

    def test_a_redirect_is_looked_at_too(self):
        pages = {"http://site.org/": (301, {"Location": "https://site.org/x"}, b""), "https://site.org/x": (302, {"Location": "//home.lan/admin"}, b"")}
        with self.assertRaises(W.Refused):
            self.get("http://site.org/", pages)
        self.assertEqual([w for w in self.went if isinstance(w, str)], ["/", "/x"])
        with self.assertRaisesRegex(W.Refused, "redirects"):
            self.get("http://site.org/", {"http://site.org/": (301, {"Location": "/"}, b"")})

    def test_what_is_refused(self):
        for u in ("ftp://site.org/", "file:///etc/passwd", "http://a:b@site.org/", "http://site.org:22/", "http:///x"):
            with self.assertRaises(W.Refused, msg=u):
                self.get(u, {})
        with self.assertRaisesRegex(W.Refused, "larger"):
            self.get("http://site.org/", {"http://site.org/": (200, {"Content-Encoding": "gzip"}, gzip.compress(b"0" * (W.LIMIT + 5)))})


if __name__ == "__main__":
    unittest.main()
