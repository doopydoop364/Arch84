# A84CP: tab completion for the shell (Arch84 module, split from A84SH to keep
# each module's compile-time memory peak low). Mixed into Shell.

from A84FS import VFSError
from A84CD import all_commands


# what the words after a command are: d directories, c commands, v variables, a aliases, o options, k packages,
# s services; files for every other one
KINDS = (" cd rmdir pushd ", " which whereis help man type command ", " export unset printenv ", " alias unalias ", " uname ", " pacman ", " systemctl ")
# after these comes a command again
BEFORE = " sudo time timeout xargs watch if then elif else while until do ! env nohup command "


class Completer:
    def complete(self, text):
        q = ""
        words = []              # the words of this command, without where its input and output go
        i = 0
        wstart = -1
        redir = False           # the next word is a file: after < or >
        while i < len(text):
            c = text[i]
            if q != "":
                if c == q:
                    q = ""
            elif c in "'\"\\":
                if wstart < 0:
                    wstart = i
                if c == "\\":
                    i += 1
                else:
                    q = c
            elif c in "|;&(`" and not (c == "&" and text[i - 1:i] in ("<", ">")):
                # a new command starts here
                words = []
                wstart = -1
                redir = False
            elif c in " \t<>":
                if wstart >= 0:
                    if not redir and not (c in "<>" and text[wstart:i].isdigit()):      # (2> is no word)
                        words.append(text[wstart:i])
                    redir = False
                    wstart = -1
                if c in "<>":
                    redir = True
            elif wstart < 0:
                wstart = i
            i += 1
        start = len(text) if wstart < 0 else wstart
        word = text[start:]
        quote = ""
        if word[:1] == "'" or word[:1] == '"':
            quote = word[:1]
            word = word[1:]     # start stays on the quote: candidates carry it
        word = word.replace("\\ ", " ")
        while words and (" " + words[0] + " " in BEFORE and (words[0] != "command" or len(words) > 1) or words[0].find("=") > 0):
            words.pop(0)
            while words and (words[0][:1] == "-" or words[0][:1].isdigit()):
                words.pop(0)    # options of sudo, xargs ..., the time of timeout
        if redir:
            cands = Completer.path_cands(self, word, False)
        elif word[:1] == "$":
            a, b = ("${", "}") if word[1:2] == "{" else ("$", "")
            cands = [a + n + b for n in Completer.match_names(self, list(self.k.env.keys()), word[len(a):])]
        elif not words:
            if "/" in word or word == "~":
                cands = Completer.path_cands(self, word, False)
            else:
                cands = Completer.match_names(self, Completer.command_names(self), word)
        else:
            cands = Completer.arguments(self, words, word)
        out = []
        for c in cands:
            if quote == "":
                c = c.replace(" ", "\\ ")
            out.append(quote + c)
        return start, out

    def arguments(self, words, word):
        kind = 0
        while kind < 7 and " " + words[0] + " " not in KINDS[kind]:
            kind += 1
        if kind == 1:
            names = Completer.command_names(self)
        elif kind == 2:
            names = list(self.k.env.keys())
        elif kind == 3:
            names = list(self.k.aliases.keys())
        elif kind == 4:
            names = ["-a", "-n", "-r", "-s"]
        elif kind == 5 and len(words) > 1 and words[1][:2] in ("-S", "-R", "-Q"):
            names = Completer.packages(self, words[1][:2] == "-S")
        elif kind == 6:
            names = "status start stop restart enable disable list-units cat".split(" ")
            if len(words) > 1:
                names = [n[:-8] for d in ("/etc/systemd/system", "/usr/lib/systemd/system") if self.vfs.isdir(d)
                         for n in self.vfs.listdir(d) if n[-8:] == ".service"] + ["atd", "autosave", "battery", "pacman-update", "timesyncd"]
        else:
            return Completer.path_cands(self, word, kind == 0)
        return Completer.match_names(self, names, word)

    def packages(self, new):
        # installed ones, or (new) those of the mirror's index: one "name<Tab>version<Tab>..." per line
        if not new:
            d = "/var/lib/pacman/local"
            return self.vfs.listdir(d) if self.vfs.isdir(d) else []
        f = "/var/lib/pacman/sync/remote.db"
        if not self.vfs.isfile(f):          # (none downloaded: those that came with the system)
            from A84PM import SHIPPED
            return [ln[:ln.find(" ")].rsplit("-", 1)[0] for ln in SHIPPED.split("\n") if "-" in ln]
        return [n[:n.find("\t")] for n in self.vfs.lines(f) if "\t" in n] if self.vfs.isfile(f) else []

    def command_names(self):
        names = all_commands() + list(self.k.aliases)
        for d in self.k.env.get("PATH", "").split(":"):
            if self.vfs.isdir(d):
                names += self.vfs.listdir(d)
        return names

    def match_names(self, names, prefix):
        out = [n for n in set(names) if n.startswith(prefix)]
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
