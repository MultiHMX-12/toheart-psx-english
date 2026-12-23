"""The PS1 opening movie (STR/DS37.STR, 320x160 at 15 fps) with the English opening lyrics.

    python str_subs.py ORIGINAL_DS37.STR PC_Op.mpg OUT.STR [--force]

The lyrics are the PS2 opening's (TEXT/video/op_lyrics.ass, its fonts in TEXT/video/fonts): the same song,
0.06 s later on the PS1. The romaji karaoke (top) and the English (bottom) keep their styles
and effects, sized again for the small frame. Frames are decoded with jPSXdec, the
lyrics burnt in with ffmpeg/libass on the PC opening (Op.mpg: the same picture at 640x320,
far cleaner than the STR's), scaled down, and every frame of the STR encoded again from it
(jPSXdec -replaceframes); the STR keeps its size and its audio.
Cached in BUILD/str: redone only when the lyrics, the fonts or this script change.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config

LYRICS = config.TEXT / "video" / "op_lyrics.ass"
FONTS = config.TEXT / "video" / "fonts"
CACHE = config.BUILD / "str"
JPSXDEC = config.JPSXDEC
SHIFT = 0.06
FPS = 15
XML_HEAD = '<?xml version="1.0"?>\n<str-replace version="0.3">\n'
XML_TAIL = "</str-replace>\n"

HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 320
PlayResY: 160
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
"""
EVENTS = """
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
SIZE = {"E": (17, 1.4, 0.6, 5), "R": (11, 1.0, 0.5, 12)}
BORD = 0.6
ORG = 160 / 478


def t_in(s: str) -> float:
    h, m, sec = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def t_out(t: float) -> str:
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ps1_ass() -> str:
    styles, events = [HEAD], [EVENTS]
    used = set()
    lines = LYRICS.read_text(encoding="utf-8-sig").splitlines()
    for line in lines:
        if not line.startswith("Dialogue:"):
            continue
        f = line[len("Dialogue:"):].strip().split(",", 9)
        if not re.fullmatch(r"LyricsOP[ER]\w*", f[3]):
            continue
        used.add(f[3])
        f[1], f[2] = t_out(t_in(f[1]) + SHIFT), t_out(t_in(f[2]) + SHIFT)
        f[5:8] = ["0", "0", "0"]
        f[9] = re.sub(r"\\bord([\d.]+)", lambda m: f"\\bord{float(m.group(1)) * BORD:g}", f[9])
        f[9] = re.sub(r"\\org\((-?[\d.]+),(-?[\d.]+)\)",
                      lambda m: f"\\org({round(float(m.group(1)) * ORG)},{round(float(m.group(2)) * ORG)})", f[9])
        events.append("Dialogue: " + ",".join(f) + "\n")
    for line in lines:
        if not line.startswith("Style:"):
            continue
        f = line[len("Style:"):].strip().split(",")
        name = f[0]
        if name not in used:
            continue
        used.discard(name)
        size, outline, shadow, margin = SIZE[name[8]]
        f[0], f[2], f[16], f[17] = name, str(size), str(outline), str(shadow)
        f[19], f[20], f[21] = "8", "8", str(margin)
        styles.append("Style: " + ",".join(f) + "\n")
    assert not used, f"styles missing from {LYRICS.name}: {sorted(used)}"
    return "".join(styles) + "".join(events)


def run(cmd, cwd):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"str_subs: {' '.join(map(str, cmd))} failed:\n{r.stdout[-2000:]}{r.stderr[-2000:]}")
    return r.stdout


def key(orig: Path, src: Path) -> str:
    h = hashlib.sha256()
    for p in [LYRICS, Path(__file__), *sorted(FONTS.iterdir())]:
        h.update(p.read_bytes())
    h.update(f"{orig.stat().st_size}:{src.stat().st_size}".encode())
    return h.hexdigest()[:16]


def burn(orig: Path, src: Path, out: Path, force: bool):
    k = key(orig, src)
    cached = CACHE / f"DS37_{k}.STR"
    if cached.exists() and not force:
        shutil.copyfile(cached, out)
        print(f"str_subs: DS37.STR from the cache ({cached.name})")
        return
    assert JPSXDEC.exists(), f"jPSXdec not found at {JPSXDEC} (set JPSXDEC)"
    w = CACHE / "work"
    shutil.rmtree(w, ignore_errors=True)
    for d in ("frames", "subbed", "check"):
        (w / d).mkdir(parents=True)
    shutil.copyfile(orig, w / "DS37.STR")
    (w / "lyrics.ass").write_text(ps1_ass(), encoding="utf-8")
    jx = ["java", "-jar", JPSXDEC]
    run(jx + ["-f", "DS37.STR", "-x", "DS37.idx"], w)
    video = [l for l in (w / "DS37.idx").read_text().splitlines() if "|Type:Video|" in l]
    assert len(video) == 1, "DS37: expected one video item"
    item = video[0].split("|")[0].split(":")[1]
    run(jx + ["-x", "DS37.idx", "-i", item, "-vf", "png", "-q", "high", "-noaud", "-dir", "frames"], w)
    frames = sorted((w / "frames").glob("*.png"))
    nd = len(frames[0].name.rsplit("[", 1)[1].split("]")[0])
    run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vf",
         f"fps={FPS}:round=near,ass=lyrics.ass:fontsdir={FONTS},scale=320:160:flags=area,format=rgb24",
         "-start_number", 0, f"subbed/%0{nd}d.png"], w)
    tail = 0
    for i, f in enumerate(frames):
        if not (w / f"subbed/{i:0{nd}d}.png").exists():
            shutil.copyfile(f, w / f"subbed/{i:0{nd}d}.png")
            tail += 1
    assert tail < FPS * 2, f"the PC movie is {tail} frames short"
    (w / "replace.xml").write_text(XML_HEAD + "".join(f'<replace frame="{i}">subbed/{i:0{nd}d}.png</replace>\n'
                                                      for i in range(len(frames))) + XML_TAIL)
    (w / "replace.log").write_text(run(jx + ["-x", "DS37.idx", "-i", item, "-replaceframes", "replace.xml"], w))
    assert (w / "DS37.STR").stat().st_size == orig.stat().st_size, "STR size changed"
    run(jx + ["-x", "DS37.idx", "-i", item, "-vf", "png", "-q", "high", "-noaud", "-dir", "check"], w)
    new = [ImageStat.Stat(ImageChops.difference(Image.open(w / "check" / f.name).convert("RGB"),
                                                Image.open(w / f"subbed/{i:0{nd}d}.png").convert("RGB"))).mean
           for i, f in enumerate(frames)]
    err = [max(m) for m in new]
    for old in CACHE.glob("DS37_*.STR"):
        old.unlink()
    shutil.copyfile(w / "DS37.STR", cached)
    shutil.copyfile(cached, out)
    print(f"str_subs: DS37.STR: {len(frames)} frames encoded again ({tail} from the STR itself), "
          f"error per frame {sum(err) / len(err):.1f}/255 on average, {max(err):.1f} at worst")


def main(a):
    if len(a) < 4:
        sys.exit(__doc__)
    burn(Path(a[1]).resolve(), Path(a[2]).resolve(), Path(a[3]).resolve(), "--force" in a)


if __name__ == "__main__":
    main(sys.argv)
