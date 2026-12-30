#!/usr/bin/env python3
"""Pages made for lynx on the calculator: a start page, the manual by chapters, the packages, a small adventure. Plain HTML, small, 31 characters wide is enough.

  python3 tools/mklynx.py [FOLDER]        writes progress/lynx (GitHub Pages: https://doopydoop364.github.io/Arch84/lynx/)
  python3 tools/mklynx.py --check         are the pages as the manual and the packages are now?"""
import html
import os
import re
import sys
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "progress", "lynx")

NEWS = """The web in text: that is where you are. Package lynx.
git with clone, pull and push, and a login by QR code. Package git.
Old commands and files are suggested while you type. DOWN takes one.
fzf finds things by a few letters, htop shows memory and jobs.
Files can be encrypted: sudo cryptsetup encrypt.""".split("\n")

SITES = (("https://en.wikipedia.org/wiki/Main_Page", "Wikipedia", "every subject for school"), ("https://news.ycombinator.com/", "Hacker News", "what programmers talk about"),
         ("https://text.npr.org/", "NPR", "news, only text"), ("https://lite.cnn.com/", "CNN lite", "news, only text"), ("https://wiki.archlinux.org/", "ArchWiki", "all about Linux"),
         ("https://www.gutenberg.org/ebooks/search/?sort_order=downloads", "Project Gutenberg", "free books: take Plain Text"), ("https://wttr.in/?0T", "Weather", "wttr.in"),
         ("https://xkcd.com/archive/", "xkcd", "comics; here only their titles"), ("https://doopydoop364.github.io/Arch84/", "Arch84", "how the project is getting on"))

# room: (title, text, [(what to do, where to)])
STORY = {
    "start": ("The locked calculator", "You wake up. It is dark, and it smells of warm plastic. Above you a cursor blinks. You are inside the calculator.\nA path leads left to a humming hall. On the right a door says /home.",
              [("Go to the humming hall", "hall"), ("Open the door", "home"), ("Call for help", "help")]),
    "help": ("Help", "\"man: what manual page do you want?\" booms a voice. Nobody comes.", [("Back", "start")]),
    "home": ("/home", "A tidy room. On the desk lies a note: .plan. Dust on a chair called evo.", [("Read the note", "note"), ("Look under the chair", "chair"), ("Back to the path", "start")]),
    "note": ("The note", "\"If the lights go out, ask the penguin. It only talks to those who say the magic word. The word is what you type before a command when you need to be root.\"", [("Put it back", "home")]),
    "chair": ("Under the chair", "A battery! It says: about 20%. You put it in your pocket.", [("Back to /home", "home2")]),
    "home2": ("/home", "The room is as before, but your pocket is heavier.", [("Read the note", "note2"), ("To the humming hall", "hall2")]),
    "note2": ("The note", "\"... ask the penguin. The magic word is what you type before a command when you need to be root.\"", [("To the humming hall", "hall2")]),
    "hall": ("The humming hall", "Numbers fly past, all of them warm. In the middle sits a penguin with its eyes closed. A big lamp flickers and goes out. Now it is quite dark.",
             [("Say please", "eaten"), ("Say sudo", "nolight"), ("Feel your way back", "start")]),
    "hall2": ("The humming hall", "Numbers fly past. A penguin sits there with its eyes closed. The big lamp goes out. In its foot is a gap, as large as a battery.",
              [("Put the battery in", "light"), ("Say sudo in the dark", "nolight"), ("Say please", "eaten")]),
    "eaten": ("Permission denied", "The penguin opens one eye. \"Permission denied\", it says, and goes on sleeping. That was polite, but not the word.", [("Try again", "start")]),
    "nolight": ("In the dark", "\"Yes?\" says the penguin. \"I would show you the way out, but I cannot see it either.\" If only there were some light.", [("Go and look for something", "home"), ("Back to the start", "start")]),
    "light": ("Light!", "The lamp hums and shines. The walls are full of signs: x, sin, STO>. The penguin blinks at you and waits for a word.", [("Say please", "eaten2"), ("Say sudo", "door"), ("Say make me a sandwich", "sandwich")]),
    "eaten2": ("Permission denied", "\"Permission denied\", says the penguin, but it smiles.", [("Think of the note", "light")]),
    "sandwich": ("What?", "\"Make it yourself\", says the penguin.", [("Say it with sudo", "sandwich2"), ("Try something else", "light")]),
    "sandwich2": ("Okay", "\"Okay\", says the penguin and gives you a sandwich. With xkcd 149 on the wrapping.", [("Eat it, then say sudo", "door")]),
    "door": ("The way out", "The penguin gets up and pushes a wall. Behind it is a long corridor with two doors: exit and poweroff.", [("Take exit", "end"), ("Take poweroff", "off")]),
    "off": ("Good night", "Everything turns black. After a while you hear a click: ON. Somebody has pressed it.", [("You wake up", "start")]),
    "end": ("Outside", "Fresh air! You stand on a desk, as tall as a key. Behind you, on a small screen, blinks a line:\n[evo@arch84 ~]$ \nYou did it. The penguin waves.", [("Play again", "start")]),
}


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]*)`", r"<b>\1</b>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?:[^)]+)\)", r'<a href="\2">\1</a>', s)
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)


def page(title, body, back=True):
    return ("<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>%s</title><body><h1>%s</h1>\n%s%s</body></html>\n" % (
        html.escape(title), html.escape(title), body, "\n<p><a href=index.html>Start page</a>" if back else ""))


def text(md):
    """the little Markdown of the manual -> HTML; a table becomes a list, as a small screen has no room for columns"""
    out, para, code, items = [], [], None, False

    def end():
        nonlocal items
        if para:
            out.append("<p>" + inline(" ".join(para)))
            para.clear()
        if items:
            out.append("</ul>")
            items = False
    for ln in md.split("\n"):
        if code is not None:
            if ln.startswith("```"):
                out.append("<pre>" + html.escape("\n".join(code), quote=False) + "</pre>")
                code = None
            else:
                code.append(ln)
        elif ln.startswith("```"):
            end()
            code = []
        elif ln.startswith("    ") and not para and not items:
            if out and out[-1].endswith("</pre>") and out[-1].startswith("<pre>"):
                out[-1] = out[-1][:-6] + "\n" + html.escape(ln[4:], quote=False) + "</pre>"
            else:
                out.append("<pre>" + html.escape(ln[4:], quote=False) + "</pre>")
        elif not ln.strip():
            end()
        elif ln.startswith("#"):
            end()
            out.append("<h2>" + inline(ln.lstrip("# ")) + "</h2>")
        elif ln.startswith("|"):
            cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", ln.strip().strip("|"))]
            if not any(cells) or all(re.fullmatch(r":?-+:?", c) for c in cells):
                if out and out[-1].startswith("<li>") and any(cells):
                    out.pop()               # (the names of the columns)
                continue
            if not items:
                end()
                out.append("<ul>")
                items = True
            out.append("<li>" + ": ".join(inline(c) for c in cells if c))
        elif re.match(r"\s*([-*]|\d+\.) ", ln):
            if not items:
                end()
                out.append("<ul>")
                items = True
            out.append("<li>" + inline(re.sub(r"^\s*([-*]|\d+\.) ", "", ln)))
        elif items:
            out[-1] += " " + inline(ln.strip())
        else:
            para.append(ln.strip())
    end()
    return "\n".join(out)


