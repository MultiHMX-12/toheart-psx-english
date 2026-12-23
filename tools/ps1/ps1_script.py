"""ToHeart (PS1) scenario text as one editable .txt per scene, and the remake's English for it.

    python ps1_script.py dump ITEMS_DIR OUT_DIR             the Japanese: OUT_DIR/<scene>.txt
    python ps1_script.py match ITEMS_DIR TEXT.tsv OUT_DIR   remake strings per line
    python ps1_script.py export ITEMS_DIR MATCH_DIR OUT_DIR the script files, remake English in

ITEMS_DIR = one disc's PAK items (pak.py x); the scenario blocks are PAK 003..016 (scene.py),
one block per scene, named by its scene id (the PS2/PC hex scene number, 0F41...).
TEXT.tsv  = the remake's text.ttb as ttb.py dumps it (tools/remake/ttb.py; ja and en columns).

A line is one message: the printable text of a block's text between two waits ({w} click,
{wa} click and new page, {p} new page) or placements ({06}/{07}); line breaks ({n}), speed
and pause codes inside it belong to the line. Line N of a scene file is message N (d N) of the
scene, in block order, in every file (Japanese, match, script).

Japanese files show the text as read: name codes as <name> <family> <nick> <hira> <kata>,
symbols and the rare kanji as their characters, other codes dropped.

Script files (script_build.py reads them): each line is the English of the message, or its
Japanese followed by "　//EN: " (English may be typed after the marker) to keep the Japanese.
English is plain ASCII; "--" draws the game's dash, "@" the heart, ";" the sweat drop, "..."
stays dots; game codes may be written as {..} (scene.py tokens: {n} line break, {spd:XXXX},
{08:01} the given name...). The line is wrapped to the text window by script_build.py.

match writes OUT_DIR/<scene>.tsv: d, method (exact / aligned / gap / reuse / direction / date /
none, see tools/remake/match.py), score, remake string index, Japanese, remake ja, remake en.
export puts the English in: a remake string shared by consecutive messages is split by
sentences in proportion to their Japanese; honorifics follow the Japanese; quote marks follow
its 「」. Unmatched messages keep their Japanese with the marker.
"""
from __future__ import annotations

import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scene

KANJI1E = "眩騙睨綺曖囁羞丼滲嗅呻呟俯瞼咄洒嗟舐掟炒囁唸痺媚躊躇悸絆璧腑屁訝嘲噪揉籠渾腱炸峙憑贅訛筐蜃獺罠"
SYM1F = {0: "\u2500", 1: "\u2501", 2: "★", 3: "＠", 4: "；", 5: "", 6: "", 7: "…", 8: "ー"}
NAMECODE = {0: "<family>", 1: "<name>", 2: "<nick>", 3: "<hira>", 4: "<kata>"}
HARD = re.compile(r"\{(w|wa|p|06:[0-9a-f]+|07:[0-9a-f]+)\}")
EN_MARK = "　//EN: "


def blocks(items: Path):
    for k in range(3, 17):
        for f in sorted((items / f"{k:03d}").glob("*.bin")):
            yield f"{k:03d}_{f.stem}", f.read_bytes()


def full_texts(sc) -> list[bytes]:
    t = list(sc.texts)
    if t and not t[-1].endswith(b"\0"):
        t[-1] = t[-1] + sc.body[:sc.body.index(b"\0") + 1]
    return t


def pieces(text: str):
    out, cur, start = [], [], None
    for m in re.finditer(r"\{[^}]*\}|.", text, re.S):
        tok = m.group(0)
        printable = not tok.startswith("{") or re.match(r"\{(1e|1f|08|11):", tok)
        if printable:
            if start is None:
                start = m.start()
            cur.append(tok)
        else:
            if cur:
                out.append(("".join(cur), start, m.start()))
            cur, start = [], None
    if cur:
        out.append(("".join(cur), start, len(text)))
    return out


