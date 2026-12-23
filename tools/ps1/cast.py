"""English cast pages of the PS1 ending (PAK 072 items 0121-0130), from the PS2 spec.

Each item is one 8bpp BG__ (the 512x240 screen as two 256-wide halves, see disc_prompt).
The picture fills the left; the text column right of x = 320 is black with the Japanese
role/actor lines in anti-aliased grey. Every Japanese line is found as a band of rows and
replaced, in order, by the matching line of credits/english.txt ([EH00] .. [EH07], with
the EH03_/EH06_ variants without Rio's family): roles small at the left, names and the
heading centred, in Chianti BT like the PS2/PC/PSP pages, widened for the PS1 pixel aspect.

Usage: python cast.py ITEMS_DIR SPEC OUT_DIR [PREVIEW.png]
       python cast.py check ITEMS_DIR      (unchanged items rebuild byte-exact)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import gfx
from disc_prompt import screen, unscreen
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

PAGES = {"0121": "EH00", "0122": "EH01", "0123": "EH02", "0124": "EH03", "0125": "EH03_",
         "0126": "EH04", "0127": "EH05", "0128": "EH06", "0129": "EH06_", "0130": "EH07"}
FONT = "Chianti BT Roman.ttf"
COLUMN = 320
ROLE_X, X1 = 330, 504
SIZE = {"role": 12, "actor": 14, "head": 14}
ASPECT = 1.6


def read_spec(path: Path) -> dict[str, list[tuple[str, str]]]:
    spec, cur = {}, None
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.startswith("[") and ln.rstrip().endswith("]"):
            cur = ln.strip()[1:-1]
            spec[cur] = []
        elif cur and cur.startswith("EH") and ln.strip() and not ln.startswith("#"):
            head, _, text = ln.partition("|")
            spec[cur].append((head.split()[2], text.strip()))
    return spec


def bands(scr: np.ndarray, lum: np.ndarray) -> list[tuple[int, int]]:
    ink = (lum[:, COLUMN + 2:] >= 60).any(1)
    out, y = [], 0
    while y < len(ink):
        if ink[y]:
            y0 = y
            while y < len(ink) and ink[y]:
                y += 1
            out.append((y0, y - 1))
        y += 1
    return out


def glyphs(text: str, size: int) -> np.ndarray:
    while True:
        f = ImageFont.truetype(str(config.font(FONT)), size * 4)
        box = f.getbbox(text)
        w = (box[2] - box[0]) / 4 * ASPECT
        if w <= X1 - ROLE_X or size <= 8:
            break
        size -= 1
    g = Image.new("L", (box[2] - box[0] + 8, box[3] - box[1] + 8), 0)
    ImageDraw.Draw(g).text((4 - box[0], 4 - box[1]), text, font=f, fill=255)
    g = g.resize((max(1, round(g.width / 4 * ASPECT)), max(1, round(g.height / 4))), Image.LANCZOS)
    return np.asarray(g, np.float32) / 255


def redraw(scr: np.ndarray, rgb: np.ndarray, lines: list[tuple[str, str]],
           shades: int = 0) -> np.ndarray:
    lum = rgb[scr, :3].astype(np.int32).sum(2) // 3
    found = bands(scr, lum)
    if len(found) != len(lines):
        raise SystemExit(f"{len(found)} text lines on the page, {len(lines)} in the spec")
    cover = np.zeros(scr.shape, np.float32)
    for (y0, y1), (style, text) in zip(found, lines):
        g = glyphs(text, SIZE[style])
        top = round((y0 + y1) / 2 - g.shape[0] / 2)
        left = ROLE_X if style == "role" else round((ROLE_X + X1) / 2 - g.shape[1] / 2)
        h, w = g.shape
        t0, l0 = max(top, 0), max(left, 0)
        cover[t0:top + h, l0:left + w] = np.maximum(cover[t0:top + h, l0:left + w],
                                                    g[t0 - top:, l0 - left:][:240 - t0, :512 - l0])
    grey = sorted((i for i in range(len(rgb)) if rgb[i][0] == rgb[i][1] == rgb[i][2]),
                  key=lambda i: rgb[i][0])
    if shades:
        grey = [grey[round(k * (len(grey) - 1) / (shades - 1))] for k in range(shades)]
    levels = np.array([rgb[i][0] for i in grey], np.float32)
    want = cover * 248
    idx = np.array(grey)[np.abs(want[..., None] - levels).argmin(-1)]
    out = scr.copy()
    out[:, COLUMN + 2:] = idx[:, COLUMN + 2:]
    return out


def load(path: Path):
    src = path.read_bytes()
    item = gfx.Item(src)
    sub = item.subs[0]
    k = next(i for i, (m, _) in enumerate(sub.chunks) if m == "BG__")
    return src, item, sub, k


def main(items: str, spec_path: str, out: str, preview: str | None = None) -> None:
    spec = read_spec(Path(spec_path))
    shots = []
    for it, page in PAGES.items():
        src, item, sub, k = load(Path(items, "072", f"{it}.bin"))
        bg = sub.chunks[k][1]
        rgb = gfx.palette(sub.get("COL_")[0])
        for shades in (0, 16, 12, 8, 6, 5, 4, 3):
            new = redraw(screen(bg), rgb, spec[page], shades)
            sub.chunks[k][1] = unscreen(bg, new)
            data = item.build()
            if -(-len(data) // 2048) <= -(-len(src) // 2048):
                break
        else:
            raise SystemExit(f"{it}: grew {len(src)} -> {len(data)}")
        dst = Path(out, "072", f"{it}.bin")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data)
        shots.append(rgb[new, :3].astype(np.uint8))
        print(it, page, len(src), "->", len(data), f"({shades or 'all'} greys)")
    if preview:
        Image.fromarray(np.concatenate(shots, 0)).save(preview)


def check(items: str) -> None:
    for it in PAGES:
        src, item, sub, k = load(Path(items, "072", f"{it}.bin"))
        bg = sub.chunks[k][1]
        sub.chunks[k][1] = unscreen(bg, screen(bg))
        print(it, "OK" if item.build() == src else "DIFFERS")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "check":
        check(sys.argv[2])
    elif len(sys.argv) in (4, 5):
        main(*sys.argv[1:])
    else:
        raise SystemExit(__doc__)
