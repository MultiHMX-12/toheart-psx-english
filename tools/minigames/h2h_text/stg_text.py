"""Shooter Lady Witch (お嬢さまは魔女) graphics in English, drawn from an editable text file.

usage: python stg_text.py ENGLISH.txt NO_TEXT_DIR OUT_DIR
       python stg_text.py elf ENGLISH.txt ELF_IN ELF_OUT    how-to-play pages and icons
  ENGLISH.txt   TEXT/minigames/shooter_lady_witch/english.txt (its header explains the format)
  NO_TEXT_DIR   TEXT/minigames_no_text/shooter_lady_witch: the images the text is drawn over
  OUT_DIR       the folder minigames.py imports from (build.sh: BUILD/mg_src/shooter_lady_witch)

Fonts: FOT-Humming E, MS PGothic for the how-to-play text.
"""
from __future__ import annotations

import re
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
import config
import bmpimg
from h2h_text import down, grow, nearest, write

HUMMING = "05_FOT-HummingStd-E.otf"
GOTHIC = "MS PGothic.ttf"
FONT_NAMES = {"humming": HUMMING, "hummingB": "04_FOT-HummingStd-B.otf",
              "hummingD": "03_FOT-HummingStd-D.otf", "gothic": GOTHIC,
              "happiness": "Happiness.OTF"}
Q = 4

STYLES = {
    "menu":    dict(font=HUMMING, fill=((255, 255, 255), (231, 231, 231)), shadow=(24, 24, 24)),
    "doc":     dict(font=GOTHIC, size=12, fill=((0, 0, 0), (0, 0, 0))),
    "title":   dict(font=HUMMING, fill=((132, 148, 255), (74, 99, 255)), outline=(66, 90, 255),
                    bubble=((255, 255, 255), (206, 198, 255))),
    "how":     dict(font=HUMMING, fill=((231, 66, 0), (255, 214, 0)), outline=(99, 24, 0)),
    "start":   dict(font=HUMMING, fill=((255, 140, 206), (255, 33, 140)), outline=(115, 0, 66)),
    "quit":    dict(font=HUMMING, fill=((239, 231, 255), (189, 165, 255)), outline=(74, 49, 148)),
    "loading": dict(font=HUMMING, fill=((255, 255, 255), (255, 255, 255)), shadow=(140, 140, 222)),
    "timeup":  dict(font=HUMMING, fill=((255, 239, 140), (255, 239, 140)), wobble=True),
    "name":    dict(font=HUMMING, fill=((255, 255, 255), (255, 255, 255)), outline=(0, 0, 0),
                    ring=2, crisp=True),
    "desc":    dict(font="04_FOT-HummingStd-B.otf", size=10,
                    fill=((255, 255, 255), (255, 255, 255)), outline=(0, 0, 0), crisp=True),
    "word":    dict(font=HUMMING, fill=((255, 255, 255), (255, 255, 255)),
                    outline=(255, 255, 255), crisp=True),
}


def _hex(v: str):
    return tuple(int(v[k:k + 2], 16) for k in (0, 2, 4))


def custom(base: dict, opts, n: int) -> dict:
    st = dict(base)
    for o in opts:
        k, _, v = o.partition("=")
        try:
            if k == "fill":
                a, _, b = v.partition("-")
                st["fill"] = (_hex(a), _hex(b or a))
            elif k in ("outline", "shadow"):
                if v == "none":
                    st.pop(k, None)
                else:
                    st[k] = _hex(v)
            elif k in ("ring", "size", "bold"):
                st[k] = int(v)
            elif k == "font":
                st["font"] = FONT_NAMES[v]
            elif o == "crisp":
                st["crisp"] = True
            elif o == "wobble":
                st["wobble"] = True
        except (KeyError, ValueError):
            raise SystemExit(f"line {n}: bad option {o!r}")
    return st



