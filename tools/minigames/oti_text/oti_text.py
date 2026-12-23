"""Puzzle minigame tutorial (まるさんかくしかくばつ) in English.

The PS2 game runs its own port of the minigame from the executable (SLPS_254.12): the
*-elf commands. The PS1 overlay IMG/PRG/otim.bin (extract/build) is only the PS1 version's.

usage:
  python oti_text.py extract-elf SLPS_254.12 TXT
      Writes the executable's tutorial as an editable text file (only if TXT is new).
  python oti_text.py build-elf SLPS_254.12 TXT OUT
      The executable with the English of TXT (the half-width cells are drawn by
      vwf_oti_cell of the PS2 VWF patch, not in this repository).

  python oti_text.py extract OTIM.bin TXT
      Writes the tutorial as an editable text file (only if TXT does not exist yet).
  python oti_text.py font OTIKANJI.bmp
      Draws the half-width letters (font_6x16.png) into the empty corner of the
      otikanji sheet (rows 11-15, columns 11-20). minigames.py imports the sheet.
  python oti_text.py build OTIM.bin TXT OUT.bin
  python oti_text.py extract-ps1 077_0003.bin TXT
  python oti_text.py build-ps1 077_0003.bin TXT OUT.bin
      The same for the PS1 game's own build of the overlay (PAK 077 item 3, loaded at
      0x8008CF48): everything sits 0x6EC8 lower than in the PS2 copy.
      OTIM.bin with the English of TXT, the messages repacked and their pointers moved,
      and the cell routine (cell.c) that draws two half-width letters per cell.

How the game draws the text: each message is a list of 16-bit codes, one per 12x16 cell
of the otikanji sheet (21 tiles per row), on a 12 x 7 grid; 0xFFFD = new line, 0xFFFE =
wait for the player, 0xFFFF = end. English cells hold two letters (cell.c): 24 letters per
line, icons keep their full cell.
"""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lz
sys.path.insert(0, str(HERE.parents[1]))
import config

BASE = 0x80093DA0
AREA = (0x800FBE50, 0x800FCFA0)
TEXT_FIRST = 0x800FC1DC
CALL_SITE = 0x800AC488
ORIG_CELL = 0x800AC4E8
CODE_AT = 0x800FB400
CODE_END = 0x800FB838
CONTINUES = {0x800FC388, 0x800FCAE0}
NEWLINE, WAIT, END = 0xFFFD, 0xFFFE, 0xFFFF
PAGE = 0xFFFA
COLS, ROWS = 12, 7
GFX_PTR = 0x80079D48
GCC = config.gcc("")

ICONS = {"CURSOR": (12, 13), "DPAD": (20, 21), "O": (72,), "TRI": (73,), "SQ": (74,),
         "X": (75,), "L1": (76, 215), "R1": (77, 216), "L2": (138, 217),
         "RED": (191, 192), "BLUE": (193, 194), "GREEN": (201, 202), "GREY": (259, 260),
         "SP": (0,)}
