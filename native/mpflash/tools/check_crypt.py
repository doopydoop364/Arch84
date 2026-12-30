#!/usr/bin/env python3
"""cryptsetup on an emulated calculator: check_crypt.py BEFORE.flash AFTER.flash PASSPHRASE. Reads both (evoemu.sh ... ctl save), decrypts on the computer
and compares: is every list encrypted, authentic and the same as before? Only A84 and A84K may be clear. (The save changes A84 and S0/S1.)"""
import hashlib, hmac, os, re, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../tools"))
from a84native import chacha
def live(path):
    d = open(path, "rb").read(); out = {}
    for m in re.finditer(rb"2TE#\xff\x00\x00\x00\x00\x00\x00\x00\x11\x00\x00\x00", d):
        i = m.start(); L, _, n = struct.unpack("<III", d[i + 16:i + 28]); w = d[i + 28:i + 28 + n]
        s = "".join(chr(65 + w[k]) if w[k + 1] == 0xE8 else chr(47 + w[k]) for k in range(0, n - 2, 2))
        r = d[i - (L + 3 & ~3) + 8:][:L - 8]
        if r[:2] in (b"A8", b"A9"): out[s] = (r, w[:n - 2])
    return out
if __name__ == "__main__":
    a, b = live(sys.argv[1]), live(sys.argv[2]); word = sys.argv[3].encode()
    H = lambda k, x: hmac.new(k, x, "sha256").digest()
    nums = [int.from_bytes(b["A84K"][0][4 + i * 5:9 + i * 5], "big") for i in range(78)]
    salt, wrap, chk = bytes(nums[2:14]), bytes(nums[14:46]), bytes(nums[46:])
    key = bytes(x ^ y for x, y in zip(wrap, hashlib.pbkdf2_hmac("sha256", word, salt, nums[1])))
    assert hashlib.pbkdf2_hmac("sha256", key, salt, 1) == chk, "passphrase"
    ck, mk = H(key, b"arch84 cipher"), H(key, b"arch84 mac"); non = set(); bad = []; plain = {}
    for s, (r, tok) in b.items():
        if r[1:2] == b"8": continue
        n = r[3] * 5
        if H(mk, tok + r[:16 + n])[:16] != r[16 + n:32 + n]: bad.append(s)
        plain[s] = chacha(ck, r[4:16], r[16:16 + n]); non.add(r[4:16])
    print("rounds", nums[1], "| before", len(a), "| after: encrypted", len(plain), "clear", sorted(s for s in b if b[s][0][1:2] == b"8"))
    print("MAC wrong:", bad, "| nonces used twice:", len(plain) - len(non))
    print("contents differ:", [s for s in a if s not in ("A84",) and plain.get(s) != a[s][0][4:4 + a[s][0][3] * 5]], "| meta same:", plain["A84E"] == a["A84"][0][4:34])