def messages(text: str) -> list[tuple[int, int]]:
    out: list[list[int]] = []
    for _, a, b in pieces(text):
        if out and not HARD.search(text[out[-1][1]:a]):
            out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def readable(s: str) -> str:
    def sub(m):
        k, v = m.group(1), int(m.group(2), 16)
        if k == "1e":
            return KANJI1E[v] if v < len(KANJI1E) else "?"
        if k == "1f":
            return SYM1F.get(v, "")
        return NAMECODE.get(v, "")
    s = re.sub(r"\{11:[0-9a-f]{2}\}", "<hira:1>", s)
    s = re.sub(r"\{(1e|1f|08):([0-9a-f]{2})\}", sub, s)
    return re.sub(r"\{[^}]*\}", "", s)


def scene_messages(item: bytes):
    sc = scene.Scene(item)
    texts = [scene.decode(t) for t in full_texts(sc)]
    return sc, texts, [(ti, a, b) for ti, t in enumerate(texts) for a, b in messages(t)]


def read_script(path: Path, n: int) -> list[str | None]:
    if not path.exists():
        return [None] * n
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) != n:
        sys.exit(f"{path}: {len(lines)} lines, the scene has {n} messages")
    mark = EN_MARK.strip()
    return [(x.split(mark, 1)[1].strip() or None) if mark in x else x for x in lines]



SENTENCE_RE = re.compile(r"(?<=[.!?…~])[\"'’”)]*\s+")
HONORIFICS = [
    (r"姫川琴音ちゃん", ["Kotone Himekawa"], "Kotone Himekawa"),
    (r"来栖川先輩", ["Kurusugawa", "Serika"], "Kurusugawa-senpai"),
    (r"坂下先輩", ["Sakashita"], "Sakashita-senpai"),
    (r"<family>先輩", ["Fujita", "Hiroyuki"], "Fujita-senpai"),
    (r"(?<![来栖川坂下>])先輩", ["Kurusugawa", "Fujita", "Serika", "Hiroyuki"], "Senpai"),
    (r"<name>ちゃん", ["Yuki", "Hiroyuki"], "Hiroyuki-chan"),
    (r"<name>さん", ["Mr. Hiroyuki", "Hiroyuki"], "Hiroyuki-san"),
    (r"<name>(?:くん|君)", ["Hiroyuki"], "Hiroyuki-kun"),
    (r"<family>(?:くん|君)", ["Mr. Fujita", "Fujita"], "Fujita-kun"),
    (r"<family>さん", ["Mr. Fujita", "Fujita"], "Fujita-san"),
    (r"<family>(?:様|さま)", ["Master Fujita", "Fujita"], "Fujita-sama"),
    (r"葵ちゃん", ["Aoi"], "Aoi-chan"),
    (r"琴音ちゃん", ["Kotone"], "Kotone-chan"),
    (r"理緒ちゃん", ["Rio"], "Rio-chan"),
    (r"志保ちゃん", ["Shiho"], "Shiho-chan"),
    (r"あかりちゃん", ["Akari"], "Akari-chan"),
    (r"雅史ちゃん", ["Masashi"], "Masashi-chan"),
    (r"メグミちゃん", ["Megumi"], "Megumi-chan"),
    (r"シンディさん", ["Cindy"], "Cindy-san"),
    (r"綾香さん", ["Ayaka"], "Ayaka-san"),
    (r"保科さん", ["Hoshina"], "Hoshina-san"),
    (r"好恵さん", ["Yoshie"], "Yoshie-san"),
    (r"神岸さん", ["Kamigishi"], "Kamigishi-san"),
    (r"セリオさん", ["Serio"], "Serio-san"),
    (r"長岡さん", ["Nagaoka"], "Nagaoka-san"),
    (r"姫川さん", ["Himekawa"], "Himekawa-san"),
    (r"来栖川さん", ["Kurusugawa"], "Kurusugawa-san"),
    (r"ラッセルさん", ["Russell"], "Russell-san"),
    (r"コックリさん", ["Kokkuri"], "Kokkuri-san"),
]
NOT_A_PERSON = re.compile(r" (?:Electric|Metals|Bank|Group|Corporation|Industries|Heavy|Family|family|"
                          r"Nagaoka|Matsubara|Hinayama|Kurusugawa|Fujita|Kamigishi|Hoshina|"
                          r"Himekawa|Miyauchi|Sakashita|Sato|Satou|Mizuki)\b")


