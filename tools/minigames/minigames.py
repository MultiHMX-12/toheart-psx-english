"""Minigame graphics (PS1 data reused by the PS2 port) <-> editable indexed BMPs.

usage:
  python minigames.py extract IMG_DIR OUT_DIR
      IMG_DIR = the minigame files (ps1/minigame_img.py). Writes OUT_DIR/<game>/<file>.bmp, a 4- or 8-bit
      indexed BMP whose palette is the image's own CLUT in its order:
        shooter_lady_witch/      STG  TIM images
        puzzle_circle_triangle/  OTI  TIM images
        heart_to_heart/          HxH  backgrounds/ (320x240 screens) and one folder per
                                 sprite file with every animation frame assembled
      Each <file>.json keeps what the BMP cannot (palette words with their PS1
      transparency / semi-transparency bits, VRAM placement, where the data lives).
  python minigames.py import OUT_DIR IMG_DIR DST_DIR
      Every BMP that differs from what extract wrote goes back into its file, written
      compressed to DST_DIR/<same path under IMG> (tools/ps1/minigames.py puts them into the PS1 items).

Editing (tools/minigames/bmpimg.py):
  - keep the image an indexed BMP of the same depth (4-bit 16 colours / 8-bit 256):
    indices are taken as they are, palette colours you change are written back;
  - any other image (24-bit BMP, PNG, another depth) is mapped to the nearest colour of
    the original palette, so nothing breaks the palette limits;
  - keep the size. PS1 transparent and opaque black are both black in a BMP: a pixel
    keeps its original index when the colour is the same, so transparency survives.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmpimg
import lz

GAMES = {"STG": "shooter_lady_witch", "OTI": "puzzle_circle_triangle"}
SPLIT_4BIT = {"STG/STG_STM.BIN": {"row": 80, "light": (235, 175, 128)}}
HXH = "heart_to_heart"


def word_rgb(w: int):
    r, g, b = (w & 31) << 3, ((w >> 5) & 31) << 3, ((w >> 10) & 31) << 3
    return (r | r >> 5, g | g >> 5, b | b >> 5)


def merge_clut(orig: list[int], rgb) -> list[int]:
    out = list(orig)
    for i, c in enumerate(rgb[:len(orig)]):
        c = tuple(int(v) for v in c)
        if word_rgb(orig[i]) == c:
            continue
        r, g, b = ((v * 31 + 127) // 255 for v in c)
        w = r | g << 5 | b << 10 | (orig[i] & 0x8000)
        out[i] = w if w else 0x8000
    return out


def sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()


def unpack_file(data: bytes):
    if data[:3] == b"\x1f\x8b\x08":
        return gzip.decompress(data), "gzip"
    size = struct.unpack_from("<I", data)[0]
    if 8 < size <= len(data):
        try:
            return lz.decompress(data), "lz"
        except IndexError:
            return None
    return None


def pack_file(raw: bytes, packing: str) -> bytes:
    return gzip.compress(raw, mtime=0) if packing == "gzip" else lz.compress(raw)


def write_target(dst: Path, rel: str, data: bytes) -> None:
    target = dst / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    target.write_bytes(data)


def parse_tim(raw: bytes) -> dict | None:
    if raw[:4] != b"\x10\x00\x00\x00":
        return None
    flags = struct.unpack_from("<I", raw, 4)[0]
    bpp = flags & 3
    if bpp > 1 or not flags & 8:
        return None
    off = 8
    bl, cx, cy, cw, ch = struct.unpack_from("<IHHHH", raw, off)
    clut = list(struct.unpack_from(f"<{cw * ch}H", raw, off + 12))
    off += bl
    bl, ix, iy, iw, ih = struct.unpack_from("<IHHHH", raw, off)
    pix = np.frombuffer(raw, np.uint8, bl - 12, off + 12)
    width = iw * (4 if bpp == 0 else 2)
    idx = np.stack([pix & 15, pix >> 4], -1).reshape(-1) if bpp == 0 else pix
    return {"bpp": bpp, "clut_xy": [cx, cy], "clut_wh": [cw, ch], "clut": clut,
            "img_xy": [ix, iy], "iw": iw, "width": width, "height": ih,
            "idx": idx[:width * ih].reshape(ih, width).copy(), "tail": raw[off + bl:].hex()}


def build_tim(t: dict, idx: np.ndarray, rgb) -> bytes:
    n = 16 if t["bpp"] == 0 else 256
    clut = t["clut"][:]
    clut[:n] = merge_clut(t["clut"][:n], rgb)
    flat = idx.reshape(-1).astype(np.uint8)
    data = ((flat[0::2] | flat[1::2] << 4).astype(np.uint8) if t["bpp"] == 0 else flat).tobytes()
    cw, ch = t["clut_wh"]
    clut_block = struct.pack("<IHHHH", 12 + cw * ch * 2, *t["clut_xy"], cw, ch) + \
        struct.pack(f"<{cw * ch}H", *clut)
    img_block = struct.pack("<IHHHH", 12 + len(data), *t["img_xy"], t["iw"], t["height"]) + data
    return b"\x10\x00\x00\x00" + struct.pack("<I", t["bpp"] | 8) + clut_block + img_block + \
        bytes.fromhex(t["tail"])


def extract_tims(img_dir: Path, out: Path) -> int:
    n = 0
    for sub, name in GAMES.items():
        for f in sorted((img_dir / sub).iterdir()):
            got = unpack_file(f.read_bytes())
            t = parse_tim(got[0]) if got else None
            if not t:
                continue
            d = out / name
            d.mkdir(parents=True, exist_ok=True)
            bmp = d / f"{f.stem}.bmp"
            if f.suffix.upper() == ".TIM" and bmp.exists():
                continue
            depth = 4 if t["bpp"] == 0 else 8
            split = SPLIT_4BIT.get(f"{sub}/{f.name}")
            idx8 = t["idx"]
            if split:
                idx8, text = split_rows(t["idx"], split)
                tb = d / f"{f.stem}_text.bmp"
                bmpimg.write_bmp(tb, text, ramp(split), 4)
                tb.with_suffix(".json").write_text(json.dumps(
                    {"kind": "tim_text", "source": f"{sub}/{f.name}", "bmp_sha1": sha(tb)}, indent=1),
                    encoding="utf-8")
            bmpimg.write_bmp(bmp, idx8, [word_rgb(w) for w in t["clut"][:1 << depth]], depth)
            meta = {"kind": "tim", "source": f"{sub}/{f.name}", "packing": got[1], "bmp_sha1": sha(bmp)}
            if (img_dir / sub / f"{f.stem}.TIM").exists() and f.suffix.upper() != ".TIM":
                meta["also"] = f"{sub}/{f.stem}.TIM"
            bmp.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
            n += 1
    return n


def split_rows(idx: np.ndarray, split: dict):
    row = split["row"]
    lower = idx[row:]
    text = np.empty((lower.shape[0], lower.shape[1] * 2), np.uint8)
    text[:, 0::2], text[:, 1::2] = lower & 15, lower >> 4
    top = idx.copy()
    top[row:] = 255
    return top, text


def ramp(split: dict):
    c = np.asarray(split["light"], float)
    return [tuple(int(v) for v in c * k / 15) for k in range(16)]


def import_tim(meta, bmp: Path | None, img_dir: Path, dst: Path, text_bmp: Path | None = None) -> str:
    raw, packing = unpack_file((img_dir / meta["source"]).read_bytes())
    t = parse_tim(raw)
    depth = 4 if t["bpp"] == 0 else 8
    ref_rgb = [word_rgb(w) for w in t["clut"][:1 << depth]]
    split = SPLIT_4BIT.get(meta["source"])
    how = []
    idx, rgb = t["idx"].copy(), ref_rgb
    if bmp:
        ref = split_rows(t["idx"], split)[0] if split else t["idx"]
        got, rgb, h = bmpimg.read_bmp_indices(bmp, ref, ref_rgb, depth)
        rows = slice(0, split["row"]) if split else slice(None)
        idx[rows] = got[rows]
        how.append(h)
    if text_bmp:
        ref = split_rows(t["idx"], split)[1]
        got, _, h = bmpimg.read_bmp_indices(text_bmp, ref, ramp(split), 4)
        idx[split["row"]:] = (got[:, 0::2] | got[:, 1::2] << 4).astype(np.uint8)
        how.append(h + " (text)")
    how = ", ".join(how)
    packed = pack_file(build_tim(t, idx, rgb), packing)
    for rel in [meta["source"]] + ([meta["also"]] if meta.get("also") else []):
        write_target(dst, rel, packed)
    return how


def extract(img_dir: Path, out: Path) -> None:
    n = extract_tims(img_dir, out)
    try:
        import hxh
        n += hxh.extract(img_dir, out / HXH)
    except ImportError:
        pass
    print(f"{n} images extracted to {out}")


def import_(out: Path, img_dir: Path, dst: Path) -> None:
    n = 0
    pending_hxh, pending_tim = {}, {}
    for meta_path in sorted(out.rglob("*.json")):
        bmp = meta_path.with_suffix(".bmp")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if not bmp.exists() or sha(bmp) == meta.get("bmp_sha1"):
            continue
        if meta["kind"] in ("tim", "tim_text"):
            pending_tim.setdefault(meta["source"], {})[meta["kind"]] = (meta, bmp)
        else:
            pending_hxh.setdefault(meta["source"], []).append((meta, bmp))
        n += 1
    for source, got in pending_tim.items():
        meta, bmp = got.get("tim", (None, None))
        tmeta, tbmp = got.get("tim_text", (None, None))
        if meta is None:
            p = tbmp.with_name(tbmp.stem[:-5] + ".json")
            meta = json.loads(p.read_text(encoding="utf-8"))
        how = import_tim(meta, bmp, img_dir, dst, tbmp)
        print(f"  {(bmp or tbmp).relative_to(out)}: {how}")
    if pending_hxh:
        import hxh
        for source, items in pending_hxh.items():
            for how, bmp in hxh.import_file(source, items, img_dir, dst):
                print(f"  {bmp.relative_to(out)}: {how}")
    print(f"{n} edited minigame images imported")


if __name__ == "__main__":
    a = sys.argv
    if len(a) == 4 and a[1] == "extract":
        extract(Path(a[2]), Path(a[3]))
    elif len(a) == 5 and a[1] == "import":
        import_(Path(a[2]), Path(a[3]), Path(a[4]))
    else:
        print(__doc__)
        raise SystemExit(1)
