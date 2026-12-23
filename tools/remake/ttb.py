"""ToHeart remake (PC 2025) Binary/Text/text.ttb reader.

Layout (little endian):
  0x00  "TTB0"
  0x04  u32 group_table_off (0xB0)
  0x08  u32 group_count
  0x0C  u32 language_count
  0x10  u32 string_count
  0x14  u32 unknown (0xC03, also in every group)
  0x18  u32 group_table_off
  0x1C  u32 id_table_off
  0x20  u32 lang_table_off
  0x24  u32 pool_off
  0x30  u32 lang_block_off[32]  (relative to lang_table_off, 0 = absent
                                 unless it is slot 0)
  groups  : {u32 hash, u32 unk, u32 count, u32 id_byte_off} * group_count
  ids     : {u32 hash, u32 string_index} * string_count
  lang blk: u32 hash, {u32 pool_off, u32 size_with_nul, u32 unk, u32 flags} * string_count
  pool    : NUL terminated UTF-8
"""
from __future__ import annotations

import struct
import sys
from dataclasses import dataclass
from pathlib import Path

SLOT_NAMES = {0: "ja", 1: "en", 10: "zh_hant", 11: "zh_hans"}


@dataclass
class TtbString:
    text: str
    unk: int
    flags: int


@dataclass
class TtbEntry:
    group: int
    group_hash: int
    id_hash: int
    index: int


class Ttb:
    def __init__(self, data: bytes):
        if data[:4] != b"TTB0":
            raise ValueError("not a TTB0 file")
        self.data = data
        (_, _, self.group_count, self.lang_count, self.string_count, self.unk14,
         self.group_off, self.id_off, self.lang_off, self.pool_off) = struct.unpack_from("<4s9I", data, 0)
        slots = struct.unpack_from("<32I", data, 0x30)
        self.slots = [0] + [i for i in range(1, 32) if slots[i]]
        if len(self.slots) != self.lang_count:
            raise ValueError(f"language slots {self.slots} vs count {self.lang_count}")
        self.lang_block = {s: self.lang_off + slots[s] for s in self.slots}

        self.entries: list[TtbEntry] = []
        for g in range(self.group_count):
            ghash, _unk, count, id_byte_off = struct.unpack_from("<4I", data, self.group_off + g * 16)
            base = self.id_off + id_byte_off
            for k in range(count):
                id_hash, index = struct.unpack_from("<2I", data, base + k * 8)
                self.entries.append(TtbEntry(g, ghash, id_hash, index))

    def lang_name(self, slot: int) -> str:
        return SLOT_NAMES.get(slot, f"lang{slot}")

    def string(self, slot: int, index: int) -> TtbString:
        off, size, unk, flags = struct.unpack_from("<4I", self.data, self.lang_block[slot] + 4 + index * 16)
        raw = self.data[self.pool_off + off:self.pool_off + off + size]
        return TtbString(raw.rstrip(b"\0").decode("utf-8"), unk, flags)

    def strings(self, slot: int) -> list[str]:
        return [self.string(slot, i).text for i in range(self.string_count)]


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: python ttb.py text.ttb out.tsv")
        print("  columns: group, group_hash, id_hash, index, then one column per language")
        print("  (newlines inside a string are written as \\n)")
        return 1
    ttb = Ttb(Path(argv[1]).read_bytes())
    langs = [ttb.lang_name(s) for s in ttb.slots]
    cols = {s: ttb.strings(s) for s in ttb.slots}
    esc = lambda s: s.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(["group", "group_hash", "id_hash", "index", *langs]) + "\n")
        for e in ttb.entries:
            f.write("\t".join([str(e.group), f"{e.group_hash:08X}", f"{e.id_hash:08X}", str(e.index),
                               *(esc(cols[s][e.index]) for s in ttb.slots)]) + "\n")
    print(f"{len(ttb.entries)} strings, {ttb.group_count} groups, languages {langs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
