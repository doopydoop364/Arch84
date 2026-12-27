#!/usr/bin/env python3
"""Text -> the scancodes that type it into Arch84 (for ARCH84_KEYS of emu2_heap.py, or evo_usb --key)."""
import sys
from pathlib import Path
R = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(R), str(R / "tools")]
from csc import GK2CSC as G
import A84UI as U
alpha = {v: k for k, v in U.ALPHA.items()}
norm = {v: k for k, v in U.NORM.items()}
sec = {v: k for k, v in U.SEC.items()}
out = []
for ch in sys.argv[1].replace("\\n", "\n"):
    if ch == "\n": out.append(9)
    elif ch in norm: out.append(G[norm[ch]])
    elif ch in alpha: out += [48, G[alpha[ch]]]
    elif ch in sec: out += [54, G[sec[ch]]]
    else: out += [48, 54, G[alpha[ch.lower()]]]        # a capital: alpha, 2nd, letter
print(*out)
