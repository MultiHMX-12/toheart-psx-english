# Building the translation

Tools to build an English version of ToHeart for the PlayStation (SLPS-01919/01920, 2 discs):
the scenario script, menus, ending credits, minigames, radio subtitles and the opening lyrics,
with a variable-width font. **No translated text is included.** The tools get the Japanese
script off your discs and match it to the English of ToHeart (2025), the remake. You need your
own copies of the games.

## What you need

- Your own discs, ripped as `.bin` (MODE2/2352, one track).
- ToHeart (2025), for its `Binary/Text/text.ttb`.
- The PC To Heart PSE: `sys.pak` (the English letters are drawn from its font).
- `Op.mpg`: the PSX opening in better quality; the lyrics from op_lyrics.ass are drawn onto it, and the result replaces the PS1 movie's frames.
- Programs:
  - `dumpsxiso` and `mkpsxiso` ([mkpsxiso](https://github.com/Lameguy64/mkpsxiso)).
  - A `mipsel-none-elf` GCC toolchain.
  - Python 3 with `numpy`, `Pillow`, `scikit-image`, and `pykakasi` (needed for `build.sh text`).
  - For the opening: Java with [jPSXdec](https://github.com/m35/jpsxdec), and `ffmpeg` with libass.
  - For the installer: `xdelta3`, `x86_64-w64-mingw32-gcc`, `makensis`, and a Windows `xdelta3.exe`.
- Fonts, which are not included. Put them in `fonts/` (or point `TH_FONTS` at your folders):
  - `Chianti BT Roman.ttf`: cast pages.
  - `DejaVuSans-Bold.ttf`, `DejaVuSans-BoldOblique.ttf`: labels, disc prompt.
  - `Happiness.OTF` (FOT Pop Happiness): labels, Heart by Heart.
  - `03_FOT-HummingStd-D.otf`, `04_FOT-HummingStd-B.otf`, `05_FOT-HummingStd-E.otf`: labels, minigames.
  - `MS PGothic.ttf`: the shooter's how-to-play page.
  - Two bitmap fonts, only for the minigames:
    - `font_16x12.png`: ASCII 0x20-0x7E in 16x12 cells, for the Heart by Heart sprites.
    - `font_6x16.png`: the puzzle tutorial's half-width letters, 6x16 each.

## Settings

Every setting is an environment variable:

| Variable | Meaning |
|---|---|
| `JP1`, `JP2` | The original disc images (`.bin`). |
| `REMAKE` | The ToHeart (2025) folder. |
| `PCPSE` | The To Heart PSE folder. |
| `PY` | The Python interpreter (default `python3`). |
| `TH_TEXT` | Your translation (default `text/`). |
| `TH_BUILD` | Work and output folder (default `build/`). |
| `TH_FONTS` | Font folders, separated by `:` (default `fonts/`). |
| `TH_PC_FONT` | `FONTEX24.FD0`, if you already have it. |
| `TH_GCC` | Toolchain prefix (default `mipsel-none-elf-`). |
| `JPSXDEC` | Path to `jpsxdec.jar`. |

## Use

```bash
tools/ps1/build.sh text
```

This makes the text to translate:

- `build/jp/<scene>.txt`: the Japanese script, one line per message. Scene ids are the PS2/PC
  hex numbers.
- `build/match/<scene>.tsv`: each message with the remake string it was matched to.
- `text/script/<scene>.txt`: the script with the remake's English in it. If `text/script`
  already exists, this goes to `build/script_remake/` instead, so your edits are never
  overwritten.
- `text/minigames/`: the minigame images as editable BMPs, and the puzzle tutorial as text.
  This is only written if the folder doesn't exist yet.

```bash
tools/ps1/build.sh
```

This builds `build/out/ToHeart EN (Disc 1).bin/.cue` and `(Disc 2)`.

```bash
tools/ps1/installer/make.sh
```

This builds a Windows installer from the two discs. It patches the player's own discs, and the
remake's English is blanked out of the patch and written back from the player's `text.ttb`.

Every part of `text/` is optional; anything missing stays Japanese.

## The translation folder

`examples/text/` shows each file's format, with the English left empty:

| File | Contents |
|---|---|
| `script/<scene>.txt` | One line per message. Write the English, or keep the Japanese with `　//EN: ` after it. `--` draws a dash, `@` a heart, `;` a sweat drop. Game codes go in `{..}`; see `tools/ps1/ps1_script.py`. |
| `menu/ps1_labels.tsv` | Menu and screen graphics (`tools/ps1/labels.py`). |
| `menu/ps1_ovl_labels.tsv` | The pause menu. |
| `menu/ps1_system.tsv` | Memory card and system messages. |
| `menu/ps1_credits.txt` | The ending staff roll. |
| `credits/english.txt` | The cast pages (`[EH00]`..). |
| `radio/4B_<scene>.txt` | Saturday radio subtitles: start time, Japanese, English. |
| `minigames/` | Edited minigame BMPs. `english.txt` files are drawn over the text-free images in `minigames_no_text/`. `puzzle_tutorial_ps1.txt` is the puzzle tutorial. |
| `video/op_lyrics.ass` | The opening lyrics (styles `LyricsOPR*` for romaji, `LyricsOPE*` for English), timed to the PC opening. Their fonts go in `video/fonts/`. |

## Other tools

- `tools/ps1/jump.py`: a test overlay where New Game starts any scene.
- `tools/ps1/state_disc.py`, `tools/ps1/state_poke.py`: point a DuckStation save state at
  another disc, or write bytes into its RAM.
- `tools/ps1/pak.py verify`, `tools/ps1/scene.py verify`, `tools/ps1/lz.py verify`,
  `tools/ps1/gfx.py verify`: round trips against the original data.

## License

The tools are under the MIT license (LICENSE). The installer carries xdelta3, under the GPL 2.0
(tools/ps1/installer/LICENSES.txt).
