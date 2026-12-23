"""Heart by Heart (ハートバイハート) graphics in English, drawn from an editable text file.

usage: python h2h_text.py ENGLISH.txt NO_TEXT_DIR OUT_DIR IMG_DIR
  ENGLISH.txt   TEXT/minigames/heart_to_heart/english.txt (its header explains the format)
  NO_TEXT_DIR   TEXT/minigames_no_text/heart_to_heart: the images without their text
  OUT_DIR       the folder minigames.py imports from (build.sh: BUILD/mg_src/heart_to_heart)
  IMG_DIR       the minigame files, ps1/minigame_img.py (which pixels of a sprite frame the game keeps)

Backgrounds use FOT Pop Happiness, sprites a bitmap font (font_16x12.png: ASCII 0x20-0x7E,
16 x 12 cells).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1]))
import config
import bmpimg
import minigames as M

HAPPINESS = "Happiness.OTF"
Q = 4

STYLES = {
    "title":  dict(size=17, fill=((255, 247, 140), (255, 214, 66)), ring=(255, 112, 0), ring_w=2,
                   halo=(255, 196, 120)),
    "part1":  dict(size=19, fill=((255, 40, 24), (214, 0, 0)), ring=(255, 230, 74), ring_w=1,
                   halo=(222, 24, 0)),
    "part2":  dict(size=19, fill=((70, 130, 255), (24, 74, 240)), ring=(255, 255, 255), ring_w=1,
                   halo=(40, 96, 250)),
    "blue":   dict(size=10, fill=((120, 120, 232), (84, 84, 214)), ring=(255, 255, 255), ring_w=1,
                   halo=(186, 186, 244)),
    "orange": dict(size=10, fill=((246, 150, 90), (236, 112, 48)), ring=(255, 255, 255), ring_w=1,
                   halo=(250, 200, 160)),
    "red":    dict(size=10, fill=((244, 40, 16), (222, 8, 0)), ring=(255, 255, 255), ring_w=1,
                   halo=(250, 150, 130)),
}
TAGS = {"tag1": (104, 104, 226), "tag2": (238, 136, 80), "tag3": (230, 24, 8)}
LINE_GAP = 1
LINE_H = 1.2
SQUEEZE = 0.88


def read_spec(path: Path):
    out, cur = {}, None
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.split("#", 1)[0].rstrip() if not line.lstrip().startswith("#") else ""
        if not line.strip():
            continue
        m = re.match(r"\[(.+)\]$", line.strip())
        if m:
            cur = out.setdefault(m.group(1), {"icons": {}, "text": []})
            continue
        if cur is None:
            raise SystemExit(f"line {n}: text before the first [image]")
        m = re.match(r"\s*erase\s+(\d+),(\d+),(\d+),(\d+)\s*$", line)
        if m:
            cur.setdefault("erase", []).append(tuple(int(m.group(k)) for k in range(1, 5)))
            continue
        m = re.match(r"\s*icon\s+(\w+)\s+(?:(jp)\s+)?(\d+),(\d+),(\d+),(\d+)\s*$", line)
        if m:
            cur["icons"][m.group(1)] = (m.group(2) or "", tuple(int(m.group(k)) for k in range(3, 7)))
            continue
        m = re.match(r"\s*(\w+)\s+(-?\d+),(-?\d+)(?:,(\d+))?\s*\|\s?(.*)$", line)
        if m:
            cur["text"].append((m.group(1), int(m.group(2)), int(m.group(3)),
                                int(m.group(4)) if m.group(4) else 0, m.group(5)))
            continue
        m = re.match(r"\s*(\w+)\s*\|\s?(.*)$", line)
        if m:
            cur["text"].append((m.group(1), 0, 0, 0, m.group(2)))
            continue
        raise SystemExit(f"line {n}: cannot read {line.strip()!r}")
    return out


def grow(m: np.ndarray, r: int) -> np.ndarray:
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy <= r * r + r:
                out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def down(a: np.ndarray) -> np.ndarray:
    h, w = a.shape[0] // Q, a.shape[1] // Q
    return a[:h * Q, :w * Q].reshape(h, Q, w, Q).mean((1, 3))


def tokens(text: str):
    out, style = [], None
    for part in re.split(r"(\{\w+\}|<\w*>|</>|\\n| )", text):
        if not part:
            continue
        if part == "\\n":
            out.append(("br", "", style))
        elif part == " ":
            out.append(("space", " ", style))
        elif part.startswith("{"):
            out.append(("icon", part[1:-1], style))
        elif part == "</>" or part == "<>":
            style = None
        elif part.startswith("<"):
            style = part[1:-1]
        else:
            out.append(("word", part, style))
    return out


class Canvas:

    def __init__(self, rgb: np.ndarray):
        self.rgb = rgb.astype(float)

    def put_layer(self, alpha: np.ndarray, color, x: int, y: int):
        h, w = alpha.shape
        H, W = self.rgb.shape[:2]
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        a = alpha[y0 - y:y1 - y, x0 - x:x1 - x, None]
        c = np.asarray(color, float)
        if c.ndim == 2:
            c = c[y0 - y:y1 - y, None, :]
        self.rgb[y0:y1, x0:x1] = self.rgb[y0:y1, x0:x1] * (1 - a) + c * a


def font(size: int):
    return ImageFont.truetype(str(config.font(HAPPINESS)), size * Q)


def word_mask(text: str, size: int):
    f = font(size)
    asc, desc = f.getmetrics()
    w = int(np.ceil(f.getlength(text))) + 2 * Q
    im = Image.new("L", (w, asc + desc), 0)
    ImageDraw.Draw(im).text((0, 0), text, font=f, fill=255)
    im = im.resize((max(1, round(w * SQUEEZE)), im.height), Image.LANCZOS)
    return np.asarray(im) > 127, f.getlength(text) * SQUEEZE / Q


def styled(mask: np.ndarray, st: dict):
    pad = (st["ring_w"] + 2) * Q
    m = np.pad(mask, pad)
    ring = grow(m, st["ring_w"] * Q)
    halo = grow(ring, Q)
    return down(m.astype(float)), down(ring.astype(float)), down(halo.astype(float)), pad // Q


def draw_text_block(cv: Canvas, icons: dict, style: str, x: int, y: int, width: int, text: str):
    st0 = STYLES.get(style)
    tag = TAGS.get(style)
    base = st0 or STYLES["blue"]
    size = base["size"]
    f = font(size)
    asc, desc = f.getmetrics()
    line_h = int(round(size * LINE_H))
    space = f.getlength(" ") * SQUEEZE / Q
    if tag:
        draw_tag(cv, text, tag, x, y, size)
        return
    items = []
    for kind, val, sty in tokens(text):
        if kind == "word":
            items.append(["word", val, sty or style, f.getlength(val) * SQUEEZE / Q])
        elif kind == "icon":
            if val not in icons:
                raise SystemExit(f"unknown icon {{{val}}}")
            items.append(["icon", val, sty or style, icons[val].shape[1] + 1])
        else:
            items.append([kind, val, sty or style, space if kind == "space" else 0])
    lines, cur, cw = [], [], 0.0
    for it in items:
        if it[0] == "br":
            lines.append(cur)
            cur, cw = [], 0.0
            continue
        if it[0] == "space":
            if cur:
                cur.append(it)
                cw += it[3]
            continue
        if width and cw + it[3] > width and cur:
            while cur and cur[-1][0] == "space":
                cw -= cur.pop()[3]
            lines.append(cur)
            cur, cw = [], 0.0
        cur.append(it)
        cw += it[3]
    lines.append(cur)
    ty = y
    for line in lines:
        tx = float(x)
        for kind, val, sty, w in line:
            if kind == "word":
                draw_word(cv, val, STYLES[sty], int(round(tx)), ty)
            elif kind == "icon":
                ic = icons[val]
                cv_icon(cv, ic, int(round(tx)), ty + (line_h - LINE_GAP - ic.shape[0]) // 2)
            tx += w
        ty += line_h


def draw_word(cv: Canvas, text: str, st: dict, x: int, y: int):
    mask, _ = word_mask(text, st["size"])
    fill, ring, halo, pad = styled(mask, st)
    h = fill.shape[0]
    top, bot = (np.asarray(c, float) for c in st["fill"])
    t = np.linspace(0, 1, h)[:, None]
    grad = np.repeat((top * (1 - t) + bot * t)[:, None, :], fill.shape[1], 1)
    cv.put_layer(halo, st["halo"], x - pad, y - pad)
    cv.put_layer(ring, st["ring"], x - pad, y - pad)
    cv.put_layer(fill, grad, x - pad, y - pad)


def draw_tag(cv: Canvas, text: str, color, x: int, y: int, size: int):
    f = font(size)
    asc, desc = f.getmetrics()
    w = int(np.ceil(f.getlength(text) * SQUEEZE / Q)) + 4
    h = int(round((asc + desc) / Q))
    box = Image.new("L", ((w + 2) * Q, (h + 2) * Q), 0)
    ImageDraw.Draw(box).rounded_rectangle((Q, Q, (w + 1) * Q - 1, (h + 1) * Q - 1), radius=3 * Q, fill=255)
    b = np.asarray(box) > 127
    pale = tuple(int(c + (255 - c) * 0.55) for c in color)
    cv.put_layer(down(grow(b, Q).astype(float)), pale, x - 1, y - 1)
    cv.put_layer(down(b.astype(float)), color, x - 1, y - 1)
    mask, _ = word_mask(text, size)
    cv.put_layer(down(mask.astype(float)), (255, 255, 255), x + 2, y)


def cv_icon(cv: Canvas, ic: np.ndarray, x: int, y: int):
    h, w = ic.shape[:2]
    ink = 1 - np.clip((ic.min(2) - 200) / 55, 0, 1)
    cv.put_layer(ink, ic.astype(float), x, y)


def background(name: str, spec: dict, no_text: Path, jp: Path, out: Path):
    idx, pal, dep = bmpimg._read_indexed(no_text)
    P = np.array(pal, float)
    rgb = P[idx]
    jidx, jpal, _ = bmpimg._read_indexed(jp)
    jp_rgb = np.array(jpal, float)[jidx]
    icons = {}
    for nm, (src, (x0, y0, x1, y1)) in spec["icons"].items():
        icons[nm] = (jp_rgb if src else rgb)[y0:y1, x0:x1].copy()
    for nm, (src, (x0, y0, x1, y1)) in spec["icons"].items():
        if not src:
            fill_in(rgb, x0, y0, x1, y1)
    for x0, y0, x1, y1 in spec.get("erase", []):
        fill_in(rgb, x0, y0, x1, y1)
    cv = Canvas(rgb)
    for style, x, y, w, text in spec["text"]:
        if style not in STYLES and style not in TAGS:
            raise SystemExit(f"[{name}]: unknown style {style}")
        draw_text_block(cv, icons, style, x, y, w, text)
    new = nearest(cv.rgb, P, np.unique(idx))
    keep = (np.abs(cv.rgb - rgb.astype(float)).sum(2) < 1) & (np.abs(P[idx] - rgb).sum(2) < 1)
    new[keep] = idx[keep]
    write(out, new, pal, dep)


def fill_in(rgb: np.ndarray, x0, y0, x1, y1):
    H, W = rgb.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)

    def edge(px):
        px = px.astype(float)
        return np.where((px.min(-1) < 170)[..., None], 255.0, px)
    left = edge(rgb[y0:y1, max(0, x0 - 1)])
    right = edge(rgb[y0:y1, min(W - 1, x1)])
    top = edge(rgb[max(0, y0 - 1), x0:x1])
    bot = edge(rgb[min(H - 1, y1), x0:x1])
    ty = np.linspace(0, 1, y1 - y0 + 2)[1:-1, None, None]
    tx = np.linspace(0, 1, x1 - x0 + 2)[None, 1:-1, None]
    horiz = left[:, None] * (1 - tx) + right[:, None] * tx
    vert = top[None] * (1 - ty) + bot[None] * ty
    rgb[y0:y1, x0:x1] = (horiz + vert) / 2


def nearest(rgb: np.ndarray, P: np.ndarray, allowed) -> np.ndarray:
    allowed = np.asarray(sorted(set(int(a) for a in allowed)))
    flat = rgb.reshape(-1, 3)
    out = np.empty(len(flat), np.uint8)
    for s in range(0, len(flat), 8192):
        d = ((flat[s:s + 8192, None, :] - P[None, allowed, :]) ** 2).sum(-1)
        out[s:s + 8192] = allowed[d.argmin(1)]
    return out.reshape(rgb.shape[:2])


def write(out: Path, idx, pal, dep):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    bmpimg.write_bmp(out, idx, pal, dep)


SEL_LOOK = {
    "frame_021": dict(fill=((255, 165, 0), (247, 123, 0)), ring=(255, 255, 255),
                      shadow=(198, 57, 0)),
    "frame_026": dict(fill=((0, 198, 255), (0, 41, 255)), ring=(255, 255, 255),
                      shadow=(8, 0, 165)),
}
_BITMAP = None


def bitmap_font():
    global _BITMAP
    if _BITMAP is None:
        _BITMAP = np.asarray(Image.open(config.font("font_16x12.png"))) > 0
    return _BITMAP


def pixel_text(text: str, sx: float, sy: int, space: int = 4) -> np.ndarray:
    parts = []
    for ch in text:
        k = ord(ch) - 0x20
        if not 0 <= k < 95:
            raise SystemExit(f"{ch!r}: not in the sprite font")
        cell = bitmap_font()[:, k * 16:k * 16 + 16]
        if ch == " " or not cell.any():
            g = np.zeros((12, space), bool)
        else:
            cols = np.where(cell.any(0))[0]
            g = cell[:, cols[0]:cols[-1] + 1]
        idx = np.floor(np.arange(max(1, round(g.shape[1] * sx))) / sx).astype(int)
        parts += [np.repeat(g[:, idx], sy, 0), np.zeros((12 * sy, max(1, round(sx))), bool)]
    return np.concatenate(parts[:-1], 1)


def fit(lines, cov, margin, sy_max=2, gap=2, pad=1):
    H, W = cov.shape
    k = margin + pad
    inner = ~grow(~np.pad(cov, k), k)[k:k + H, k:k + W] if k else cov
    ys, xs = np.where(cov)
    cy, cx = ys.mean(), xs.mean()
    tries = [(sy, sx, sp) for sy, sx in ((3, 2), (2, 2), (2, 1), (1, 1)) if sy <= sy_max
             for sp in (4, 3)]
    for sy, sx, sp in tries:
        if True:
            m = stack([pixel_text(l, sx, sy, sp) for l in lines], gap)
            h, w = m.shape
            if h > H or w > W:
                continue
            spots = sorted(((y0, x0) for y0 in range(H - h + 1) for x0 in range(W - w + 1)),
                           key=lambda p: (p[0] + h / 2 - cy) ** 2 + (p[1] + w / 2 - cx) ** 2)
            for y0, x0 in spots:
                if not (m & ~inner[y0:y0 + h, x0:x0 + w]).any():
                    out = np.zeros((H, W), bool)
                    out[y0:y0 + h, x0:x0 + w] = m
                    return out
    raise SystemExit(f"{lines}: does not fit the sprite")


def coverage(meta: dict, img_dir: Path) -> np.ndarray:
    import hxh
    raws = [r for r, _ in hxh.streams((img_dir / meta["source"]).read_bytes())]
    parts = hxh._frames(raws[meta["stream"]], meta["ptn"])[meta["frame"]]
    _, _, w, h, lay = hxh._layout(parts, meta["depth"], meta["page_h"])
    m = np.zeros((h, w), bool)
    for dx, dy, sy, sx, ph, pw, flip in lay:
        m[dy:dy + ph, dx:dx + pw] = True
    return m


def stack(ms, gap, align="center"):
    W = max(m.shape[1] for m in ms)
    rows = []
    for k, m in enumerate(ms):
        l = (W - m.shape[1]) // 2
        rows.append(np.pad(m, ((0, gap if k + 1 < len(ms) else 0), (l, W - m.shape[1] - l))))
    return np.concatenate(rows, 0)


def place(m, H, W, cov):
    ys, xs = np.where(cov)
    cy, cx = (ys.min() + ys.max() + 1) // 2, (xs.min() + xs.max() + 1) // 2
    out = np.zeros((H, W), bool)
    y0 = min(max(0, cy - m.shape[0] // 2), H - m.shape[0])
    x0 = min(max(0, cx - m.shape[1] // 2), W - m.shape[1])
    out[y0:y0 + m.shape[0], x0:x0 + m.shape[1]] = m
    return out


def ring8(m):
    return grow(m, 1) & ~m


def sprite(folder: str, frame: str, text: str, no_text: Path, out: Path, img_dir: Path):
    meta = json.loads(out.with_suffix(".json").read_text())
    idx, pal, dep = bmpimg._read_indexed(no_text)
    P = np.array(pal, float)
    H, W = idx.shape
    cov = coverage(meta, img_dir)
    used = np.unique(idx[cov])
    lines = text.split("\\n")
    new = idx.copy()
    if folder == "SYS16":
        m = fit(lines, cov, 1, sy_max=2)
        ring = ring8(m) & cov
        new[cov] = 15
        new[ring] = 0
        ys, _ = np.where(m)
        y0, y1 = ys.min(), ys.max()
        for y in range(y0, y1 + 1):
            t = (y - y0) / max(1, y1 - y0)
            new[y][m[y] & cov[y]] = int(round(2 + 8 * (1 - abs(2 * t - 1))))
    elif folder == "SYS256_2":
        m = fit(lines, cov, 1, sy_max=2)
        ring = ring8(m) & cov
        cols = sorted((u for u in used if P[u].sum() > 0), key=lambda u: P[u].sum())
        black = [u for u in used if P[u].sum() == 0] or [0]
        new[cov] = black[0]
        new[ring] = cols[0]
        grad = cols[1:] or cols
        ys, _ = np.where(m)
        y0, y1 = ys.min(), ys.max()
        for y in range(y0, y1 + 1):
            k = int((y - y0) / max(1, y1 - y0) * (len(grad) - 1) + 0.5)
            row = m[y]
            new[y][row] = grad[::-1][k]
    elif folder == "SEL256_0":
        import hxh
        look = SEL_LOOK.get(frame, SEL_LOOK["frame_026"])
        pi, po, _ = meta["palette"]
        raws = [r for r, _ in hxh.streams((img_dir / meta["source"]).read_bytes())]
        words = hxh._palette_words(raws[pi], po, 8, 0)[0]
        clear = words.index(0)
        P0 = np.array([M.word_rgb(w) for w in words], float)
        solid = [u for u in used if words[u] & 0x7FFF]

        def pick(c):
            return min(solid, key=lambda u: np.abs(P0[u] - c).sum())
        m = fit(lines, cov, 2, sy_max=3, gap=4, pad=3)
        ring = ring8(m)
        sh = np.zeros_like(m)
        sh[2:, 2:] = (m | ring)[:-2, :-2]
        sh &= ~(m | ring)
        new[cov] = clear
        new[sh & cov] = pick(look["shadow"])
        new[ring & cov] = pick(look["ring"])
        ys, _ = np.where(m)
        y0, y1 = ys.min(), ys.max()
        top, bot = (np.asarray(c, float) for c in look["fill"])
        for y in range(y0, y1 + 1):
            t = (y - y0) / max(1, y1 - y0)
            new[y][m[y] & cov[y]] = pick(top * (1 - t) + bot * t)
    else:
        raise SystemExit(f"{folder}: no sprite style")
    write(out, new, pal, dep)


def main(spec_path: Path, no_text: Path, out_dir: Path, img_dir: Path):
    import tempfile
    import hxh
    spec = read_spec(spec_path)
    with tempfile.TemporaryDirectory() as tmp:
        jp_dir = Path(tmp)
        if any(n.startswith("backgrounds/") for n in spec):
            hxh.extract(img_dir, jp_dir)
        for name, sp in spec.items():
            if name.startswith("backgrounds/"):
                background(name, sp, no_text / f"{name}.bmp", jp_dir / f"{name}.bmp",
                           out_dir / f"{name}.bmp")
            else:
                for frame, _, _, _, text in sp["text"]:
                    sprite(name, frame, text, no_text / name / f"{frame}.bmp",
                           out_dir / name / f"{frame}.bmp", img_dir)
    print(f"heart by heart: {len(spec)} images / sprite groups drawn from {spec_path.name}")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        print(__doc__)
        raise SystemExit(1)
    main(*(Path(a) for a in sys.argv[1:]))
