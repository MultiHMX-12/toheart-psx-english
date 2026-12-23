"""English scenario blocks for the PS1 discs, from the script files (ps1_script.py).

    python script_build.py build ITEMS_DIR SCRIPT_DIR OUT_DIR
    python script_build.py todo ITEMS_DIR SCRIPT_DIR       messages still in Japanese

SCRIPT_DIR/<scene>.txt: one line per message (ps1_script.py); a line with English replaces
the message's text in its block (the waits around it stay). A text with English is wrapped
with {n} to the text window (440 px, the VWF widths of vwf_font.py); Japanese indents are
dropped, "..." stays dots, "--" becomes the game's dash symbol {1f:00}, "@" / ";" the heart
and the sweat drop. OUT_DIR/<pak>/<item>.bin for build_disc.py -i.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ps1_script as ps
import scene
import vwf_font

LINE_W = 440
SPACE_W = 5
CELL_W = 22
MAX_BLOCK = 40960

_W = None
JP = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff\uff01-\uff1a\uff1c-\uff1f\uff21-\uff5e]")


def widths():
    global _W
    if _W is None:
        _W = {chr(c): w for c, (g, w) in vwf_font.table().items()}
        _W[" "] = SPACE_W
    return _W


def tokens(s: str):
    return re.findall(r"\{[^}]*\}|.", s, re.S)


def tok_w(t: str) -> int:
    if t.startswith("{"):
        return CELL_W if re.match(r"\{(1e|1f|08):", t) else 0
    return widths().get(t, CELL_W)


def clean_en(e: str) -> str:
    lead = " " if re.match(r"^(\s|<3e8>|\u3000)", e) else ""
    e = e.replace("<3e8>", " ").replace("　", " ")
    for a in ("--", "─", "―", "—"):
        e = e.replace(a, "{1f:00}")
    e = e.replace("{note}", "♪").replace("＠", "{1f:03}").replace("；", "{1f:04}")
    e = e.replace("@", "{1f:03}").replace(";", "{1f:04}")
    e = re.sub(r"[“”]", '"', e)
    e = re.sub(r"[‘’]", "'", e)
    e = e.replace("…", "...")
    e = re.sub(r" +", " ", e).strip()
    return lead + e if e else e


LEFT = 28


def fit_positioned(text: str) -> str:
    def fix(m):
        xx, rest, body = int(m.group(1), 16), m.group(2), m.group(3)
        w = sum(tok_w(t) for t in tokens(body))
        rel = xx * 8 - LEFT
        if rel + w > LINE_W:
            xx = max(LEFT // 8 + 1, (LINE_W - w + LEFT) // 8)
        return "{06:%02x%s%s" % (xx, rest, body)
    return re.sub(r"\{06:([0-9a-f]{2})([0-9a-f]{2}\}(?:\{07:[0-9a-f]{4}\})?)((?:(?!\{(?:w|wa|n|p|06:[0-9a-f]+)\}).)*)",
                  fix, text)


def wrap(text: str, x0: int = 0) -> tuple[str, int]:
    out, x, last_space = [], x0, None
    for t in tokens(text):
        if t.startswith("{06:"):
            out.append(t)
            x, last_space = max(0, int(t[4:6], 16) * 8 - LEFT), None
            continue
        if t == "{n}":
            out.append(t)
            x, last_space = 0, None
            continue
        w = tok_w(t)
        if t == " " and x == 0:
            continue
        if x + w > LINE_W and t != " ":
            if last_space is not None:
                out[last_space] = "{n}"
                x = sum(tok_w(u) for u in out[last_space + 1:])
            else:
                out.append("{n}")
                x = 0
            last_space = None
        if t == " ":
            last_space = len(out)
        out.append(t)
        x += w
    return "".join(out), x


def clean_line(e: str) -> str:
    for a in ("--", "\u2014"):
        e = e.replace(a, "{1f:00}")
    return e.replace("{note}", "♪").replace("@", "{1f:03}").replace(";", "{1f:04}")


def finish(sc, texts: list[str], new: list[str | None]):
    new_texts = []
    x = 0
    for ti, t in enumerate(texts):
        s = new[ti]
        changed = s is not None
        if changed:
            s = re.sub(r"(\{n\}|^)((?:\{[^}]*\})*) ", r"\1\2", s)
            s = re.sub(r" ((?:\{(?!n\})[^}]*\})*)(\{n\})", r"\1\2", s)
            s = re.sub(r"(?<=[A-Za-z0-9!?,.\"'*~])(\{w\}(?:\{p\})?)(?=[A-Za-z\"'(*])", r"\1 ", s)
            s, x = wrap(fit_positioned(s), x)
        else:
            s, x = t, 0
        if re.search(r"(\{n\}|\{wa\})(\{[^}]*\})*$", s):
            x = 0
        new_texts.append(scene.encode(s) if changed else sc.texts[ti])
    sc.texts = new_texts
    return sc


def english_block(item: bytes, script_dir: Path, todo: list | None = None):
    sc, texts, msgs = ps.scene_messages(item)
    lines = ps.read_script(script_dir / f"{sc.id:04X}.txt", len(msgs))
    new: list[str | None] = [None] * len(texts)
    for (ti, a, b), en in reversed(list(zip(msgs, lines))):
        if en is None:
            if todo is not None:
                todo.append(f"{sc.id:04X}")
            continue
        s = new[ti] if new[ti] is not None else texts[ti]
        new[ti] = s[:a] + clean_line(en) + s[b:]
    return finish(sc, texts, new)


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("build", "todo"):
        print(__doc__)
        return 1
    cmd, items, script_dir = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if cmd == "todo":
        todo: list = []
        for _, b in ps.blocks(items):
            english_block(b, script_dir, todo)
        c = {}
        for k in todo:
            c[k] = c.get(k, 0) + 1
        for k, n in sorted(c.items()):
            print(f"{k}\t{n}")
        print(len(todo), "messages in Japanese in", len(c), "scenes")
        return 0
    out = Path(sys.argv[4])
    big, sizes = [], []
    for name, b in ps.blocks(items):
        nb = english_block(b, script_dir).build()
        sizes.append((len(nb), name))
        if len(nb) > MAX_BLOCK:
            big.append((name, len(nb)))
        pak, it = name.split("_")
        (out / pak).mkdir(parents=True, exist_ok=True)
        (out / pak / f"{it}.bin").write_bytes(nb)
    print("largest:", sorted(sizes)[-3:])
    print("blocks over the scene buffer:", big or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