def honorify(en: str, ja: str) -> str:
    if not en:
        return en
    for jp, bases, out in HONORIFICS:
        n = len(re.findall(jp, ja))
        if not n:
            continue
        ja = re.sub(jp, "", ja)
        n -= len(re.findall(r"(?<![\w-])" + re.escape(out) + r"(?![\w-])", en))
        if n <= 0:
            continue
        alt = "|".join(re.escape(b) for b in bases)
        pat = re.compile(r"(?<![\w-])(?:" + alt + r")(?: (?:" + alt + r"))?(?![\w-])")

        def rep(m):
            nonlocal n
            if n <= 0 or (" " not in m.group(0) and NOT_A_PERSON.match(en[m.end():])):
                return m.group(0)
            n -= 1
            return out
        en = pat.sub(rep, en)
    return en


def split_sentences(en: str) -> list[str]:
    parts = [p for p in SENTENCE_RE.split(en.strip()) if p]
    out: list[str] = []
    carry = ""
    for i, p in enumerate(parts):
        p = (carry + " " + p).strip() if carry else p
        carry = ""
        if len(p.split()) <= 2 and i < len(parts) - 1:
            carry = p
            continue
        out.append(p)
    if carry:
        out.append(carry)
    return out or [en]


def distribute(en: str, weights: list[int]) -> list[str]:
    n = len(weights)
    if n == 1:
        return [en]
    sents = split_sentences(en)
    total = sum(w or 1 for w in weights)
    if len(sents) < n:
        bounds, acc = [], 0
        for w in weights:
            acc += w or 1
            bounds.append(acc / total)
        en_total = sum(len(x) for x in sents) or 1
        out = [[] for _ in range(n)]
        pos = 0
        for x in sents:
            start = pos / en_total
            pos += len(x)
            out[next((i for i, b in enumerate(bounds) if start < b), n - 1)].append(x)
        return [" ".join(o) for o in out]
    lens = [len(s) for s in sents]
    en_total = sum(lens)
    out, k, acc_en, acc_w = [], 0, 0, 0
    for m in range(n):
        acc_w += weights[m] or 1
        target = en_total * acc_w / total
        start = k
        while k < len(sents) - (n - m - 1) and (k == start or acc_en + lens[k] / 2 <= target):
            acc_en += lens[k]
            k += 1
        if m == n - 1:
            k = len(sents)
        out.append(" ".join(sents[start:k]))
    return out


def ascii_en(s: str) -> str:
    s = s.replace("\\r\\n", " ").replace("\\n", " ").replace("\\r", " ")
    s = re.sub(r"<[^>]*>", "", s)
    for a, b in (("…", "..."), ("—", "--"), ("–", "--"), ("“", '"'), ("”", '"'), ("‘", "'"),
                 ("’", "'"), ("　", " "), ("♪", "{note}")):
        s = s.replace(a, b)
    s = "".join(c if ord(c) < 0x80 else unicodedata.normalize("NFKD", c)[0] for c in s)
    s = "".join(c for c in s if ord(c) < 0x80 or c == "♪")
    return re.sub(r"\s+", " ", s).strip()


def wordless(s: str) -> bool:
    return not any(unicodedata.category(c)[0] in "LN" for c in re.sub(r"<[^>]*>", "", s))


def punct_en(ja: str) -> str:
    t = re.sub(r"[…‥]+", "...", ja.strip("　 "))
    t = re.sub(r"[─━]+", "--", t)
    for a, b in (("「", '"'), ("」", '"'), ("・", "."), ("。", "."), ("？", "?"), ("！", "!"),
                 ("～", "~"), ("、", ","), ("　", " ")):
        t = t.replace(a, b)
    return t