INDENT = "{SP}"
JA = {0: "　", 1: "ま", 2: "ず", 3: "は", 4: "操", 5: "作", 6: "の", 7: "解", 8: "説", 9: "ね",
      10: "。", 11: "こ", 14: "印", 15: "を", 16: "、", 18: "ッ", 19: "ド", 22: "キ", 23: "ー",
      24: "で", 25: "上", 26: "下", 27: "左", 28: "右", 29: "に", 30: "移", 31: "動", 32: "さ",
      33: "せ", 34: "る", 35: "と", 36: "が", 37: "き", 38: "わ", 39: "け", 40: "あ", 41: "り",
      42: "基", 43: "本", 44: "的", 45: "す", 46: "ぎ", 47: "て", 48: "人", 49: "小", 50: "バ",
      51: "カ", 52: "し", 53: "た", 54: "明", 55: "次", 56: "ブ", 57: "ロ", 58: "ク", 59: "交",
      60: "換", 61: "や", 62: "方", 63: "だ", 64: "ど", 65: "い", 66: "コ", 67: "ン", 68: "ト",
      69: "ラ", 70: "ボ", 71: "タ", 78: "れ", 79: "も", 80: "か", 81: "ら", 82: "押", 83: "み",
      84: "同", 85: "じ", 86: "入", 87: "替", 88: "よ", 89: "ほ", 90: "っ", 91: "～", 92: "う",
      93: "出", 94: "来", 95: "ん", 96: "く", 97: "ば", 98: "つ", 99: "変", 100: "な", 101: "ふ",
      102: "そ", 103: "ぇ", 104: "置", 105: "場", 106: "今", 107: "無", 108: "好", 109: "ゲ",
      110: "ム", 111: "ゃ", 112: "消", 113: "簡", 114: "単", 115: "言", 116: "縦", 117: "横",
      118: "３", 119: "以", 120: "並", 121: "べ", 122: "え", 123: "ち", 124: "寸", 125: "法",
      126: "別", 127: "落", 128: "埋", 129: "め", 130: "お", 131: "立", 132: "会", 133: "『",
      134: "』", 135: "モ", 136: "大", 137: "！", 139: "自", 140: "分", 141: "風", 142: "行",
      143: "一", 144: "番", 145: "チ", 146: "ョ", 147: "危", 148: "険", 149: "届", 150: "状",
      151: "態", 152: "負", 153: "厄", 154: "介", 155: "降", 156: "対", 157: "戦", 158: "相",
      159: "手", 160: "送", 161: "ノ", 162: "ぱ", 163: "嬉", 164: "楽", 165: "感", 166: "連",
      167: "鎖", 168: "血", 169: "サ", 170: "ビ", 171: "ス", 172: "ぅ", 173: "ぁ", 174: "ご",
      175: "溜", 176: "？", 177: "開", 178: "注", 179: "意", 180: "止", 181: "放", 182: "ジ",
      183: "イ", 184: "事", 185: "ぐ", 186: "引", 187: "込", 188: "得", 189: "策", 190: "位",
      195: "続", 196: "呼", 197: "ょ", 198: "高", 199: "度", 200: "組", 203: "合", 204: "要",
      205: "ェ", 206: "時", 207: "２", 208: "起", 209: "間", 210: "更", 211: "…", 212: "テ",
      213: "多", 214: "段", 219: "超", 220: "他", 221: "知"}
FIRST_TILE_OF = {v[0]: k for k, v in ICONS.items()}


def load(path: Path) -> bytearray:
    return bytearray(lz.decompress(path.read_bytes()))


def word(d, va):
    return struct.unpack_from("<I", d, va - BASE)[0]


def refs(d) -> dict[int, list[tuple[int, int]]]:
    out = {}
    for i in range(0, len(d) - 40, 4):
        w = struct.unpack_from("<I", d, i)[0]
        if w >> 26 != 0xF:
            continue
        rt = (w >> 16) & 31
        for k in range(1, 10):
            w2 = struct.unpack_from("<I", d, i + 4 * k)[0]
            if (w2 >> 26) in (9, 0x23, 0x21, 0x25) and (w2 >> 21) & 31 == rt:
                lo = w2 & 0xFFFF
                a = ((w & 0xFFFF) << 16) + (lo - 0x10000 if lo >= 0x8000 else lo)
                if AREA[0] <= a < AREA[1] and (w2 >> 26) == 9:
                    out.setdefault(a, []).append((BASE + i, BASE + i + 4 * k))
                break
            if writes(w2) == rt:
                break
    return out


def writes(w: int) -> int | None:
    op = w >> 26
    if op == 0:
        return (w >> 11) & 31 if w & 0x3F not in (0x08, 0x0C, 0x0D, 0x11, 0x13, 0x18, 0x19, 0x1A, 0x1B) else None
    if op == 3:
        return 31
    if 8 <= op <= 15 or 0x20 <= op <= 0x26:
        return (w >> 16) & 31
    return None


def messages(d, starts):
    out = []
    text = [s for s in starts if s >= TEXT_FIRST]
    for n, s in enumerate(text):
        e = text[n + 1] if n + 1 < len(text) else AREA[1]
        out.append((s, list(struct.unpack_from(f"<{(e - s) // 2}H", d, s - BASE))))
    return out


def split_tail(ws):
    k = len(ws)
    while k and (ws[k - 1] >= 0xFF00 or ws[k - 1] == 0):
        k -= 1
    return ws[:k], ws[k:]


def ja_text(ws):
    out, i = [], 0
    while i < len(ws):
        w = ws[i]
        if w == NEWLINE:
            out.append("\\n")
        elif w >= 0xFF00:
            pass
        elif w in FIRST_TILE_OF and tuple(ws[i:i + len(ICONS[FIRST_TILE_OF[w]])]) == ICONS[FIRST_TILE_OF[w]]:
            out.append("{%s}" % FIRST_TILE_OF[w])
            i += len(ICONS[FIRST_TILE_OF[w]])
            continue
        else:
            out.append(JA.get(w, "<%d>" % w))
        i += 1
    return "".join(out).replace("　", "")


