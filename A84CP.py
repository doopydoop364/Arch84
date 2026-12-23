# A84CP: tab completion for the shell (Arch84 module, split from A84SH to keep
# each module's compile-time memory peak low). Mixed into Shell.

from A84FS import VFSError
from A84CD import all_commands


ARGKIND = {
    "cd": "d", "rmdir": "d", "ls": "p", "cat": "p", "rm": "p", "cp": "p",
    "mv": "p", "head": "p", "tail": "p", "touch": "p", "mkdir": "p",
    "tee": "p", "edit": "p", "cut": "p", "sed": "p", "rev": "p", "nl": "p", "archive": "p", "pacman": "p", "makepkg": "p", "uniq": "p", "grep": "p", "sort": "p", "wc": "p",
    "which": "c", "help": "c", "export": "v", "unalias": "a", "uname": "o",
}


class Completer:
    def complete(self, text):
        start = 0
        q = ""
        words = []
        i = 0
        wstart = -1
        while i < len(text):
            c = text[i]
            if q != "":
                if c == q:
                    q = ""
            elif c == "'" or c == '"':
                q = c
                if wstart < 0:
                    wstart = i
            elif c == "\\":
                if wstart < 0:
                    wstart = i
                i += 1
            elif c == "|":
                # a new command starts after a pipe
                words = []
                wstart = -1
            elif c == " " or c == "\t":
                if wstart >= 0:
                    words.append(text[wstart:i])
                    wstart = -1
            elif wstart < 0:
                wstart = i
            i += 1
        if wstart < 0:
            start = len(text)
            word = ""
        else:
            start = wstart
            word = text[wstart:]
        quote = ""
        if word[:1] == "'" or word[:1] == '"':
            quote = word[:1]
            word = word[1:]     # start stays on the quote: candidates carry it
        word = word.replace("\\ ", " ")
        prev = ""
        if words:
            prev = words[-1]
        cands = []
        if len(words) == 0 and prev == "":
            cands = Completer.match_names(self, Completer.command_names(self), word)
        elif word[:1] == "$":
            cands = ["$" + n for n in Completer.match_names(self, list(self.k.env.keys()), word[1:])]
        else:
            kind = ARGKIND.get(words[0], "")
            if prev == ">" or prev == ">>" or prev == "<":
                kind = "p"
            if kind == "d" or kind == "p":
                cands = Completer.path_cands(self, word, kind == "d")
            elif kind == "c":
                cands = Completer.match_names(self, Completer.command_names(self), word)
            elif kind == "v":
                cands = Completer.match_names(self, list(self.k.env.keys()), word)
            elif kind == "a":
                cands = Completer.match_names(self, list(self.k.aliases.keys()), word)
            elif kind == "o":
                cands = Completer.match_names(self, ["-a", "-n", "-r", "-s"], word)
        out = []
        for c in cands:
            if quote == "":
                c = c.replace(" ", "\\ ")
            out.append(quote + c)
        return start, out

    def command_names(self):
        names = all_commands()
        for a in self.k.aliases:
            if a not in names:
                names.append(a)
        return names

    def match_names(self, names, prefix):
        out = [n for n in names if n.startswith(prefix)]
        out.sort()
        return out

    def path_cands(self, word, dirs_only):
        if word == "~":
            return ["~/"]
        i = word.rfind("/")
        dirpart = word[:i + 1]
        base = word[i + 1:]
        if dirpart == "":
            d = self.cwd
        else:
            d = self.resolve(dirpart)
        try:
            names = self.vfs.listdir(d)
        except VFSError:
            return []
        out = []
        for n in names:
            if not n.startswith(base):
                continue
            if n.startswith(".") and not base.startswith("."):
                continue
            isd = self.vfs.isdir(d.rstrip("/") + "/" + n)
            if dirs_only and not isd:
                continue
            if isd:
                out.append(dirpart + n + "/")
            else:
                out.append(dirpart + n)
        return out


def tab(self):
    # Tab in the line editor (self: A84LE.LineEditor)
    if self.cyc is not None:
        start, end, cands, idx = self.cyc
        idx = (idx + 1) % len(cands)
        replace(self, start, end, cands, idx)
        return
    start, cands = self.completer(self.buf[:self.pos])
    if len(cands) == 0:
        self.hint = "no matches"
        return
    word = self.buf[start:self.pos]
    if len(cands) == 1:
        self.buf = self.buf[:start] + cands[0] + self.buf[self.pos:]
        self.pos = start + len(cands[0])
        return
    cp = cands[0]
    for c in cands:
        j = 0
        while j < len(cp) and j < len(c) and cp[j] == c[j]:
            j += 1
        cp = cp[:j]
    if len(cp) > len(word):
        self.buf = self.buf[:start] + cp + self.buf[self.pos:]
        self.pos = start + len(cp)
        self.hint = cand_hint(cands, -1)
    else:
        self.cyc = [start, self.pos, cands, -1]
        replace(self, start, self.pos, cands, 0)


def replace(self, start, end, cands, idx):
    c = cands[idx]
    self.buf = self.buf[:start] + c + self.buf[end:]
    self.pos = start + len(c)
    self.cyc = [start, self.pos, cands, idx]
    self.hint = cand_hint(cands, idx)


def cand_hint(cands, idx):
    # current candidate first (in brackets) so it never scrolls off
    out = []
    n = len(cands)
    start = idx
    if start < 0:
        start = 0
    for k in range(n):
        i = (start + k) % n
        c = cands[i]
        c = c[c.rfind("/", 0, len(c) - 1) + 1:][:26]
        if i == idx:
            c = "[" + c + "]"
        out.append(c)
    return " ".join(out)
