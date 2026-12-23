"""Files out of a To Heart PSE (PC) LEAFPACK archive (sys.pak, chr.pak...).

    python leafpack.py ARCHIVE OUT_DIR [NAME...]     every file, or only the NAMEs

Layout: "LEAFPACK", the key (key length bytes), the files, the index, u16 file count,
u8 key length. Files and index are stored with the key added byte by byte (cycling from
the start of each), so key[i % len] is subtracted again. Index entries (24 bytes): the 8.3
name (8 + 3 bytes, space-padded, then 0), u32 offset, u32 size, u32 offset + size.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np


def unkey(data: bytes, key: bytes) -> bytes:
    a = np.frombuffer(data, np.uint8)
    return (a - np.resize(np.frombuffer(key, np.uint8), a.size)).astype(np.uint8).tobytes()


def entries(blob: bytes):
    if blob[:8] != b"LEAFPACK":
        sys.exit("not a LEAFPACK archive")
    count, klen = struct.unpack_from("<HB", blob, len(blob) - 3)
    key = blob[8:8 + klen]
    at = len(blob) - 3 - 24 * count
    index = unkey(blob[at:at + 24 * count], key)
    for i in range(count):
        e = index[24 * i:24 * i + 24]
        base, ext = e[:8].rstrip(b" \0").decode("cp932"), e[8:11].rstrip(b" \0").decode("cp932")
        off, size, end = struct.unpack_from("<3I", e, 12)
        assert off + size == end <= at, f"entry {i}: bad offsets"
        yield (f"{base}.{ext}" if ext else base), unkey(blob[off:end], key)


def main(a: list[str]) -> int:
    if len(a) < 3:
        print(__doc__)
        return 1
    out, want = Path(a[2]), set(a[3:])
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for name, data in entries(Path(a[1]).read_bytes()):
        if not want or name in want:
            (out / name).write_bytes(data)
            n += 1
    print(f"{n} files -> {out}")
    return 0 if not want or n == len(want) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
