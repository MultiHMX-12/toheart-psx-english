#!/bin/bash
# The PS1 release installer: BUILD/ps1inst/ToHeartPS1_EN.exe (installer.nsi), carrying
# no ToHeart (2025) text (mask_ps1.py blanks it; ps1fill.exe puts it back from the player's
# copy). The discs are patched without the opening's lyrics; the subtitled DS37.STR sectors
# come as their own small patch (opening.xdelta).
#   tools/ps1/installer/make.sh          after tools/ps1/build.sh built the two discs
# Settings (environment): JP1, JP2, REMAKE, PY, TH_BUILD as for tools/ps1/build.sh, and
#   XDELTA_EXE   xdelta3.exe (Windows build), carried by the installer
# Needs: xdelta3, x86_64-w64-mingw32-gcc, gcc, makensis.
set -euo pipefail
K="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(realpath "$K/../../..")"
BUILD="$(realpath -m "${TH_BUILD:-$ROOT/build}")"
PY="${PY:-python3}"
O="$BUILD/ps1inst"
: "${JP1:?set JP1 to the original disc 1 .bin}" "${JP2:?set JP2 to the original disc 2 .bin}"
: "${REMAKE:?set REMAKE to the ToHeart (2025) folder}" "${XDELTA_EXE:?set XDELTA_EXE to xdelta3.exe}"
REL1="${REL1:-$BUILD/out/ToHeart EN (Disc 1).bin}"
REL2="${REL2:-$BUILD/out/ToHeart EN (Disc 2).bin}"
mkdir -p "$O"

echo "== disc 1 without the opening's lyrics"
"$PY" "$K/mask_ps1.py" nosub "$REL1" "$JP1" "$O/release1.bin" "$O/str.nsh"
. <(sed -n 's/^!define \(\w*\) \(.*\)$/\1=\2/p' "$O/str.nsh")

echo "== remake text blanked (mask_ps1.py)"
"$PY" "$K/mask_ps1.py" mask "$BUILD/script_en" "$O/release1.bin" "$REMAKE" "$O" 1 & p1=$!
"$PY" "$K/mask_ps1.py" mask "$BUILD/script_en" "$REL2" "$REMAKE" "$O" 2 & p2=$!
wait $p1; wait $p2

echo "== ps1fill"
x86_64-w64-mingw32-gcc -O2 -s -Wall -Wno-unused-function -Wl,--no-insert-timestamp -o "$O/ps1fill.exe" "$K/ps1fill.c"
gcc -O2 -Wall -Wno-unused-function -o "$O/ps1fill" "$K/ps1fill.c"
cp "$XDELTA_EXE" "$O/xdelta3.exe"

echo "== round trip (masked + fill = release)"
for d in 1 2; do
    cp --reflink=auto "$O/masked$d.bin" "$O/check.bin"
    "$O/ps1fill" "$O/check.bin" "$O/fill$d.bin" "$REMAKE/Binary/Text/text.ttb" | tail -1
    cmp "$O/check.bin" "$([ $d = 1 ] && echo "$O/release1.bin" || echo "$REL2")"
done
rm -f "$O/check.bin"

echo "== xdelta (original -> release without its text, 512 MB window)"
LIMIT=()
command -v systemd-run >/dev/null && LIMIT=(systemd-run --user --scope -q -p MemoryMax=3500M -p MemorySwapMax=0)
for d in 1 2; do
    JP=JP$d
    "${LIMIT[@]}" xdelta3 -e -9 -A -f -B 536870912 -s "${!JP}" "$O/masked$d.bin" "$O/ToHeart_EN_Disc$d.xdelta"
done
rm -f "$O/masked1.bin" "$O/masked2.bin" "$O/release1.bin"

echo "== opening (DS37.STR's sectors: original -> with lyrics)"
"$O/ps1fill" cut "$JP1" "$STR_ORIG_OFF" "$STR_LEN" "$O/op_jp.raw"
"$O/ps1fill" cut "$REL1" "$STR_OFF" "$STR_LEN" "$O/op_en.raw"
xdelta3 -e -9 -A -f -s "$O/op_jp.raw" "$O/op_en.raw" "$O/opening.xdelta"
rm -f "$O/op_jp.raw" "$O/op_en.raw"
ls -l "$O"/*.xdelta
cp "$K/LICENSES.txt" "$O/LICENSES.txt"

echo "== installer"
makensis -V2 -DDATA="$O" -DOUTFILE="$O/ToHeartPS1_EN.exe.new" "$K/installer.nsi"
mv -f "$O/ToHeartPS1_EN.exe.new" "$O/ToHeartPS1_EN.exe"
ls -l "$O/ToHeartPS1_EN.exe"
