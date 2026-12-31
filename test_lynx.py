"""lynx (repo/src/lynx): HTML to rows of text, addresses, and walking through pages with keys."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "emu"))
import A84NT
from emu import BS, CLEAR, DOWN, ENTER, LEFT, RIGHT, UP
from test_editor import shell
from emu import keys_for_text as T
from test_fzf import keys
from test_packages import install
from test_pipes import mk

PAGES = {
    "https://a.org/": ("200", "text/html", """<!DOCTYPE html><html><head><title>First &amp; best</title><style>p{color:red}</style><script>var a = "<p>no</p>";</script></head><body>
<h1>Hello&nbsp;World</h1><!-- <p>not this</p> --><p>Some <b>bold</b> text &ndash; with a <a href="two.html">link
to two</a>, gr\u00fcn &#8364;5 and \u201cquotes\u201d.</p><ul><li>one<li><a href='/x/y?q=1&amp;r=2'>why</a><ul><li>deep</ul></ul><pre>a  b
  c</pre><img alt="A cat" src=x><form action="/find"><input type=hidden name=l value=en><input name="q" placeholder="Search it"><input type=submit></form></body></html>"""),
    "https://a.org/two.html": ("200", "text/html", "<title>Two</title>" + "".join("<p>row %d <a href='https://b.org/%d'>l%d</a></p>" % (i, i, i) for i in range(30))),
    "https://a.org/x/y?q=1&r=2": ("200", "text/plain", "plain <b>\n\nit is\n"), "https://b.org/": ("404", "text/html", "<p>gone"),
    "https://a.org/find?l=en&q=tea+%26+milk": ("200", "text/html", "found"), "https://a.org/pic": ("200", "image/png", "xx")}


class LynxTests(unittest.TestCase):
    def setUp(self):
        self.asked = []

        def request(sh, op, args, sink, *a, **kw):
            u = args.decode()
            self.asked.append(u)
            if u not in PAGES:
                out = b"\x02" + b"nowhere is not a public web site"
            else:
                c, t, s = PAGES[u]
                out = ("\0" + c + " " + u + "\n" + t + "\n" + s).encode()
            for k in range(0, len(out), self.step):
                sink(out[k:k + self.step])
        self.step = 1200
        q = mock.patch.object(A84NT, "request", request)
        q.start()
        self.addCleanup(q.stop)

    def dump(self, a):
        sh, t = mk()
        install(sh, "lynx")
        sh.execute("lynx -dump " + a + " > o 2>&1; cat o")
        return t.text

    def test_a_page_as_text(self):
        want = ("Hello World\n\nSome bold text - with a link to two[0], grün EUR5 and \"quotes\".\n\n* one\n* why[1]\n  * deep\n\na  b\n  c\n\n[A cat]\n[Search_it___][2]\n\nLinks:\n"
                "0 https://a.org/two.html\n1 https://a.org/x/y?q=1&r=2\n2 (form)\n")
        for self.step in (1200, 7, 1, 64):          # (however it is cut)
            self.assertEqual(self.dump("a.org/"), want, self.step)

    def test_a_lone_less_than_is_text(self):
        # a < that starts no tag stays, and a > in a quoted value does not end the tag: what followed them was lost
        PAGES["https://a.org/lt"] = ("200", "text/html", '<p>If a < b and c > d then the rest</p><p>1<2 and 3 > 2, <<b>x</b> and 5 <</p>'
                                     '<img alt="1 > 0" src=x> <a title="x > y" href="/z">link</a> end <')
        for self.step in (1200, 7, 1, 64):
            self.assertEqual(self.dump("https://a.org/lt"), "If a < b and c > d then the rest\n\n1<2 and 3 > 2, <x and 5 <\n\n[1 > 0] link[0] end <\n\nLinks:\n0 https://a.org/z\n", self.step)

    def test_named_letters(self):
        # &ntilde; and the other names of letters from 0xa0 to 0xff stayed as typed; the font has few of them, so most lose their accent
        PAGES["https://a.org/n"] = ("200", "text/html", "<p>Espa&ntilde;a, gar&ccedil;on, &Aacute;frica, &frac12; &pound;5 &plusmn;1 x&sup2; &le; 3 &ne; 4 &ouml;l &deg;C x &hearts;</p>")
        self.assertEqual(self.dump("https://a.org/n"), "Espana, garcon, Africa, 1/2 GBP5 +-1 x^2 <= 3 != 4 \u00f6l \u00b0C x &hearts;\n")

    def test_the_menu_comes_last(self):
        PAGES["https://a.org/m"] = ("200", "text/html", "<ul><li><a href=/home>Home</a></ul><main><h1>News</h1><p>It works<a href=/more>more</a></main><footer>End</footer>")
        self.assertEqual(self.dump("https://a.org/m").split("\nLinks")[0].rstrip(), "News\n\nIt worksmore[1]\nEnd\n\n-- Menu --\n* Home[0]")

    def test_the_welcome_pages(self):
        # as the manual and the packages are now; every link leads somewhere; the adventure can be won; and each can be read here
        import re
        sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
        import mklynx
        with mock.patch.object(sys, "argv", ["mklynx.py", "--check"]):
            mklynx.main()
        new = mklynx.pages()
        for n in new:
            for to in re.findall(r"<a href=([^'>]+)>", new[n]):
                self.assertIn(to, new, n)
        seen, todo = set(), ["start"]
        while todo:
            k = todo.pop()
            if k not in seen:
                seen.add(k)
                todo += [to for w, to in mklynx.STORY[k][2]]
        self.assertEqual(seen, set(mklynx.STORY))
        for n in ("index.html", "manual.html", "m4.html", "m12.html", "packages.html", "play-start.html"):
            PAGES["https://a.org/w"] = ("200", "text/html", new[n])
            out = self.dump("https://a.org/w")
            self.assertNotIn("<", out.replace("<<", "").split("Links:")[0] if n in ("index.html", "manual.html", "play-start.html") else "", n)
            self.assertGreater(len(out), 150, n)
        self.assertIn("* mkdir a, touch a: make a folder, an empty file", out if False else self.dump_of(new["m4.html"]))

    def dump_of(self, text):
        PAGES["https://a.org/w"] = ("200", "text/html", text)
        return self.dump("https://a.org/w")

    def test_attributes_however_they_are_written(self):
        text = """<a href="/1">a</a> <a class='x href="/no"' href="/2">b</a> <a title="see href=" href=/3>c</a> <A HREF = '/4'>d</A> <a data-href="/no" href="/5&amp;x">e</a> <a href="/6\u00fc">f</a><br/>g</ p >"""
        self.assertEqual([x.split(" ", 1)[1] for x in self.dump_of(text).split("Links:\n")[1].split("\n")[:-1]],
                         ["https://a.org/" + x for x in ("1", "2", "3", "4", "5&x", "6\u00fc")])

    def test_rows_are_packed_and_come_back(self):
        ns = {}
        with open("repo/src/lynx/root/usr/lib/lynx/html", encoding="utf-8") as f:
            exec(f.read(), ns)
        for row in ([], [("a b", "w", None)], [("* ", "d", None), ("gr\u00fcn", "b", 0), (" ", "w", None), ("x", "b", 4000)]):
            self.assertEqual(ns["unpack"](ns["pack"](row)), row)
        self.assertIn("x y z", self.dump_of("<p>x&#1;y\x01z</p>"))

    def test_stops_while_there_is_memory_left(self):
        # (it read a whole long article once, and then had no room to write it)
        import gc
        PAGES["https://a.org/w"] = ("200", "text/html", "<p>row</p>" * 2000)
        free = [400000]

        def mem_free():
            free[0] -= 60000
            return free[0]
        with mock.patch.object(gc, "mem_free", mem_free, create=True):
            out = self.dump("https://a.org/w")
        self.assertTrue(out.startswith("row\n\nrow\n"))
        self.assertTrue(out.rstrip().endswith("(the page goes on)"), out[-60:])
        self.assertLess(out.count("row"), 2000)
        self.assertGreater(out.count("row"), 400)

    def test_accents(self):
        self.assertEqual(self.dump_of("<p>Aragon\u00e9s \u0160koda \u65e5 \u00fcber"), "Aragones Skoda ? \u00fcber\n")

    def test_the_first_screen_comes_early(self):
        PAGES["https://a.org/long"] = ("200", "text/html", "<title>Long</title>" + "<p>word</p>" * 400)
        self.walk("lynx a.org/long", CLEAR)
        self.assertTrue(self.early[0].startswith("Long\nword\n"))
        self.assertIn("1/799", self.pages[-1])

    def test_plain_text_and_trouble(self):
        self.assertEqual(self.dump("'https://a.org/x/y?q=1&r=2'"), "plain <b>\n\nit is\n")
        self.assertIn("lynx: denied: nowhere is not a public", self.dump("http://192.168.1.1/"))
        self.assertIn("no text: image/png", self.dump("https://a.org/pic"))

    def walk(self, line, *a, setup=()):
        sh, t, ti = shell(keys(*a), True)
        install(sh, "lynx")
        for s in setup:
            sh.execute(s)
        self.pages, self.early = [], []
        real = t.paint

        def paint(rows):
            s = "\n".join("".join(x[0] for x in r).rstrip() for r in rows)
            if s[:1] != "[":            # (not the star that turns)
                (self.early if "loading..." in s else self.pages).append(s)
            self.marked = "".join(x[0] for r in rows[1:] for x in r if x[1] == "y")
            return real(rows)
        t.paint = paint
        t.lines = ["before"]
        sh.execute(line)
        sh.flush_out()
        self.assertEqual((ti.keys, t.lines, t.mod), ([], ["before"], ""))
        return sh

    def test_links_and_back(self):
        self.walk("lynx a.org/", RIGHT, DOWN, DOWN, LEFT, DOWN, ENTER, LEFT, CLEAR)
        self.assertEqual(self.asked, ["https://a.org/", "https://a.org/two.html", "https://a.org/", "https://a.org/x/y?q=1&r=2", "https://a.org/"])
        self.assertTrue(self.pages[0].startswith("First & best\nHello World\n"), self.pages[0])
        self.assertIn("Two\nrow 0 l0", self.pages[1])
        self.assertIn("https://b.org/1", self.pages[2].split("\n")[-1])

    def test_scrolls_when_there_is_no_link_left(self):
        self.walk("lynx a.org/two.html", *[DOWN] * 12, CLEAR)
        self.assertNotIn("row 0", self.pages[-1])
        self.assertRegex(self.marked, r"l\d")

    def test_a_search(self):
        self.walk("lynx a.org/", *[DOWN] * 6, ENTER, *T("tea & milk"), ENTER, CLEAR)
        self.assertEqual(self.asked[-1], "https://a.org/find?l=en&q=tea+%26+milk")
        self.assertIn("found", self.pages[-1])

    def test_an_address_and_remembering(self):
        sh = self.walk("lynx", "g", *T("a.org/"), ENTER, "a", "h", CLEAR)
        self.assertEqual(sh.vfs.read("/home/evo/.lynx"), "https://a.org/ First & best\n")
        self.assertIn("Welcome to Arch84", self.pages[0])
        self.assertIn("remembered", "".join(self.pages))
        self.walk("lynx", "g", *T("tea milk"), ENTER, CLEAR)
        self.assertEqual(self.asked[-1], "https://lite.duckduckgo.com/lite/?q=tea+milk")
        self.assertIn("denied: nowhere is not a public", self.pages[-1])      # (and it goes on from where it was)
        self.assertIn("Wikipedia", self.pages[-1])

    def test_addresses(self):
        sh, t = mk()
        install(sh, "lynx")
        text = sh.vfs.read("/usr/bin/lynx")
        ns = {}
        exec(text[text.index("def join("):text.index("def place(")], ns)
        for base, u, want in (("https://a.org", "x", "https://a.org/x"), ("https://a.org/b/c.html?q", "d", "https://a.org/b/d"), ("https://a.org/b/c", "../d/./e", "https://a.org/d/e"),
                              ("https://a.org/b/c", "//b.org/x", "https://b.org/x"), ("http://a.org/b/c", "?n=2", "http://a.org/b/c?n=2"), ("https://a.org/b/c", "/", "https://a.org/"),
                              ("https://a.org/b/", "..", "https://a.org/"), ("https://a.org/b", "mailto:x", "mailto:x"), ("https://a.org/b", "a/x:y", "https://a.org/a/x:y"),
                              ("https://a.org/b", "c#d", "https://a.org/c")):
            self.assertEqual(ns["join"](base, u), want)


if __name__ == "__main__":
    unittest.main()
