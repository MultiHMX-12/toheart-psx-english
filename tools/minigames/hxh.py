"""Heart to Heart (HxH) graphics: the chunk stream the port's loader FUN_001dadf0 reads.

A file is either a compressed chunk stream, or a TBL1 table (u32 'TBL1', u32 count,
count u32 offsets, bit 31 = compressed) of such streams. Chunks (4-char tag):
  BG__  12-byte header (u16 bpp-flag, u16 width, u16 height, u16 colours) + pixels
  COL_  u16 0, u16 colour count, then colours (PS1 16-bit)
  BANK  u16 bpp (1 = 8-bit, 0 = 4-bit), u16 page flag, u16 first VRAM line, u16 rows;
        a 240-pixel-wide sheet of rows lines
  PTN_  u16 a, u16 b, a*4 + b*12 bytes (sprite patterns)
  OHIT  u16 a, u16 b, a*4 + b*4 bytes
  MASK  u16 ?, u16 ?, u16 ?, u16 n, n*0x78 bytes
  SPRD / ETCD  u32 size + data;  BTBL / BGMP  u16 n at +6, u32 size at +8, n*4 + size
  BGH4  last chunk (map data), XXXX  end
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmpimg
import lz


def streams(data: bytes):
    if data[:4] == b"TBL1":
        n = struct.unpack_from("<I", data, 4)[0]
        out = []
        for o in struct.unpack_from(f"<{n}I", data, 8):
            comp, o = o >> 31, o & 0x7FFFFFFF
            out.append((lz.decompress(data[o:]) if comp else data[o:], bool(comp)))
        return out
    size = struct.unpack_from("<I", data)[0]
    if 8 < size <= len(data) and data[4:8] != b"BTBL":
        return [(lz.decompress(data), True)]
    return [(data, False)]


def chunk_size(raw: bytes, i: int) -> int | None:
    tag = raw[i:i + 4]
    u16 = lambda o: struct.unpack_from("<H", raw, i + o)[0]
    u32 = lambda o: struct.unpack_from("<I", raw, i + o)[0]
    if tag == b"BG__":
        bpp, w, h = u16(4), u16(6), u16(8)
        return 12 + (w * h if bpp else w * h // 2)
    if tag == b"COL_":
        return 8 + u16(6) * 2
    if tag == b"BANK":
        return 12 + u16(10) * (240 if u16(4) else 120)
    if tag == b"PTN_":
        return 8 + u16(4) * 4 + u16(6) * 12
    if tag == b"OHIT":
        return 8 + u16(4) * 4 + u16(6) * 4
    if tag == b"MASK":
        return 12 + u16(10) * 0x78
    if tag in (b"SPRD", b"ETCD"):
        return 8 + u32(4)
    if tag in (b"BTBL", b"BGMP"):
        return 12 + u16(6) * 4 + u32(8)
    return None


def chunks(raw: bytes):
    out, i = [], 0
    while i + 4 <= len(raw):
        tag = raw[i:i + 4]
        if tag == b"XXXX":
            break
        if tag == b"BGH4":
            out.append(("BGH4", i, len(raw) - i))
            break
        n = chunk_size(raw, i)
        if n is None:
            out.append((tag.decode("latin1"), i, None))
            break
        out.append((tag.decode("ascii"), i, n))
        i += n
    return out


if __name__ == "__main__":
    for f in sorted(Path(sys.argv[1]).iterdir()):
        try:
            ss = streams(f.read_bytes())
        except Exception as e:
            print(f.name, "unreadable", e)
            continue
        print(f.name, " | ".join(" ".join(f"{t}" + ("" if n else "?") for t, _, n in chunks(r)) for r, _ in ss))


SCREEN_W, SCREEN_H = 320, 240


def _u16(raw, o):
    return struct.unpack_from("<H", raw, o)[0]


def _pixels(raw, off, w, h, depth):
    data = np.frombuffer(raw, np.uint8, w * h * depth // 8, off + 12)
    if depth == 4:
        data = np.stack([data & 15, data >> 4], -1).reshape(-1)
    return data.reshape(h, w).copy()


def _store_pixels(raw: bytearray, off, img, depth):
    flat = img.reshape(-1).astype(np.uint8)
    px = (flat[0::2] | flat[1::2] << 4).astype(np.uint8) if depth == 4 else flat
    raw[off + 12:off + 12 + len(px)] = px.tobytes()


def _bg_screen(vram):
    return np.concatenate([vram[0:SCREEN_H, :], vram[256:256 + SCREEN_H, 0:SCREEN_W - 256]], axis=1)


def _bg_store(vram, screen):
    vram[0:SCREEN_H, :] = screen[:, :256]
    vram[256:256 + SCREEN_H, 0:SCREEN_W - 256] = screen[:, 256:]


def _palette_words(raw, col_off, depth, which):
    n = 1 << depth
    count = _u16(raw, col_off + 6)
    start = min(which * n, max(0, count - n))
    words = list(struct.unpack_from(f"<{min(n, count)}H", raw, col_off + 8 + start * 2))
    return words + [0] * (n - len(words)), start


def _frames(raw, ptn_off):
    a, b = _u16(raw, ptn_off + 4), _u16(raw, ptn_off + 6)
    starts = [_u16(raw, ptn_off + 8 + i * 4) for i in range(a)] + [b]
    base = ptn_off + 8 + a * 4
    parts = [struct.unpack_from("<BBHhhBBBB", raw, base + i * 12) for i in range(b)]
    return [parts[starts[k]:max(starts[k], starts[k + 1])] for k in range(a)]


def _layout(parts, depth, page_h):
    xs = [p[3] for p in parts] + [p[3] + p[7] for p in parts]
    ys = [p[4] for p in parts] + [p[4] + p[8] for p in parts]
    x0, y0 = min(xs), min(ys)
    out = [(p[3] - x0, p[4] - y0, (p[0] & 0x7F) * page_h + p[6] - 8, p[5] - 8, p[8], p[7], 0)
           for p in parts]
    return x0, y0, max(xs) - x0, max(ys) - y0, out


def _assemble(sheet, lay, w, h):
    img = np.zeros((h, w), np.uint8)
    for dx, dy, sy, sx, ph, pw, flip in lay:
        piece = sheet[sy:sy + ph, sx:sx + pw]
        img[dy:dy + ph, dx:dx + pw] = piece[:, ::-1] if flip else piece
    return img


def _scatter(sheet, lay, img, ref):
    for dx, dy, sy, sx, ph, pw, flip in lay:
        new = img[dy:dy + ph, dx:dx + pw]
        old = ref[dy:dy + ph, dx:dx + pw]
        if flip:
            new, old = new[:, ::-1], old[:, ::-1]
        ch = new != old
        sheet[sy:sy + ph, sx:sx + pw][ch] = new[ch]


def _items(raws):
    items, last_col = [], None
    for si, raw in enumerate(raws):
        cs = chunks(raw)
        for k, (tag, off, size) in enumerate(cs):
            if tag == "COL_":
                last_col = (si, off)
            nxt_col = next(((si, o) for t, o, _ in cs[k + 1:] if t == "COL_"), last_col)
            if tag == "BG__" and nxt_col:
                depth = 8 if _u16(raw, off + 4) else 4
                count = _u16(raws[nxt_col[0]], nxt_col[1] + 6)
                items.append({"kind": "bg", "stream": si, "chunk": off, "depth": depth,
                              "palette": [*nxt_col, max(0, count // (1 << depth) - 1)]})
            if tag == "BANK":
                ptn = next((o for t, o, _ in cs[k + 1:] if t == "PTN_"), None)
                if ptn is None or not nxt_col:
                    continue
                depth = 8 if _u16(raw, off + 4) else 4
                page_h = 224 if _u16(raw, off + 6) else 240
                for fi, parts in enumerate(_frames(raw, ptn)):
                    if not parts:
                        continue
                    pal = parts[0][2] // 64 if depth == 8 else parts[0][2]
                    items.append({"kind": "frame", "stream": si, "chunk": off, "ptn": ptn,
                                  "frame": fi, "depth": depth, "page_h": page_h,
                                  "palette": [*nxt_col, pal]})
    return items


def _item_image(raws, it):
    raw = raws[it["stream"]]
    if it["kind"] == "bg":
        return _bg_screen(_pixels(raw, it["chunk"], 256, 512, it["depth"])), None
    sheet = _pixels(raw, it["chunk"], 240, _u16(raw, it["chunk"] + 10), it["depth"])
    parts = _frames(raw, it["ptn"])[it["frame"]]
    x0, y0, w, h, lay = _layout(parts, it["depth"], it["page_h"])
    return _assemble(sheet, lay, w, h), (sheet, lay)


def extract(img_dir: Path, out: Path) -> int:
    import minigames as M
    n = 0
    for f in sorted((img_dir / "HxH").iterdir()):
        if f.name.upper().startswith("PCM"):
            continue
        try:
            raws = [r for r, _ in streams(f.read_bytes())]
        except Exception:
            continue
        items = _items(raws)
        bgs = [it for it in items if it["kind"] == "bg"]
        for it in items:
            if it["kind"] == "bg":
                d = out / "backgrounds"
                name = f.stem + ("" if len(bgs) == 1 else f"_{bgs.index(it)}")
            else:
                d = out / (f.stem + (f"_{it['stream']}" if len(raws) > 1 else ""))
                name = f"frame_{it['frame']:03d}"
            d.mkdir(parents=True, exist_ok=True)
            img, _ = _item_image(raws, it)
            pi, po, which = it["palette"]
            words, _ = _palette_words(raws[pi], po, it["depth"], which)
            bmp = d / f"{name}.bmp"
            bmpimg.write_bmp(bmp, img, [M.word_rgb(w_) for w_ in words], it["depth"])
            meta = dict(it, source=f"HxH/{f.name}", bmp_sha1=M.sha(bmp))
            meta["kind"] = "hxh_" + it["kind"]
            bmp.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
            n += 1
    return n


def _rebuild(data: bytes, ss, raws) -> bytes:
    if data[:4] == b"TBL1":
        n = len(raws)
        blobs = [lz.compress(r) if comp else r for r, (_, comp) in zip(raws, ss)]
        offs, pos = [], 8 + 4 * n
        for b in blobs:
            pos = (pos + 3) & ~3
            offs.append(pos)
            pos += len(b)
        out = bytearray(b"TBL1" + struct.pack("<I", n))
        for o, (_, comp) in zip(offs, ss):
            out += struct.pack("<I", o | (0x80000000 if comp else 0))
        for o, b in zip(offs, blobs):
            out += bytes(o - len(out)) + b
        return bytes(out)
    return lz.compress(raws[0]) if ss[0][1] else raws[0]


def import_file(source, items, img_dir: Path, dst: Path):
    import minigames as M
    data = (img_dir / source).read_bytes()
    ss = streams(data)
    orig = [r for r, _ in ss]
    raws = [bytearray(r) for r in orig]
    done = []
    for meta, bmp in items:
        it = dict(meta, kind=meta["kind"][4:])
        ref, extra = _item_image(orig, it)
        pi, po, which = it["palette"]
        words, start = _palette_words(orig[pi], po, it["depth"], which)
        idx, rgb, how = bmpimg.read_bmp_indices(bmp, ref, [M.word_rgb(w) for w in words], it["depth"])
        raw = raws[it["stream"]]
        if it["kind"] == "bg":
            vram = _pixels(bytes(raw), it["chunk"], 256, 512, it["depth"])
            _bg_store(vram, idx)
            _store_pixels(raw, it["chunk"], vram, it["depth"])
        else:
            sheet = _pixels(bytes(raw), it["chunk"], 240, _u16(raw, it["chunk"] + 10), it["depth"])
            _scatter(sheet, extra[1], idx, ref)
            _store_pixels(raw, it["chunk"], sheet, it["depth"])
        new = M.merge_clut(words, rgb)
        count = _u16(raws[pi], po + 6)
        k = min(len(new), count - start)
        struct.pack_into(f"<{k}H", raws[pi], po + 8 + start * 2, *new[:k])
        done.append((how, bmp))
    M.write_target(dst, source, _rebuild(data, ss, [bytes(r) for r in raws]))
    return done
