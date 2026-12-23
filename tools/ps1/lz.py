"""ToHeart (PS1) lz: the format of most PAK items (decoder in the exe at 0x8001E4A0) and of the
minigame files the PS2 port reuses (tools/minigames/lz.py has the decoder notes).

    python lz.py verify ITEMS_DIR...     recompress every lz item; compare with the original

Stream: u32 size (header included), then tokens
  00-7F xx  copy (b>>2)+2 bytes from distance ((b<<8|xx) & 0x3FF)
  80-9F     (b&0x1F) literal bytes follow
  C0-DF xx  xx repeated (b&0x1F)+2 times     (A0-BF decode the same; the encoder never uses them)
  E0-FE     (b&0x1F)+2 zero bytes
  FF xx     xx+2 zero bytes
compress() is the original encoder's choice of tokens, so it rebuilds every original stream:
at each position the longest of a zero run (2..257), a byte run (3..32) and a match (4..33,
distance <= 991, the nearest of the longest) wins, ties in that order; else a literal
(literals flushed in 31-byte tokens). Zero runs stop at the end of the encoder's input
buffer: 0x421 bytes at first, 0x400 more whenever 33 bytes or fewer are left ahead.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

WINDOW = 991


def decompress(data: bytes) -> bytes:
    total = struct.unpack_from("<I", data)[0]
    i, out = 4, bytearray()
    while i < total:
        b = data[i]
        i += 1
        if b < 0x80:
            dist = ((b << 8) | data[i]) & 0x3FF
            i += 1
            src = len(out) - dist
            for k in range((b >> 2) + 2):
                out.append(out[src + k])
        elif b < 0xA0:
            n = b & 0x1F
            out += data[i:i + n]
            i += n
        elif b < 0xE0:
            out += bytes([data[i]]) * ((b & 0x1F) + 2)
            i += 1
        elif b < 0xFF:
            out += bytes((b & 0x1F) + 2)
        else:
            out += bytes(data[i] + 2)
            i += 1
    return bytes(out)


def compress(raw: bytes) -> bytes:
    n = len(raw)
    out, lit, heads = bytearray(), bytearray(), {}
    buf_end = 0x421

    def flush():
        while lit:
            chunk = lit[:31]
            out.append(0x80 | len(chunk))
            out.extend(chunk)
            del lit[:31]

    i = 0
    while i < n:
        while buf_end - i <= 33:
            buf_end += 0x400
        zl = min(n, buf_end)
        z = 0
        while i + z < zl and raw[i + z] == 0 and z < 257:
            z += 1
        r = 1
        while i + r < n and raw[i + r] == raw[i] and r < 32:
            r += 1
        best = dist = 0
        if i + 4 <= n:
            for j in reversed(heads.get(raw[i:i + 4], ())):
                if i - j > WINDOW:
                    break
                ln = 4
                while ln < 33 and i + ln < n and raw[j + ln] == raw[i + ln]:
                    ln += 1
                if ln > best:
                    best, dist = ln, i - j
                    if ln == 33:
                        break
        cand = [(z if z >= 2 else 0, "z"), (r if r >= 3 and raw[i] else 0, "r"), (best, "m")]
        top = max(c[0] for c in cand)
        kind = next(k for v, k in cand if v == top) if top else None
        if kind == "z":
            flush()
            out += bytes((0xE0 | (z - 2),)) if z <= 32 else bytes((0xFF, z - 2))
            step = z
        elif kind == "r":
            flush()
            out += bytes((0xC0 | (r - 2), raw[i]))
            step = r
        elif kind == "m":
            flush()
            out += bytes((((best - 2) << 2) | (dist >> 8), dist & 0xFF))
            step = best
        else:
            lit.append(raw[i])
            step = 1
        for p in range(i, i + step):
            if p + 4 <= n:
                heads.setdefault(raw[p:p + 4], []).append(p)
        i += step
    flush()
    return struct.pack("<I", len(out) + 4) + bytes(out)


def is_lz(d: bytes) -> bool:
    if len(d) < 8:
        return False
    t = struct.unpack_from("<I", d)[0]
    if not 8 < t <= len(d):
        return False
    try:
        decompress(d)
        return True
    except (IndexError, ValueError):
        return False


def _check(path: str):
    d = Path(path).read_bytes()
    if not is_lz(d):
        return path, None
    t = struct.unpack_from("<I", d)[0]
    return path, compress(decompress(d)) == d[:t]


def main(a):
    if len(a) < 3 or a[1] != "verify":
        print(__doc__)
        return 1
    from concurrent.futures import ProcessPoolExecutor
    files = sorted(str(f) for root in a[2:] for f in Path(root).rglob("*.bin"))
    ok = bad = 0
    with ProcessPoolExecutor() as ex:
        for path, r in ex.map(_check, files, chunksize=4):
            if r is None:
                continue
            if r:
                ok += 1
            else:
                bad += 1
                print("differs:", path)
    print(f"{ok + bad} lz items: " + ("all identical" if not bad else f"{bad} differ"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