HEADER = """# Puzzle minigame tutorial (まるさんかくしかくばつ, IMG/PRG/otim.bin).
# One block per message, in the order they are shown:
#   [n]  keep the number
#   JP:  the original, for reference
#   EN:  your translation. Lines wrap by themselves at 24 letters (7 lines per box);
#        \\n starts a new paragraph, \\p a new box (after a button press; a text
#        longer than 7 lines gets one by itself). The first line of each box begins one
#        cell in, clear of the speaker's face; lines after \\n begin at the left edge. Icons: {CURSOR} {DPAD} {O} {TRI} {SQ}
#        {X} {L1} {R1} {L2} {RED} {BLUE} {GREEN} {GREY}. An empty EN keeps the Japanese.
# Messages marked (continues) go on where the previous one stopped (the game pauses
# in the middle of the sentence while the player acts).
"""


def extract(otim: Path, txt: Path):
    if txt.exists():
        raise SystemExit(f"{txt} exists, not overwritten")
    d = load(otim)
    out = [HEADER]
    for n, (s, ws) in enumerate(messages(d, sorted(set(refs(d)) | CONTINUES))):
        body, _ = split_tail(ws)
        tag = " (continues)" if s in CONTINUES else ""
        out.append(f"[{n}]{tag}\nJP: {ja_text(body)}\nEN: \n")
    txt.write_text("\n".join(out), encoding="utf-8")


def read_txt(txt: Path) -> dict[int, str]:
    out, cur = {}, None
    for line in txt.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\d+)\]", line)
        if m:
            cur = int(m.group(1))
        elif line.startswith("EN:") and cur is not None:
            out[cur] = line[3:].strip()
    return out


def tokens(en: str):
    out = []
    for part in re.split(r"(\{[A-Z0-9]+\}|\\[np])", en):
        if not part:
            continue
        if part in ("\\n", "\\p") or (part.startswith("{") and part[1:-1] in ICONS):
            out.append(part)
        elif part.startswith("{"):
            raise SystemExit(f"unknown icon {part}")
        else:
            for ch in part:
                if not (0x20 <= ord(ch) < 0x7F):
                    raise SystemExit(f"character {ch!r} is not ASCII")
                out.append(ch)
    return out


def width(item):
    return 2 * len(ICONS[item[1:-1]]) if item.startswith("{") else 1


def wrap(items, col0, line0=0, indent=True, paged=False):
    words, cur = [], []
    for it in items:
        if it in (" ", "\\n", "\\p"):
            if cur:
                words.append(cur)
                cur = []
            words.append([it])
        else:
            cur.append(it)
    if cur:
        words.append(cur)
    rows, pages = [], set()
    st = {"row": [], "col": col0, "line": line0, "wrapped": False}

    def start(new_box):
        if new_box:
            st["line"] = 0
            pages.add(len(rows))
        st["row"], st["col"] = [], 0
        if st["line"] == 0:
            st["row"], st["col"] = [INDENT], 2

    def end(force_box=False, wrapped=False):
        row = st["row"]
        while row and row[-1] == " ":
            row.pop()
        rows.append(row)
        st["line"] += 1
        start(force_box or (paged and st["line"] >= ROWS))
        st["wrapped"] = wrapped

    if indent and line0 == 0 and col0 == 0:
        st["row"], st["col"] = [INDENT], 2
    for w in words:
        if w in (["\\n"], ["\\p"]):
            empty = st["row"] in ([], [INDENT])
            if w == ["\\p"]:
                if empty and st["wrapped"]:
                    pages.add(len(rows))
                    st["line"] = 0
                    st["row"], st["col"] = [INDENT], 2
                else:
                    end(force_box=True)
            elif not (empty and st["wrapped"]):
                end()
            st["wrapped"] = False
            continue
        if w == [" "]:
            if st["col"] and st["row"] != [INDENT] and st["col"] < 2 * COLS:
                st["row"].append(" ")
                st["col"] += 1
            continue
        need = sum(width(x) + (1 if x.startswith("{") else 0) for x in w)
        if st["col"] + need > 2 * COLS and st["row"] not in ([], [INDENT]):
            end(wrapped=True)
        for x in w:
            if x.startswith("{") and st["col"] % 2:
                st["row"].append(" ")
                st["col"] += 1
            st["row"].append(x)
            st["col"] += width(x)
        st["wrapped"] = False
    rows.append(st["row"])
    wrap.pages = pages
    return rows