def read_spec(path: Path):
    out, cur = {}, None
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"\[(\w+)\](?:\s+(\w+))?(\s+keep)?$", s)
        if m:
            cur = out.setdefault(m.group(1), {"style": m.group(2) or "menu", "items": [],
                                              "pages": {}, "icons": [], "keep": bool(m.group(3))})
            continue
        if cur is None:
            raise SystemExit(f"line {n}: text before the first [image]")
        m = re.match(r"glyphfont\s+(\w+)\s+(\d+),(\d+),(\d+),(\d+)\s+(\S+)$", s)
        if m:
            cur.setdefault("fonts", {}).setdefault(m.group(1), []).append(
                (tuple(int(m.group(k)) for k in range(2, 6)), m.group(6)))
            continue
        m = re.match(r"glyphs\s+(\d+),(\d+),(\d+),(\d+)\s+(\w+)(?:\s+gap=(-?\d+))?\s*\|\s?(.*)$", s)
        if m:
            cur.setdefault("glyphs", []).append((tuple(int(m.group(k)) for k in range(1, 5)),
                                                 m.group(5), int(m.group(6) or 0), m.group(7)))
            continue
        m = re.match(r"page\s+([1-6])\s+(\d+),(\d+)$", s)
        if m:
            cur["pages"][int(m.group(1))] = (int(m.group(2)), int(m.group(3)))
            continue
        m = re.match(r"icon\s+([14])\s+(\w+)\s+(\d+),(\d+)$", s)
        if m:
            if m.group(2).lower() not in ICONS:
                raise SystemExit(f"line {n}: unknown icon {m.group(2)!r} ({', '.join(ICONS)})")
            cur["icons"].append((int(m.group(1)), m.group(2).lower(), int(m.group(3)), int(m.group(4))))
            continue
        m = re.match(r"(box|para|erase|line)\s+(\d+),(\d+),(\d+),(\d+)((?:\s+[\w=.-]+)*)\s*(?:\|\s?(.*))?$", s)
        if not m:
            raise SystemExit(f"line {n}: cannot read {s!r}")
        opts = m.group(6).split()
        name = next((o for o in opts if o in STYLES), cur["style"])
        align = next((o for o in opts if o in ("left", "center", "right")),
                     "left" if name in ("menu", "doc") else "center")
        style = custom(STYLES[name], opts, n)
        pitch = next((int(o[6:]) for o in opts if o.startswith("pitch=")), 14)
        cur["items"].append((m.group(1), tuple(int(m.group(k)) for k in range(2, 6)), style,
                             align, pitch, (m.group(7) or "").rstrip()))
    return out