def read_match(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8", newline="\n") as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            rows.append(dict(zip(head, line.rstrip("\n").split("\t"))))
    return rows


def export_scene(jp: list[str], rows: list[dict]) -> list[str]:
    out = [j + EN_MARK for j in jp]
    i = 0
    while i < len(rows):
        if not rows[i].get("index"):
            i += 1
            continue
        j = i + 1
        while j < len(rows) and rows[j].get("index") == rows[i]["index"]:
            j += 1
        group = list(range(i, j))
        weights = [len(re.sub(r"<[^>]*>|[「」　]", "", jp[k])) for k in group]
        parts = distribute(ascii_en(honorify(rows[i]["en"], "".join(jp[k] for k in group))), weights)
        for k, part in zip(group, parts):
            ja = jp[k].strip("　 ")
            if not part:
                out[k] = ""
                continue
            if ja.startswith("「") and not part.startswith('"'):
                part = '"' + part
            if ja.endswith("」") and "「" not in ja[1:-1] and not part.endswith('"'):
                part += '"'
            out[k] = part
        i = j
    if any(not o.endswith(EN_MARK) for o in out):
        for k, j in enumerate(jp):
            if out[k].endswith(EN_MARK) and wordless(j) and j.strip("　 "):
                out[k] = punct_en(j)
    return out



def dump(items: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for _, item in blocks(items):
        sc, texts, msgs = scene_messages(item)
        lines = [readable(texts[ti][a:b]) for ti, a, b in msgs]
        (out / f"{sc.id:04X}.txt").write_text("".join(x + "\n" for x in lines), encoding="utf-8")
        n += 1
    print(f"{n} scenes -> {out}")


def match(items: Path, tsv: Path, out: Path) -> None:
    sys.path.insert(0, str(HERE.parent / "remake"))
    import match as M
    out.mkdir(parents=True, exist_ok=True)
    ja, en = M.load_remake(tsv)
    m = M.Matcher(ja, en)
    total: Counter = Counter()
    esc = lambda s: str(s).replace("\n", "\\n").replace("\t", " ")
    for _, item in blocks(items):
        sc, texts, msgs = scene_messages(item)
        lines = [readable(texts[ti][a:b]) for ti, a, b in msgs]
        if not lines:
            continue
        rows = m.scene([([k + 1], t) for k, t in enumerate(lines)])
        total.update(r[1] for r in rows)
        with (out / f"{sc.id:04X}.tsv").open("w", encoding="utf-8") as f:
            f.write("d\tmethod\tscore\tindex\tps1\tja\ten\n")
            for r in rows:
                f.write("\t".join(esc(x) for x in r) + "\n")
    n = sum(total.values())
    print(f"{n} messages: " + ", ".join(f"{k} {total[k]} ({total[k] / n:.1%})" for k in M.METHODS))


def export(items: Path, match_dir: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    en = todo = 0
    for _, item in blocks(items):
        sc, texts, msgs = scene_messages(item)
        jp = [readable(texts[ti][a:b]) for ti, a, b in msgs]
        mf = match_dir / f"{sc.id:04X}.tsv"
        lines = export_scene(jp, read_match(mf)) if mf.exists() else [j + EN_MARK for j in jp]
        todo += sum(x.endswith(EN_MARK) for x in lines)
        en += sum(not x.endswith(EN_MARK) for x in lines)
        (out / f"{sc.id:04X}.txt").write_text("".join(x + "\n" for x in lines), encoding="utf-8")
    print(f"{en} lines in English, {todo} still marked {EN_MARK.strip()!r} -> {out}")


def main(a: list[str]) -> int:
    if len(a) == 4 and a[1] == "dump":
        dump(Path(a[2]), Path(a[3]))
    elif len(a) == 5 and a[1] == "match":
        match(Path(a[2]), Path(a[3]), Path(a[4]))
    elif len(a) == 5 and a[1] == "export":
        export(Path(a[2]), Path(a[3]), Path(a[4]))
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
