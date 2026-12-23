"""ToHeart (PS1) ending staff roll in English: item 072/0117.

    python credits.py ITEMS_DIR SPEC OUT_DIR [PREVIEW.png]

The item holds the COL_ palette (sub 0) and 14 subs of one pattern each: pages 1-13 of the
roll (page k starts 224 rows below page k - 1; some are drawn a few rows higher, the
overlap left empty) and the closing screen. SPEC (TEXT/menu/ps1_credits.txt) places every
English line in the roll; each page then takes the roll's rows 224 * (k - 1) .. 224 * k,
drawn in the PC font (labels.render_pc) with the white-on-black ramp of the palette,
and is packed into its own sheet in place of the Japanese.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import gfx
import labels

PAGE = 224
ASPECT = 1.6
X0, X1 = 120, 460
GAP = 4


def read_spec(path: Path) -> dict[str, list[tuple[int, str, int, str]]]:
    out, cur = {}, None
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("["):
            cur = out.setdefault(s.strip("[]"), [])
            continue
        head, text = s.split("|", 1)
        y, x, size = head.split()
        cur.append((int(y), x, int(size), text.strip()))
    return out


def draw(lines, height: int, rgb: np.ndarray) -> np.ndarray:
    canvas = np.zeros((height, X1 - X0), np.int32)
    owner = np.full(canvas.shape, -1, np.int32)
    used = list(range(1, 16))
    for n, (y, x, size, text) in enumerate(lines):
        im = labels.render_pc(text, size, X1 - X0, (248, 248, 248), (8, 8, 8),
                              {"size": str(size), "aspect": str(ASPECT)})
        q = labels.quantise(im, rgb[:, :3].astype(np.int32), used + [0], 0)
        h, w = q.shape
        left = int(x[1:]) - w // 2 if x.startswith("c") else int(x)
        left -= X0
        y0 = y - round(size * (labels.PC_TOP + 0.5) / labels.PC_CAP) + 1
        if left < 0 or left + w > canvas.shape[1]:
            raise SystemExit(f"{text!r} does not fit on the screen ({left + X0}..{left + X0 + w})")
        reg = canvas[max(y0, 0):y0 + h, left:left + w]
        src = q[max(0, -y0):max(0, -y0) + reg.shape[0], :reg.shape[1]]
        m = src != 0
        own = owner[max(y0, 0):y0 + h, left:left + w]
        near = owner[max(y0, 0):y0 + h, max(left - GAP, 0):left + w + GAP]
        hit = near[(near >= 0)]
        if len(hit):
            raise SystemExit(f"{text!r} runs into {lines[hit[0]][3]!r}")
        reg[m] = src[m]
        own[m] = n
    return canvas


def words(img: np.ndarray):
    out, rows, y = [], img.any(1), 0
    while y < len(rows):
        if not rows[y]:
            y += 1
            continue
        a = y
        while y < len(rows) and rows[y]:
            y += 1
        xs = np.where(img[a:y].any(0))[0]
        s = pv = xs[0]
        for x in list(xs[1:]) + [1 << 30]:
            if x - pv > 4:
                out.append((a, s, y - a, pv - s + 1))
                s = x
            pv = x
    return out


def put_page(sub: gfx.Sub, img: np.ndarray, top: int):
    bank = sub.get("BANK")[0]
    pats = gfx.patterns(sub.get("PTN_")[0])
    w0, w1 = pats[0][0]["w0"], pats[0][0]["w1"]
    pk = labels.Packer(bank, [], pats[0], 0, [0])
    parts = []
    for y, x, h, w in sorted(words(img), key=lambda b: (-b[2], -b[3])):
        spot = pk.find(h, w)
        if spot is None:
            raise SystemExit(f"credits: page {top} rows does not fit its sheet")
        pg, r, c, v0, first = spot
        pk.px[r:r + h, c:c + w] = img[y:y + h, x:x + w]
        pk.occ[r:r + h, c:c + w] = True
        parts.append(dict(w0=w0 & 0x7F80 | pg, w1=w1, x=X0 + x, y=top + y, u=8 + c,
                          v=v0 + r - first, w=w, h=h))
    if not parts:
        parts.append(dict(pats[0][0], w=1, h=1))
    pats[0] = sorted(parts, key=lambda p: (p["y"], p["x"]))
    for i, (m, c) in enumerate(sub.chunks):
        if m == "BANK":
            sub.chunks[i][1] = pk.bank_bytes()
        elif m == "PTN_":
            sub.chunks[i][1] = gfx.build_ptn(pats)


def main(items: Path, spec_path: Path, out: Path, preview: Path | None = None):
    src = items / "072/0117.bin"
    it = gfx.Item(src.read_bytes())
    rgb = gfx.palette(it.subs[0].get("COL_")[0])
    spec = read_spec(spec_path)
    roll = draw(spec["roll"], PAGE * 13, rgb)
    shots = []
    for k in range(1, 14):
        page = roll[PAGE * (k - 1):PAGE * k]
        put_page(it.subs[k], page, 0)
        shots.append(page)
    end = draw(spec["end"], 240, rgb)
    put_page(it.subs[14], end[134:], 134)
    shots.append(end)
    dst = out / "072/0117.bin"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(it.build())
    if preview:
        full = np.concatenate(shots)
        g = np.where(full > 0, rgb[np.clip(full, 0, 15), 0], 40).astype(np.uint8)
        Image.fromarray(g).save(preview)
    print(f"credits: {len(spec['roll']) + len(spec['end'])} lines -> {dst}")


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        print(__doc__)
        raise SystemExit(1)
    main(*(Path(a) for a in sys.argv[1:]))
