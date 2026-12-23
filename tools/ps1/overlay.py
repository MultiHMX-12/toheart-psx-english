"""Scenario overlay (PAK 077 item 1, loaded at 0x8008CF48) English patches.

    python overlay.py build OVERLAY_ITEM OUT_ITEM      (lz item in, lz item out)

Text cells moved to 0x801EC000 (512 instead of 230, see patch()). Line step 23 -> vwf_font.LINE.
System messages (memory card, album, disc) from TEXT/menu/ps1_system.tsv, see system_messages().
No name entry screen: the default (Japanese) names are set at New Game (patch/names.c).
VWF: the overlay font's hiragana slots 0..0x5F (codes 0x829F..0x82FE) get the English
glyphs of ASCII 0x20..0x7F (vwf_font.py); the 1-byte ASCII table maps 0x21..0x7E to those
codes; the glyph drawer accepts slots up to 0x5F; the layout takes each English glyph's
advance from vwf_widths (patch/vwf_hook.S, placed in the unused katakana slots); the half
space of byte 0x20 becomes a quarter cell. Disc 2's overlay is shifted by a few bytes, so
every site is found by its instruction pattern.
"""
from __future__ import annotations

import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import lz
import scene
import vwf_font
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

BASE = 0x8008CF48
FONT = 0x7244
HOOK = 0x80094D8C
HERE = Path(__file__).parent / "patch"
SYSTEM_TSV = config.TEXT / "menu/ps1_system.tsv"
FILE_LABELS = (16, 49)


def find1(b: bytes, pat: bytes) -> int:
    i = b.find(pat)
    if i < 0 or b.find(pat, i + 1) >= 0:
        raise RuntimeError(f"pattern {pat.hex()} not unique")
    return i


def build_hook() -> tuple[bytes, dict]:
    with tempfile.TemporaryDirectory() as t:
        o, o2, o3 = Path(t, "h.o"), Path(t, "n.o"), Path(t, "r.o")
        e, bn = Path(t, "h.elf"), Path(t, "h.bin")
        cc = [config.gcc("gcc"), "-c", "-march=r3000", "-mno-abicalls", "-fno-pic", "-G0"]
        subprocess.run(cc + [HERE / "vwf_hook.S", "-o", o], check=True)
        c = cc + ["-O1", "-ffreestanding", "-fno-builtin", "-fno-tree-loop-distribute-patterns"]
        subprocess.run(c + [HERE / "names.c", "-o", o2], check=True)
        subprocess.run(c + [HERE / "radio.c", "-o", o3], check=True)
        subprocess.run([config.gcc("ld"), "-T", HERE / "vwf.ld", o, o2, o3, "-o", e], check=True)
        subprocess.run([config.gcc("objcopy"), "-O", "binary", "-j", ".text", e, bn], check=True)
        syms = {}
        for line in subprocess.run([config.gcc("nm"), e], capture_output=True, text=True).stdout.split("\n"):
            if line.strip():
                a, _, n = line.split()
                syms[n] = int(a, 16) & 0xFFFFFFFF
        return bn.read_bytes(), syms


def jal(addr: int) -> bytes:
    return struct.pack("<I", 0x0C000000 | ((addr >> 2) & 0x3FFFFFF))


def system_messages(b: bytearray) -> None:
    T = find1(b, bytes.fromhex("3a00" "7400"))
    n = struct.unpack_from("<H", b, T)[0]
    st = [T + 2 * (i + 1) + struct.unpack_from("<H", b, T + 2 * (i + 1))[0] for i in range(n)]
    assert scene.decode(b[st[9]:st[10]].rstrip(b"\0")) == "はい", "system message table"
    en = {}
    for line in SYSTEM_TSV.read_text(encoding="utf-8").splitlines():
        if line[:1].isdigit():
            k, t = line.split("\t")[:2]
            en[int(k)] = t
    out = bytearray()
    for i in range(n - 1):
        parts = bytes(b[st[i]:st[i + 1]]).split(b"\0")
        if i in en:
            k = max(j for j, x in enumerate(parts) if x)
            t = en[i]
            if i not in FILE_LABELS:
                t = t.replace("{n}", "{n}{20}")
            parts[k] = scene.encode(t, end=False)
        struct.pack_into("<H", b, T + 2 * (i + 1), st[0] + len(out) - (T + 2 * (i + 1)))
        out += b"\0".join(parts)
    assert len(out) <= st[n - 1] - st[0], (len(out), st[n - 1] - st[0])
    b[st[0]:st[n - 1]] = out + bytes(st[n - 1] - st[0] - len(out))


SAVE_NAMES = [("スロット%dのシステム", "Slot %d system"),
              ("システム（ブロック１）", "System (block 1)"),
              ("ファイル（ブロック%d）", "diary %d")]


def save_names(b: bytearray) -> None:
    raw = [ja.encode("cp932") for ja, _ in SAVE_NAMES]
    at = find1(b, b"\0".join(raw[:1]) + b"\0")
    for (ja, en), r in zip(SAVE_NAMES, raw):
        assert b[at:at + len(r)] == r, ja
        room = len(r)
        while b[at + room] == 0 and room < len(r) + 8:
            room += 1
        e = en.encode("ascii")
        assert len(e) < room, (en, room)
        b[at:at + room] = e + bytes(room - len(e))
        at += room