def cells_of(row):
    out, half = [], []
    for x in row + [None]:
        if x is None or x.startswith("{"):
            if half:
                half += [" "] * (len(half) % 2)
                for a, b in zip(half[0::2], half[1::2]):
                    ka, kb = ord(a) - 0x20, ord(b) - 0x20
                    out.append(0x4000 + (ka << 7) + kb if (ka or kb) else 0)
                half = []
            if x:
                out += list(ICONS[x[1:-1]])
        else:
            half.append(x)
    return out


def encode(en: str, col0: int, row0: int, label: str, indent: bool = True, paged: bool = False):
    col0 = (col0 + 1) // 2 * 2
    rows = wrap(tokens(en), col0, row0, indent, paged)
    out = []
    for r, row in enumerate(rows):
        codes = cells_of(row)
        out += codes
        if r + 1 == len(rows):
            break
        used = (col0 // 2 if r == 0 else 0) + len(codes)
        if r + 1 in wrap.pages:
            out.append(PAGE)
        elif used < COLS:
            out.append(NEWLINE)
    if not paged and row0 + len(rows) > ROWS:
        print(f"  warning: {label} needs {row0 + len(rows)} lines (the box has {ROWS})")
    last = sum(width(x) for x in rows[-1]) + (col0 if len(rows) == 1 else 0)
    return out, row0 + len(rows) - 1, last


def use_ps1():
    global BASE, AREA, TEXT_FIRST, CALL_SITE, ORIG_CELL, CODE_AT, CODE_END, CONTINUES, GFX_PTR, lz
    import importlib.util
    spec = importlib.util.spec_from_file_location("ps1_lz", HERE.parents[1] / "ps1/lz.py")
    lz = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lz)
    d = 0x6EC8
    BASE = 0x8008CF48
    AREA = (AREA[0] - d, AREA[1] - d)
    TEXT_FIRST, CALL_SITE, ORIG_CELL = TEXT_FIRST - d, CALL_SITE - d, ORIG_CELL - d
    CODE_AT, CODE_END = CODE_AT - d, CODE_END - d
    CONTINUES = {a - d for a in CONTINUES}
    GFX_PTR = 0x80077648


def compile_cell(at: int) -> bytes:
    with tempfile.TemporaryDirectory() as t:
        o, e, b = Path(t, "c.o"), Path(t, "c.elf"), Path(t, "c.bin")
        flags = ["-march=r3000", "-mabi=32", "-Os", "-fno-pic", "-mno-abicalls", "-G0",
                 "-ffreestanding", "-nostdlib", "-msoft-float", "-fno-builtin"]
        subprocess.run([str(GCC) + "gcc", *flags, f"-DTILE_FN={ORIG_CELL:#x}", f"-DGFX_PTR={GFX_PTR:#x}",
                        "-c", str(HERE / "cell.c"), "-o", str(o)], check=True)
        subprocess.run([str(GCC) + "ld", "-Ttext", hex(at), "-e", "oti_cell", str(o), "-o", str(e)],
                       check=True)
        subprocess.run([str(GCC) + "objcopy", "-O", "binary", "-j", ".text", str(e), str(b)], check=True)
        nm = subprocess.run([str(GCC) + "nm", str(e)], capture_output=True, text=True, check=True).stdout
        entry = int(next(l.split()[0] for l in nm.splitlines() if l.endswith(" oti_cell")), 16)
        return b.read_bytes(), entry


