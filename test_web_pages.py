"""tools/a84web.py: pages for the browser, from public addresses only."""
import gzip
import os
import random
import re
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import a84web as W

HOSTS = {"site.org": ["93.184.215.14"], "home.lan": ["192.168.1.1"], "both.org": ["93.184.215.14", "10.0.0.68"], "me.org": ["127.0.0.1"], "six.org": ["2606:2800:21f:cb07:6820:80da:af6b:8b2c"],
         "tricky.org": ["::ffff:10.0.0.1"], "link.org": ["fe80::1%eth0"], "meta.org": ["169.254.169.254"], "cg.org": ["100.64.0.1"], "nat.org": ["64:ff9b::a00:1"]}


def lookup(host, port, type=0):
    if host not in HOSTS:
        raise OSError("Name or service not known")
    return [(0, 0, 0, "", (a, port)) for a in HOSTS[host]]


def slim_as_before(s, site=""):
    # slim() as it was with regular expressions, which can take hours on a page made for it: what it gives is still the measure
    def tag(m):
        end, name, rest = m.group(1), m.group(2).lower(), m.group(3)
        if name in W.DROP:
            return ""
        if end:
            return "</" + name + ">"
        keep = "".join(" %s=%s" % (k.lower(), v) for k, v in W.ATTR.findall(rest) if k.lower() in W.WITH.get(name, ()))
        if name == "div" and re.search(r"\srole=[\"']?main", rest):
            name = "main"
        return "<" + name + keep + ">"
    s = re.sub(r"<!--.*?-->|<(script|style|svg|noscript|template|math|iframe|select|video|audio|canvas)\b.*?</\1\s*>|<!DOCTYPE[^>]*>", "", s, flags=re.I | re.S)
    s = re.sub(r'<div id="p-lang-btn".*?</ul>', "", s, flags=re.S)
    s = re.sub(r'<nav[^>]*class="vector-toc-landmark".*?</nav>', "", s, flags=re.S)
    s = re.sub(r'<span class="mw-editsection">.*?</a>.*?</span></span>', "", s, flags=re.S)
    s = re.sub(r"<(/?)([a-zA-Z][\w-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", tag, s)
    if site:
        s = re.sub(r"""(<a href=["'])""" + re.escape(site) + r"(?=/(?!/))", r"\1", s)
    parts = re.split(r"(<pre>.*?</pre>)", s, flags=re.S)
    return "".join(p if p.startswith("<pre>") else re.sub(r"\s+", " ", p) for p in parts)


PIECES = ["<", ">", '"', "'", "<a", "<a ", "</a>", "<A href='x'>", '<a href="https://s.org/p">', "<!--", "-->", "<!DOCTYPE html>", "<!doctype", "<script>", "</script>", "</SCRIPT >",
          "<style>", "</style", "<scriptx>", "<svg", "</svg>", "<div role=main>", "<div", " role='main'", "<pre>", "</pre>", "<pre class=x>", " ", "  ", "\n", "x", "text", "=", "<b>",
          "</b>", '<div id="p-lang-btn"', "<ul>", "</ul>", "<nav", ' class="vector-toc-landmark"', "</nav>", '<span class="mw-editsection">', "</span></span>", "</span>",
          "<input type=text name=q>", "<img alt='c'>", "<form action=/s method=get>", "\u00fc", "-", "/", "<1>", "</ >", "<a-b c=d>", "<math>", "</math>", "\t"]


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

    def test_a_page_made_to_be_slow(self):
        # with regular expressions 8,000 "<a " took 4.5 s, and 300 KB of them would take minutes, 1.5 MB hours: each "<" looked up to the end
        for x in ("<a ", '<a "', "<a ''\"", "<script>", "<!--", "<!doctype", '<div id="p-lang-btn"', "<nav", '<nav class="vector-toc-landmark"',
                  '<span class="mw-editsection"></a>', "<pre>", "<a<b", "<a '>"):
            t = time.time()
            W.slim(x * (300000 // len(x)), "https://site.org")
            self.assertLess(time.time() - t, 3, x)

    def test_what_comes_out_is_as_before(self):
        r = random.Random(84)
        for n in range(4000):
            s = "".join(r.choice(PIECES) for _ in range(r.randint(0, 40)))
            site = r.choice(("", "https://s.org"))
            self.assertEqual(W.slim(s, site), slim_as_before(s, site), s)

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