def save_date(b: bytearray) -> None:
    at = find1(b, b"%d\0\0-\0\0\0  %d\0")
    b[at + 8:at + 13] = b"%d\0\0\0"


OVL_LABELS = config.TEXT / "menu/ps1_ovl_labels.tsv"


def pause_sheet(b: bytearray) -> None:
    import gfx
    import labels
    a = find1(b, b"TBL1\x02\x00\x00\x00\x10\x00\x00\x80")
    it = gfx.Item(bytes(b[a:b.find(b"TBL1", a + 4)]))
    room = len(it.b) - len(it.tail)
    rows: dict = {}
    for key, v in labels.load_tsv(OVL_LABELS).items():
        si, k = key.split("/")
        rows.setdefault(int(si), {})[int(k)] = v
    for si, todo in rows.items():
        s = it.subs[si]
        labels.translate_sub(s, s.get("COL_")[0], todo, None, f"077/0001/ovl/{si}")
    new = it.build()
    last = struct.unpack_from("<I", new, 8 + 4 * (len(it.subs) - 1))[0] & 0x7FFFFFFF
    size = last + len(it.subs[-1].data())
    assert size <= room, f"pause menu sheet: {size:#x} bytes, room for {room:#x}"
    b[a:a + room] = new[:size] + bytes(room - size)


def patch(ov: bytes) -> bytes:
    b = bytearray(ov)
    system_messages(b)
    save_names(b)
    save_date(b)
    pause_sheet(b)
    tab = vwf_font.table()
    for c in range(0x20, 0x80):
        g, w = tab.get(c, (None, 0))
        rows = bytearray(32)
        if g is not None:
            for r in range(16):
                v = 0
                for x in range(16):
                    if g[r, x]:
                        v |= 0x8000 >> x
                rows[2 * r:2 * r + 2] = struct.pack(">H", v)
        b[FONT + (c - 0x20) * 32:FONT + (c - 0x20) * 32 + 32] = rows
    t = find1(b, bytes.fromhex("81498168")) - 0x21 * 2
    for c in range(0x21, 0x7F):
        struct.pack_into(">H", b, t + 2 * c, 0x829F + c - 0x20)
    i = find1(b, bytes.fromhex("5300822c"))
    b[i] = 0x60
    i = find1(b, bytes.fromhex("64004492" "01004224" "5c0042a6"))
    code, syms = build_hook()
    b[i:i + 4] = jal(syms["vwf_adv"])
    i = find1(b, bytes.fromhex("64004292" "00000000" "42100200"))
    b[i + 8:i + 12] = bytes.fromhex("82100200")
    j = find1(b, bytes.fromhex("e6000224"))
    i = j - 16
    assert b[i:i + 4] == bytes.fromhex("1e80023c") and b[i + 5:i + 8] == bytes.fromhex("aa4224"), b[i:j].hex()
    b[i:i + 8] = bytes.fromhex("1f80023c" "00c04224")
    b[j:j + 4] = bytes.fromhex("00020224")
    i = find1(b, bytes.fromhex("16000224" "640002a2" "17000224")) + 8
    assert b[i + 8:i + 12] == bytes.fromhex("650002a2"), b[i:i + 12].hex()
    b[i] = vwf_font.LINE
    i = find1(b, bytes.fromhex("1a00c284" "0a00e384" "2110a200"))
    b[i:i + 4] = bytes.fromhex("01000224")
    i = find1(b, bytes.fromhex("b0bc448e" "80010624")) + 16
    assert b[i:i + 4] == jal(0x8002BC68), b[i:i + 4].hex()
    b[i:i + 4] = jal(syms["new_game_names"])
    i = find1(b, bytes.fromhex("6800ffff0248060100721d"))
    b[i] = 0x05
    i = find1(b, bytes.fromhex("a708fb" "a708fa"))
    b[i + 2] = b[i + 5] = 0xEF
    i = find1(b, bytes.fromhex("00000000" "acbc028e" "00000000" "00804230")) - 4
    w = struct.unpack_from("<I", b, i)[0]
    assert w >> 26 == 3, hex(w)
    radio_next = (BASE & 0xF0000000) | (w & 0x3FFFFFF) << 2
    b[i:i + 4] = jal(syms["radio_frame"])
    i = find1(b, bytes.fromhex("21200002" "7c0002ae" "09600224")) - 4
    w = struct.unpack_from("<I", b, i)[0]
    assert w >> 26 == 3, hex(w)
    layout = (BASE & 0xF0000000) | (w & 0x3FFFFFF) << 2
    h = HOOK - BASE
    assert len(code) <= 0x40 * 32, len(code)
    b[h:h + len(code)] = code
    struct.pack_into("<I", b, syms["radio_next"] - BASE, radio_next)
    struct.pack_into("<I", b, syms["radio_layout"] - BASE, layout)
    wo = syms["vwf_widths"] - BASE
    for c in range(0x20, 0x80):
        b[wo + c - 0x20] = tab[c][1] if c in tab else 0
    return bytes(b)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "build":
        src = Path(sys.argv[2]).read_bytes()
        out = lz.compress(patch(lz.decompress(src)))
        Path(sys.argv[3]).write_bytes(out + bytes(-len(out) % 2048))
        print(len(src), "->", len(out) + (-len(out) % 2048))
    else:
        sys.exit(__doc__)
