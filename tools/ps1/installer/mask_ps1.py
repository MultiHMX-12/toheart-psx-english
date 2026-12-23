"""The PS1 release discs without ToHeart (2025)'s English in them, for the installer
(tools/ps1/installer/make.sh). Every run of script text copied from a remake string is
blanked (spaces) in the disc image; ps1fill.exe writes it back from the player's text.ttb.

    python mask_ps1.py nosub RELEASE1.bin ORIGINAL1.bin OUT.bin OUT.nsh
        disc 1 with the original DS37.STR sectors (the opening without lyrics) in place of
        the subtitled ones; OUT.nsh: !define STR_OFF / STR_LEN (its raw sectors in the image)
    python mask_ps1.py mask BLOCKS_DIR RELEASE.bin REMAKE_DIR OUT_DIR N
        OUT_DIR/maskedN.bin (the xdelta's target), OUT_DIR/fillN.bin

The images are MODE2/2352: the script lives in Form 1 sectors (user data at +24, 2048
bytes); the blanked sectors get their EDC/ECC again, as ps1fill does after writing.
Scene blocks (BLOCKS_DIR = BUILD/script_en, as script_build.py built them) are found whole in the
image's user data and every text in them read byte by byte: printable ASCII is one byte
per character (scene.py), the rest (codes, SJIS) breaks a run.

fillN.bin (little endian): "THS1", SHA-1[20] of the release image, u64 its size,
u32 strings, u32 enc, u32 spans; strings {u32 group, u32 id, u32 crc32 of the UTF-8};
enc {u32 code point, u32 byte}; spans {u64 user-data offset (sector * 2048 + offset in
it), u32 k, u32 a, u32 b}: characters a..b of string k, one byte each.
"""
from __future__ import annotations

import difflib
import hashlib
import io
import struct
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(TOOLS / "remake"))
import scene
from ttb import Ttb

RAW, USER, HDR = 2352, 2048, 24
N, MIN = 8, 4
BLANK = 0x20


def remake_strings(ttb_path: Path):
    t = Ttb(ttb_path.read_bytes())
    en = t.strings(1)
    keys, texts, seen = [], [], set()
    for e in t.entries:
        k = (e.group_hash, e.id_hash)
        s = en[e.index]
        if k in seen or len(s) < MIN:
            continue
        seen.add(k)
        keys.append(k)
        texts.append(s)
    return keys, texts


FOLD = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})

_F = [0] * 256
_B = [0] * 256
_EDC = [0] * 256
for _i in range(256):
    _j = ((_i << 1) ^ (0x11D if _i & 0x80 else 0)) & 0xFF
    _F[_i] = _j
    _B[_i ^ _j] = _i
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    _EDC[_i] = _e


