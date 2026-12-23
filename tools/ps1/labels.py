"""English sprite labels for the PS1 graphics (BANK sheets + PTN_ patterns, see gfx.py).

    python labels.py build ITEMS_DIR TSV OUT_DIR [PREVIEW_DIR]

TSV columns: key  ja  en  opts
  key  = PAK/ITEM/SUB/PATTERN (e.g. 002/0010/0/1); en "<keep>" or empty = untouched.
  en   = text; "|" breaks the line.
  opts = space-separated k=v: clut=N (4bpp palette used to sample colours, default 0),
         w=N (max width, default the original's), align=l|c|r (default l),
         font=pc|label|chalk|mono (pc = the PC PSE's FONTEX24 letters, the default), size=N
         (pc: ink height in px), outline=0|1, condense=0.6 (narrowest x scale),
         dy=N (vertical nudge), fill=RRGGBB, edge=RRGGBB; pc font: aspect=1|2 (sprite pixel
         width on screen, default measured from the Japanese), shade=RRGGBB|edge (shadow colour,
         default the darkest the original used); over=1: lettering over a picture, wiped
         and redrawn (outlined) in place; keep=x0,y0,x1,y1/.. text=x0,y0,x1,y1/..: icons
         kept, line k drawn over text box k; span=1: keep the original's horizontal extent
         (clear end dots; for menus the game centres on it); pal8=N: 8-bit sheets drawn with palette N; tiles=1|0 (cut into 16x16 tiles; default
         when the original is made of 16x16 tiles: some screens clip other piece sizes).
The label keeps the original's anchor. Its colours are sampled from the original (fill =
the most common inner colour, edge = the most common colour touching the background) and
every pixel becomes the nearest colour among the indices the original label used, so the
sheet's palette never changes. The new label is cut into pieces that go into sheet space
no longer used by any pattern; pieces that are all background are left out when the
background index is transparent.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
import gfx
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

PC_FONT = config.PC_FONT
PC_TOP, PC_ROWS = 2, 23
PC_CAP = 20
_pc = None


def pc_line(text: str) -> tuple[np.ndarray, np.ndarray]:
    global _pc
    if _pc is None:
        _pc = PC_FONT.read_bytes()
    let, sha = [], []
    def add(a, b):
        let.append(a)
        sha.append(b)
    for ch in text:
        if ch == " " or not 0x21 <= ord(ch) <= 0x7E:
            add(np.zeros((PC_ROWS, 6)), np.zeros((PC_ROWS, 6)))
            continue
        t = np.frombuffer(_pc, np.uint8, 27 * 15, 7023 * 27 * 27 + (ord(ch) - 0x21) * 27 * 15).reshape(27, 15)
        l = (t >> 4).astype(np.float64)[PC_TOP:PC_TOP + PC_ROWS] / 15
        sh = (t & 15).astype(np.float64)[PC_TOP:PC_TOP + PC_ROWS] / 15
        ink = np.where((np.maximum(l, sh) >= 0.25).any(0))[0]
        if len(ink):
            add(l[:, ink[0]:ink[-1] + 1], sh[:, ink[0]:ink[-1] + 1])
        else:
            add(np.zeros((PC_ROWS, 4)), np.zeros((PC_ROWS, 4)))
        add(np.zeros((PC_ROWS, 1)), np.zeros((PC_ROWS, 1)))
    if not let:
        return np.zeros((PC_ROWS, 1)), np.zeros((PC_ROWS, 1))
    return np.concatenate(let, 1), np.concatenate(sha, 1)


def _dilate(m: np.ndarray, r: int) -> np.ndarray:
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + r:
                sh = np.zeros_like(m)
                ys, ye = max(dy, 0), m.shape[0] + min(dy, 0)
                xs, xe = max(dx, 0), m.shape[1] + min(dx, 0)
                sh[ys:ye, xs:xe] = m[ys - dy:ye - dy, xs - dx:xe - dx]
                out |= sh
    return out


def render_pc(text: str, h_ink: int, max_w: int, fill, shade, opts: dict) -> Image.Image:
    import vwf_font
    lines = text.split("|")
    lh = h_ink if len(lines) == 1 else max(6, (h_ink - (len(lines) - 1)) // len(lines))
    cap = int(opts.get("size", min(round(vwf_font.ROWS * PC_CAP / PC_ROWS), lh)))
    full = cap * PC_ROWS / PC_CAP
    rows = round(full)
    asp = float(opts.get("aspect", 1.0)) * float(opts.get("xscale", 1.0))
    def scale(a, w):
        return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, rows), Image.LANCZOS)) / 255
    parts = []
    for t in lines:
        l, sh = pc_line(t)
        w = max(1, round(l.shape[1] * cap / PC_CAP * asp))
        parts.append((scale(l, w), scale(sh, w)))
    tw = max(p[0].shape[1] for p in parts)
    H = rows * len(lines) + (len(lines) - 1)
    img = np.zeros((H, tw, 4))
    for k, (l, sh) in enumerate(parts):
        y = k * (rows + 1)
        x = (tw - l.shape[1]) // 2 if opts.get("align", "l") == "c" and len(lines) > 1 else 0
        reg = img[y:y + rows, x:x + l.shape[1]]
        a = np.clip(sh * 1.5, 0, 1)[..., None]
        reg[..., :3] = np.array(shade, float) * a
        reg[..., 3:] = a
        b = np.clip((l - 0.15) / 0.5, 0, 1)[..., None]
        reg[..., :3] = np.array(fill, float) * b + reg[..., :3] * (1 - b)
        reg[..., 3:] = b + reg[..., 3:] * (1 - b)
    rgb = img[..., :3] / np.maximum(img[..., 3:], 1e-6)
    out = np.concatenate([rgb, img[..., 3:] * 255], -1)
    im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")
    m = np.asarray(im)[..., 3] >= 128
    if m.any():
        ys, xs = np.where(m.any(1))[0], np.where(m.any(0))[0]
        im = im.crop((xs[0], ys[0], xs[-1] + 1, im.height))
    if im.width > max_w:
        cx = max_w / im.width
        if cx < float(opts.get("condense", 0.6)) and cap > 5:
            return render_pc(text, h_ink, max_w, fill, shade, dict(opts, size=str(cap - 1)))
        im = im.resize((max_w, im.height), Image.LANCZOS)
    return im


FONTS = {
    "label": "Happiness.OTF",
    "chalk": "03_FOT-HummingStd-D.otf",
    "mono": "DejaVuSans-Bold.ttf",
}


def pattern_index(bank: bytes, ps: list[dict]):
    px = gfx.sheet(bank)
    x0 = min(p["x"] for p in ps)
    y0 = min(p["y"] for p in ps)
    x1 = max(p["x"] + p["w"] for p in ps)
    y1 = max(p["y"] + p["h"] for p in ps)
    im = np.full((y1 - y0, x1 - x0), -1, np.int32)
    for p in ps:
        r, c = gfx.part_rows(bank, p)
        t = px[r:r + p["h"], c:c + p["w"]].astype(np.int32)
        dst = im[p["y"] - y0:p["y"] - y0 + t.shape[0], p["x"] - x0:p["x"] - x0 + t.shape[1]]
        m = (dst < 0) | (t != 0)
        dst[m] = t[m]
    return im, (x0, y0)


def _neighbours_bg(mask_bg: np.ndarray) -> np.ndarray:
    m = mask_bg.copy()
    m[1:] |= mask_bg[:-1]
    m[:-1] |= mask_bg[1:]
    m[:, 1:] |= mask_bg[:, :-1]
    m[:, :-1] |= mask_bg[:, 1:]
    return m


def style(im: np.ndarray, rgb: np.ndarray):
    border = np.concatenate([im[0], im[-1], im[:, 0], im[:, -1]])
    border = border[border >= 0]
    bg = Counter(border.tolist()).most_common(1)[0][0] if len(border) else 0
    dark_idx = [i for i in range(len(rgb)) if int(rgb[i].sum()) < 40 and i != bg]
    cov = im >= 0
    dark = cov & np.isin(im, dark_idx)
    ink = cov & (im != bg) & ~dark
    if not ink.any():
        ink, dark = cov & (im != bg), np.zeros_like(cov)
    shadow = outer = None
    if dark.sum() > 4:
        def frac(dx, dy):
            src = np.zeros_like(ink)
            ys, ye = max(dy, 0), im.shape[0] + min(dy, 0)
            xs, xe = max(dx, 0), im.shape[1] + min(dx, 0)
            src[ys:ye, xs:xe] = ink[ys - dy:ye - dy, xs - dx:xe - dx]
            return (dark & src).sum() / dark.sum()
        best = max(((frac(dx, dy), (dx, dy)) for dx, dy in ((1, 1), (1, 0), (0, 1), (2, 2), (2, 1), (1, 2))), key=lambda t: t[0])
        sc = tuple(int(v) for v in rgb[Counter(im[dark].tolist()).most_common(1)[0][0]])
        if best[0] > 0.5 and frac(-best[1][0], -best[1][1]) < 0.35:
            shadow = (sc, best[1])
        else:
            outer = sc
    out = ~ink
    edge = ink & _neighbours_bg(out)
    inner = ink & ~edge
    def mode(m):
        if not m.any():
            return None
        return tuple(int(v) for v in Counter(map(tuple, rgb[np.maximum(im[m], 0)].tolist())).most_common(1)[0][0])
    ed = mode(edge)
    fill = None
    for m in (inner, ink):
        if m.any():
            cs = Counter(map(tuple, rgb[np.maximum(im[m], 0)].tolist()))
            far = [c for c, _ in cs.most_common() if ed is None or abs(lum(c) - lum(ed)) > 40]
            if far:
                fill = tuple(int(v) for v in far[0])
                break
    if fill is None:
        fill = ed or (255, 255, 255)
    runs = []
    if ed is not None and fill != ed:
        lm = np.array([lum(c) for c in rgb[np.maximum(im, 0)].reshape(-1, 3)]).reshape(im.shape)
        close = ink & (np.abs(lm - lum(ed)) <= 40)
        for row_o, row_c in zip(out, close):
            n = None
            for o, c in zip(row_o, row_c):
                if o:
                    n = 0
                elif n is not None and c:
                    n += 1
                else:
                    if n:
                        runs.append(n)
                    n = None
    thick = int(np.median(runs)) if runs else 0
    rows = np.where(ink.any(1))[0]
    used = sorted(set(im[ink | dark].tolist()))
    return dict(bg=bg, fill=fill, edge=ed, shadow=shadow, outer=outer, rows=(rows.min(), rows.max()) if len(rows) else (0, im.shape[0] - 1),
                used=used, thick=thick)


def lum(c) -> float:
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def render_text(text: str, h_ink: int, max_w: int, fill, edge, opts: dict, shadow=None, outer=None) -> Image.Image:
    if opts.get("font", "pc") == "pc":
        dark = [c for c in (opts.get("_dark"), shadow and shadow[0], outer, edge) if c is not None]
        shade = min(dark, key=lum) if dark else (0, 0, 0)
        if opts.get("shade") == "edge" and edge is not None:
            shade = edge
        elif len(opts.get("shade", "")) == 6:
            shade = tuple(int(opts["shade"][i:i + 2], 16) for i in (0, 2, 4))
        elif "_shade" in opts:
            shade = opts["_shade"]
        return render_pc(text, h_ink, max_w, fill, shade, opts)
    font_path = str(config.font(FONTS[opts.get("font", "label")]))
    outline = int(opts.get("outline", 1 if edge is not None and abs(lum(fill) - lum(edge)) > 40 else 0))
    lines = text.split("|")
    lh = h_ink if len(lines) == 1 else max(8, (h_ink - (len(lines) - 1)) // len(lines))
    size = int(opts.get("size", lh + 6))
    min_cx = float(opts.get("condense", 0.6))
    while True:
        font = ImageFont.truetype(font_path, size)
        sw = outline
        ow = sw + 1 if outer is not None else sw
        mt, mb = font.getbbox("Hg", stroke_width=ow)[1::2]
        if mb - mt <= lh + 1 or size <= 6:
            break
        size -= 1
    widths = [font.getbbox(t, stroke_width=ow) for t in lines]
    tw = max(b[2] - b[0] for b in widths) + 1
    th = (mb - mt) * len(lines) + (len(lines) - 1)
    sdx, sdy = shadow[1] if shadow else (0, 0)
    im = Image.new("RGBA", (tw + 2 + sdx, th + 1 + sdy))
    d = ImageDraw.Draw(im)
    for k, (t, b) in enumerate(zip(lines, widths)):
        y = k * (mb - mt + 1) - mt
        x = (tw - (b[2] - b[0])) // 2 - b[0] if opts.get("align", "l") == "c" and len(lines) > 1 else -b[0]
        if shadow:
            d.text((x + sdx, y + sdy), t, font=font, fill=tuple(shadow[0]) + (255,), stroke_width=ow,
                   stroke_fill=tuple(shadow[0]) + (255,))
        if outer is not None:
            d.text((x, y), t, font=font, fill=tuple(outer) + (255,), stroke_width=ow,
                   stroke_fill=tuple(outer) + (255,))
    for k, (t, b) in enumerate(zip(lines, widths)):
        y = k * (mb - mt + 1) - mt
        x = (tw - (b[2] - b[0])) // 2 - b[0] if opts.get("align", "l") == "c" and len(lines) > 1 else -b[0]
        if sw:
            d.text((x, y), t, font=font, fill=tuple(fill) + (255,), stroke_width=sw,
                   stroke_fill=tuple(edge) + (255,))
        else:
            d.text((x, y), t, font=font, fill=tuple(fill) + (255,))
    bbox = im.getbbox() or (0, 0, 1, 1)
    im = im.crop((bbox[0], 0, bbox[2], im.height))
    if im.width > max_w:
        cx = max_w / im.width
        if cx < min_cx and size > 6:
            o = dict(opts, size=str(size - 1))
            return render_text(text, h_ink, max_w, fill, edge, o, shadow, outer)
        im = im.resize((max_w, im.height), Image.LANCZOS)
    return im


def quantise(img: Image.Image, rgb: np.ndarray, used: list[int], bg: int) -> np.ndarray:
    a = np.asarray(img).astype(np.int32)
    out = np.full(a.shape[:2], bg, np.int32)
    cand = np.array(used)
    pal = rgb[cand].astype(np.int32)
    m = a[..., 3] >= 128
    if m.any():
        d = ((a[m][:, None, :3] - pal[None]) ** 2).sum(-1)
        out[m] = cand[d.argmin(1)]
    return out


def glyph_ratio(im: np.ndarray, rgb: np.ndarray, ja: str) -> float | None:
    n = len([c for c in ja if not c.isspace() and c != "|"])
    nl = ja.count("|") + 1
    st = style(im, rgb[:, :3].astype(np.int32))
    t0, t1 = st["rows"]
    cols = np.where(((im >= 0) & (im != st["bg"])).any(0))[0]
    if not n or not len(cols):
        return None
    return (cols[-1] - cols[0] + 1) * nl * nl / n / (t1 - t0 + 1)


def label_canvas(im: np.ndarray, rgb: np.ndarray, en: str, opts: dict, fit: bool = False, shift: bool = False):
    st = style(im, rgb[:, :3].astype(np.int32))
    bg, fill, edge, (t0, t1), used, thick = st["bg"], st["fill"], st["edge"], st["rows"], st["used"], st["thick"]
    if "fill" in opts:
        fill = tuple(int(opts["fill"][i:i + 2], 16) for i in (0, 2, 4))
    if "edge" in opts:
        edge = tuple(int(opts["edge"][i:i + 2], 16) for i in (0, 2, 4))
    shadow = None if opts.get("shadow") == "0" else st["shadow"]
    max_w = int(opts.get("w", im.shape[1]))
    o = dict({"outline": str(min(thick, 3)) if thick and fill != edge else "0"}, **opts)
    if o.get("font", "pc") == "pc":
        cs = [tuple(int(v) for v in rgb[i][:3]) for i in used if i != bg]
        o["_dark"] = min(cs, key=lum) if cs else (0, 0, 0)
        if "fill" not in opts and cs:
            fill = max(cs, key=lum)
    timg = render_text(en, t1 - t0 + 1, max_w, fill, edge, o, shadow, None if opts.get("outer") == "0" else st["outer"])
    if "_shade" in opts and "shade" not in opts:
        ok = [i for i in range(len(rgb)) if i != bg and (len(rgb[i]) < 4 or rgb[i][3])]
        used = used + [min(ok, key=lambda i: sum((int(rgb[i][j]) - opts["_shade"][j]) ** 2 for j in range(3)))]
    q = quantise(timg, rgb[:, :3].astype(np.int32), used + [bg], bg)
    th, tw = q.shape
    al = opts.get("align", "l")
    ink = np.where(((im >= 0) & (im != bg)).any(0))[0]
    cx = (ink[0] + ink[-1] + 1) / 2 if ink.size else im.shape[1] / 2
    ox = 0 if al == "l" else round(cx - tw / 2) if al == "c" else im.shape[1] - tw
    dx = min(ox, 0) if shift else 0
    ox = max(ox, 0)
    oy = max(0, t0 + int(opts.get("dy", 0)))
    W = max(im.shape[1] if ((rgb[bg][3] and rgb[bg][:3].any()) or fit) else 0, ox + tw)
    canvas = np.full((max(im.shape[0], oy + th), max(W, 1)), bg, np.int32)
    canvas[oy:oy + th, ox:ox + tw] = q
    return (canvas, dx) if shift else canvas

def keep_canvas(im: np.ndarray, rgb: np.ndarray, en: str, opts: dict) -> np.ndarray:
    st = style(im, rgb[:, :3].astype(np.int32))
    bg = st["bg"]
    canvas = np.full(im.shape, bg, np.int32)
    box = lambda v: [tuple(int(n) for n in b.split(",")) for b in v.split("/")]
    for x0, y0, x1, y1 in box(opts["keep"]):
        canvas[y0:y1, x0:x1] = np.where(im[y0:y1, x0:x1] < 0, bg, im[y0:y1, x0:x1])
    texts = box(opts["text"])
    for line, (x0, y0, x1, y1) in zip(en.split("|"), texts):
        sub = np.where(im[y0:y1, x0:x1] < 0, bg, im[y0:y1, x0:x1])
        o = {k: v for k, v in opts.items() if k not in ("keep", "text", "align")}
        c = label_canvas(sub, rgb, line, dict(o, w=str(im.shape[1] - x0)), fit=True)
        h, w = min(c.shape[0], im.shape[0] - y0), min(c.shape[1], im.shape[1] - x0)
        reg = canvas[y0:y0 + h, x0:x0 + w]
        m = c[:h, :w] != bg
        reg[m] = c[:h, :w][m]
    return canvas


def over_canvas(im: np.ndarray, rgb: np.ndarray, en: str, opts: dict, trans: list[int]) -> np.ndarray:
    tidx = trans[0] if trans else 0
    canvas = np.where(im < 0, tidx, im).astype(np.int32)
    solid = (im >= 0) & ~np.isin(im, trans)
    c = rgb[np.clip(canvas, 0, len(rgb) - 1), :3].astype(np.float64)
    mx, mn = c.max(-1), c.min(-1)
    letters = solid & (mx - mn > int(opts.get("chroma", 90))) & (mx > 120)
    vivid = mx - mn > int(opts.get("chroma", 90))
    text = solid & _dilate(letters | (solid & (vivid | (mx > 150)) & _dilate(letters, 3)), 1)
    if not text.any():
        raise SystemExit(f"over: no lettering found for {en!r}")
    ys, xs = np.where(text)
    fill = Counter(map(tuple, c[letters].astype(int).tolist())).most_common(1)[0][0]
    edge = tuple(int(v) for v in c[text & ~letters].max(0)) if (text & ~letters).any() else (255, 255, 255)
    used = sorted(set(canvas[solid].tolist()))
    plain = sorted(set(canvas[solid & ~text & ~vivid].tolist())) or used
    out = canvas.copy()
    col, known = c.copy(), solid & ~text
    todo = text.copy()
    while todo.any():
        acc, n = np.zeros_like(col), np.zeros(col.shape[:2])
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            k = np.roll(np.roll(known, dy, 0), dx, 1)
            acc += np.roll(np.roll(col, dy, 0), dx, 1) * k[..., None]
            n += k
        new = todo & (n > 0)
        if not new.any():
            break
        col[new] = acc[new] / n[new][:, None]
        known |= new
        todo &= ~new
    cand = rgb[plain, :3].astype(np.float64)
    for y, x in zip(*np.where(text & known)):
        out[y, x] = plain[int(((cand - col[y, x]) ** 2).sum(1).argmin())]
    t0, t1 = ys.min(), ys.max()
    x0, x1 = xs.min(), xs.max()
    o = dict(opts)
    o.setdefault("size", str(max(5, round((t1 - t0 + 1) / max(1, en.count("|") + 1) * 0.6))))
    img = render_pc(en, t1 - t0 + 1, x1 - x0 + 1, fill, (0, 0, 0), dict(o, align="c"))
    a = np.asarray(img).astype(np.int32)
    let = (a[..., 3] >= 128) & ((a[..., :3] - np.array(fill)) ** 2).sum(-1).__lt__(60 ** 2)
    ring = _dilate(let, 1) & ~let
    h, w = let.shape
    oy = (t0 + t1 + 1 - h) // 2 + int(opts.get("dy", 0))
    ox = (x0 + x1 + 1 - w) // 2
    cand = rgb[used, :3].astype(np.int32)
    pick = lambda col: used[int(((cand - np.array(col)) ** 2).sum(1).argmin())]
    for m, col in ((ring, edge), (let, fill)):
        yy, xx = np.where(m)
        yy, xx = yy + oy, xx + ox
        k = (yy >= 0) & (yy < out.shape[0]) & (xx >= 0) & (xx < out.shape[1])
        k &= solid[yy.clip(0, out.shape[0] - 1), xx.clip(0, out.shape[1] - 1)]
        out[yy[k], xx[k]] = pick(col)
    return out


def text_clusters(im: np.ndarray, trans: list[int], gap: int = 4):
    from skimage.measure import label as cc_label, regionprops
    solid = (im >= 0) & ~np.isin(im, trans)
    if not solid.any():
        return [], solid, None
    bgc = Counter(im[solid].tolist()).most_common(1)[0][0]
    text = solid & (im != bgc)
    lab0 = cc_label(text, connectivity=2)
    for r in regionprops(lab0):
        y0, x0, y1, x1 = r.bbox
        if y1 - y0 > 24 and x1 - x0 <= 6:
            text[lab0 == r.label] = False
    grow = text.copy()
    for d in range(1, gap + 1):
        grow[:, d:] |= text[:, :-d]
        grow[:, :-d] |= text[:, d:]
    lab = cc_label(grow, connectivity=1)
    out = []
    for r in regionprops(lab):
        y0, x0, y1, x1 = r.bbox
        out.append(((y0, x0, y1, x1), (lab[y0:y1, x0:x1] == r.label) & text[y0:y1, x0:x1]))
    return out, solid, bgc


def find_all(im: np.ndarray, ref: np.ndarray, mask: np.ndarray):
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return []
    v0 = ref[ys[0], xs[0]]
    cand = np.argwhere(im == v0) - (ys[0], xs[0])
    h, w = ref.shape
    out = []
    for y, x in cand:
        if y < 0 or x < 0 or y + h > im.shape[0] or x + w > im.shape[1]:
            continue
        if (im[y + ys, x + xs] == ref[ys, xs]).all():
            out.append((y, x))
    return out


class Packer:
    def __init__(self, bank: bytes, keep_parts: list[dict], free_parts: list[dict], transparent: int | None, empty=()):
        self.bank = bank
        self.px = gfx.sheet(bank).astype(np.uint8)
        self.rows = self.px.shape[0]
        self.pages = gfx.pages(bank)
        self.occ = np.zeros(self.px.shape, bool)
        for p in keep_parts:
            r, c = gfx.part_rows(bank, p)
            self.occ[r:r + p["h"], c:c + p["w"]] = True
        for p in free_parts:
            r, c = gfx.part_rows(bank, p)
            m = ~self.occ[r:r + p["h"], c:c + p["w"]]
            self.px[r:r + p["h"], c:c + p["w"]][m] = 0
        self.transparent = transparent
        self.empty = np.array(sorted(set(empty) | ({transparent} if transparent is not None else set())), np.int32)
        self.tiles = {}
        self.whole = {}
        for p in keep_parts:
            r, c = gfx.part_rows(bank, p)
            t = self.px[r:r + p["h"], c:c + p["w"]]
            self.whole.setdefault((p["w"], p["h"], t.tobytes()), (p["w0"] & 0x7F, p["u"], p["v"]))
        for p in keep_parts:
            r, c = gfx.part_rows(bank, p)
            pg = p["w0"] & 0x7F
            for ty in range(0, p["h"] - 15, 16):
                for tx in range(0, p["w"] - 15, 16):
                    t = self.px[r + ty:r + ty + 16, c + tx:c + tx + 16]
                    self.tiles.setdefault(t.tobytes(), (pg, p["u"] + tx, p["v"] + ty))

    def find(self, h: int, w: int, align: int = 1):
        if align > 1:
            r = self._find(h, w, align)
            if r is not None:
                return r
        return self._find(h, w, 1)

    def _find(self, h: int, w: int, align: int):
        for pg, (first, n, v0) in enumerate(self.pages):
            if h > n or w > 240:
                continue
            occ = self.occ[first:first + n].astype(np.int32)
            s = np.zeros((n + 1, 241), np.int32)
            s[1:, 1:] = occ.cumsum(0).cumsum(1)
            area = s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]
            ys, xs = np.nonzero(area == 0)
            if align > 1:
                keep = (ys % align == 0) & (xs % align == 0)
                ys, xs = ys[keep], xs[keep]
            if len(ys):
                k = np.lexsort((xs, ys))[0]
                return pg, first + ys[k], xs[k], v0, first
        return None

    def place_tiles(self, img: np.ndarray, x0: int, y0: int, w0: int, w1: int) -> list[dict]:
        H, W = img.shape
        pad = np.full(((H + 15) // 16 * 16, (W + 15) // 16 * 16), self.transparent if self.transparent is not None else img[0, 0], np.uint8)
        pad[:H, :W] = img
        out = []
        for ty in range(0, pad.shape[0], 16):
            for tx in range(0, pad.shape[1], 16):
                t = pad[ty:ty + 16, tx:tx + 16]
                if len(self.empty) and np.isin(t, self.empty).all():
                    continue
                key = t.tobytes()
                if key not in self.tiles:
                    spot = self.find(16, 16, 16)
                    if spot is None:
                        raise RuntimeError("sheet full")
                    pg, r, c, v0, first = spot
                    self.px[r:r + 16, c:c + 16] = t
                    self.occ[r:r + 16, c:c + 16] = True
                    self.tiles[key] = (pg, 8 + c, v0 + r - first)
                pg, u, v = self.tiles[key]
                out.append(dict(w0=w0 & 0x7F80 | pg, w1=w1, x=x0 + tx, y=y0 + ty, u=u, v=v, w=16, h=16))
        return out or self.dot(img, x0, y0, w0, w1)

    def dot(self, img: np.ndarray, x0: int, y0: int, w0: int, w1: int) -> list[dict]:
        pg, r, c, v0, first = self.find(1, 1)
        self.px[r, c] = img[0, 0]
        self.occ[r, c] = True
        return [dict(w0=w0 & 0x7F80 | pg, w1=w1, x=x0, y=y0, u=8 + c, v=v0 + r - first, w=1, h=1)]

    def place_geom(self, img: np.ndarray, x0: int, y0: int, old: list[dict]) -> list[dict]:
        out = []
        for p in old:
            t = img[p["y"] - y0:p["y"] - y0 + p["h"], p["x"] - x0:p["x"] - x0 + p["w"]]
            if t.shape != (p["h"], p["w"]):
                full = np.full((p["h"], p["w"]), self.transparent or 0, np.uint8)
                full[:t.shape[0], :t.shape[1]] = t
                t = full
            if len(self.empty) and np.isin(t, self.empty).all():
                continue
            key = (p["w"], p["h"], t.tobytes())
            if key not in self.whole:
                spot = self.find(p["h"], p["w"], 16)
                if spot is None:
                    raise RuntimeError("sheet full")
                pg, r, c, v0, first = spot
                self.px[r:r + p["h"], c:c + p["w"]] = t
                self.occ[r:r + p["h"], c:c + p["w"]] = True
                self.whole[key] = (pg, 8 + c, v0 + r - first)
            pg, u, v = self.whole[key]
            out.append(dict(p, w0=p["w0"] & 0x7F80 | pg, u=u, v=v))
        return out

    def tile_cost(self, img: np.ndarray) -> int:
        H, W = img.shape
        pad = np.zeros(((H + 15) // 16 * 16, (W + 15) // 16 * 16), np.uint8)
        pad[:H, :W] = img
        seen, n = set(), 0
        for ty in range(0, pad.shape[0], 16):
            for tx in range(0, pad.shape[1], 16):
                t = pad[ty:ty + 16, tx:tx + 16]
                if len(self.empty) and np.isin(t, self.empty).all():
                    continue
                k = t.tobytes()
                if k not in self.tiles and k not in seen:
                    seen.add(k)
                    n += 256
        return n

    def place(self, img: np.ndarray, x0: int, y0: int, w0: int, w1: int) -> list[dict]:
        ne = ~np.isin(img, self.empty) if len(self.empty) else np.ones(img.shape, bool)
        rect = int(ne.any(1).sum()) * int(ne.any(0).sum())
        if img.shape[0] > 48 or self.tile_cost(img) < rect * 0.8:
            return self.place_tiles(img, x0, y0, w0, w1)
        saved = (self.px.copy(), self.occ.copy())
        try:
            return self._place(img, x0, y0, w0, w1)
        except RuntimeError:
            self.px, self.occ = saved
            return self.place_tiles(img, x0, y0, w0, w1)

    def _place(self, img: np.ndarray, x0: int, y0: int, w0: int, w1: int) -> list[dict]:
        parts = []
        H, W = img.shape
        pieces = [(0, 0, H, W)]
        out = []
        while pieces:
            y, x, h, w = pieces.pop(0)
            sub = img[y:y + h, x:x + w]
            if len(self.empty) and np.isin(sub, self.empty).all():
                continue
            if len(self.empty):
                ne = ~np.isin(sub, self.empty)
                rr = np.where(ne.any(1))[0]
                cc = np.where(ne.any(0))[0]
                y, x = y + rr[0], x + cc[0]
                h, w = rr[-1] - rr[0] + 1, cc[-1] - cc[0] + 1
                sub = img[y:y + h, x:x + w]
            spot = self.find(h, w) if w <= 240 else None
            if spot is None:
                if w > 8:
                    half = (w // 2 + 7) & ~7 if w > 16 else w // 2
                    pieces[:0] = [(y, x, h, half), (y, x + half, h, w - half)]
                    continue
                if h > 8:
                    pieces[:0] = [(y, x, h // 2, w), (y + h // 2, x, h - h // 2, w)]
                    continue
                raise RuntimeError("sheet full")
            pg, r, c, v0, first = spot
            self.px[r:r + h, c:c + w] = sub
            self.occ[r:r + h, c:c + w] = True
            out.append(dict(w0=w0 & 0x7F80 | pg, w1=w1, x=x0 + x, y=y0 + y, u=8 + c, v=v0 + r - first, w=w, h=h))
        return out or self.dot(img, x0, y0, w0, w1)

    def bank_bytes(self) -> bytes:
        return gfx.set_sheet(self.bank, self.px)


def parse_opts(s: str) -> dict:
    return dict(kv.split("=", 1) for kv in s.split() if "=" in kv)


def load_tsv(path: str) -> dict:
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#") or line.startswith("key\t"):
            continue
        f = line.split("\t") + ["", "", ""]
        key, ja, en, opts = f[0], f[1], f[2], f[3]
        if en and en != "<keep>":
            rows[key] = (ja, en, parse_opts(opts))
    return rows


def translate_sub(sub: gfx.Sub, pal_cols, todo: dict, previews: list | None, tag: str, refdefs: dict | None = None) -> None:
    bank = sub.get("BANK")[0]
    ptn = sub.get("PTN_")[0]
    pats = gfx.patterns(ptn)
    depth = gfx.H(bank, 4)
    pal = gfx.palette(pal_cols)
    replaced = set(todo)
    keep = [p for k, ps in enumerate(pats) if k not in replaced for p in ps]
    free = [p for k in replaced for p in pats[k]]
    jobs = []
    transparent_votes = []
    refs = []
    for (rk, rn), (rja, ren, ropts) in sorted((refdefs or {}).items()):
        depth_rgb = pal[np.minimum(np.arange(256 if depth else 16), len(pal) - 1)]
        rim, _ = pattern_index(bank, pats[rk])
        rtrans = [i for i in range(len(depth_rgb)) if depth_rgb[i][3] == 0 or not depth_rgb[i][:3].any()]
        cl = text_clusters(rim, rtrans)[0]
        (y0, x0, y1, x1), m = cl[rn]
        refs.append((rim[y0:y1, x0:x1], m, ren, ropts))
    ratios = []
    for k, (ja, en, opts) in todo.items():
        if en not in ("<blank>", "<refs>") and "cells" not in opts:
            im, _ = pattern_index(bank, pats[k])
            r = glyph_ratio(im, pal[np.minimum(np.arange(256 if depth else 16), len(pal) - 1)], ja)
            if r is not None and r >= 0.9:
                ratios.append(r)
    sheet_aspect = "1" if ratios and float(np.median(ratios)) < 1.3 else "2"
    def label_rgb(im, opts):
        if depth == 0 and "clut" not in opts:
            idx = np.unique(im[im >= 0])
            best = (-1, 0)
            for c in range(max(1, len(pal) // 16)):
                cols = pal[np.minimum(idx + 16 * c, len(pal) - 1)]
                n = len({tuple(x) for x in cols.tolist()})
                if n > best[0]:
                    best = (n, c)
            clut = best[1]
        else:
            clut = int(opts.get("clut", 0)) if depth == 0 else 0
        base = 16 * clut if depth == 0 else 256 * int(opts.get("pal8", 0))
        return pal[np.minimum(np.arange(256 if depth else 16) + base, len(pal) - 1)]

    darks = []
    for k, (ja, en, opts) in todo.items():
        if en in ("<blank>", "<refs>") or opts.get("font", "pc") != "pc" or "shade" in opts:
            continue
        im, _ = pattern_index(bank, pats[k])
        prgb = label_rgb(im, opts)
        st = style(im, prgb[:, :3].astype(np.int32))
        darks += [tuple(int(v) for v in prgb[i][:3]) for i in st["used"] if i != st["bg"] and i >= 0]
    uni = min(darks, key=lum) if darks else None

    for k, (ja, en, opts) in sorted(todo.items()):
        im, (x0, y0) = pattern_index(bank, pats[k])
        rgb = label_rgb(im, opts)
        if uni is not None and "shade" not in opts and opts.get("font", "pc") == "pc":
            opts = dict(opts, _shade=uni)
        trans = [i for i in range(len(rgb)) if rgb[i][3] == 0 or not rgb[i][:3].any()]
        if en == "<blank>":
            canvas = np.full((1, 1), trans[0] if trans else 0, np.int32)
            transparent_votes.append(trans[0] if trans else None)
        elif en == "<refs>":
            tidx = trans[0] if trans else 0
            canvas = np.where(im < 0, tidx, im).astype(np.int32)
            done = np.zeros(im.shape, bool)
            solid = (im >= 0) & ~np.isin(im, trans)
            for ref, mask, ten, ropts in sorted(refs, key=lambda r: -int(r[1].sum())):
                for y, x in find_all(im, ref, mask):
                    h, w = ref.shape
                    if done[y:y + h, x:x + w][mask].any():
                        continue
                    bgc = Counter(im[y:y + h, x:x + w][solid[y:y + h, x:x + w] & ~mask].tolist() or [im[y, x]]).most_common(1)[0][0]
                    y_0, y_1, x_0 = max(0, y - 1), min(im.shape[0], y + h + 1), max(0, x - 1)
                    mid = y + h // 2
                    x_e = x + w
                    while x_e < im.shape[1] and solid[mid, x_e] and im[mid, x_e] == bgc:
                        x_e += 1
                    cell = np.where(solid[y_0:y_1, x_0:x_e], im[y_0:y_1, x_0:x_e], bgc)
                    if ten != "=":
                        c = label_canvas(cell, rgb, ten, dict(opts, **ropts, w=str(x_e - x_0 + 40)), fit=True)
                        cw = min(c.shape[1], im.shape[1] - x_0)
                        ch = min(c.shape[0], y_1 - y_0)
                        c = c[:ch, :cw]
                        m = np.zeros((ch, cw), bool)
                        sw = min(cw, x_e - x_0)
                        m[:, :sw] = solid[y_0:y_0 + ch, x_0:x_0 + sw]
                        m[y - y_0:y - y_0 + h, x - x_0:x - x_0 + w] |= im[y:y + h, x:x + w][:ch - (y - y_0), :cw - (x - x_0)] >= 0
                        m |= c != bgc
                        reg = canvas[y_0:y_0 + ch, x_0:x_0 + cw]
                        reg[m] = c[m]
                    done[y:y + h, x:x + w] |= mask
            transparent_votes.append(tidx if trans else None)
        elif "keep" in opts:
            canvas = keep_canvas(im, rgb, en, dict({"aspect": sheet_aspect}, **opts))
            bg = style(im, rgb[:, :3].astype(np.int32))["bg"]
            transparent_votes.append(bg if (rgb[bg][3] == 0 or not rgb[bg][:3].any()) else None)
        elif "over" in opts:
            canvas = over_canvas(im, rgb, en, dict({"aspect": sheet_aspect}, **opts), trans)
            transparent_votes.append(trans[0] if trans else None)
        elif "cells" in opts:
            tidx = trans[0] if trans else 0
            canvas = np.where(im < 0, tidx, im).astype(np.int32)
            solid = (im >= 0) & ~np.isin(im, trans)
            bgc = Counter(im[solid].tolist()).most_common(1)[0][0]
            text = solid & (im != bgc)
            gap = int(opts.get("cells") or 4)
            grow = text.copy()
            for d in range(1, gap + 1):
                grow[:, d:] |= text[:, :-d]
                grow[:, :-d] |= text[:, d:]
            from skimage.measure import label as cc_label, regionprops
            lab = cc_label(grow, connectivity=1)
            regs = sorted(regionprops(lab), key=lambda r: ((r.bbox[0] + r.bbox[2]) // 2 // 10, r.bbox[1]))
            texts = [t.strip() for t in en.split(";;")]
            for r, t in zip(regs, texts):
                if t in ("", "="):
                    continue
                y_0, x_0, y_1, x_1 = r.bbox
                y_0, y_1 = max(0, y_0 - 1), min(im.shape[0], y_1 + 1)
                x_0 = max(0, x_0 - 1)
                mid = (y_0 + y_1) // 2
                x_e = x_1
                while x_e < im.shape[1] and solid[mid, x_e] and im[mid, x_e] == bgc:
                    x_e += 1
                if x_e - x_0 > 4 * (x_1 - x_0) + 64:
                    x_e = x_1 + 1
                cell = np.where(solid[y_0:y_1, x_0:x_e], im[y_0:y_1, x_0:x_e], -1)
                cell[(cell < 0)] = bgc
                c = label_canvas(cell, rgb, t, dict(opts, w=str(x_e - x_0)), fit=True)
                region = canvas[y_0:y_1, x_0:x_e]
                m = solid[y_0:y_1, x_0:x_e]
                cc = c[:y_1 - y_0, :x_e - x_0]
                region[:cc.shape[0], :cc.shape[1]][m[:cc.shape[0], :cc.shape[1]]] = cc[m[:cc.shape[0], :cc.shape[1]]]
            transparent_votes.append(tidx if trans else None)
        else:
            canvas, dx = label_canvas(im, rgb, en, dict({"aspect": sheet_aspect}, **opts), shift=True)
            x0 += dx
            bg = style(im, rgb[:, :3].astype(np.int32))["bg"]
            transparent_votes.append(bg if (rgb[bg][3] == 0 or not rgb[bg][:3].any()) else None)
        jobs.append((k, canvas, x0, y0, pats[k][0]["w0"], pats[k][0]["w1"], im, rgb, en == "<refs>", trans, opts.get("tiles", "1" if all(p["w"] == p["h"] == 16 for p in pats[k]) else "0") == "1"))
    tr = transparent_votes[0] if len(set(transparent_votes)) == 1 else None
    pk = Packer(bank, keep, free, tr, [i for i in range(len(pal) if depth else 16) if pal[min(i, len(pal) - 1)][3] == 0 or not pal[min(i, len(pal) - 1)][:3].any()] if depth else [i for i in range(16) if all(pal[min(i + 16 * c, len(pal) - 1)][3] == 0 or not pal[min(i + 16 * c, len(pal) - 1)][:3].any() for c in range(max(1, len(pal) // 16)) if any(pal[16 * c:16 * c + 16, 3]))])
    old = {k: pats[k] for k in replaced}
    for k, canvas, x0, y0, w0, w1, im, rgb, geom, trans, tiles in sorted(jobs, key=lambda j: (j[8], -j[1].shape[1], -j[1].size)):
        pk.empty = np.array(trans, np.int32)
        if geom:
            pats[k] = pk.place_geom(canvas.astype(np.uint8), x0, y0, old[k])
        elif tiles:
            try:
                saved = (pk.px.copy(), pk.occ.copy())
                pats[k] = pk.place_tiles(canvas.astype(np.uint8), x0, y0, w0, w1)
            except RuntimeError:
                pk.px, pk.occ = saved
                pats[k] = pk.place(canvas.astype(np.uint8), x0, y0, w0, w1)
        else:
            pats[k] = pk.place(canvas.astype(np.uint8), x0, y0, w0, w1)
        if todo[k][2].get("span") == "1":
            o = old[k]
            for x in (min(q["x"] for q in o), max(q["x"] + q["w"] for q in o) - 1):
                pats[k] = pats[k] + pk.dot(np.full((1, 1), trans[0] if trans else 0), x, pats[k][0]["y"], pats[k][0]["w0"], pats[k][0]["w1"])
        if previews is not None:
            previews.append((f"{tag}/{k}", im, canvas, rgb))
    for i, (m, c) in enumerate(sub.chunks):
        if m == "BANK":
            sub.chunks[i][1] = pk.bank_bytes()
            break
    for i, (m, c) in enumerate(sub.chunks):
        if m == "PTN_":
            sub.chunks[i][1] = gfx.build_ptn(pats)
            break


def preview_sheet(previews, out: Path) -> None:
    from PIL import ImageDraw
    tiles = []
    for tag, a, b, rgb in previews:
        def rgba(x):
            r = rgb[np.clip(x, 0, len(rgb) - 1)].copy()
            r[x < 0] = (0, 0, 0, 0)
            return Image.fromarray(r.astype(np.uint8), "RGBA")
        tiles.append((tag, rgba(a), rgba(b)))
    W = 2 * max(max(t[1].width, t[2].width) for t in tiles) * 2 + 40
    Hh = sum(max(t[1].height, t[2].height) * 2 + 14 for t in tiles)
    S = Image.new("RGBA", (W, Hh), (30, 60, 90, 255))
    d = ImageDraw.Draw(S)
    y = 0
    for tag, a, b in tiles:
        d.text((0, y), tag, fill=(255, 255, 0, 255))
        S.alpha_composite(a.resize((a.width * 2, a.height * 2), Image.NEAREST), (0, y + 12))
        S.alpha_composite(b.resize((b.width * 2, b.height * 2), Image.NEAREST), (W // 2, y + 12))
        y += max(a.height, b.height) * 2 + 14
    S.convert("RGB").save(out)


def cmd_build(items: str, tsv: str, out: str, preview: str | None) -> None:
    rows = load_tsv(tsv)
    by_item: dict = {}
    refdefs: dict = {}
    for key, v in rows.items():
        pak, item, sub, pat = key.split("/")
        if "@" in pat:
            k, n = pat.split("@")
            refdefs.setdefault((pak, item, int(sub)), {})[(int(k), int(n))] = v
            continue
        by_item.setdefault((pak, item), {}).setdefault(int(sub), {})[int(pat)] = v
    for (pak, item) in [k for k in by_item if k[1] == "*"]:
        wild = by_item.pop((pak, item))
        for f in sorted(Path(items, pak).glob("*.bin")):
            it = gfx.Item(f.read_bytes())
            subs = {si: rows_ for si, rows_ in wild.items() if si < len(it.subs) and it.subs[si].get("PTN_")}
            if subs:
                by_item.setdefault((pak, f.stem), {}).update(subs)
                for si in subs:
                    if (pak, "*", si) in refdefs:
                        refdefs[(pak, f.stem, si)] = refdefs[(pak, "*", si)]
    for (pak, item), subs in sorted(by_item.items()):
        src = Path(items, pak, f"{item}.bin")
        it = gfx.Item(src.read_bytes())
        previews = [] if preview else None
        cols = None
        for si, s in enumerate(it.subs):
            c = s.get("COL_")
            if c:
                cols = c[0]
            if si in subs:
                translate_sub(s, cols, subs[si], previews, f"{pak}/{item}/{si}", refdefs.get((pak, item, si)))
        dst = Path(out, pak, f"{item}.bin")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(it.build())
        if preview and previews:
            Path(preview).mkdir(parents=True, exist_ok=True)
            preview_sheet(previews, Path(preview, f"{pak}_{item}.png"))
        print(pak, item, sum(len(v) for v in subs.values()), "labels")


if __name__ == "__main__":
    if len(sys.argv) >= 5 and sys.argv[1] == "build":
        cmd_build(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else None)
    else:
        sys.exit(__doc__)