def text_mask(text: str, st: dict, size: int, squeeze: float = 1.0) -> np.ndarray:
    f = ImageFont.truetype(str(config.font(st["font"])), size * Q)
    asc, desc = f.getmetrics()
    if st.get("wobble"):
        rng = np.random.default_rng(sum(map(ord, text)))
        parts = []
        for ch in text:
            g = Image.new("L", (int(f.getlength(ch)) + 4 * Q, asc + desc + 4 * Q), 0)
            ImageDraw.Draw(g).text((2 * Q, 2 * Q), ch, font=f, fill=255)
            g = g.rotate(float(rng.uniform(-8, 8)), resample=Image.BICUBIC)
            a = np.asarray(g) > 127
            a = np.roll(a, int(rng.uniform(-2, 2) * Q), 0)
            cols = np.where(a.any(0))[0]
            if len(cols):
                a = a[:, cols.min():cols.max() + 1]
                a = np.pad(a, ((0, 0), (0, max(1, size * Q // 14))))
            else:
                a = a[:, :max(1, size * Q // 3)]
            parts.append(a)
        m = np.concatenate(parts, 1)
    else:
        w = int(np.ceil(f.getlength(text))) + 4 * Q
        im = Image.new("L", (w, asc + desc + 2 * Q), 0)
        ImageDraw.Draw(im).text((Q, Q), text, font=f, fill=255)
        m = np.asarray(im) > 127
    if st.get("bold"):
        from scipy import ndimage
        m = ndimage.binary_dilation(m, iterations=st["bold"] * Q // 2)
    if squeeze != 1.0:
        im = Image.fromarray(m.astype(np.uint8) * 255)
        m = np.asarray(im.resize((max(1, round(im.width * squeeze)), im.height), Image.LANCZOS)) > 127
    ys, xs = np.where(m)
    if not len(ys):
        return np.zeros((Q, Q), bool)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def extra(st: dict) -> int:
    return 5 if st.get("bubble") else st.get("ring", 1) if (st.get("outline") or st.get("shadow")) else 0


def fit_line(text: str, st: dict, w: int, h: int) -> np.ndarray:
    e = extra(st)
    if "size" in st:
        sizes = [st["size"]]
    else:
        sizes = range(max(6, int(h * 1.6)), 5, -1)
    for size in sizes:
        for sq in (1.0, 0.95, 0.9, 0.85, 0.8):
            m = text_mask(text, st, size, sq)
            if m.shape[0] / Q + 2 * e <= h and m.shape[1] / Q + 2 * e <= w:
                return m
    if "size" in st:
        return text_mask(text, st, st["size"], 0.8)
    raise SystemExit(f"{text!r} does not fit {w}x{h}")


def fit_lines(lines, st: dict, w: int, h: int):
    e = extra(st)
    gap = 1 + 2 * e
    sizes = [st["size"]] if "size" in st else range(max(6, int(h * 1.6)), 5, -1)
    for size in sizes:
        for sq in (1.0, 0.95, 0.9, 0.85, 0.8, 0.75):
            ms = [text_mask(t, st, size, sq) for t in lines]
            hs = sum(m.shape[0] / Q for m in ms) + gap * (len(ms) - 1) + 2 * e
            if hs <= h and all(m.shape[1] / Q + 2 * e <= w for m in ms):
                return ms
    raise SystemExit(f"{lines!r} do not fit {w}x{h}")


def paint(rgb: np.ndarray, m: np.ndarray, st: dict, x: int, y: int):
    e = extra(st)
    pad = (e + 1) * Q
    mp = np.pad(m, pad)
    H, W = rgb.shape[:2]

    first = [True]

    def put(alpha, color, dx=0, dy=0):
        a = down(alpha.astype(float))
        if st.get("crisp") and first[0]:
            a = (a >= 0.5).astype(float)
        first[0] = False
        h, w = a.shape
        x0, y0 = x - e - 1 + dx, y - e - 1 + dy
        sx0, sy0 = max(0, -x0), max(0, -y0)
        x1, y1 = min(W, x0 + w), min(H, y0 + h)
        if x1 <= max(0, x0) or y1 <= max(0, y0):
            return
        a = a[sy0:sy0 + y1 - max(0, y0), sx0:sx0 + x1 - max(0, x0), None]
        c = np.asarray(color, float)
        if c.ndim == 3:
            c = c[sy0:sy0 + a.shape[0], sx0:sx0 + a.shape[1]]
        region = rgb[max(0, y0):y1, max(0, x0):x1]
        region[:] = region * (1 - a) + c * a
    if st.get("bubble"):
        inner, rim = st["bubble"]
        put(grow(mp, 5 * Q), rim)
        put(grow(mp, 4 * Q), inner)
    if st.get("shadow"):
        put(mp, st["shadow"], 1, 1)
    if st.get("outline"):
        put(grow(mp, Q * st.get("ring", 1)), st["outline"])
    top, bot = (np.asarray(c, float) for c in st["fill"])
    hh = mp.shape[0] // Q
    t = np.clip((np.arange(hh) - (e + 1)) / max(1, hh - 2 * (e + 1) - 1), 0, 1)[:, None, None]
    grad = np.broadcast_to(top * (1 - t) + bot * t, (hh, mp.shape[1] // Q, 3))
    put(mp, grad)


def clear(idx: np.ndarray, box):
    x0, y0, x1, y1 = box
    H, W = idx.shape
    sides = [idx[max(0, y0 - 1), x0:x1], idx[min(H - 1, y1), x0:x1],
             idx[y0:y1, max(0, x0 - 1)], idx[y0:y1, min(W - 1, x1)]]
    seen = np.zeros(256, int)
    total = np.zeros(256, int)
    for side in sides:
        n = np.bincount(side, minlength=256)
        seen += n >= len(side) * 0.15
        total += n
    keep = [v for v in range(256) if seen[v] >= 2]
    fill = max(keep, key=lambda v: total[v]) if keep else int(total.argmax())
    sub = idx[y0:y1, x0:x1]
    sub[~np.isin(sub, keep or [fill])] = fill


def place(m: np.ndarray, box, align: str, st: dict):
    x0, y0, x1, y1 = box
    e = extra(st)
    w, h = m.shape[1] / Q, m.shape[0] / Q
    if align == "left":
        x = x0 + e
    elif align == "right":
        x = x1 - e - w
    else:
        x = x0 + (x1 - x0 - w) / 2
    y = y0 + (y1 - y0 - h) / 2
    return int(round(x)), int(round(y))


def wrap(text: str, st: dict, width: int):
    f = ImageFont.truetype(str(config.font(st["font"])), st["size"])
    lines, cur = [], ""
    for para in text.split("\\n"):
        cur = ""
        for word in para.split():
            t = f"{cur} {word}".strip()
            if f.getlength(t) <= width or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def put_glyphs(idx: np.ndarray, rows, box, gap: int, text: str):
    cells = {}
    for (x, y, w, h), chars in rows:
        for k, ch in enumerate(chars):
            cell = idx[y:y + h, x + k * w:x + k * w + w].copy()
            bg = np.bincount(np.concatenate([cell[0], cell[-1], cell[:, 0], cell[:, -1]])).argmax()
            ink = cell != bg
            cols = np.where(ink.any(0))[0]
            if len(cols):
                cells[ch] = (cell[:, cols.min():cols.max() + 1], ink[:, cols.min():cols.max() + 1])
    space = max(1, rows[0][0][2] // 2)
    parts, width = [], 0
    for ch in text:
        if ch == " ":
            width += space
            continue
        if ch not in cells:
            raise SystemExit(f"glyphs: no {ch!r} in the font")
        parts.append((width, *cells[ch]))
        width += cells[ch][0].shape[1] + gap
    width -= gap
    x0, y0, x1, y1 = box
    h = parts[0][1].shape[0]
    if width > x1 - x0 or h > y1 - y0 + 1:
        print(f"  warning: glyphs {text!r} ({width}x{h}) larger than {box}")
    ox, oy = x0 + (x1 - x0 - width) // 2, y0 + (y1 - y0 - h) // 2
    for dx, cell, ink in parts:
        reg = idx[oy:oy + h, ox + dx:ox + dx + cell.shape[1]]
        reg[ink[:reg.shape[0], :reg.shape[1]]] = cell[:reg.shape[0], :reg.shape[1]][ink[:reg.shape[0], :reg.shape[1]]]


TOKEN = re.compile(r"\{(\w+)\}")
ICON_GAP = 2


def icon_line(text: str, st: dict, box, align: str):
    f = ImageFont.truetype(str(config.font(st["font"])), st["size"] * Q)
    asc, desc = f.getmetrics()
    parts = TOKEN.split(text)
    pos, draws, icons = 0.0, [], []
    for k, part in enumerate(parts):
        if k % 2:
            name = part.lower()
            if name not in ICONS:
                raise SystemExit(f"unknown icon {{{part}}} ({', '.join(ICONS)})")
            icons.append((name, pos / Q + ICON_GAP))
            pos += (ICONS[name][2] + 2 * ICON_GAP) * Q
        elif part:
            draws.append((pos, part))
            pos += f.getlength(part)
    im = Image.new("L", (int(np.ceil(pos)) + Q, asc + desc + 2 * Q), 0)
    d = ImageDraw.Draw(im)
    for dx, t in draws:
        d.text((dx, Q), t, font=f, fill=255)
    m = np.asarray(im) > 127
    rows = np.where(m.any(1))[0]
    if len(rows):
        m = m[rows.min():rows.max() + 1]
    width = pos / Q
    x0, y0, x1, y1 = box
    lx = x0 if align == "left" else x1 - width if align == "right" else x0 + (x1 - x0 - width) / 2
    lx = int(round(lx))
    ly = y0 + (y1 - y0 - m.shape[0] // Q) // 2
    iy = y0 + (y1 - y0 - 12) // 2 + 1
    return m, lx, ly, [(n, lx + int(round(ix)), iy) for n, ix in icons]


def render(name: str, spec: dict, src: Path, out: Path):
    idx, pal, dep = bmpimg._read_indexed(src)
    idx = idx.copy()
    used = np.unique(idx)
    for kind, box, style, align, pitch, text in spec["items"]:
        if kind == "erase" or (kind in ("box", "para", "line") and not spec.get("keep")):
            clear(idx, box)
    for box, font, gap, text in spec.get("glyphs", []):
        put_glyphs(idx, spec["fonts"][font], box, gap, text)
    P = np.array(pal, float)
    rgb = P[idx]
    base = rgb.copy()
    for kind, box, style, align, pitch, text in spec["items"]:
        st = style
        if kind == "box" and text:
            lines = text.split("\\n")
            if len(lines) == 1:
                m = fit_line(text, st, box[2] - box[0], box[3] - box[1])
                paint(rgb, m, st, *place(m, box, align, st))
            else:
                ms = fit_lines(lines, st, box[2] - box[0], box[3] - box[1])
                e = extra(st)
                gap = 1 + 2 * e
                total = sum(m.shape[0] // Q for m in ms) + gap * (len(ms) - 1)
                y = box[1] + (box[3] - box[1] - total) // 2
                for m in ms:
                    x, _ = place(m, box, align, st)
                    paint(rgb, m, st, x, y)
                    y += m.shape[0] // Q + gap
        elif kind == "line" and text:
            m, x, y, _ = icon_line(text, st, box, align)
            if x < box[0] or x + m.shape[1] // Q > box[2]:
                print(f"  warning: [{name}] line wider than {box}: {text!r}")
            paint(rgb, m, st, x, y)
        elif kind == "para" and text:
            x0, y0, x1, y1 = box
            for k, line in enumerate(wrap(text, st, x1 - x0 - 2 * extra(st))):
                lb = (x0, y0 + k * pitch, x1, y0 + k * pitch + pitch - 2)
                if lb[3] > y1 + 1:
                    print(f"  warning: [{name}] text runs past {box}: {line!r}")
                if line:
                    m = text_mask(line, st, st["size"])
                    x, _ = place(m, lb, align, st)
                    paint(rgb, m, st, x, lb[1] + (pitch - 2 - m.shape[0] // Q) // 2)
    new = nearest(rgb, P, used)
    same = np.abs(rgb - base).sum(2) < 1
    new[same] = idx[same]
    write(out, new, pal, dep)


PAGES, ICONS1, ICONS4 = 0x2BC6B0, 0x2BC710, 0x2BC738
TEXT_ROW = 80
DEFAULT_PAGES = {1: (16, 72), 2: (72, 142), 3: (142, 170), 4: (16, 72), 5: (72, 128), 6: (128, 170)}
ICONS = {"circle": (0, 64, 12, 12), "triangle": (12, 64, 12, 12), "square": (24, 64, 12, 12),
         "cross": (36, 64, 12, 12), "l1": (48, 64, 16, 12), "r1": (67, 64, 16, 12)}


def elf_offset(elf: bytes, va: int) -> int:
    phoff, phentsize, phnum = struct.unpack_from("<I", elf, 0x1C)[0], *struct.unpack_from("<HH", elf, 0x2A)
    for k in range(phnum):
        _, off, vaddr, _, filesz = struct.unpack_from("<5I", elf, phoff + k * phentsize)
        if vaddr <= va < vaddr + filesz:
            return off + va - vaddr
    raise SystemExit(f"{va:#x} is not in the executable")


def patch_elf(spec_path: Path, elf_in: Path, elf_out: Path):
    elf = bytearray(elf_in.read_bytes())
    patch_tables(spec_path, elf, elf_offset(elf, PAGES), elf_offset(elf, ICONS1), elf_offset(elf, ICONS4))
    elf_out.write_bytes(elf)
    print("shooter lady witch: how-to-play pages and icons written to the executable")


def patch_tables(spec_path: Path, elf: bytearray, po: int, i1: int, i4: int):
    sp = read_spec(spec_path).get("STG_STM_text")
    if sp:
        bands = {**DEFAULT_PAGES, **sp["pages"]}
        for kind, box, style, align, pitch, text in sp["items"]:
            if kind != "line":
                continue
            for name, x, y in icon_line(text, style, box, align)[3]:
                first = 1 if x < 256 else 4
                page = next((n for n in range(first, first + 3)
                             if bands[n][0] <= y < bands[n][1]), None)
                if page not in (1, 4):
                    raise SystemExit(f"{{{name}}} in {text!r}: the game only draws icons on "
                                     "pages 1 and 4")
                sp["icons"].append((page, name, x, y))
    if sp and (sp["pages"] or sp["icons"]):
        pages = [list(struct.unpack_from("<4i", elf, po + 16 * k)) for k in range(6)]
        for n, (y0, y1) in sp["pages"].items():
            if not 0 <= y0 < y1 <= 256 - TEXT_ROW:
                raise SystemExit(f"page {n}: rows {y0},{y1} are not inside the text image")
            pages[n - 1][1], pages[n - 1][3] = y0 + TEXT_ROW, y1 + TEXT_ROW
        for k, pg in enumerate(pages):
            struct.pack_into("<4i", elf, po + 16 * k, *pg)
        for page, at, count in ((1, i1, 6), (4, i4, 1)):
            got = [i for i in sp["icons"] if i[0] == page]
            if not got:
                continue
            if len(got) != count:
                raise SystemExit(f"page {page} takes exactly {count} icon(s), not {len(got)}")
            u0, v0, u1, v1 = pages[page - 1]
            left = (256 - 2 * (u1 - u0)) // 2
            top = (256 - (v1 - v0)) // 2
            x_base = 0 if page <= 3 else 256
            out = b""
            for _, name, x, y in got:
                sx, sy = left + x - x_base, top + y - (v0 - TEXT_ROW)
                if not (0 <= sx < 256 and 0 <= sy < 256):
                    raise SystemExit(f"icon {name} at {x},{y} is off the page {page}")
                out += bytes((sx, sy, *ICONS[name]))
            elf[at:at + len(out)] = out


def main(spec_path: Path, no_text: Path, out_dir: Path):
    spec = read_spec(spec_path)
    for name, sp in spec.items():
        render(name, sp, no_text / f"{name}.bmp", out_dir / f"{name}.bmp")
    print(f"{out_dir.name}: {len(spec)} images drawn from {spec_path.name}")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "elf":
        patch_elf(*(Path(a) for a in sys.argv[2:]))
    elif len(sys.argv) == 4:
        main(*(Path(a) for a in sys.argv[1:]))
    else:
        print(__doc__)
        raise SystemExit(1)