def _ecc_block(s, major_count, minor_count, major_mult, minor_inc, dest):
    size = major_count * minor_count
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = s[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = _F[a]
        a = _B[_F[a] ^ b]
        s[dest + major - 0xC] = a
        s[dest + major + major_count - 0xC] = a ^ b


def fix_sector(sec: bytearray):
    assert not sec[18] & 0x20, "not a Form 1 sector"
    e = 0
    for x in sec[0x10:0x818]:
        e = (e >> 8) ^ _EDC[(e ^ x) & 0xFF]
    sec[0x818:0x81C] = struct.pack("<I", e)
    s = bytearray(4) + sec[0x10:0x930]
    _ecc_block(s, 86, 24, 2, 86, 0x81C)
    _ecc_block(s, 52, 43, 86, 88, 0x8C8)
    sec[0x81C:0x930] = s[0x81C - 0xC:]


def user_view(raw: np.ndarray) -> bytes:
    return raw.reshape(-1, RAW)[:, HDR:HDR + USER].tobytes()


def iso_files(view: bytes):
    f = io.BytesIO(view)
    root = view[16 * USER + 156:16 * USER + 190]

    def walk(lba, size, path):
        d = view[lba * USER:lba * USER + size]
        o = 0
        while o < len(d):
            n = d[o]
            if n == 0:
                o = (o // USER + 1) * USER
                continue
            ext, sz = struct.unpack_from("<I", d, o + 2)[0], struct.unpack_from("<I", d, o + 10)[0]
            name = d[o + 33:o + 33 + d[o + 32]]
            if name not in (b"\0", b"\1"):
                nm = name.decode("ascii").split(";")[0]
                if d[o + 25] & 2:
                    yield from walk(ext, sz, f"{path}/{nm}")
                else:
                    yield f"{path}/{nm}".lstrip("/"), ext, sz
            o += n
    del f
    return {p: (lba, sz) for p, lba, sz in walk(struct.unpack_from("<I", root, 2)[0],
                                                  struct.unpack_from("<I", root, 10)[0], "")}


def nosub(rel1, orig1, out, nsh):
    r = np.fromfile(rel1, np.uint8)
    o = np.fromfile(orig1, np.uint8)
    (rl, rs), (ol, os_) = iso_files(user_view(r))["STR/DS37.STR"], iso_files(user_view(o))["STR/DS37.STR"]
    assert rs == os_, "DS37.STR sizes differ"
    n = -(-rs // USER)
    a, b = rl * RAW, ol * RAW
    sub = r[a:a + n * RAW].copy()
    r[a:a + n * RAW] = o[b:b + n * RAW]
    r.tofile(out)
    Path(nsh).write_text(f"!define STR_OFF {a}\n!define STR_LEN {n * RAW}\n!define STR_ORIG_OFF {b}\n")
    print(f"DS37.STR: {n} sectors at LBA {rl} (original disc: {ol}); "
          f"{int((sub != r[a:a + n * RAW]).any(axis=None))} region differs from the subtitled one")


def texts_of(block: bytes):
    sc = scene.Scene(block)
    n = struct.unpack_from("<H", block, 0x24)[0]
    starts = [0x26 + 2 * i + struct.unpack_from("<H", block, 0x26 + 2 * i)[0] for i in range(n)]
    return list(zip(starts, sc.texts))


def chars(t: bytes, base: int):
    out, i = [], 0
    while i < len(t):
        b = t[i]
        if 0x21 <= b <= 0x7E or b == 0x20:
            out.append((chr(b), base + i))
            i += 1
        elif 0x81 <= b <= 0x9F:
            out.append(("\0", None))
            i += 2
        elif b in scene.ARGS:
            out.append((" " if b == 0x0D else "\0", None))
            i += 1 + scene.ARGS[b]
        else:
            out.append(("\0", None))
            i += 1
    return out


def runs(lines, remake: Path):
    keys, texts = remake_strings(remake / "Binary" / "Text" / "text.ttb")
    folded = [s.translate(FOLD) for s in texts]
    grams = defaultdict(set)
    for i, s in enumerate(folded):
        for p in range(max(len(s) - N + 1, 0)):
            grams[s[p:p + N]].add(i)
    cand = []
    total = 0
    for line in lines:
        plain = "".join(c for c, _ in line)
        total += sum(1 for _, o in line if o is not None)
        pieces = [(0, plain)]
        for _ in range(6):
            best = None
            for pi, (st, piece) in enumerate(pieces):
                if len(piece) < N:
                    continue
                c = Counter(i for p in range(len(piece) - N + 1) for i in grams.get(piece[p:p + N], ()))
                for i, _n in c.most_common(3):
                    sm = difflib.SequenceMatcher(None, piece, folded[i], autojunk=False)
                    blocks = [b for b in sm.get_matching_blocks() if b.size >= MIN]
                    gain = sum(b.size for b in blocks)
                    if gain and (best is None or gain > best[0]):
                        best = (gain, pi, i, blocks)
            if not best:
                break
            _, pi, i, blocks = best
            st, piece = pieces.pop(pi)
            rest, p0 = [], 0
            for b in blocks:
                if b.a > p0:
                    rest.append((st + p0, piece[p0:b.a]))
                seg = line[st + b.a:st + b.a + b.size]
                cand.append(([o for _, o in seg], i, b.b, b.b + b.size, [c for c, _ in seg]))
                p0 = b.a + b.size
            if p0 < len(piece):
                rest.append((st + p0, piece[p0:]))
            pieces[pi:pi] = rest
    use = defaultdict(Counter)
    for offs, i, a, b, cs in cand:
        for ch, o, c in zip(texts[i][a:b], offs, cs):
            if o is not None:
                use[ch][ord(c)] += 1
    enc = {ch: c.most_common(1)[0][0] for ch, c in use.items()}
    spans, used, copied = [], {}, 0
    for offs, i, a, b, cs in cand:
        s = texts[i][a:b]
        run = None

        def close(end):
            nonlocal copied
            if end - run >= MIN:
                k = used.setdefault(i, len(used))
                spans.append((offs[run], k, a + run, a + end))
                copied += end - run
        for j in range(len(s)):
            ok = (offs[j] is not None and enc.get(s[j]) == ord(cs[j])
                  and (run is None or offs[j] == offs[j - 1] + 1))
            if run is not None and not ok:
                close(j)
                run = None
            if ok and run is None:
                run = j
        if run is not None:
            close(len(s))
    strings = [None] * len(used)
    for i, k in used.items():
        strings[k] = (keys[i][0], keys[i][1], zlib.crc32(texts[i].encode("utf-8")))
    return spans, strings, enc, (len(lines), total, copied)


def mask(blocks: Path, rel: Path, remake: Path, out: Path, n: str):
    raw = np.fromfile(rel, np.uint8)
    view = user_view(raw)
    lines, found, missing = [], 0, []
    for f in sorted(blocks.glob("*/*.bin")):
        block = f.read_bytes()
        texts = texts_of(block)
        p = view.find(block)
        if p < 0:
            missing.append(f"{f.parent.name}/{f.stem}")
            continue
        while p >= 0:
            found += 1
            for st, t in texts:
                line = chars(t, p + st)
                if any(c.isalpha() for c, o in line if o is not None):
                    lines.append(line)
            p = view.find(block, p + 1)
    spans, strings, enc, (nl, total, copied) = runs(lines, remake)
    m = raw.reshape(-1, RAW).copy()
    touched = set()
    for o, k, a, b in spans:
        for x in range(o, o + b - a):
            s, q = divmod(x, USER)
            m[s, HDR + q] = BLANK
            touched.add(s)
    for s in touched:
        sec = bytearray(m[s].tobytes())
        fix_sector(sec)
        m[s] = np.frombuffer(bytes(sec), np.uint8)
    m.tofile(out / f"masked{n}.bin")
    h = hashlib.sha1(raw.tobytes()).digest()
    with open(out / f"fill{n}.bin", "wb") as f:
        f.write(b"THS1" + h + struct.pack("<Q3I", raw.size, len(strings), len(enc), len(spans)))
        for g, i, crc in strings:
            f.write(struct.pack("<3I", g, i, crc))
        for ch, x in sorted(enc.items()):
            f.write(struct.pack("<2I", ord(ch), x))
        for o, k, a, b in spans:
            f.write(struct.pack("<Q3I", o, k, a, b))
    print(f"disc {n}: {found} scene blocks found ({len(missing)} not on the disc), {nl} English texts, "
          f"{total} characters: {copied} ({copied / max(total, 1):.1%}) blanked in {len(spans)} runs "
          f"from {len(strings)} remake strings, {len(touched)} sectors; "
          f"fill{n}.bin {(out / f'fill{n}.bin').stat().st_size / 1e3:.0f} KB")


def main(a):
    if a[1] == "nosub":
        nosub(*a[2:6])
    elif a[1] == "mask":
        mask(Path(a[2]).resolve(), Path(a[3]).resolve(), Path(a[4]).resolve(), Path(a[5]).resolve(), a[6])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
