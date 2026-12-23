#!/bin/bash
# ToHeart (PS1, SLPS-01919/01920) in English.
#
#   tools/ps1/build.sh text    the text to translate, from the discs and the remake:
#                                BUILD/jp/<scene>.txt       the Japanese script
#                                BUILD/match/<scene>.tsv    remake strings matched to it
#                                TEXT/script/<scene>.txt    the script with the remake's English
#                                                           (BUILD/script_remake if TEXT/script exists)
#                                TEXT/minigames/            minigame images and the puzzle tutorial
#                                                           (only if TEXT/minigames does not exist)
#   tools/ps1/build.sh         the discs: BUILD/out/ToHeart EN (Disc 1|2).bin/.cue
#
# Settings (environment):
#   JP1, JP2   the original discs as .bin (MODE2/2352, one track)
#   REMAKE     the ToHeart (2025) folder (Binary/Text/text.ttb), for "text"
#   PCPSE      the PC To Heart PSE folder: sys.pak (the font), Op.mpg (the opening's picture)
#   PY         python 3 with numpy, Pillow, scikit-image; pykakasi for "text"
#   TH_TEXT, TH_BUILD, TH_FONTS, TH_PC_FONT, TH_GCC, JPSXDEC: see tools/config.py
# Needs dumpsxiso and mkpsxiso, the mipsel-none-elf toolchain; for the opening java and ffmpeg.
# Every part of the translation is optional: what TEXT lacks stays Japanese.
set -euo pipefail
K="$(cd "$(dirname "$0")" && pwd)"
T="$(dirname "$K")"
ROOT="$(dirname "$T")"
export TH_TEXT="$(realpath -m "${TH_TEXT:-$ROOT/text}")"
export TH_BUILD="$(realpath -m "${TH_BUILD:-$ROOT/build}")"
TEXT="$TH_TEXT" B="$TH_BUILD"
PY="${PY:-python3}"
: "${JP1:?set JP1 to the original disc 1 .bin}" "${JP2:?set JP2 to the original disc 2 .bin}"
mkdir -p "$B"

prepare() {
    for d in 1 2; do
        JP=JP$d
        if [[ ! -f "$B/disc$d.xml" ]]; then
            echo "== disc $d: files (dumpsxiso)"
            dumpsxiso -x "$B/disc$d" -s "$B/disc$d.xml" "${!JP}" >/dev/null
        fi
        if [[ ! -d "$B/items$d" ]]; then
            echo "== disc $d: PAK items"
            "$PY" "$K/pak.py" x "$B/disc$d" "${!JP}" "$B/items$d"
        fi
    done
}

text() {
    prepare
    echo "== Japanese script"
    "$PY" "$K/ps1_script.py" dump "$B/items1" "$B/jp"
    : "${REMAKE:?set REMAKE to the ToHeart (2025) folder}"
    echo "== remake text"
    "$PY" "$T/remake/ttb.py" "$REMAKE/Binary/Text/text.ttb" "$B/remake_text.tsv"
    "$PY" "$K/ps1_script.py" match "$B/items1" "$B/remake_text.tsv" "$B/match"
    out="$TEXT/script"
    [[ -d "$out" ]] && out="$B/script_remake"
    "$PY" "$K/ps1_script.py" export "$B/items1" "$B/match" "$out"
    if [[ ! -d "$TEXT/minigames" ]]; then
        echo "== minigame images"
        "$PY" "$K/minigame_img.py" "$B/items1" "$B/img"
        "$PY" "$T/minigames/minigames.py" extract "$B/img" "$TEXT/minigames"
        "$PY" "$T/minigames/oti_text/oti_text.py" extract-ps1 "$B/items1/077/0003.bin" \
            "$TEXT/minigames/puzzle_tutorial_ps1.txt"
    fi
}

