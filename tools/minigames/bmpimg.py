"""Indexed BMPs for paletted PS1 images .

write_bmp(path, idx, rgb_palette, depth)   4- or 8-bit indexed BMP, palette in CLUT order
read_bmp_indices(path, ref_idx, ref_rgb, depth) -> (indices, palette_rgb)
    An indexed BMP of the same depth: its indices as they are, its palette as edited.
    Anything else (24/32-bit, another depth, PNG...): every pixel becomes the nearest
    colour of the reference palette. Where several entries share that colour (PS1
    transparent 0x0000 and opaque black both show as black), the pixel keeps the index
    it had in the reference image.
"""
from __future__ import annotations

import struct

import numpy as np
from PIL import Image


def write_bmp(path, idx: np.ndarray, pal, depth: int) -> None:
    h, w = idx.shape
    rowb = (w * depth + 7) // 8
    stride = (rowb + 3) & ~3
    a = idx.astype(np.uint8)
    if depth == 4:
        if w % 2:
            a = np.pad(a, ((0, 0), (0, 1)))
        a = (a[:, 0::2] << 4) | a[:, 1::2]
    ncol = 1 << depth
    pal = list(pal)[:ncol] + [(0, 0, 0)] * (ncol - len(pal))
    palb = b"".join(bytes((c[2], c[1], c[0], 0)) for c in pal)
    data = b"".join(a[y].tobytes() + bytes(stride - rowb) for y in range(h - 1, -1, -1))
    off = 14 + 40 + len(palb)
    hdr = b"BM" + struct.pack("<IHHI", off + len(data), 0, 0, off)
    info = struct.pack("<IiiHHIIiiII", 40, w, h, 1, depth, 0, len(data), 2835, 2835, ncol, 0)
    with open(path, "wb") as f:
        f.write(hdr + info + palb + data)


def _read_indexed(path):
    d = open(path, "rb").read()
    if d[:2] != b"BM":
        return None
    off = struct.unpack_from("<I", d, 10)[0]
    hs, w, h, _, dep, comp = struct.unpack_from("<IiiHHI", d, 14)
    if comp != 0 or dep not in (4, 8):
        return None
    ncol = struct.unpack_from("<I", d, 46)[0] or (1 << dep)
    pal = [(d[14 + hs + i * 4 + 2], d[14 + hs + i * 4 + 1], d[14 + hs + i * 4]) for i in range(ncol)]
    rowb = (w * dep + 7) // 8
    stride = (rowb + 3) & ~3
    top = h < 0
    h = abs(h)
    rows = [np.frombuffer(d, np.uint8, rowb, off + (r if top else h - 1 - r) * stride) for r in range(h)]
    a = np.array(rows)
    img = np.stack([a >> 4, a & 15], -1).reshape(h, -1)[:, :w] if dep == 4 else a
    return img, pal, dep


def read_bmp_indices(path, ref_idx: np.ndarray, ref_rgb, depth: int):
    got = _read_indexed(path)
    h, w = ref_idx.shape
    if got and got[2] == depth:
        img, pal, _ = got
        if img.shape != (h, w):
            raise SystemExit(f"{path}: size {img.shape[1]}x{img.shape[0]}, must stay {w}x{h}")
        n = 1 << depth
        pal = list(pal)[:n] + list(ref_rgb[len(pal):n])
        return img.astype(np.uint8), pal, "indexed"
    rgb = np.asarray(Image.open(path).convert("RGB"), np.int32)
    if rgb.shape[:2] != (h, w):
        raise SystemExit(f"{path}: size {rgb.shape[1]}x{rgb.shape[0]}, must stay {w}x{h}")
    P = np.array(ref_rgb, np.int32)
    d = ((rgb[:, :, None, :] - P[None, None, :, :]) ** 2).sum(-1)
    best = d.min(-1)
    out = d.argmin(-1).astype(np.uint8)
    keep = d[np.arange(h)[:, None], np.arange(w)[None, :], ref_idx] == best
    out[keep] = ref_idx[keep]
    return out, list(ref_rgb), "nearest colour"
