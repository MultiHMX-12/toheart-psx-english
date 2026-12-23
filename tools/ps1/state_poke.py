"""Write bytes into the PS1 RAM held in a DuckStation save state (zstd data, version 109).

    python state_poke.py IN.sav OUT.sav EXE ADDR=HEX [ADDR=HEX ...]

EXE (SLPS_019.19/.20) locates RAM in the state: a run of its code is searched for.
ADDR is a RAM address (0x80077A72), HEX the bytes to write there (FF07).
Needs the zstd command. Header fields: see state_disc.py.
"""
import struct
import subprocess
import sys
from pathlib import Path

RAM = 2 * 1024 * 1024


def zstd(data: bytes, *args) -> bytes:
    return subprocess.run(["zstd", "-q", "-c", *args], input=data, capture_output=True, check=True).stdout


def main(a):
    src, out, exe = Path(a[1]), Path(a[2]), Path(a[3]).read_bytes()
    b = bytearray(src.read_bytes())
    assert b[:4] == b"DUCC"
    f = list(struct.unpack_from("<12I", b, 0xA8))
    assert f[8] == 2, "data not zstd"
    doff, dsize = f[11], f[9]
    raw = bytearray(zstd(bytes(b[doff:doff + dsize]), "-d"))
    assert len(raw) == f[10]
    load = struct.unpack_from("<I", exe, 0x18)[0]
    probe = exe[0x800 + 0x1000:0x800 + 0x1040]
    i = raw.find(probe)
    assert i >= 0 and raw.find(probe, i + 1) < 0, "RAM not found"
    base = i - (load - 0x80000000 + 0x1000)
    for p in a[4:]:
        addr, hx = p.split("=")
        o = base + (int(addr, 16) & 0x1FFFFF)
        v = bytes.fromhex(hx)
        assert o + len(v) <= base + RAM
        raw[o:o + len(v)] = v
    z = zstd(bytes(raw), "-19")
    f[9], f[10] = len(z), len(raw)
    head = bytearray(b[:doff])
    struct.pack_into("<12I", head, 0xA8, *f)
    out.write_bytes(bytes(head) + z)
    print(f"{out}: {len(a) - 4} writes, RAM at state offset {base:#x}")


if __name__ == "__main__":
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    main(sys.argv)
