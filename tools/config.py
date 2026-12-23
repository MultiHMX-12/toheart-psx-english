"""Where the tools find what is not in the repository. Environment variables override:

  TH_TEXT     the translation (default text/ beside tools/): script/, menu/, credits/,
              radio/, minigames/, minigames_no_text/, video/ (see text/README.md)
  TH_BUILD    work and output folder (default build/)
  TH_FONTS    folders (":"-separated) searched, with their subfolders, for the font files
              the tools name (default fonts/ beside tools/)
  TH_PC_FONT  FONTEX24.FD0 of the PC To Heart PSE (default: BUILD/pc/sys, unpacked by build.sh)
  TH_GCC      mipsel-none-elf toolchain prefix (default: on PATH, else ~/.local/opt/gcc-mipsel-none-elf/bin)
  JPSXDEC     jpsxdec.jar (the opening movie)
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _p(var: str, default: Path) -> Path:
    return Path(os.environ[var]).expanduser() if os.environ.get(var) else default


TEXT = _p("TH_TEXT", ROOT / "text")
BUILD = _p("TH_BUILD", ROOT / "build")
FONTS = [Path(x).expanduser() for x in os.environ["TH_FONTS"].split(os.pathsep)] \
    if os.environ.get("TH_FONTS") else [ROOT / "fonts"]
PC_FONT = _p("TH_PC_FONT", BUILD / "pc" / "sys" / "FONTEX24.FD0")
JPSXDEC = _p("JPSXDEC", ROOT / "jpsxdec" / "jpsxdec.jar")


def gcc(tool: str) -> str:
    pre = os.environ.get("TH_GCC")
    if not pre:
        pre = "mipsel-none-elf-"
        if not shutil.which(pre + "gcc"):
            pre = str(Path.home() / ".local/opt/gcc-mipsel-none-elf/bin/mipsel-none-elf-")
    return pre + tool


FONT_DIRS = [*FONTS, Path.home() / ".local/share/fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts")]


def font(name: str) -> Path:
    for d in FONT_DIRS:
        if d.is_dir():
            hit = next(iter(sorted(d.rglob(name))), None)
            if hit:
                return hit
    sys.exit(f"font {name!r} not found: put it in {FONTS[0]} (or set TH_FONTS)")