def build(otim: Path, txt: Path, out: Path):
    d = load(otim)
    rf = refs(d)
    starts = sorted(set(rf) | CONTINUES)
    en = read_txt(txt)
    msgs = messages(d, starts)
    blob, new_addr = bytearray(), {}
    row = col = 0
    for n, (s, ws) in enumerate(msgs):
        body, tail = split_tail(ws)
        if s not in CONTINUES:
            row = col = 0
        new_addr[s] = TEXT_FIRST + len(blob)
        if en.get(n):
            codes, row, col = encode(en[n], col, row, f"[{n}]", indent=s not in CONTINUES)
            ws = codes + tail
        else:
            col = 0
        if tail and tail[0] == NEWLINE:
            row, col = row + 1, 0
        blob += struct.pack(f"<{len(ws)}H", *ws)
    if TEXT_FIRST + len(blob) > AREA[1]:
        raise SystemExit(f"the English is {TEXT_FIRST + len(blob) - AREA[1]} bytes too long "
                         f"for the tutorial's space")
    code, entry = compile_cell(CODE_AT)
    if CODE_AT + len(code) > CODE_END or any(d[CODE_AT - BASE:CODE_AT - BASE + len(code)]) and \
            bytes(d[CODE_AT - BASE:CODE_AT - BASE + len(code)]) != code:
        raise SystemExit("no room for the cell routine")
    d[CODE_AT - BASE:CODE_AT - BASE + len(code)] = code
    o = TEXT_FIRST - BASE
    d[o:AREA[1] - BASE] = bytes(blob) + bytes(AREA[1] - TEXT_FIRST - len(blob))
    for old, new in new_addr.items():
        for lui, addiu in rf.get(old, []):
            hi, lo = (new + 0x8000) >> 16, new & 0xFFFF
            w1, w2 = word(d, lui), word(d, addiu)
            struct.pack_into("<I", d, lui - BASE, (w1 & 0xFFFF0000) | hi)
            struct.pack_into("<I", d, addiu - BASE, (w2 & 0xFFFF0000) | lo)
    jal = lambda t: 0x0C000000 | ((t >> 2) & 0x3FFFFFF)
    if word(d, CALL_SITE) != jal(ORIG_CELL):
        raise SystemExit(f"{CALL_SITE:08X} is not the expected call")
    struct.pack_into("<I", d, CALL_SITE - BASE, jal(entry))
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    out.write_bytes(lz.compress(bytes(d)))
    print(f"puzzle tutorial: {sum(1 for v in en.values() if v)} messages in English, "
          f"{AREA[1] - TEXT_FIRST - len(blob)} bytes left")


ELF_AREA = (0x2BDF80, 0x2BEE60)


def eoff(va):
    return va - 0x100000 + 0x80


def elf_starts(d) -> list[int]:
    ws = struct.unpack_from(f"<{(ELF_AREA[1] - ELF_AREA[0]) // 2}H", d, eoff(ELF_AREA[0]))
    out = [ELF_AREA[0]]
    for i, w in enumerate(ws):
        if w == WAIT:
            n = (ELF_AREA[0] + 2 * i + 2 + 15) & ~15
            if n < ELF_AREA[1]:
                out.append(n)
    return out


def _writes(w):
    op = w >> 26
    if op in (0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x19, 0x20, 0x21, 0x23, 0x24, 0x25, 0x37):
        return (w >> 16) & 31
    if op == 0:
        return (w >> 11) & 31
    return None


def elf_refs(d) -> dict[int, list[tuple[int, int]]]:
    starts = set(elf_starts(d))
    lo_end = eoff(ELF_AREA[0])
    out = {}
    luis = []
    for i in range(eoff(0x100000), lo_end, 4):
        w = struct.unpack_from("<I", d, i)[0]
        if w >> 26 != 0xF:
            continue
        luis.append(i)
        rt = (w >> 16) & 31
        for k in range(1, 40):
            w2 = struct.unpack_from("<I", d, i + 4 * k)[0]
            if w2 >> 26 == 9 and (w2 >> 21) & 31 == rt:
                lo = w2 & 0xFFFF
                a = ((w & 0xFFFF) << 16) + (lo - 0x10000 if lo >= 0x8000 else lo)
                if a in starts:
                    out.setdefault(a, []).append((i, i + 4 * k))
            if _writes(w2) == rt:
                break
    for a in starts - set(out):
        hi, lo = (a + 0x8000) >> 16, a & 0xFFFF
        for i in luis:
            w = struct.unpack_from("<I", d, i)[0]
            if w & 0xFFFF != hi:
                continue
            rt = (w >> 16) & 31
            for k in range(1, 16):
                w2 = struct.unpack_from("<I", d, i + 4 * k)[0]
                if w2 >> 26 == 9 and (w2 >> 21) & 31 == rt and w2 & 0xFFFF == lo:
                    out.setdefault(a, []).append((i, i + 4 * k))
    missing = starts - set(out)
    if missing:
        raise SystemExit("no pointer found to " + ", ".join(f"{a:X}" for a in sorted(missing)))
    return out


def elf_messages(d, rf):
    starts = sorted(rf)
    out = []
    for n, s in enumerate(starts):
        e = starts[n + 1] if n + 1 < len(starts) else ELF_AREA[1]
        out.append((s, list(struct.unpack_from(f"<{(e - s) // 2}H", d, eoff(s)))))
    return out


