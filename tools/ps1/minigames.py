"""ToHeart (PS1) minigames in English, from the edited minigame files.

    python minigames.py ITEMS_DIR IMG_DIR EN_DIR OUT_DIR

ITEMS_DIR   = one disc's PAK items (pak.py x)
IMG_DIR     = the minigame files (minigame_img.py)
EN_DIR      = what tools/minigames/minigames.py import wrote (only the edited files)
OUT_DIR     = OUT_DIR/<pak>/<item>.bin for build_disc.py -i

The minigame files are the PS1's items under their names (minigame_img.py):
  PAK 073  Heart by Heart (HxH): lz files
  PAK 074  Shooter (STG) and 075 puzzle (OTI): TIMs, some lz-compressed; the edited pixels and
           CLUT go into every item holding the same original pixels
  PAK 077  overlays 3 (puzzle) and 4 (shooter): the PS1's own builds. The puzzle tutorial
           (TEXT/minigames/puzzle_tutorial_ps1.txt) goes in through oti_text.py build-ps1,
           the shooter's how-to page bands and icon spots through stg_text.py's tables.
Items are matched by content, so both discs work. With no English file, the output is
empty (round trip: nothing changes).
"""
from __future__ import annotations

import hashlib
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lz
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

sys.path.insert(0, str(HERE.parent / "minigames" / "h2h_text"))
import stg_text

PUZZLE_TXT = config.TEXT / "minigames/puzzle_tutorial_ps1.txt"
SHOOTER_TXT = config.TEXT / "minigames/shooter_lady_witch/english.txt"
OTI_TEXT = HERE.parent / "minigames/oti_text/oti_text.py"
STG_PAGES, STG_ICONS1, STG_ICONS4 = 0x46C08, 0x1294, 0x12B8


def tim_blocks(b: bytes):
    assert b[:4] == b"\x10\0\0\0", "not a TIM"
    flags, o, out = struct.unpack_from("<I", b, 4)[0], 8, []
    for present in (flags & 8, True):
        if present:
            n = struct.unpack_from("<I", b, o)[0]
            out.append((o + 12, n - 12))
            o += n
    return out


def tim_of(b: bytes) -> bytes:
    return b if b[:4] == b"\x10\0\0\0" else lz.decompress(b)


def pix_key(b: bytes) -> str:
    o, n = tim_blocks(b)[-1]
    return hashlib.sha1(b[o:o + n]).hexdigest()


def put(out: Path, pak: str, item: str, data: bytes):
    (out / pak).mkdir(parents=True, exist_ok=True)
    (out / pak / f"{item}.bin").write_bytes(data)


def main(items: Path, img: Path, en: Path, out: Path):
    n = 0
    hxh = {hashlib.sha1(f.read_bytes().rstrip(b"\0")).hexdigest(): f.stem
           for f in sorted((items / "073").glob("*.bin"))}
    for f in sorted((en / "HxH").glob("*")):
        orig = (img / "HxH" / f.name).read_bytes()
        item = hxh[hashlib.sha1(orig.rstrip(b"\0")).hexdigest()]
        put(out, "073", item, f.read_bytes())
        n += 1
    for pak, game in (("074", "STG"), ("075", "OTI")):
        by_pix = {}
        for f in sorted((items / pak).glob("*.bin")):
            try:
                by_pix.setdefault(pix_key(tim_of(f.read_bytes())), []).append(f)
            except (AssertionError, IndexError, struct.error):
                pass
        for f in sorted((en / game).glob("*")):
            new = tim_of(f.read_bytes())
            orig = tim_of((img / game / f.name).read_bytes())
            for dst in by_pix[pix_key(orig)]:
                raw = dst.read_bytes()
                packed = raw[:4] != b"\x10\0\0\0"
                b = bytearray(tim_of(raw))
                for (o, ln), (no, nln) in zip(tim_blocks(b), tim_blocks(new)):
                    assert ln == nln, f"{f.name}: block size differs"
                    b[o:o + ln] = new[no:no + ln]
                put(out, pak, dst.stem, lz.compress(bytes(b)) if packed else bytes(b))
                n += 1
    if PUZZLE_TXT.exists():
        (out / "077").mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(OTI_TEXT), "build-ps1", str(items / "077/0003.bin"),
                        str(PUZZLE_TXT), str(out / "077/0003.bin")], check=True)
    if SHOOTER_TXT.exists():
        d = bytearray(lz.decompress((items / "077/0004.bin").read_bytes()))
        stg_text.patch_tables(SHOOTER_TXT, d, STG_PAGES, STG_ICONS1, STG_ICONS4)
        put(out, "077", "0004", lz.compress(bytes(d)))
    print(f"minigames: {n} graphics items, puzzle tutorial and shooter pages -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        print(__doc__)
        raise SystemExit(1)
    main(*(Path(a) for a in sys.argv[1:]))
