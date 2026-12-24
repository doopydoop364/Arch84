# A84NF: neofetch (Arch84 module, lazily loaded): the login greeting. The Arch logo on
# the left (the arch holds an "84"; drawn on the color screen, letters elsewhere), system facts on the right, in color, and a row of
# solid color blocks that are the colors the terminal really draws with (it asks the
# terminal for its palette; a text-only terminal has none, so the row is left out).
# The shell runs it once after login unless ~/.hushlogin exists; `neofetch` runs it by hand.
from A84FS import BLK, CLR, VERSION, ms_since
from A84CD import COMMANDS, unload

LOGO = ("      /\\      ",
        "     /  \\     ",
        "    /    \\    ",
        "   /      \\   ",
        "  /   ,,   \\  ",
        " /   |84|   \\ ",
        "/_-''    ''-_\\")
# the same as a picture (A84GX.draw_row, "^"): for each of the 6 strips of a row the left edge and half the width of
# the arch, + 48, in steps of 2 pixels from the middle and the edge; then the text in the arch
SOLID = ('R0Q0P0P0O0N0  ',
         'M0L0K0K0J0I0  ',
         'H0G0G0F0E0D0  ',
         'C0B0B0A0@0?0  ',
         '>0>4=5<6;7:7  ',
         '97978777675884',
         '5;4?3C2G1L0Q  ')
W = 14                  # logo width (the rows above are padded to it)
PAD = " " * W
ART = "n"               # logo / label color (cyan, like Arch)


def logo_row(i, solid):
    if i >= len(LOGO):
        return PAD + " "
    if solid:
        return CLR + "^" + SOLID[i] + CLR + "w "
    r = LOGO[i][:W]
    j = r.find("84")
    if j < 0:
        return CLR + ART + r + " "
    return CLR + ART + r[:j] + CLR + "y" + "84" + CLR + ART + r[j + 2:] + " "


def kv(key, val):
    return CLR + ART + key + " " + CLR + "w" + val


def facts(sh):
    k = sh.k
    out = [CLR + "g" + (k.env.get("USER", "evo") + CLR + "w@" + CLR + "g" + k.hostname())[:15]]
    out.append(kv("OS", "Arch84 " + VERSION))
    out.append(kv("Host", "TI-84 Evo"))
    t = sh.term
    kind = "gfx" if hasattr(t, "palette") else "text"
    out.append(kv("Term", kind + " " + str(getattr(t, "cols", 31)) + "x" + str(getattr(t, "rows", 10))))
    try:
        import gc
        gc.collect()
        out.append(kv("Mem", str(gc.mem_free() // 1000) + "K free"))
    except (ImportError, AttributeError):
        pass
    disk = "unsaved"
    try:
        m = k.storage._meta()       # the saved copy: stored (compressed) bytes and lists used
        if m is not None:
            disk = str(m[4]) + "B " + str(m[3]) + "blk"
    except Exception:
        pass
    out.append(kv("Disk", disk))
    pk = 0
    try:
        pk = len(sh.vfs.listdir("/var/lib/pacman/local"))
    except Exception:
        pass
    line = kv("Pkgs", str(pk))
    up = ms_since(k.t0)
    if up is not None:
        s = up // 1000
        line += " " + kv("Up", str(s // 60) + "m" if s >= 60 else str(s) + "s")
    out.append(line)
    return out


def palette(sh):
    # solid blocks (2 cells each) of the colors the terminal reports; "" if it has none
    pal = ""
    if hasattr(sh.term, "palette"):
        pal = sh.term.palette
    out = ""
    for c in pal[:7]:
        out += CLR + c + BLK + BLK
    return out


def cmd_neofetch(sh, args):
    try:
        info = facts(sh)
        solid = hasattr(sh.term, "palette") and sh._sink is None
        for i in range(max(len(info), len(LOGO))):
            sh.out(logo_row(i, solid) + (info[i] if i < len(info) else "") + "\n")
        p = palette(sh)
        if p != "":
            sh.out(PAD + " " + p + "\n")
        if __name__[5:]:                # the backup copy of the system: an update was interrupted (tools/a84update.py)
            sh.out("Update not finished: plug in\nthe PC, then pacman -Syu\n")
    finally:
        # Login uses this once. Reload it on demand instead of keeping its code
        # resident for the rest of the session.
        unload("neofetch", "A84NF")


COMMANDS["neofetch"] = cmd_neofetch