def extract_elf(elf: Path, txt: Path):
    if txt.exists():
        raise SystemExit(f"{txt} exists, not overwritten")
    d = elf.read_bytes()
    out = [HEADER.replace("IMG/PRG/otim.bin", "SLPS_254.12")]
    for n, (s, ws) in enumerate(elf_messages(d, elf_refs(d))):
        body, _ = split_tail(ws)
        out.append(f"[{n}]\nJP: {ja_text(body)}\nEN: \n")
    txt.write_text("\n".join(out), encoding="utf-8")


def build_elf(elf: Path, txt: Path, out: Path):
    d = bytearray(elf.read_bytes())
    rf = elf_refs(d)
    msgs = elf_messages(d, rf)
    if len(msgs) != 43:
        raise SystemExit(f"{len(msgs)} tutorial messages found, expected 43")
    en = read_txt(txt)
    blob, new_addr = bytearray(), {}
    for n, (s, ws) in enumerate(msgs):
        body, tail = split_tail(ws)
        new_addr[s] = ELF_AREA[0] + len(blob)
        if en.get(n):
            codes, _, _ = encode(en[n], 0, 0, f"[{n}]", paged=True)
            ws = codes + [x for x in tail if x]
        blob += struct.pack(f"<{len(ws)}H", *ws)
        blob += bytes(-len(blob) % 16)
    if ELF_AREA[0] + len(blob) > ELF_AREA[1]:
        raise SystemExit(f"the English is {ELF_AREA[0] + len(blob) - ELF_AREA[1]} bytes too "
                         f"long for the tutorial's space")
    d[eoff(ELF_AREA[0]):eoff(ELF_AREA[1])] = bytes(blob) + bytes(ELF_AREA[1] - ELF_AREA[0] - len(blob))
    for old, new in new_addr.items():
        for lui, addiu in rf.get(old, []):
            hi, lo = (new + 0x8000) >> 16, new & 0xFFFF
            w1, w2 = struct.unpack_from("<II", d, lui)[0], struct.unpack_from("<I", d, addiu)[0]
            struct.pack_into("<I", d, lui, (w1 & 0xFFFF0000) | hi)
            struct.pack_into("<I", d, addiu, (w2 & 0xFFFF0000) | lo)
    Path(out).write_bytes(d)
    print(f"puzzle tutorial: {sum(1 for v in en.values() if v)} messages in English, "
          f"{ELF_AREA[1] - ELF_AREA[0] - len(blob)} bytes left")


FONT_ROW0, FONT_COL0, FONT_COLS = 11, 11, 10


def font(bmp: Path):
    sys.path.insert(0, str(HERE.parent))
    import bmpimg
    import numpy as np
    from PIL import Image
    idx, pal, dep = bmpimg._read_indexed(bmp)
    idx = idx.copy()
    P = np.array(pal, float)
    sheet = np.asarray(Image.open(config.font("font_6x16.png")).convert("RGB")).astype(float)
    for k in range(1, 96):
        g = sheet[:, k * 6:k * 6 + 6]
        j = k >> 1
        ty = (FONT_ROW0 + j // FONT_COLS) * 16
        tx = (FONT_COL0 + j % FONT_COLS) * 12 + (k & 1) * 6
        dd = ((g.reshape(-1, 1, 3) - P[None]) ** 2).sum(-1)
        idx[ty:ty + 16, tx:tx + 6] = dd.argmin(1).reshape(16, 6)
    bmpimg.write_bmp(bmp, idx, pal, dep)
    print(f"letters drawn into {bmp}")


if __name__ == "__main__":
    a = sys.argv
    if len(a) == 4 and a[1] == "extract":
        extract(Path(a[2]), Path(a[3]))
    elif len(a) == 4 and a[1] == "extract-elf":
        extract_elf(Path(a[2]), Path(a[3]))
    elif len(a) == 5 and a[1] == "build-elf":
        build_elf(Path(a[2]), Path(a[3]), Path(a[4]))
    elif len(a) == 3 and a[1] == "font":
        font(Path(a[2]))
    elif len(a) == 4 and a[1] == "extract-ps1":
        use_ps1()
        extract(Path(a[2]), Path(a[3]))
    elif len(a) == 5 and a[1] == "build-ps1":
        use_ps1()
        build(Path(a[2]), Path(a[3]), Path(a[4]))
    elif len(a) == 5 and a[1] == "build":
        build(Path(a[2]), Path(a[3]), Path(a[4]))
    else:
        print(__doc__)
        raise SystemExit(1)
