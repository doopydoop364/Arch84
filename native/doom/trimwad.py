#!/usr/bin/env python3
"""trimwad.py DOOM1.WAD OUT.WAD --maps 1,2,3,8 --info INFO.C : a smaller game file with some of the levels and only what those use.

EVOKER 2's Doom (apps/doom) is 2.6 MB in the Archive, too much beside Arch84. Its converter, mkwad.py, stays as it is and gets this
file in place of the whole one. The numbers of textures and flats stay the same (the engine counts with them): what is not used keeps its place
and gets a picture that is there anyway. Whole sprites go, never single frames. INFO.C is the engine's table of things and their states.
No game data comes with Arch84: use your own copy, and don't pass on what comes out."""
import argparse, re, struct
from pathlib import Path

# Shot or dropped by those that are there: the tables do not say it
MAKES = {"MT_POSSESSED": ["MT_CLIP"], "MT_SHOTGUY": ["MT_MISC27"], "MT_TROOP": ["MT_TROOPSHOT"], "MT_BRUISER": ["MT_BRUISERSHOT"],
         "MT_HEAD": ["MT_HEADSHOT"]}
ALWAYS = ["MT_PUFF", "MT_BLOOD", "MT_TFOG", "MT_IFOG", "MT_ROCKET"]
WEAPONS = {"PUNG", "PISG", "PISF", "SHTG", "SHTF", "CHGG", "CHGF", "MISG", "MISF", "SAWG"}      # (a cheat can give each of them)
FLATS = {"F_SKY1", "FLOOR4_8", "FLOOR7_2"}      # the sky, behind the last text, around a smaller picture
TEXTURES = {"SKY1"}
ANIMATED = [("NUKAGE1", "NUKAGE3"), ("FWATER1", "FWATER4"), ("LAVA1", "LAVA4"), ("BLOOD1", "BLOOD3")]
LUMPS = 10                                      # of a level, after its name


def text(raw):
    return raw.split(b"\0")[0].decode("ascii", "replace").upper()


def read(data):
    n, at = struct.unpack_from("<II", data, 4)
    rows = [struct.unpack_from("<II8s", data, at + 16 * i) for i in range(n)]
    return [[text(name), data[p:p + size]] for p, size, name in rows]


def write(lumps):
    body, rows = bytearray(12), []
    for name, data in lumps:
        rows.append(struct.pack("<II8s", len(body), len(data), name.encode()))
        body += data
    struct.pack_into("<4sII", body, 0, b"IWAD", len(lumps), len(body))
    return bytes(body) + b"".join(rows)


def things(info):
    """{number in a level: name}, {name: its sprites} from the engine's info.c"""
    body = info[info.index("states[NUMSTATES]"):]
    states = {}
    for sprite, after, name in re.findall(r"\{\s*SPR_(\w+)\s*,[^,]*,[^,]*,\s*(\w+)\s*,[^}]*\}\s*,?\s*//\s*(S_\w+)", body[:body.index("mobjinfo[NUM")]):
        states[name] = sprite, after
    number, sprites = {}, {}
    for name, fields in re.findall(r"\{\s*//\s*(MT_\w+)\n(.*?)\n\s*\}", info[info.index("mobjinfo[NUM"):], re.S):
        first = re.match(r"\s*(-?\d+)", fields).group(1)
        number[int(first)] = name
        todo, seen = re.findall(r"\bS_\w+", fields), set()
        while todo:
            s = todo.pop()
            if s in seen or s == "S_NULL":
                continue
            seen.add(s)
            todo.append(states[s][1])
        sprites[name] = {states[s][0] for s in seen}
    return number, sprites


