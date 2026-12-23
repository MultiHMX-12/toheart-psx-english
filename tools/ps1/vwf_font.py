"""English VWF glyphs for the PS1 text engine (512-px-wide mode: pixels are 0.625 wide).

    python vwf_font.py preview OUT.png "text"
Glyphs: ASCII 0x20..0x7F, 16 rows x 16 px 1bpp (2 bytes per row, MSB first, the game's own
glyph format), left-aligned; width = advance in pixels. Drawn from the PC PSE's own
half-width font (FONTEX24.FD0, the letters without their shadow: the PS1 engine adds one).
"""
from __future__ import annotations

import sys

from pathlib import Path

import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

FONT = config.PC_FONT
FULL_GLYPHS = 7023
SRC_TOP, SRC_ROWS = 2, 23
ROWS = 12
LINE = 15
XS = ROWS / SRC_ROWS / 0.625
THRESH = 0.45
GAP = 2
SPACE = 5
THIN = True

_font = None


def pc_tile(ch: str) -> np.ndarray:
    global _font
    if _font is None:
        _font = Path(FONT).read_bytes()
    t = np.frombuffer(_font, np.uint8, 27 * 15, FULL_GLYPHS * 27 * 27 + (ord(ch) - 0x21) * 27 * 15)
    return (t.reshape(27, 15) >> 4).astype(np.float32) / 15


HAND = {
    "!": (5, [".#", ".#", ".#", ".#", ".#", ".#", ".#", "..", ".#", ".#"]),
    "?": (8, [".###.", "#...#", "....#", "....#", "...#.", "..#..", "..#..", ".....", "..#..", "..#.."]),
}


def glyph(ch: str):
    if ch in HAND:
        w, rows = HAND[ch]
        out = np.zeros((16, 16), bool)
        for r, line in enumerate(rows):
            out[r, :len(line)] = [c == "#" for c in line]
        return out, w
    if ch == " ":
        return np.zeros((16, 16), bool), SPACE
    a = pc_tile(ch)[SRC_TOP:SRC_TOP + SRC_ROWS]
    cols = np.where((a >= 0.25).any(0))[0]
    if not len(cols):
        return np.zeros((16, 16), bool), SPACE
    a = a[:, cols[0]:cols[-1] + 1]
    w = min(15, max(1, round(a.shape[1] * XS)))
    small = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, ROWS), Image.LANCZOS))
    out = np.zeros((16, 16), bool)
    out[:ROWS, :w] = small >= THRESH * 255
    if THIN:
        thin = out.copy()
        thin[:, :-1] &= ~(out[:, :-1] & ~out[:, 1:] & np.roll(out, 1, 1)[:, :-1])
        out = thin
    if ch in ",;":
        r = np.where(out.any(1))[0][-1]
        c = np.where(out[r])[0][0]
        out[r + 1, max(0, c - 1)] = True
    return out, w + GAP


def table():
    return {c: glyph(chr(c)) for c in range(0x20, 0x7F)}


def render_line(text: str, tab=None):
    tab = tab or table()
    x = 0
    canvas = np.zeros((16, 16 * len(text) + 16), bool)
    for ch in text:
        g, w = tab.get(ord(ch), tab[0x3F])
        canvas[:, x:x + 16] |= g
        x += w
    return canvas[:, :x]


if __name__ == "__main__":
    if sys.argv[1] == "preview":
        tab = table()
        rows = [render_line(t, tab) for t in sys.argv[3:]]
        W = max(r.shape[1] for r in rows)
        img = np.zeros((18 * len(rows), W), np.uint8)
        for i, r in enumerate(rows):
            img[i * 18:i * 18 + 16, :r.shape[1]] = r * 255
        im = Image.fromarray(img)
        im = im.resize((round(W * 0.625 * 3), im.height * 3), Image.NEAREST)
        im.save(sys.argv[2])
        print("widths", {chr(c): tab[c][1] for c in range(0x20, 0x7F)})
