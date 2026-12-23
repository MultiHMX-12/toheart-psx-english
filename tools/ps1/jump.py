"""Test overlay: New Game starts any scene (the PS1 has no debug menu).

    python jump.py OVERLAY_ITEM ITEMS_DIR SCENE OUT_DIR

OVERLAY_ITEM = a built 077/0001.bin (lz), ITEMS_DIR = the disc's PAK items (to find the block),
SCENE = the scene id in hex as on the PS2/PC (0F41...). Writes OUT_DIR/077/0001.bin for
build_disc.py -i (put it last). The overlay's New Game script ends with op 59 (go to block:
item + 1, PAK, 01) = 59 01 03 01, block 003_0000; it is pointed at the scene's block.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lz


def block_of(items: Path, sid: int) -> tuple[int, int]:
    for p in range(3, 17):
        for f in sorted((items / f"{p:03d}").glob("*.bin")):
            d = f.read_bytes()
            if len(d) >= 0x24 and struct.unpack_from("<I", d, 0x20)[0] == sid:
                return p, int(f.stem)
    raise SystemExit(f"no block for scene {sid:04X}")


def main(a):
    src, items, sid, out = Path(a[1]), Path(a[2]), int(a[3], 16), Path(a[4])
    p, i = block_of(items, sid)
    b = bytearray(lz.decompress(src.read_bytes()))
    old = bytes.fromhex("59010301")
    k = b.find(old)
    assert k >= 0 and b.find(old, k + 1) < 0, "New Game jump not found once"
    b[k:k + 4] = bytes((0x59, i + 1, p, 1))
    (out / "077").mkdir(parents=True, exist_ok=True)
    z = lz.compress(bytes(b))
    (out / "077/0001.bin").write_bytes(z + bytes(-len(z) % 2048))
    print(f"New Game -> scene {sid:04X} = block {p:03d}_{i:04d}")


if __name__ == "__main__":
    main(sys.argv)
