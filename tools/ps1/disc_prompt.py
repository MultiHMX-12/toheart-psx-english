"""English 'Please insert DISC n' screens (PAK 017 items 0118 = DISC 1, 0119 = DISC 2).

Each is one 8bpp BG__ of 256x512: the 512x240 screen stored as its left half (rows 0-239)
then its right half (rows 256-495). The original's "DISC n" lettering is kept and moved;
the kana (をセット / してください) are wiped and "Please insert" is drawn before it.

Usage: python disc_prompt.py ITEMS_DIR OUT_DIR [PREVIEW.png]
       python disc_prompt.py check ITEMS_DIR      (unchanged items rebuild byte-exact)
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage.measure import label, regionprops

sys.path.insert(0, str(Path(__file__).parent))
import gfx
from labels import _dilate
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

ITEMS = ("017/0118", "017/0119")
BOX = (180, 155, 352, 205)
KANA_X = 275
FONT = "DejaVuSans-BoldOblique.ttf"
TEXT = "Please insert"
GAP = 0
HALO = 4


def screen(bg: bytes) -> np.ndarray:
    px = np.frombuffer(bg, np.uint8, 256 * 512, 12).reshape(512, 256)
    return np.concatenate([px[:240], px[256:496]], 1).astype(np.int32)


def unscreen(bg: bytes, scr: np.ndarray) -> bytes:
    px = np.frombuffer(bg, np.uint8, 256 * 512, 12).reshape(512, 256).copy()
    px[:240], px[256:496] = scr[:, :256], scr[:, 256:]
    return bg[:12] + px.tobytes() + bg[12 + px.size:]


def inpaint(col: np.ndarray, todo: np.ndarray) -> np.ndarray:
    col, known, todo = col.copy(), ~todo, todo.copy()
    while todo.any():
        acc, n = np.zeros_like(col), np.zeros(col.shape[:2])
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            acc += np.roll(np.roll(col, dy, 0), dx, 1) * k[..., None]
            n += k
        new = todo & (n > 0)
        col[new] = acc[new] / n[new][:, None]
        known |= new
        todo &= ~new
    return col


def redraw(scr: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    x0, y0, x1, y1 = BOX
    c = rgb[scr, :3].astype(np.float64)
    white = np.zeros(scr.shape, bool)
    white[y0:y1, x0:x1] = c[y0:y1, x0:x1].mean(-1) > 200
    lettering = _dilate(white, HALO)
    disc = np.zeros_like(white)
    for r in regionprops(label(white)):
        ry0, rx0, ry1, rx1 = r.bbox
        if rx1 <= KANA_X and ry1 <= 184:
            disc[tuple(r.coords.T)] = True
    disc = _dilate(disc, HALO) & ~_dilate(white & ~disc, 2)
    dy0, dx0 = [a.min() for a in np.where(disc)]
    dy1, dx1 = [a.max() + 1 for a in np.where(disc)]
    keep = scr[dy0:dy1, dx0:dx1].copy()
    kmask = disc[dy0:dy1, dx0:dx1]
    fill = tuple(int(v) for v in np.median(c[white], 0))
    edge = tuple(int(v) for v in np.median(c[_dilate(white, 2) & ~_dilate(white, 1)], 0))

    out = scr.copy()
    plain = sorted(set(scr[y0 - 20:y1 + 20, x0 - 20:x1 + 20][~lettering[y0 - 20:y1 + 20, x0 - 20:x1 + 20]].tolist()))
    cand = rgb[plain, :3].astype(np.float64)
    col = inpaint(c, lettering)
    nearest = lambda v: plain[int(((cand - v) ** 2).sum(1).argmin())]
    for y, x in zip(*np.where(lettering)):
        out[y, x] = nearest(col[y, x])

    caps = white[:, dx0:dx0 + 50]
    cy = np.where(caps[dy0:dy1].any(1))[0]
    base = dy0 + cy[-1]
    cap_h = 9
    size = 6
    while ImageFont.truetype(str(config.font(FONT)), size + 1).getbbox("P")[3] - ImageFont.truetype(str(config.font(FONT)), size + 1).getbbox("P")[1] <= cap_h:
        size += 1
    font = ImageFont.truetype(str(config.font(FONT)), size)
    l, t, r, b = font.getbbox(TEXT, stroke_width=1)
    m = HALO - 1
    glow = Image.new("RGBA", (r - l + 2 * m, b - t + 2 * m))
    ImageDraw.Draw(glow).text((-l + m, -t + m), TEXT, font=font, fill=edge + (110,), stroke_width=m,
                              stroke_fill=edge + (110,))
    im = Image.new("RGBA", glow.size)
    ImageDraw.Draw(im).text((-l + m, -t + m), TEXT, font=font, fill=fill + (255,), stroke_width=1,
                            stroke_fill=edge + (255,))
    im = Image.alpha_composite(glow, im)
    l, t = l - m + 1, t - m + 1
    a = np.asarray(im).astype(np.float64)
    tw = a.shape[1]
    kw = dx1 - dx0
    total = tw + GAP + kw
    sx = (x0 + x1) // 2 - total // 2
    ty = base - (font.getbbox("P")[3] - t + 1) + 1
    used = sorted(set(plain) | set(keep[kmask].tolist()))
    ucand = rgb[used, :3].astype(np.float64)
    for yy in range(a.shape[0]):
        for xx in range(tw):
            al = a[yy, xx, 3] / 255
            if al < 0.25:
                continue
            Y, X = ty + yy, sx + xx
            v = a[yy, xx, :3] * al + rgb[out[Y, X], :3] * (1 - al)
            out[Y, X] = used[int(((ucand - v) ** 2).sum(1).argmin())]
    nx = sx + tw + GAP
    reg = out[dy0:dy1, nx:nx + kw]
    reg[kmask] = keep[kmask]
    return out


def item_path(d: str, it: str) -> Path:
    return Path(d) / f"{it}.bin"


def main(items: str, out: str, preview: str | None = None) -> None:
    shots = []
    for it in ITEMS:
        src = item_path(items, it).read_bytes()
        item = gfx.Item(src)
        sub = item.subs[0]
        k = next(i for i, (m, _) in enumerate(sub.chunks) if m == "BG__")
        bg = sub.chunks[k][1]
        rgb = gfx.palette(sub.get("COL_")[0])
        new = redraw(screen(bg), rgb)
        sub.chunks[k][1] = unscreen(bg, new)
        data = item.build()
        if len(data) > len(src):
            raise SystemExit(f"{it}: grew {len(src)} -> {len(data)}")
        dst = item_path(out, it)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        shots.append(rgb[new, :3].astype(np.uint8))
        print(it, len(src), "->", len(data))
    if preview:
        Image.fromarray(np.concatenate(shots, 0)).save(preview)


def check(items: str) -> None:
    for it in ITEMS:
        src = item_path(items, it).read_bytes()
        item = gfx.Item(src)
        sub = item.subs[0]
        k = next(i for i, (m, _) in enumerate(sub.chunks) if m == "BG__")
        bg = sub.chunks[k][1]
        sub.chunks[k][1] = unscreen(bg, screen(bg))
        print(it, "OK" if item.build() == src else "DIFFERS")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    elif len(sys.argv) in (3, 4):
        main(*sys.argv[1:])
    else:
        raise SystemExit(__doc__)