def textures(data, change=None):
    """[(name, patch numbers)] of TEXTURE1; with change: [new patch number or None] -> the lump anew"""
    n, = struct.unpack_from("<I", data)
    out, rows, at = [], [], 4 + 4 * n
    for i in range(n):
        p, = struct.unpack_from("<I", data, 4 + 4 * i)
        count, = struct.unpack_from("<h", data, p + 20)
        out.append((text(data[p:p + 8]), [struct.unpack_from("<h", data, p + 26 + 10 * j)[0] for j in range(count)]))
        if change is not None:
            row = data[p:p + 22 + 10 * count]
            if change[i] is not None:
                row = row[:20] + struct.pack("<hhhhhh", 1, 0, 0, change[i], 1, 0)
            rows.append(row)
    if change is None:
        return out
    offsets = []
    for row in rows:
        offsets.append(at)
        at += len(row)
    return struct.pack("<I%dI" % n, n, *offsets) + b"".join(rows)


def columns(d):
    """[bytes of a column] of a picture; None: not one"""
    if len(d) < 8:
        return None
    width, height, _, _ = struct.unpack_from("<4h", d)
    if not (0 < width <= 1024 and 0 < height <= 512) or len(d) < 8 + 4 * width:
        return None
    out = []
    for p in struct.unpack_from("<%dI" % width, d, 8):
        q = p
        while q < len(d) and d[q] != 255:
            q += d[q + 1] + 4
        if q >= len(d):
            return None
        out.append(d[p:q + 1])
    return out


def soften(d, colour, limit, most=2):
    """The picture, with a column in place of the next ones that look nearly like it (mkwad.py stores equal ones once). limit: the mean
    difference of a pixel, squared; most: how many columns in a row at most"""
    cols = columns(d)
    if not cols or not limit:
        return d
    def shape(c):
        out, q = [], 0
        while c[q] != 255:
            out.append((q, c[q], c[q + 1]))
            q += c[q + 1] + 4
        return out
    new, run = [cols[0]], 1
    for c in cols[1:]:
        k = new[-1]
        same = False
        if run < most and len(k) == len(c) and shape(k) == shape(c):
            total = n = 0
            for q, _, count in shape(c):
                for a, b in zip(k[q + 3:q + 3 + count], c[q + 3:q + 3 + count]):
                    n += 1
                    if a != b:
                        x, y = colour[a], colour[b]
                        total += (x[0] - y[0]) ** 2 + (x[1] - y[1]) ** 2 + (x[2] - y[2]) ** 2
            same = total <= limit * n
        run = run + 1 if same else 1
        new.append(k if same else c)
    body, at, offsets = bytearray(), {}, []
    for c in new:
        if c not in at:
            at[c] = 8 + 4 * len(new) + len(body)
            body += c
        offsets.append(at[c])
    return d[:8] + struct.pack("<%dI" % len(new), *offsets) + bytes(body)