def pages():
    out = {}
    with open(os.path.join(ROOT, "docs", "MANUAL.md"), encoding="utf-8") as f:
        parts = re.split(r"(?m)^## ", f.read())
    parts = [p for p in parts[1:] if re.match(r"\d+\. ", p)]
    names = [p.split("\n", 1)[0] for p in parts]
    for i, p in enumerate(parts):
        body = text(p.split("\n", 1)[1])
        out["m%d.html" % (i + 1)] = page(names[i], body + ("\n<p><a href=m%d.html>Next: %s</a>" % (i + 2, html.escape(names[i + 1])) if i + 1 < len(parts) else "") + "\n<p><a href=manual.html>All chapters</a>")
    out["manual.html"] = page("The manual", "<ul>" + "".join("<li><a href=m%d.html>%s</a>" % (i + 1, html.escape(n)) for i, n in enumerate(names)) + "</ul>")
    rows = []
    with open(os.path.join(ROOT, "repo", "pkgs", "index2"), encoding="utf-8") as f:
        for ln in f.read().split("\n")[1:]:
            r = ln.split("\t")
            if len(r) > 9:
                rows.append("<li><b>%s</b> %s" % (html.escape(r[0]), html.escape(re.sub("^" + re.escape(r[0]) + ": ", "", r[9].replace("\\n", " ")))))
    out["packages.html"] = page("Packages", "<p>sudo pacman -S NAME installs one. %d there are:<ul>%s</ul>" % (len(rows), "\n".join(rows)))
    out["news.html"] = page("What is new", "<ul>" + "".join("<li>" + html.escape(n) for n in NEWS) + "</ul>")
    out["sites.html"] = page("Good places for text", "<ul>" + "".join("<li><a href='%s'>%s</a> %s" % tuple(html.escape(x) for x in s) for s in SITES) + "</ul>")
    for k, (title, words, ways) in STORY.items():
        out["play-%s.html" % k] = page(title, "<p>" + "<p>".join(html.escape(w, quote=False) for w in words.split("\n")) + "<ul>" + "".join("<li><a href=play-%s.html>%s</a>" % (to, html.escape(w)) for w, to in ways) + "</ul>")
    out["index.html"] = page("Welcome to Arch84", """<p>These pages are made for the small screen. Up and down: a link. Right: open it. Left: back.
<form action="https://lite.duckduckgo.com/lite/"><input name=q placeholder="Search the web"></form>
<ul><li><a href=play-start.html>A small adventure</a> play it by links
<li><a href=manual.html>The manual</a> all of Arch84
<li><a href=news.html>What is new</a>
<li><a href=packages.html>Packages</a> %d to install
<li><a href=sites.html>Good places for text</a> news, books, weather
</ul><form action="https://en.wikipedia.org/w/index.php"><input name=search placeholder="Ask Wikipedia"></form>""" % len(rows), False)
    return out


def main():
    new = pages()
    where = OUT if len(sys.argv) < 2 or sys.argv[1] == "--check" else sys.argv[1]
    if "--check" in sys.argv:
        old = {n: Path(OUT, n).read_text(encoding="utf-8") for n in sorted(os.listdir(OUT))} if os.path.isdir(OUT) else {}
        if old != new:
            sys.exit("progress/lynx is not as the manual and the packages are now: python3 tools/mklynx.py")
        return
    os.makedirs(where, exist_ok=True)
    for n in os.listdir(where):
        if n.endswith(".html") and n not in new:
            os.remove(os.path.join(where, n))
    for n, t in new.items():
        with open(os.path.join(where, n), "w", encoding="utf-8") as f:
            f.write(t)
    print("%d pages, %d KB, the largest %s" % (len(new), sum(map(len, new.values())) // 1024, max(new, key=lambda n: len(new[n]))))


if __name__ == "__main__":
    main()
