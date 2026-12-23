"""Point a DuckStation save state at another disc image (same game, same layout).

    python state_disc.py STATE.sav DISC.cue [OUT.sav]

States made on a scene-jump test disc (jump.py: only the overlay differs, every file
keeps its place) are retargeted at the English release disc this way. Header (state
version 109): magic "DUCC", version, title[128], serial[32], then u32 media path length,
media path offset, subimage, screenshot compression, width, height, size, offset,
data compression, compressed size, uncompressed size, data offset; then the media path,
the screenshot and the data, in that order.
"""
import struct
import sys
from pathlib import Path


def main(a):
    src, disc = Path(a[1]), str(Path(a[2]).resolve())
    out = Path(a[3]) if len(a) > 3 else src
    b = bytearray(src.read_bytes())
    assert b[:4] == b"DUCC", "not a DuckStation state"
    f = list(struct.unpack_from("<12I", b, 0xA8))
    plen, poff, ssize, soff, dsize, doff = f[0], f[1], f[6], f[7], f[9], f[11]
    assert poff + plen == soff and soff + ssize == doff, f
    path = disc.encode()
    shot, data = bytes(b[soff:soff + ssize]), bytes(b[doff:doff + dsize])
    f[0] = len(path)
    f[7] = poff + len(path)
    f[11] = f[7] + ssize
    head = bytearray(b[:poff])
    struct.pack_into("<12I", head, 0xA8, *f)
    out.write_bytes(bytes(head) + path + shot + data + bytes(b[doff + dsize:]))
    print(f"{out}: {disc}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(sys.argv)