def trim(data, maps, info, walls_limit=0, sprites_limit=0, most=2):
    lumps = read(data)
    where = {name: i for i, (name, _) in enumerate(lumps)}
    number, sprites = things(info)
    kinds, walls, flats = {"MT_PLAYER", *ALWAYS}, set(TEXTURES), set(FLATS)
    keep = ["E1M%d" % m for m in maps]
    if [k for k in keep if k not in where]:
        raise ValueError("no such level in this file: " + ", ".join([k for k in keep if k not in where]))
    for name in keep:
        level = {n: d for n, d in lumps[where[name] + 1:where[name] + 1 + LUMPS]}
        kinds |= {number[k] for _, _, _, k, _ in struct.iter_unpack("<5h", level["THINGS"]) if k in number and k > 0}
        for side in struct.iter_unpack("<hh8s8s8sH", level["SIDEDEFS"]):
            walls |= {text(raw) for raw in side[2:5]}
        for sector in struct.iter_unpack("<hh8s8shhh", level["SECTORS"]):
            flats |= {text(raw) for raw in sector[2:4]}
    for kind in list(kinds):
        kinds.update(MAKES.get(kind, ()))
    seen = set(WEAPONS) | {"POL5"}              # (POL5: what a door leaves of them)
    for kind in kinds:
        seen |= sprites[kind]
    walls |= {("SW2" if w[2] == "1" else "SW1") + w[3:] for w in walls if w[:3] in ("SW1", "SW2")}
    order = [name for name, _ in lumps]
    for a, b in ANIMATED:
        if a in where:
            run = order[where[a]:where[b] + 1]
            if flats & set(run):
                flats |= set(run)

    names = lumps[where["PNAMES"]][1]
    names = [text(names[4 + 8 * i:12 + 8 * i]) for i in range(struct.unpack_from("<I", names)[0])]
    size = lambda p: len(lumps[where[names[p]]][1]) if names[p] in where else 1 << 30
    kinds_of = textures(lumps[where["TEXTURE1"]][1])
    table = {name: row for name, row in kinds_of}
    for a, b in (("BLODGR1", "BLODGR4"), ("SLADRIP1", "SLADRIP3")):
        run = [name for name, _ in kinds_of]
        run = run[run.index(a):run.index(b) + 1] if a in table and b in table else []
        if walls & set(run):
            walls |= set(run)
    patches = {p for name, row in kinds_of if name in walls for p in row}
    small = min(patches, key=size)
    lumps[where["TEXTURE1"]][1] = textures(lumps[where["TEXTURE1"]][1], [None if name in walls else small for name, _ in kinds_of])
    patch_names = {names[p] for p in patches}

    colours = lumps[where["PLAYPAL"]][1]
    colour = [tuple(colours[3 * i:3 * i + 3]) for i in range(256)]
    body = min((d for n, d in lumps if n[:5] == "PLAYN"), key=len)
    out, section, skip = [], None, 0
    demos = [d for n, d in lumps if n[:4] == "DEMO" and d[2] == 1]
    demo = next((d for d in demos if d[3] in maps), None)
    if 1 not in maps or demos and not demo:     # (New Game begins with level 1; the title page plays a demo)
        raise ValueError("take level 1 and at least one of these, which have a demo: " + ", ".join(sorted({str(d[3]) for d in demos})))
    for name, d in lumps:
        if skip:
            skip -= 1
            continue
        if re.fullmatch(r"E\dM\d", name) and name not in keep:
            skip = LUMPS
            continue
        if name in ("S_START", "P_START", "F_START"):
            section = name[0]
        elif name in ("S_END", "P_END", "F_END"):
            section = None
        elif section == "S" and name[:4] not in seen:
            continue
        elif section == "S" and name[:4] == "PLAY" and name[4] not in "NW":
            d = body                            # the player's own body: only other players see it (N, W: the dead ones that lie about)
        elif section == "P" and d and name not in patch_names:
            d = b""
        elif section == "F" and d and name not in flats:
            d = b""
        elif name[:4] == "DEMO" and not (d[2] == 1 and d[3] in maps):
            d = demo                            # (the same bytes twice cost nothing)
        elif name == "CREDIT":
            d = lumps[where["TITLEPIC"]][1]
        if section == "P" and name != "SKY1":
            d = soften(d, colour, walls_limit, most)
        elif section == "S" and name[:4] not in WEAPONS:        # (the weapon in the hand is always near)
            d = soften(d, colour, sprites_limit, most)
        out.append([name, d])
    return write(out), seen


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("wad", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--maps", default="1,2,3")
    ap.add_argument("--walls", type=int, default=0, help="how different columns of a wall may be that become one (0: none)")
    ap.add_argument("--sprites", type=int, default=0)
    ap.add_argument("--most", type=int, default=2, help="columns in a row that become one")
    ap.add_argument("--info", type=Path, required=True)
    a = ap.parse_args()
    try:
        a.out.write_bytes(trim(a.wad.read_bytes(), [int(m) for m in a.maps.split(",")], a.info.read_text(), a.walls, a.sprites, a.most)[0])
    except (ValueError, KeyError) as e:
        ap.exit(1, "trimwad: %s\n" % e)
