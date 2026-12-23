"""The minigames' compression (PS1 data reused in the PS2 port; decoder FUN_00156xxx at
0x156a?? in SLPS_254.12, the loop ending at 0x156d7c).

File: u32 total size (this header included), then control bytes until that size:
  b < 0x80         copy (b >> 2) + 2 bytes from distance ((b << 8 | next) & 0x3ff)
  0x80..0x9F       copy (b & 0x1f) literal bytes
  0xA0..0xDF       repeat the next byte (b & 0x1f) + 2 times
  0xE0..0xFE       (b & 0x1f) + 2 zero bytes
  0xFF             next + 2 zero bytes
"""
import struct


def decompress(data: bytes) -> bytes:
    total = struct.unpack_from("<I", data)[0]
    i, out = 4, bytearray()
    while i < total:
        b = data[i]
        i += 1
        if b < 0x80:
            dist = ((b << 8) | data[i]) & 0x3FF
            i += 1
            n = (b >> 2) + 2
            src = len(out) - dist
            for k in range(n):
                out.append(out[src + k])
        elif b < 0xA0:
            n = b & 0x1F
            out += data[i:i + n]
            i += n
        elif b < 0xE0:
            out += bytes([data[i]]) * ((b & 0x1F) + 2)
            i += 1
        elif b < 0xFF:
            out += bytes((b & 0x1F) + 2)
        else:
            out += bytes(data[i] + 2)
            i += 1
    return bytes(out)


def compress(raw: bytes) -> bytes:
    out = bytearray()
    lit = bytearray()

    def flush():
        while lit:
            chunk = lit[:31]
            out.append(0x80 | len(chunk))
            out.extend(chunk)
            del lit[:31]

    i, n = 0, len(raw)
    while i < n:
        z = 0
        while i + z < n and raw[i + z] == 0 and z < 257:
            z += 1
        if z >= 2:
            flush()
            if z <= 32:
                out.append(0xE0 | (z - 2))
            else:
                out += bytes((0xFF, z - 2))
            i += z
            continue
        r = 1
        while i + r < n and raw[i + r] == raw[i] and r < 33:
            r += 1
        best_len, best_dist = 0, 0
        lo = max(0, i - 0x3FF)
        for j in range(i - 1, lo - 1, -1):
            l = 0
            while l < 33 and i + l < n and raw[j + l] == raw[i + l]:
                l += 1
            if l > best_len:
                best_len, best_dist = l, i - j
                if l == 33:
                    break
        if r >= 3 and r >= best_len:
            flush()
            out += bytes((0xA0 | (r - 2), raw[i]))
            i += r
        elif best_len >= 3:
            flush()
            code = ((best_len - 2) << 2) | (best_dist >> 8)
            out += bytes((code, best_dist & 0xFF))
            i += best_len
        else:
            lit.append(raw[i])
            i += 1
    flush()
    return struct.pack("<I", len(out) + 4) + bytes(out)
