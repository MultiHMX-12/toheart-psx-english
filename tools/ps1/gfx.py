"""ToHeart (PS1) graphics items: TBL1 tables of chunk chains (BANK sheets, PTN_ sprite patterns,
COL_ palettes, BG__ backgrounds...). Chunk sizes follow the loader at 0x800BB1BC.

    python gfx.py verify ITEMS_DIR...        rebuild every graphics item; compare with the original
    python gfx.py export ITEMS_DIR OUT PAK [ITEM...]   one PNG per sprite pattern + sheets

Item     = optional lz around a TBL1 or a bare chunk chain.
TBL1     = "TBL1", u32 n, n x u32 offset (bit 31: lz-compressed sub-item), data aligned to 4.
           The original gap bytes and the tail are kept when the layout does not change.
BANK     = 12-byte header (u16 depth 0=4bpp/1=8bpp @4, u16 first-page row offset @8, u16 rows @10),
           240-pixel-wide sheet uploaded in texture pages of 240 rows (the first one 240-offset).
PTN_     = u16 patterns @4, u16 parts @6, u32 first part per pattern, 12-byte parts:
           u16 page|0x8000 last, u16 mode, s16 x, s16 y, u8 u, u8 v, u8 w, u8 h  (u/v = 8 + sheet pos)
COL_     = u16 @6 colours, RGB555; the 4bpp CLUT is picked by the code drawing the pattern.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lz

H = lambda b, o: struct.unpack_from("<H", b, o)[0]
I = lambda b, o: struct.unpack_from("<I", b, o)[0]
MAGICS = (b"TBL1", b"BANK", b"BG__", b"COL_", b"MASK", b"BTBL", b"BGMP", b"PTN_")


def chunk_len(b: bytes, o: int) -> int:
    m = b[o:o + 4]
    if m == b"XXXX":
        return 4
    if m == b"MASK":
        return 12 + H(b, o + 10) * 0x78
    if m in (b"ETCD", b"SPRD"):
        return 8 + I(b, o + 4)
    if m in (b"BGH4", b"M8X8"):
        return 8 + H(b, o + 4) * H(b, o + 6) * 2
    if m == b"BANK":
        return 12 + H(b, o + 10) * (1 << H(b, o + 4)) * 0x78
    if m == b"BG__":
        return 12 + H(b, o + 6) * ((1 << H(b, o + 4)) << 7)
    if m == b"OHIT":
        return 8 + 4 * (H(b, o + 4) + H(b, o + 6))
    if m in (b"BTBL", b"BGMP"):
        return 12 + 4 * H(b, o + 6) + I(b, o + 8)
    if m == b"PTN_":
        return 8 + 4 * H(b, o + 4) + 12 * H(b, o + 6)
    if m == b"COL_":
        return 8 + 2 * H(b, o + 6)
    raise ValueError(f"unknown chunk {m!r} at {o:#x}")


def split_chunks(b: bytes, o: int = 0) -> tuple[list[list], int]:
    out = []
    while o < len(b):
        n = chunk_len(b, o)
        out.append([b[o:o + 4].decode(), bytes(b[o:o + n])])
        o += n
        if out[-1][0] == "XXXX":
            break
    return out, o


class Sub:
    def __init__(self, packed: bool, raw: bytes, stored: bytes):
        self.packed, self.stored = packed, stored
        self.chunks, end = split_chunks(raw)
        self.extra = raw[end:]

    def raw(self) -> bytes:
        return b"".join(c for _, c in self.chunks) + self.extra

    def data(self) -> bytes:
        r = self.raw()
        if self.packed:
            if lz.decompress(self.stored) == r:
                return self.stored
            return lz.compress(r)
        return r

    def get(self, magic: str) -> list[bytes]:
        return [c for m, c in self.chunks if m == magic]


class Item:
    def __init__(self, d: bytes):
        self.orig = d
        self.aligned = len(d) % 2048 == 0
        self.packed = lz.is_lz(d)
        b = lz.decompress(d) if self.packed else d
        self.b = b
        self.table = b[:4] == b"TBL1"
        if not self.table:
            self.subs = [Sub(False, b, b)]
            return
        n = I(b, 4)
        offs = [I(b, 8 + 4 * k) for k in range(n)]
        self.subs, self.gaps, pos = [], [], 8 + 4 * n
        for o in offs:
            c, o = o >> 31, o & 0x7FFFFFFF
            self.gaps.append(b[pos:o])
            if c:
                st = b[o:o + I(b, o)]
                self.subs.append(Sub(True, lz.decompress(st), st))
            else:
                ch, e = split_chunks(b, o)
                st = b[o:e]
                self.subs.append(Sub(False, st, st))
            pos = o + len(st)
        self.tail = b[pos:]

    def build(self) -> bytes:
        if not self.table:
            b = self.subs[0].raw()
        else:
            n = len(self.subs)
            hdr, body = bytearray(b"TBL1" + struct.pack("<I", n) + bytes(4 * n)), bytearray()
            same = True
            for k, s in enumerate(self.subs):
                pos = len(hdr) + len(body)
                g = self.gaps[k]
                if len(g) != (-pos) % 4:
                    same = False
                body += g if same and len(g) == (-pos) % 4 else bytes((-pos) % 4)
                o = len(hdr) + len(body)
                struct.pack_into("<I", hdr, 8 + 4 * k, o | (0x80000000 if s.packed else 0))
                d = s.data()
                if d != s.stored:
                    same = False
                body += d
            b = bytes(hdr + body)
            if same:
                b += self.tail
            else:
                b += bytes(-len(b) % 2048)
        if b == self.b and self.packed:
            return self.orig
        if not self.packed:
            return b if b == self.b else b + bytes(-len(b) % 2048)
        out = lz.compress(b)
        return out + bytes(-len(out) % 2048) if self.aligned else out


def is_gfx(d: bytes) -> bool:
    b = lz.decompress(d) if lz.is_lz(d) else d
    return b[:4] in MAGICS



def palette(col: bytes):
    import numpy as np
    p = np.frombuffer(col, "<u2", H(col, 6), 8)
    rgb = np.stack([(p & 31) << 3, ((p >> 5) & 31) << 3, ((p >> 10) & 31) << 3], -1)
    a = np.where(p == 0, 0, 255)
    return np.concatenate([rgb, a[:, None]], -1).astype(np.uint8)


def sheet(bank: bytes):
    import numpy as np
    d, rows = H(bank, 4), H(bank, 10)
    if d:
        return np.frombuffer(bank, np.uint8, 240 * rows, 12).reshape(rows, 240).copy()
    r = np.frombuffer(bank, np.uint8, 120 * rows, 12).reshape(rows, 120)
    px = np.empty((rows, 240), np.uint8)
    px[:, 0::2], px[:, 1::2] = r & 15, r >> 4
    return px


def set_sheet(bank: bytes, px) -> bytes:
    import numpy as np
    if H(bank, 4):
        return bank[:12] + px.astype(np.uint8).tobytes()
    return bank[:12] + (px[:, 0::2] | (px[:, 1::2] << 4)).astype(np.uint8).tobytes()


def pages(bank: bytes) -> list[tuple[int, int, int]]:
    off, rows, cap = H(bank, 8), H(bank, 10), 0xE0 if H(bank, 6) else 0xF0
    out, r = [], 0
    n = min(rows, cap - off)
    out.append((0, n, 8 + off))
    r = n
    while r < rows:
        n = min(rows - r, cap)
        out.append((r, n, 8))
        r += n
    return out


def patterns(ptn: bytes) -> list[list[dict]]:
    a, n = H(ptn, 4), H(ptn, 6)
    starts = [I(ptn, 8 + 4 * i) for i in range(a)]
    parts = []
    for i in range(n):
        w0, w1, x, y, u, v, w, h = struct.unpack_from("<HHhhBBBB", ptn, 8 + 4 * a + 12 * i)
        parts.append(dict(w0=w0, w1=w1, x=x, y=y, u=u, v=v, w=w, h=h))
    out = []
    for s in starts:
        ps, i = [], s
        while i < n:
            ps.append(parts[i])
            if parts[i]["w0"] & 0x8000:
                break
            i += 1
        out.append(ps)
    return out


def build_ptn(pats: list[list[dict]]) -> bytes:
    starts, flat = [], []
    for ps in pats:
        starts.append(len(flat))
        for k, p in enumerate(ps):
            q = dict(p)
            q["w0"] = (q["w0"] & 0x7FFF) | (0x8000 if k == len(ps) - 1 else 0)
            flat.append(q)
    out = bytearray(b"PTN_" + struct.pack("<HH", len(pats), len(flat)))
    out += struct.pack(f"<{len(starts)}I", *starts)
    for p in flat:
        out += struct.pack("<HHhhBBBB", p["w0"], p["w1"], p["x"], p["y"], p["u"], p["v"], p["w"], p["h"])
    return bytes(out)


def part_rows(bank: bytes, p: dict) -> tuple[int, int]:
    first, _, v0 = pages(bank)[p["w0"] & 0x7F]
    return first + p["v"] - v0, p["u"] - 8


def render(bank: bytes, pal, ps: list[dict], clut: int = 0):
    import numpy as np
    from PIL import Image
    px = sheet(bank)
    d = H(bank, 4)
    x0 = min(p["x"] for p in ps)
    y0 = min(p["y"] for p in ps)
    x1 = max(p["x"] + p["w"] for p in ps)
    y1 = max(p["y"] + p["h"] for p in ps)
    im = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    for p in ps:
        r, c = part_rows(bank, p)
        t = px[r:r + p["h"], c:c + p["w"]].astype(np.int32)
        if not d:
            t = t + 16 * clut
        rgba = pal[np.minimum(t, len(pal) - 1)]
        sub = im[p["y"] - y0:p["y"] - y0 + t.shape[0], p["x"] - x0:p["x"] - x0 + t.shape[1]]
        m = rgba[..., 3] > 0
        sub[m] = rgba[m]
    return Image.fromarray(im, "RGBA"), (x0, y0)



def _verify_one(f: str) -> tuple[str, bool]:
    d = Path(f).read_bytes()
    if not is_gfx(d):
        return f, True
    return f, Item(d).build() == d


def cmd_verify(dirs: list[str]) -> None:
    from concurrent.futures import ProcessPoolExecutor
    files = [str(f) for d in dirs for f in sorted(Path(d).glob("*/*.bin"))]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(_verify_one, files, chunksize=8))
    bad = [f for f, ok in res if not ok]
    n = sum(1 for f in files if is_gfx(Path(f).read_bytes()))
    print(f"{n} graphics items: " + ("all identical" if not bad else f"{len(bad)} differ"))
    for f in bad:
        print("  ", f)


def cmd_export(items: str, out: str, pak: str, which: list[str]) -> None:
    import numpy as np
    from PIL import Image
    gray = np.array([[i * 17, i * 17, i * 17, 255 if i else 0] for i in range(16)] * 16, np.uint8)
    files = sorted(Path(items, pak).glob("*.bin"))
    if which:
        files = [f for f in files if f.stem in {w.zfill(4) for w in which}]
    for f in files:
        d = f.read_bytes()
        if not is_gfx(d):
            continue
        it = Item(d)
        pal = None
        for si, s in enumerate(it.subs):
            cols = s.get("COL_")
            if cols:
                pal = palette(cols[0])
            banks, ptns = s.get("BANK"), s.get("PTN_")
            if not banks:
                continue
            dst = Path(out, f"{pak}_{f.stem}_{si:02d}")
            dst.mkdir(parents=True, exist_ok=True)
            p = pal if pal is not None else gray
            sh = sheet(banks[0]).astype(np.int32)
            Image.fromarray(p[np.minimum(sh, len(p) - 1)], "RGBA").save(dst / "sheet.png")
            if ptns:
                for k, ps in enumerate(patterns(ptns[0])):
                    if ps:
                        render(banks[0], p, ps)[0].save(dst / f"p{k:03d}.png")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    if sys.argv[1] == "verify":
        cmd_verify(sys.argv[2:])
    elif sys.argv[1] == "export":
        cmd_export(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
    else:
        sys.exit(__doc__)
