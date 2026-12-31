#!/usr/bin/env python3
"""Build the Arch84 package repository from repo/src.

    repo/src/<name>/PKGINFO         version = 1.0 / desc = ... / depends = a b   (name = the folder)
    repo/src/<name>/root/...        the files, laid out as they appear on the calculator (usr/bin/...)

    python3 tools/mkrepo.py                    build repo/src -> repo/pkgs (the .ar84 files + index)
    python3 tools/mkrepo.py --publish          also copy repo/pkgs to <site>/arch84/pkgs, commit and push
                                               (site = a clone of doopydoop364.github.io, see --site)

The packages are built with the calculator's own makepkg code (A84PK.build) so they are exactly
what `pacman -U` expects; the index (ARCH84-REPO 1, one line per package: name, version, file,
size in characters, checksum, depends, escaped description, tab separated) is what `pacman -Sy`
downloads and `pacman -S` checks every download against.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from A84FS import VFS, dpieces, dlen
from A84PM import REPO, Sum, esc
import A84PK


def read_info(path):
    info = {"version": "", "desc": "", "depends": ""}
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.strip() == "" or line.startswith("#"):
            continue
        k, _, v = line.partition("=")
        info[k.strip()] = v.strip()
    return info


WIDE = 160      # characters on a line: files are read line by line on the calculator


def smaller(text):
    # A Python program as it goes into a package: no comments, one space per level, short names for what is local to a
    # function. An installed program sits in lists, which take 900 bytes of the calculator's RAM for 485 of text.
    first, _, rest = text.partition("\n")
    if first[:2] != "#!" or "python" not in first:
        return text
    import ast
    import bundle
    small = bundle.tight(bundle.compact(bundle.shorten(ast.unparse(bundle.strip(ast.parse(rest)))), WIDE))
    # A84A1.parts compiles a program in parts, which end at an empty line: without any, calc no longer fitted (2026-12-23)
    out, n = [first], 0
    starts = {x.lineno for x in ast.parse(small).body}
    for i, ln in enumerate(small.split("\n"), 1):
        if n > 300 and i in starts:
            out.append("")
            n = 0
        out.append(ln)
        n += len(ln)
    return "\n".join(out) + "\n"


def load_tree(vfs, disk, dest):
    vfs.mkdir(dest) if not vfs.isdir(dest) else None
    for name in sorted(os.listdir(disk)):
        p = os.path.join(disk, name)
        q = dest.rstrip("/") + "/" + name
        if os.path.isdir(p):
            if not vfs.isdir(q):
                vfs.mkdir(q)
            load_tree(vfs, p, q)
        else:
            vfs.write(q, smaller(open(p, encoding="utf-8").read()))


def build_package(src_dir, name):
    info = read_info(os.path.join(src_dir, "PKGINFO"))
    if not info["version"]:
        raise SystemExit(name + ": PKGINFO needs a version")
    vfs = VFS()
    vfs.reset_default()
    for d in ("/tmp/pk", "/tmp/pk/usr"):
        if not vfs.isdir(d):
            vfs.mkdir(d)
    load_tree(vfs, os.path.join(src_dir, "root"), "/tmp/pk")
    out, nfiles, nbytes = A84PK.build(vfs, "/tmp/pk", name, info["version"], info["desc"], info["depends"].split(),
                                       [k + " " + info[k] for k in ("groups", "needs") if info.get(k)])
    data = vfs._file(out).data
    text = "".join(dpieces(data))
    return info, text


def build_all(src, out):
    os.makedirs(out, exist_ok=True)
    rows = []
    rows2 = []
    for name in sorted(os.listdir(src)):
        d = os.path.join(src, name)
        if not os.path.isfile(os.path.join(d, "PKGINFO")):
            continue
        info, text = build_package(d, name)
        file = "%s-%s.ar84" % (name, info["version"])
        with open(os.path.join(out, file), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        s = Sum()
        s.add(text)
        rows.append("\t".join([name, info["version"], file, str(len(text)), s.hex(),
                               info["depends"], esc(info["desc"])]))
        b = os.path.join(d, "root/usr/bin")
        cmds = " ".join(sorted(os.listdir(b))) if os.path.isdir(b) else ""
        rows2.append("\t".join(rows[-1].split("\t")[:6] + [info.get("groups", ""), info.get("needs", ""), cmds, esc(info["desc"]),
                                hashlib.sha256(text.encode()).hexdigest()]))       # (the sum before it is only against accidents)
        print("built %-28s %6d chars  %s" % (file, len(text), s.hex()))
    with open(os.path.join(out, "index"), "w", encoding="utf-8", newline="") as f:
        f.write("ARCH84-REPO 1\n" + "".join(r + "\n" for r in rows))
    with open(os.path.join(out, "index2"), "w", encoding="utf-8", newline="") as f:
        f.write("ARCH84-REPO 2\n" + "".join(r + "\n" for r in rows2))
    here = [r.split("\t")[2] for r in rows2]
    for f in os.listdir(out):
        if f.endswith(".ar84") and f not in here:
            os.remove(os.path.join(out, f))         # the version before: it would be shipped with the system as well
    print("index: %d packages" % len(rows))
    return rows


def git(site, *args):
    return subprocess.run(["git", "-C", site] + list(args), check=True, capture_output=True, text=True).stdout


OUT = os.path.join(ROOT, "repo", "pkgs")


def system_rows(sysdir, release=None, testing=False):
    # the lines of index 2 about Arch84 itself, one for each channel: <site>/arch84/sys/rows. release:
    # (a84update.Release, its line, its files): added there, the 5 newest of each channel stay
    os.makedirs(sysdir, exist_ok=True)
    # testing: those in the index of the channel testing, which has a folder and a key of its own
    path = os.path.join(sysdir, "rows-testing" if testing else "rows")
    other = os.path.join(sysdir, "rows" if testing else "rows-testing")
    rows, others = [Path(p).read_text(encoding="utf-8").splitlines() if os.path.isfile(p) else [] for p in (path, other)]
    rows = [r for r in rows if r.split("\t")[4].endswith("testing") == testing]
    if release is not None:
        rel, line, files = release
        rows = [r for r in rows if r.split("\t")[4] != rel.channel] + [line]
        for f in files:
            if os.path.isdir(f):            # Arch84 in flash (tools/a84nrelease.py): the 3 newest stay
                shutil.copytree(f, os.path.join(sysdir, os.path.basename(f)), dirs_exist_ok=True)
                keep = {r.split("\t")[2] for r in rows + others}
                dirs = sorted(d for d in os.listdir(sysdir) if os.path.isfile(os.path.join(sysdir, d, "parts")))
                for d in dirs[:-3]:
                    if d not in keep:
                        shutil.rmtree(os.path.join(sysdir, d))
            else:
                shutil.copy(f, sysdir)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("".join(r + "\n" for r in sorted(rows)))
        import a84update
        used = {r.split("\t")[2] for r in rows + others}
        have = sorted(f[7:-4] for f in os.listdir(sysdir) if f.startswith("arch84-") and f.endswith(".zip"))
        for b in have[:-2 * a84update.KEEP]:
            if b not in used:
                for ext in ("", ".sig"):
                    os.remove(os.path.join(sysdir, a84update.zip_name(b) + ext))
    return sorted(rows)


def folder(out, site, subdir, sysdir, release, testing):
    # one folder of packages with its signed index
    import a84release
    dest = os.path.join(site, subdir)
    os.makedirs(dest, exist_ok=True)
    for f in os.listdir(dest):                      # replace the whole folder: removed packages go too
        if f.endswith((".ar84", ".evapp")) or f in ("index", "index2", "index2.sig"):
            os.remove(os.path.join(dest, f))
    for f in os.listdir(out):
        with open(os.path.join(out, f), "rb") as a, open(os.path.join(dest, f), "wb") as b:
            b.write(a.read())
    with open(os.path.join(dest, "index2"), "a", encoding="utf-8", newline="") as f:
        f.write("".join(r + "\n" for r in system_rows(sysdir, release, testing)))
    with open(os.path.join(dest, "index2"), "rb") as f:
        sig = a84release.sign(f.read(), a84release.KEY)
    with open(os.path.join(dest, "index2.sig"), "wb") as f:
        f.write(sig)
    git(site, "add", subdir, sysdir)


def publish(out, site, subdir="arch84/pkgs", message="Arch84 package repository: update packages", release=None):
    import a84release
    if not os.path.isfile(a84release.KEY):
        raise SystemExit("the package index is signed: no key at " + a84release.KEY)
    if not os.path.isdir(os.path.join(site, ".git")):
        os.makedirs(os.path.dirname(site), exist_ok=True)
        subprocess.run(["git", "clone", "https://github.com/doopydoop364/doopydoop364.github.io", site], check=True)
    git(site, "pull", "--rebase", "--autostash")
    testing = release is not None and release[0].channel.endswith("testing")
    sysdir = os.path.join(site, os.path.dirname(subdir), "sys")
    if testing:
        folder(out, site, subdir + "-testing", sysdir, release, True)
    else:
        folder(out, site, subdir, sysdir, release, False)
        if os.path.isdir(os.path.join(site, subdir + "-testing")):      # the same packages for the channel testing (only its Arch84 is another)
            folder(out, site, subdir + "-testing", sysdir, None, True)
    if not git(site, "status", "--porcelain", "--untracked-files=no").strip():
        print("the site already has these packages")
        return
    git(site, "commit", "-m", message)
    print(git(site, "push", "origin", "HEAD:main") or "pushed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--src", default=os.path.join(ROOT, "repo", "src"))
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--site", default=os.path.expanduser("~/.cache/arch84/site"))
    ap.add_argument("--message", default="Arch84 package repository: update packages")
    a = ap.parse_args()
    build_all(a.src, a.out)
    if a.publish:
        publish(a.out, a.site, message=a.message)
