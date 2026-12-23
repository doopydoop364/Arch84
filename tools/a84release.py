#!/usr/bin/env python3
"""Make a signed release of Arch84 (docs/UPDATES.md) from this tree.

  python3 tools/a84release.py --channel testing             -> repo/sys/arch84-BUILD.zip, .zip.sig and rows
  python3 tools/a84release.py --channel testing --publish   also copies it to the web site, with the package index

Only from a clean commit: the build id is its time and hash. The key is ~/.config/arch84/signing_key."""
import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT]
import a84update
import bundle
import deploy

KEY = os.path.expanduser("~/.config/arch84/signing_key")
OUT = os.path.join(ROOT, "repo", "sys")


def sign(data, key=KEY):
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/f", "wb") as f:
            f.write(data)
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", a84update.NAMESPACE, d + "/f"], check=True,
                       capture_output=True)
        with open(d + "/f.sig", "rb") as f:
            return f.read()


def parts_of(programs):
    """{part: what it needs, its modules, its programs}: what `pacman -S`, `-R` can add and leave out (A84YS)"""
    from A84YS import rows
    names = [n for n, t in programs]
    out = {}
    for part, needs, mods, desc in rows():
        if mods:
            mine = {"A84" + m for m in mods}
            more = [p for group, progs in bundle.GROUPS for p in progs if set(group) <= mine]
            out[part] = {"needs": needs, "modules": mods, "programs": [n for n in names if n in mine or n in more]}
    return out


STARTER = ("A84B1", "A84B2", "A84B5", "A84IN", "A84NM", "A84NS", "A84NT", "A84PU")


def starter_of(programs):
    """what one sends to a calculator without Arch84: enough to start, save and run archinstall. -> its programs, and what the
    launcher says is missing: the modules and merged programs of the core that are in none of them"""
    if not set(STARTER) <= {n for n, t in programs}:
        return None
    inside = {m for mods, progs in bundle.GROUPS for p in progs if p in STARTER for m in mods} | {m for n, l, mods in bundle.BUNDLES for m in mods}
    away = {x for d in parts_of(programs).values() for x in d["programs"]} | {"A84" + m for d in parts_of(programs).values() for m in d["modules"]}
    return {"programs": list(STARTER), "modules": sorted(n[3:] for n, t in programs[:-1] if n not in inside | away | set(STARTER))}


def make(build, channel, programs=None, bak=None, version=None, parts=None):
    """-> the zip's bytes; the same tree always gives the same bytes"""
    if programs is None:
        programs = bundle.build(stamp=build)
        parts = parts_of(programs)
    if bak is None:
        # the backup system is not merged (deploy.py --bak-only sends the same)
        bak = [(deploy.bak_name(n), deploy.bak_source(bundle.read_root(n))) for n in deploy.MODULES + [deploy.LAUNCHER]]
    if version is None:
        from A84FS import VERSION as version
    out = io.BytesIO()
    z = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)

    def add(name, text):
        z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text.encode(), zipfile.ZIP_DEFLATED)
    add("manifest.json", json.dumps({"version": version, "build": build, "channel": channel, "save_format": 2, "parts": parts or {}, "starter": starter_of(programs) if parts else None,
                                     "programs": [n for n, t in programs], "bak": [n for n, t in bak]}))
    for n, t in programs:
        add("programs/" + n + ".py", t)
    for n, t in bak:
        add("bak/" + n + ".py", t)
    z.close()
    return out.getvalue()


def row(rel, size):
    # the release's line in the package index (A84PU.offer, A84PM)
    return "\t".join(["arch84", rel.version, rel.build, str(size), rel.channel, "", "", "", "", "Arch84 itself"])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--channel", required=True, choices=a84update.CHANNELS)
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--site", default=os.path.expanduser("~/.cache/arch84/site"))
    ap.add_argument("--note", default="", help="more lines for the web site's commit message")
    a = ap.parse_args()
    build = bundle.build_id()
    if not a84update.ok_build(build):
        sys.exit("commit first: a release is made from a clean commit (now: %r)" % build)
    data = make(build, a.channel)
    sig = sign(data)
    a84update.verify(data, sig)
    rel = a84update.Release(data)
    os.makedirs(OUT, exist_ok=True)
    name = a84update.zip_name(build)
    for n, part in ((name, data), (name + ".sig", sig)):
        with open(os.path.join(OUT, n), "wb") as f:
            f.write(part)
    size = sum(len(t) for n, t in rel.programs)
    print("%s: %d programs, %d bytes, zip %d bytes, %s" % (name, len(rel.programs), size, len(data), a.channel))
    if a.publish:
        import mkrepo
        mkrepo.publish(mkrepo.OUT, a.site, message="Arch84 %s (%s, %s)" % (rel.version, a.channel, build) + ("\n\n" + a.note if a.note else ""),
                       release=(rel, row(rel, size), [os.path.join(OUT, name), os.path.join(OUT, name + ".sig")]))


if __name__ == "__main__":
    main()
