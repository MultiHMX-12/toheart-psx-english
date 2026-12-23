"""Subtitles for the Saturday radio (Heart to Heart) on the PS1: appended to the radio blocks.

    python radio.py BLOCKS_DIR OUT_DIR

BLOCKS_DIR = the English blocks (BUILD/script_en); OUT_DIR/004/<item>.bin for
build_disc.py -i (after BLOCKS_DIR). The English and the timings are the PC/PS2 ones
(TEXT/radio/4B_<scene>.txt: start seconds <TAB> Japanese <TAB> English, last line "end" <TAB>
clip length); the PS1 clip is the same recording (its length in the block is the PC clip's
to the sample: 2040144 ADPCM bytes = 111.57 s at 32 kHz).

The radio scene's script plays the clip and waits; its block stays loaded in the scene
buffer (0x80010000..0x8001A000), so the subtitles ride along after it, from the next 2048
boundary (patch/radio.c finds them there):
  "RSUB", u16 n, u16 0, u32 clip length (ADPCM bytes, as the block's own clip record),
  n x {u32 ms, u16 text offset (from "RSUB"), u16 0}, then the texts (0-terminated,
  wrapped with {n} to the text window like the script, script_build.wrap).
The last entry, at the clip's end, has an empty text: the page is cleared there.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import scene
import script_build
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

RADIO = config.TEXT / "radio"
SCENES = [0x0F41, 0x0F44, 0x0F47, 0x0F4A, 0x0F4D, 0x0F50, 0x0F53, 0x0F56]
CLIP = bytes(7)


def read(path: Path):
    subs, end = [], None
    for ln in path.read_text(encoding="utf-8").splitlines():
        f = ln.split("\t")
        if not ln.strip():
            continue
        if f[0] == "end":
            end = float(f[1])
        else:
            subs.append((float(f[0]), f[2]))
    return subs, end


def clip_length(blk: bytes) -> int:
    i = blk.find(b"\x7f" + CLIP)
    assert i >= 0 and blk.find(b"\x7f" + CLIP, i + 1) < 0, "clip record"
    return struct.unpack_from("<I", blk, i + 8)[0]


def rsub(blk: bytes, subs, end) -> bytes:
    rows = [(t, script_build.wrap(script_build.clean_en(en))[0]) for t, en in subs] + [(end, "")]
    head = 12 + 8 * len(rows)
    out, texts, at = bytearray(), bytearray(), {}
    out += b"RSUB" + struct.pack("<HHI", len(rows), 0, clip_length(blk))
    for t, s in rows:
        e = scene.encode(s)
        if e not in at:
            at[e] = head + len(texts)
            texts += e
        out += struct.pack("<IHH", round(t * 1000), at[e], 0)
    return bytes(out + texts)


def main(a):
    blocks, out = Path(a[1]), Path(a[2])
    found = {}
    for f in sorted((blocks / "004").glob("*.bin")):
        b = f.read_bytes()
        if len(b) >= 0x24:
            found.setdefault(struct.unpack_from("<I", b, 0x20)[0], f)
    for sid in SCENES:
        f = found[sid]
        blk = f.read_bytes()
        scene.Scene(blk)
        assert len(blk) % 2048 == 0 and blk[-4:] == bytes(4), f
        subs, end = read(RADIO / f"4B_{sid:04X}.txt")
        r = rsub(blk, subs, end)
        new = blk + r + bytes(-len(r) % 2048)
        assert len(new) <= script_build.MAX_BLOCK, (f, len(new))
        (out / "004").mkdir(parents=True, exist_ok=True)
        (out / "004" / f.name).write_bytes(new)
        print(f"{sid:04X} {f.parent.name}_{f.stem}: {len(subs)} lines, {len(r)} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv)
