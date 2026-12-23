"""Build a ToHeart PS1 disc image with replaced PAK items and/or executable.

    python build_disc.py DISC_DIR DISC.bin LAYOUT.xml OUT.bin [-i ITEMS_DIR]... [-e EXE] [-f PATH=FILE]...

DISC_DIR   the original disc's files (dumpsxiso), DISC.bin its image (for the original LBAs)
LAYOUT.xml the dumpsxiso layout of the original
-i DIR     replacement items DIR/<pak>/<NNNN>.bin (e.g. 003/0001.bin); later dirs win
-e EXE     replacement executable (before the position table is written)
-f P=FILE  replace the disc file P (e.g. PAK/077.PAK) as a whole

The PAKs are rebuilt from their items, the files laid out by mkpsxiso, then the
executable's position table is rewritten for the new LBAs (pak.write_table) and the image
built. With no replacements the result is the original image, byte for byte.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pak


def mkpsxiso_lbas(xml: Path, work: Path) -> dict[str, int]:
    log = work / "lba.txt"
    subprocess.run(["mkpsxiso", "-q", "-y", "-noisogen", "-lba", str(log), str(xml)], check=True)
    lbas, stack = {}, []
    for line in log.read_text(errors="replace").splitlines():
        f = [c.strip() for c in line.split("|")]
        if len(f) < 4 or f[0] not in ("File", "Dir", "STR", "XA", "DA") or not f[3].isdigit():
            continue
        indent = len(line) - len(line.lstrip())
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if f[0] == "Dir":
            stack.append((indent, f[1]))
        else:
            lbas["/".join([d for _, d in stack] + [f[1]])] = int(f[3])
    return lbas


def main(a):
    if len(a) < 5:
        print(__doc__)
        return 1
    disc, bin_path, xml_in, out = Path(a[1]), Path(a[2]), Path(a[3]), Path(a[4])
    items_dirs, exe_file, files = [], None, {}
    k = 5
    while k < len(a):
        if a[k] == "-i":
            items_dirs.append(Path(a[k + 1]))
        elif a[k] == "-e":
            exe_file = Path(a[k + 1])
        elif a[k] == "-f":
            p, _, f = a[k + 1].partition("=")
            files[p] = Path(f)
        else:
            raise SystemExit(f"unknown option {a[k]}")
        k += 2
    paks, rest = pak.layout(disc, bin_path)
    items = pak.split(disc, paks)
    changed = set()
    for d in items_dirs:
        for p in items:
            sub = d / Path(p).stem
            if not sub.is_dir():
                continue
            for f in sub.glob("*.bin"):
                i = int(f.stem)
                b = f.read_bytes()
                b += bytes(-len(b) % pak.SECTOR)
                if items[p][i] != b:
                    items[p][i] = b
                    changed.add(p)
    work = Path(tempfile.mkdtemp(prefix="th_disc_", dir=os.environ.get("TMPDIR")))
    try:
        tree = work / "tree"
        for root, dirs, fs in os.walk(disc):
            r = Path(root).relative_to(disc)
            (tree / r).mkdir(parents=True, exist_ok=True)
            for f in fs:
                rel = (r / f).as_posix()
                dst = tree / r / f
                if rel in files:
                    os.symlink(files[rel].resolve(), dst)
                elif rel in changed:
                    dst.write_bytes(pak.join(items[rel]))
                elif rel == pak.exe_name(disc).name:
                    pass
                else:
                    os.symlink((disc / rel).resolve(), dst)
        exe_name = pak.exe_name(disc).name
        exe = bytearray((exe_file or disc / exe_name).read_bytes())
        (tree / exe_name).write_bytes(exe)
        x = xml_in.read_text()
        src = re.search(r'<directory_tree source="([^"]*)"', x).group(1)
        x = x.replace(f'source="{src}"', f'source="{tree}"')
        x = re.sub(r'<license file="[^"]*/([^"/]*)"', lambda m: f'<license file="{tree}/{m.group(1)}"', x)
        xml = work / "disc.xml"
        xml.write_text(x)
        lbas = mkpsxiso_lbas(xml, work)
        orig = {p: l for p, (l, _) in pak.iso_files(bin_path).items()}
        VOICES = sorted(p for p in orig if re.fullmatch(r"PAK/V\d+\.PAK", p))
        delta = orig[VOICES[0]] - lbas[VOICES[0]]
        if delta:
            pat = r'<dummy sectors="(\d+)"([^>]*)/>(\s*<file name="' + Path(VOICES[0]).name + '")'
            m = re.search(pat, x)
            n = int(m.group(1)) + delta
            if n < 0:
                raise SystemExit(f"the PAKs grew {-n} sectors past {VOICES[0]}")
            x = x[:m.start()] + f'<dummy sectors="{n}"{m.group(2)}/>{m.group(3)}' + x[m.end():]
            xml.write_text(x)
            lbas = mkpsxiso_lbas(xml, work)
        for v in VOICES:
            assert lbas[v] == orig[v], (v, lbas[v], orig[v])
        sizes = {p: [len(b) // pak.SECTOR for b in its] for p, its in items.items()}
        pak.write_table(exe, paks, rest, lbas, sizes)
        (tree / exe_name).write_bytes(exe)
        cue = out.with_suffix(".cue")
        subprocess.run(["mkpsxiso", "-q", "-y", "-o", str(out), "-c", str(cue), str(xml)], check=True)
        cue.write_text(cue.read_text().replace(str(out.parent) + "/", ""))
        print(f"{out}: {len(changed)} PAKs rebuilt" + (", new executable" if exe_file else ""))
    finally:
        shutil.rmtree(work)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
