"""ToHeart (PS1) scenario blocks: PAK/003..016.PAK items (see pak.py).

    python scene.py verify ITEMS_DIR            rebuild every block and re-encode every text; compare
    python scene.py dump ITEMS_DIR OUT_DIR      one OUT_DIR/<pak>_<item>.txt per block (readable text)

Block (little endian), loaded whole by the scenario overlay (077.PAK item 1):
  +0x00 u32 h[8]: h0 event table, h1 0x20 (texts), h2 event code, h3 = h2-4, h4..h7 later sections
  +0x20 u32 scene id
  +0x24 u16 n, then n u16 self-relative offsets (slot address + value = text start)
        text i runs to text i+1, the last to h2 (its 00 and the zero padding to 4); trailing
        slots may point 1-4 bytes past h2 (empty texts in the zero header of h2's section).
        With no text at all, h2 may start inside the table (the overlap is kept).
  h2..h0 code and data; h0.. the event table (u16 count, self-relative u16 entries) and its
  code, then zeros to the 2048 boundary; h2.. to the end moves as one piece
Texts (decoder 0x800AE82C): 00 end; 81-9F xx SJIS; A0-FF one byte (hiragana, F3-FE punctuation,
FF = full-width space) via table 0x800E627C; 21-7E full-width ASCII via 0x800E62BC; control codes
of 1 byte (01 02 09 0A 0D 0E 0F 10 20), 2 bytes (03 08 0C 11 12 13 15 16 1E 1F) or 3 bytes
(04-07 0B 14). 1E/1F xx pick symbols/rare kanji from tables in the overlay.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ARGS = {**{c: 0 for c in (0x01, 0x02, 0x09, 0x0A, 0x0D, 0x0E, 0x0F, 0x10, 0x20)},
        **{c: 1 for c in (0x03, 0x08, 0x0C, 0x11, 0x12, 0x13, 0x15, 0x16, 0x1E, 0x1F)},
        **{c: 2 for c in (0x04, 0x05, 0x06, 0x07, 0x0B, 0x14)}}
NAMES = {0x01: "w", 0x02: "wa", 0x0D: "n", 0x10: "p", 0x0B: "spd"}
BYNAME = {v: k for k, v in NAMES.items()}
ONE = "ぁあぃいぅうぇえぉおかがきぎくぐけげこごさざしじすずせぜそぞただちぢっつづてでとどなにぬねのはばぱひびぴふぶぷへべぺほぼぽまみむめもゃやゅゆょよらりるれろゎわゐゑをん"
PUNCT = {0xF7: "、", 0xF8: "。", 0xF9: "？", 0xFA: "！", 0xFB: "「", 0xFC: "」", 0xFD: "～", 0xFE: "―",
         0xFF: "　"}
BYTE2CH = {0xA0 + i: c for i, c in enumerate(ONE)} | PUNCT
CH2BYTE = {c: b for b, c in BYTE2CH.items()}


class Scene:
    def __init__(self, item: bytes):
        h = list(struct.unpack_from("<8I", item, 0))
        assert h[1] == 0x20 and h[3] == h[2] - 4, h
        self.h, self.id = h, struct.unpack_from("<I", item, 0x20)[0]
        n = struct.unpack_from("<H", item, 0x24)[0]
        starts = [0x26 + 2 * i + struct.unpack_from("<H", item, 0x26 + 2 * i)[0] for i in range(n)]
        assert starts[0] == 0x26 + 2 * n
        k = n
        while k and starts[k - 1] >= h[2]:
            k -= 1
        self.trail = [x - h[2] for x in starts[k:]]
        starts = starts[:k]
        ends = starts[1:] + [h[2]]
        self.texts = [item[a:b] for a, b in zip(starts, ends)]
        self.gap = h[2] - (0x26 + 2 * n) if not starts else 0
        self.body = item[h[2]:h[0]]
        self.tail = item[h[0]:]

    def build(self, tail: bytes | None = None) -> bytes:
        n = len(self.texts) + len(self.trail)
        out = bytearray(0x26 + 2 * n)
        struct.pack_into("<IH", out, 0x20, self.id, n)
        for i, t in enumerate(self.texts):
            struct.pack_into("<H", out, 0x26 + 2 * i, len(out) - (0x26 + 2 * i))
            out += t
        if self.texts:
            out += bytes(-len(out) % 4)
        h2 = len(out) + self.gap
        for i, x in enumerate(self.trail, len(self.texts)):
            struct.pack_into("<H", out, 0x26 + 2 * i, h2 + x - (0x26 + 2 * i))
        out = out[:h2]
        d = h2 - self.h[2]
        h = [self.h[0] + d, 0x20, h2, h2 - 4] + [x + d for x in self.h[4:]]
        struct.pack_into("<8I", out, 0, *h)
        out += self.body
        if tail is None:
            tail = self.tail
            if d:
                tail = tail.rstrip(b"\0")
                tail += bytes(-(len(out) + len(tail)) % 2048)
        return bytes(out + tail)


def decode(t: bytes) -> str:
    s, i = [], 0
    while i < len(t):
        b = t[i]
        if b == 0 and i == len(t) - 1:
            break
        if 0x81 <= b <= 0x9F and i + 1 < len(t):
            c = t[i:i + 2].decode("cp932", "replace")
            s.append(c if c not in CH2BYTE and len(c) == 1 and c != "�" and c not in "{}" else "{%s}" % t[i:i + 2].hex())
            i += 2
        elif b >= 0xA0 and b in BYTE2CH:
            s.append(BYTE2CH[b])
            i += 1
        elif 0x21 <= b <= 0x7E and chr(b) not in "{}":
            s.append(chr(b))
            i += 1
        elif b in ARGS and i + ARGS[b] < len(t):
            a = t[i + 1:i + 1 + ARGS[b]]
            nm = NAMES.get(b, "%02x" % b)
            s.append("{%s}" % (nm if not a else f"{nm}:{a.hex()}"))
            i += 1 + ARGS[b]
        else:
            s.append("{%02x}" % b)
            i += 1
    return "".join(s)


def encode(s: str, end: bool = True) -> bytes:
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i]
        if c == "{":
            j = s.index("}", i)
            tok = s[i + 1:j]
            i = j + 1
            nm, _, a = tok.partition(":")
            if nm in BYNAME:
                out.append(BYNAME[nm])
            else:
                out += bytes.fromhex(nm)
            out += bytes.fromhex(a)
            continue
        i += 1
        if c in CH2BYTE:
            out.append(CH2BYTE[c])
        elif 0x21 <= ord(c) <= 0x7E:
            out.append(ord(c))
        else:
            out += c.encode("cp932")
    return bytes(out + (b"\0" if end else b""))


def items(root: Path):
    for k in range(3, 17):
        for f in sorted((root / f"{k:03d}").glob("*.bin")):
            yield f"{k:03d}_{f.stem}", f.read_bytes()


def text_ok(t: bytes) -> bool:
    if t.endswith(b"\0") and encode(decode(t)) == t:
        return True
    return encode(decode(t), end=False) == t


def main(a):
    if len(a) < 3 or a[1] not in ("verify", "dump"):
        print(__doc__)
        return 1
    root = Path(a[2])
    bad = n = nt = 0
    for name, item in items(root):
        sc = Scene(item)
        n += 1
        if sc.build() != item:
            print("block differs:", name)
            bad += 1
        for i, t in enumerate(sc.texts):
            nt += 1
            if not text_ok(t):
                print(f"text differs: {name} #{i}: {t.hex(' ')}")
                bad += 1
        if a[1] == "dump":
            out = Path(a[3])
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{name}.txt").write_text(
                f"# scene {sc.id}\n" + "".join(f"[{i}] {decode(t)}\n" for i, t in enumerate(sc.texts)),
                encoding="utf-8")
    print(f"{n} blocks, {nt} texts: " + ("all identical" if not bad else f"{bad} differ"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
