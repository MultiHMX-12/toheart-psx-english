"""ToHeart (PS1, SLPS-01919/01920) PAK files and the executable's position table.

    python pak.py x DISC_DIR DISC.bin OUT_DIR      split every PAK into its items
    python pak.py verify DISC_DIR DISC.bin         rebuild every PAK and the table from the
                                                   items in memory; compare with the originals

The PAKs (PAK/000.PAK..077.PAK, then V*.PAK, STR/*) are read by CD position, not by name.
The executable (SLPS_019.19/.20) holds every position as a 4-byte CdlLOC (BCD minute,
second, sector, track 0/1) in one table at RAM 0x80052CB4 (file 0x394B4), 3505 entries:
  category k (PAK/0kk.PAK) = entries ptr[k]..ptr[k+1]-1, the starts of its items and, last,
  its end (the sector after it); ptr[0..78] are u32 RAM addresses at RAM 0x80056378
  (file 0x3CB78). Entries after ptr[78] point into V*.PAK and STR/* (voices, movies).
An item is the sectors from its start to the next entry; it may end with bytes left over
from the authoring tool (kept as they are).
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

RAM0 = 0x8001A000 - 0x800
TABLE = 0x80052CB4
PTRS = 0x80056378
N_ENTRIES = 3505
N_PAK = 78
SECTOR = 2048
RAW = 2352


def bcd(v):
    return (v // 10) << 4 | v % 10


def unbcd(b):
    return (b >> 4) * 10 + (b & 15)


def loc(lba: int, track: int) -> bytes:
    a = lba + 150
    return bytes((bcd(a // 4500), bcd(a // 75 % 60), bcd(a % 75), track))


def unloc(b: bytes) -> tuple[int, int]:
    return unbcd(b[0]) * 4500 + unbcd(b[1]) * 75 + unbcd(b[2]) - 150, b[3]


def iso_files(bin_path: Path) -> dict[str, tuple[int, int]]:
    def rd(f, lba, n=1):
        out = b""
        for i in range(n):
            f.seek((lba + i) * RAW + 24)
            out += f.read(SECTOR)
        return out

    def walk(f, lba, size, path=""):
        d, o = rd(f, lba, (size + SECTOR - 1) // SECTOR), 0
        while o < len(d):
            n = d[o]
            if n == 0:
                o = (o // SECTOR + 1) * SECTOR
                continue
            ext, sz = struct.unpack_from("<I", d, o + 2)[0], struct.unpack_from("<I", d, o + 10)[0]
            nm = d[o + 33:o + 33 + d[o + 32]]
            if nm not in (b"\0", b"\1"):
                nm = nm.decode().split(";")[0]
                if d[o + 25] & 2:
                    yield from walk(f, ext, sz, f"{path}/{nm}")
                else:
                    yield f"{path}/{nm}".lstrip("/"), ext, sz
            o += n

    with open(bin_path, "rb") as f:
        root = rd(f, 16)[156:190]
        return {p: (l, s) for p, l, s in walk(f, struct.unpack_from("<I", root, 2)[0],
                                               struct.unpack_from("<I", root, 10)[0])}


def exe_name(disc: Path) -> Path:
    return next(disc.glob("SLPS_*"))


def read_table(exe: bytes):
    ents = [unloc(exe[TABLE - RAM0 + 4 * i:TABLE - RAM0 + 4 * i + 4]) for i in range(N_ENTRIES)]
    ptrs = [(struct.unpack_from("<I", exe, PTRS - RAM0 + 4 * k)[0] - TABLE) // 4 for k in range(N_PAK + 1)]
    return ents, ptrs


def layout(disc: Path, bin_path: Path):
    exe = exe_name(disc).read_bytes()
    files = iso_files(bin_path)
    by_lba = sorted((l, p, s) for p, (l, s) in files.items())
    ents, ptrs = read_table(exe)
    paks = []
    for k in range(N_PAK):
        p = f"PAK/{k:03d}.PAK"
        base, size = files[p]
        span = ents[ptrs[k]:ptrs[k + 1]]
        assert span[0][0] == base, (p, span[0], base)
        assert span[-1][0] == base + (size + SECTOR - 1) // SECTOR, (p, span[-1])
        items = [(i, a - base, b - a) for i, ((a, _), (b, _)) in enumerate(zip(span, span[1:]))]
        assert all(n >= 0 for _, _, n in items), p
        paks.append((p, items, [t for _, t in span]))
    rest = []
    for lba, t in ents[ptrs[N_PAK]:]:
        l, p, s = max(x for x in by_lba if x[0] <= lba)
        rest.append((p, lba - l, t))
    return paks, rest


def split(disc: Path, paks):
    out = {}
    for p, items, _ in paks:
        d = (disc / p).read_bytes()
        out[p] = [d[s * SECTOR:(s + n) * SECTOR] for _, s, n in items]
    return out


def join(items: list[bytes]) -> bytes:
    return b"".join(x + bytes(-len(x) % SECTOR) for x in items)


def write_table(exe: bytearray, paks, rest, lbas: dict[str, int], sizes: dict[str, list[int]]):
    e = 0
    for k, (p, _, tracks) in enumerate(paks):
        struct.pack_into("<I", exe, PTRS - RAM0 + 4 * k, TABLE + 4 * e)
        at = lbas[p]
        for n, t in zip(sizes[p] + [0], tracks):
            exe[TABLE - RAM0 + 4 * e:TABLE - RAM0 + 4 * e + 4] = loc(at, t)
            at += n
            e += 1
    struct.pack_into("<I", exe, PTRS - RAM0 + 4 * N_PAK, TABLE + 4 * e)
    for p, off, t in rest:
        exe[TABLE - RAM0 + 4 * e:TABLE - RAM0 + 4 * e + 4] = loc(lbas[p] + off, t)
        e += 1
    assert e == N_ENTRIES, e


def main(a):
    if len(a) < 4 or a[1] not in ("x", "verify"):
        print(__doc__)
        return 1
    disc, bin_path = Path(a[2]), Path(a[3])
    paks, rest = layout(disc, bin_path)
    items = split(disc, paks)
    if a[1] == "x":
        out = Path(a[4])
        for p, its in items.items():
            d = out / Path(p).stem
            d.mkdir(parents=True, exist_ok=True)
            for i, b in enumerate(its):
                (d / f"{i:04d}.bin").write_bytes(b)
        print(f"{sum(len(v) for v in items.values())} items from {len(items)} PAKs")
        return 0
    bad = 0
    for p, its in items.items():
        if join(its) != (disc / p).read_bytes():
            print("PAK differs:", p)
            bad += 1
    exe = bytearray(exe_name(disc).read_bytes())
    orig = bytes(exe)
    files = iso_files(bin_path)
    sizes = {p: [len(b) // SECTOR for b in its] for p, its in items.items()}
    exe[TABLE - RAM0:TABLE - RAM0 + 4 * N_ENTRIES] = bytes(4 * N_ENTRIES)
    exe[PTRS - RAM0:PTRS - RAM0 + 4 * (N_PAK + 1)] = bytes(4 * (N_PAK + 1))
    write_table(exe, paks, rest, {p: l for p, (l, s) in files.items()}, sizes)
    if bytes(exe) != orig:
        print("table differs")
        bad += 1
    print(f"{len(items)} PAKs, {sum(len(v) for v in items.values())} items, table of {N_ENTRIES}: "
          + ("all identical" if not bad else f"{bad} differ"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