discs() {
    prepare
    if [[ -z "${TH_PC_FONT:-}" && ! -f "$B/pc/sys/FONTEX24.FD0" ]]; then
        : "${PCPSE:?set PCPSE to the PC To Heart PSE folder (or TH_PC_FONT)}"
        echo "== PC font"
        "$PY" "$T/pc/leafpack.py" "$PCPSE/sys.pak" "$B/pc/sys" FONTEX24.FD0 >/dev/null
    fi
    local I=() F=()
    if [[ -d "$TEXT/script" ]]; then
        echo "== script"
        rm -rf "$B/script_en"
        "$PY" "$K/script_build.py" build "$B/items1" "$TEXT/script" "$B/script_en"
        I+=(-i "$B/script_en")
        if [[ -d "$TEXT/radio" ]]; then
            echo "== radio subtitles"
            rm -rf "$B/radio"
            "$PY" "$K/radio.py" "$B/script_en" "$B/radio" >/dev/null
            I+=(-i "$B/radio")
        fi
    fi
    local D=()
    if [[ -f "$TEXT/menu/ps1_labels.tsv" ]]; then
        echo "== menu graphics"
        rm -rf "$B/labels"
        "$PY" "$K/labels.py" build "$B/items1" "$TEXT/menu/ps1_labels.tsv" "$B/labels"
        D+=(-i "$B/labels")
    fi
    if [[ -f "$TEXT/menu/ps1_credits.txt" ]]; then
        echo "== staff roll"
        rm -rf "$B/credits"
        "$PY" "$K/credits.py" "$B/items1" "$TEXT/menu/ps1_credits.txt" "$B/credits"
        D+=(-i "$B/credits")
    fi
    local M=0
    if [[ -d "$TEXT/minigames" ]]; then
        echo "== minigames"
        "$PY" "$K/minigame_img.py" "$B/items1" "$B/img" >/dev/null
        rm -rf "$B/mg_src" "$B/mg_en"
        cp -rL "$TEXT/minigames" "$B/mg_src"
        NT="$TEXT/minigames_no_text"
        for g in heart_to_heart shooter_lady_witch puzzle_circle_triangle; do
            [[ -f "$B/mg_src/$g/english.txt" && -d "$NT/$g" ]] || continue
            if [[ $g = heart_to_heart ]]; then
                "$PY" "$T/minigames/h2h_text/h2h_text.py" "$B/mg_src/$g/english.txt" "$NT/$g" "$B/mg_src/$g" "$B/img"
            else
                "$PY" "$T/minigames/h2h_text/stg_text.py" "$B/mg_src/$g/english.txt" "$NT/$g" "$B/mg_src/$g"
            fi
        done
        "$PY" "$T/minigames/minigames.py" import "$B/mg_src" "$B/img" "$B/mg_en" | tail -1
        M=1
    fi
    echo "== disc messages"
    rm -rf "$B/discmsg"
    "$PY" "$K/disc_prompt.py" "$B/items1" "$B/discmsg"
    local E=(-i "$B/discmsg")
    if [[ -f "$TEXT/credits/english.txt" ]]; then
        echo "== cast pages"
        rm -rf "$B/cast"
        "$PY" "$K/cast.py" "$B/items1" "$TEXT/credits/english.txt" "$B/cast"
        E+=(-i "$B/cast")
    fi
    if [[ -f "$TEXT/video/op_lyrics.ass" ]]; then
        echo "== opening lyrics"
        : "${PCPSE:?set PCPSE to the PC To Heart PSE folder (Op.mpg)}"
        "$PY" "$K/str_subs.py" "$B/disc1/STR/DS37.STR" "$PCPSE/Op.mpg" "$B/str/DS37.STR"
        F=(-f "STR/DS37.STR=$B/str/DS37.STR")
    fi
    mkdir -p "$B/out"
    for d in 1 2; do
        JP=JP$d
        echo "== disc $d"
        rm -rf "$B/ovl$d" "$B/mini$d"
        mkdir -p "$B/ovl$d/077"
        "$PY" "$K/overlay.py" build "$B/items$d/077/0001.bin" "$B/ovl$d/077/0001.bin" >/dev/null
        local G=() X=()
        [[ $d = 1 ]] && X=("${F[@]}")
        if [[ $M = 1 ]]; then
            "$PY" "$K/minigames.py" "$B/items$d" "$B/img" "$B/mg_en" "$B/mini$d" >/dev/null
            G=(-i "$B/mini$d")
        fi
        "$PY" "$K/build_disc.py" "$B/disc$d" "${!JP}" "$B/disc$d.xml" "$B/out/ToHeart EN (Disc $d).bin" \
            "${I[@]}" -i "$B/ovl$d" "${D[@]}" "${G[@]}" "${E[@]}" "${X[@]}" | tail -1
    done
}

case "${1:-}" in
    text) text ;;
    "") discs ;;
    *) sed -n '2,22p' "$0"; exit 1 ;;
esac
