; ToHeart (PS1, SLPS-01919/01920) English patch installer (make.sh builds it).
; It writes English disc images (.bin/.cue) from the player's original ones: xdelta3 applies
; each disc's patch (made by mask_ps1.py against a release image without its script text),
; then ps1fill.exe puts the text back, with ToHeart (2025)'s English from the player's own
; text.ttb, checked against the release (SHA-1). Owning the remake is checked (ToHeart.exe +
; steam_api64.dll + Binary\Text\text.ttb). Disc 1's opening movie gets English lyrics (its sectors
; patched on their own). Nothing is installed.
; Silent: ToHeartPS1_EN.exe /S /DISC1=<disc 1 .bin> /DISC2=<disc 2 .bin> /REMAKE=<ToHeart (2025)
;         folder> [/OUTDIR=<folder>]   (default: next to disc 1)
Unicode true
SetCompressor /SOLID lzma
SetDateSave off
RequestExecutionLevel user
!include MUI2.nsh
!include LogicLib.nsh
!include FileFunc.nsh
!include nsDialogs.nsh
!include Sections.nsh

!ifndef DATA
  !error "-DDATA=folder with ToHeart_EN_Disc1/2.xdelta, fill1/2.bin, opening.xdelta, str.nsh, ps1fill.exe, xdelta3.exe, LICENSES.txt"
!endif
!ifndef OUTFILE
  !define OUTFILE "ToHeartPS1_EN.exe"
!endif
!include "${DATA}/str.nsh"
!define SIZE1 750135120
!define SIZE2 745073616
!define WINDOW 536870912
!define NAME1 "ToHeart (English) (Disc 1)"
!define NAME2 "ToHeart (English) (Disc 2)"

Name "ToHeart (PS1) English Patch"
OutFile "${OUTFILE}"
ShowInstDetails show
SpaceTexts none

Var REMAKE
Var DISC1
Var DISC2
Var DEST
Var BOX1
Var BOX2
Var BOXO

!macro NOSLASH VAR
  StrCpy $R8 ${VAR} "" -1
  StrCmp $R8 "\" 0 +2
    StrCpy ${VAR} ${VAR} -1
!macroend

!macro GETOPT PARAMS NAME VAR
  Push `${PARAMS}`
  Push `${NAME}`
  Call GetOpt
  Pop $R9
  IfErrors +2
    StrCpy ${VAR} $R9
!macroend

!define MUI_ICON "${NSISDIR}\Contrib\Graphics\Icons\modern-install.ico"
!define MUI_WELCOMEPAGE_TITLE "ToHeart (PS1) English Patch"
!define MUI_WELCOMEPAGE_TEXT "This makes English disc images of the PlayStation ToHeart (SLPS-01919/01920).$\r$\n$\r$\nYou need:$\r$\n  - images of your own two Japanese discs (.bin/.cue, one track each)$\r$\n  - ToHeart (2025) installed: most of the English text comes from it$\r$\n  - about 1.5 GB of free space for the new images$\r$\n$\r$\nYour original images are left as they are."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${DATA}\LICENSES.txt"
!define MUI_PAGE_HEADER_TEXT "ToHeart (2025)"
!define MUI_PAGE_HEADER_SUBTEXT "Where is your copy installed?"
!define MUI_DIRECTORYPAGE_TEXT_TOP "The English text comes from ToHeart (2025), so the patch needs your copy: pick its folder, the one with ToHeart.exe and steam_api64.dll."
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "ToHeart (2025) folder"
!define MUI_DIRECTORYPAGE_VARIABLE $REMAKE
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE LeaveRemake
!insertmacro MUI_PAGE_DIRECTORY
Page custom DiscPage DiscLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Done"
!define MUI_FINISHPAGE_TEXT "The English disc images are ready in$\r$\n$DEST$\r$\n$\r$\nPlay them by their .cue files."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Function FindRemake
  ReadRegStr $0 HKCU "Software\Valve\Steam" "SteamPath"
  StrCmp $0 "" done
  ${If} ${FileExists} "$0\steamapps\common\ToHeart\ToHeart.exe"
    StrCpy $REMAKE "$0\steamapps\common\ToHeart"
    Goto done
  ${EndIf}
  ClearErrors
  FileOpen $1 "$0\steamapps\libraryfolders.vdf" r
  IfErrors done
  loop:
    FileRead $1 $2
    IfErrors close
    StrCpy $3 0
    find:
      StrCpy $4 $2 6 $3
      StrCmp $4 "" loop
      StrCmp $4 '"path"' found
      IntOp $3 $3 + 1
      Goto find
    found:
      IntOp $3 $3 + 6
      StrCpy $5 ""
    copy:
      StrCpy $4 $2 1 $3
      StrCmp $4 "" check
      IntOp $3 $3 + 1
      StrCmp $4 '"' copy
      StrCmp $4 "$\t" copy
      StrCmp $4 " " copy
      StrCmp $4 "$\r" copy
      StrCmp $4 "$\n" copy
      ${If} $4 == "\"
        StrCpy $6 $2 1 $3
        ${If} $6 == "\"
          IntOp $3 $3 + 1
        ${EndIf}
      ${EndIf}
      StrCpy $5 "$5$4"
      Goto copy
    check:
      ${If} ${FileExists} "$5\steamapps\common\ToHeart\ToHeart.exe"
        StrCpy $REMAKE "$5\steamapps\common\ToHeart"
        Goto close
      ${EndIf}
      Goto loop
  close:
  FileClose $1
  done:
FunctionEnd


Function SilentError
  ${If} ${Silent}
    FileOpen $9 "$EXEDIR\ToHeartPS1_EN_error.txt" w
    FileWrite $9 "$0$\r$\n"
    FileClose $9
  ${EndIf}
FunctionEnd

Function CheckRemake
  !insertmacro NOSLASH $REMAKE
  StrCpy $0 ""
  ${IfNot} ${FileExists} "$REMAKE\ToHeart.exe"
  ${OrIfNot} ${FileExists} "$REMAKE\steam_api64.dll"
    StrCpy $0 "This is not a ToHeart (2025) folder (no ToHeart.exe or steam_api64.dll)."
  ${ElseIfNot} ${FileExists} "$REMAKE\Binary\Text\text.ttb"
    StrCpy $0 "This ToHeart (2025) folder has no Binary\Text\text.ttb, which the English text comes from."
  ${EndIf}
FunctionEnd

!macro CHECKBIN VAR SIZE N
  ${If} $0 == ""
    StrCpy $1 ${VAR} 4 -4
    ${If} $1 == ".cue"
      StrCpy ${VAR} ${VAR} -4
      StrCpy ${VAR} "${VAR}.bin"
    ${EndIf}
    ${IfNot} ${FileExists} ${VAR}
      StrCpy $0 "Pick the image of your ToHeart disc ${N} (.bin)."
    ${Else}
      ClearErrors
      FileOpen $1 ${VAR} r
      ${If} ${Errors}
        StrCpy $0 "${VAR} can't be read."
      ${Else}
        FileSeek $1 0 END $2
        FileClose $1
        ${If} $2 != ${SIZE}
          StrCpy $0 "This image is $2 bytes; the Japanese ToHeart disc ${N} is ${SIZE} (one MODE2/2352 track). Use a plain .bin dump of the disc (not .chd, .pbp, .iso or a patched image)."
        ${EndIf}
      ${EndIf}
    ${EndIf}
  ${EndIf}
!macroend

Function CheckDiscs
  StrCpy $0 ""
  !insertmacro CHECKBIN $DISC1 ${SIZE1} 1
  !insertmacro CHECKBIN $DISC2 ${SIZE2} 2
  StrCmp $0 "" 0 done
  ${If} $DEST == ""
    ${GetParent} "$DISC1" $DEST
  ${EndIf}
  !insertmacro NOSLASH $DEST
  ${If} "$DEST\${NAME1}.bin" == $DISC1
  ${OrIf} "$DEST\${NAME2}.bin" == $DISC2
    StrCpy $0 "The English images can't replace the originals: pick another folder."
  ${EndIf}
  done:
FunctionEnd

Function LeaveRemake
  Call CheckRemake
  StrCmp $0 "" +3
    MessageBox MB_ICONEXCLAMATION $0
    Abort
FunctionEnd

Function DiscPage
  !insertmacro MUI_HEADER_TEXT "Disc images" "Your Japanese ToHeart discs and where to write the English ones"
  ${If} $DEST == ""
  ${AndIf} $DISC1 != ""
    ${GetParent} "$DISC1" $DEST
  ${EndIf}
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateLabel} 0 0 100% 10u "Disc 1 (SLPS-01919), a .bin of ${SIZE1} bytes. Only read."
  Pop $0
  ${NSD_CreateText} 0 12u 80% 12u $DISC1
  Pop $BOX1
  ${NSD_CreateBrowseButton} 82% 11u 18% 14u "Browse..."
  Pop $0
  ${NSD_OnClick} $0 Browse1
  ${NSD_CreateLabel} 0 32u 100% 10u "Disc 2 (SLPS-01920), a .bin of ${SIZE2} bytes. Only read."
  Pop $0
  ${NSD_CreateText} 0 44u 80% 12u $DISC2
  Pop $BOX2
  ${NSD_CreateBrowseButton} 82% 43u 18% 14u "Browse..."
  Pop $0
  ${NSD_OnClick} $0 Browse2
  ${NSD_CreateLabel} 0 64u 100% 10u "Folder for the English images (about 1.5 GB):"
  Pop $0
  ${NSD_CreateText} 0 76u 80% 12u $DEST
  Pop $BOXO
  ${NSD_CreateBrowseButton} 82% 75u 18% 14u "Browse..."
  Pop $0
  ${NSD_OnClick} $0 BrowseOut
  nsDialogs::Show
FunctionEnd

!macro BROWSEDISC BOX
  ${NSD_GetText} ${BOX} $0
  nsDialogs::SelectFileDialog open $0 "Disc images (*.bin;*.cue)|*.bin;*.cue|All files|*.*"
  Pop $0
  ${If} $0 != ""
    ${NSD_SetText} ${BOX} $0
    ${NSD_GetText} $BOXO $1
    ${If} $1 == ""
      ${GetParent} $0 $2
      ${NSD_SetText} $BOXO $2
    ${EndIf}
  ${EndIf}
!macroend

Function Browse1
  !insertmacro BROWSEDISC $BOX1
FunctionEnd

Function Browse2
  !insertmacro BROWSEDISC $BOX2
FunctionEnd

Function BrowseOut
  ${NSD_GetText} $BOXO $0
  nsDialogs::SelectFolderDialog "Folder for the English disc images" $0
  Pop $0
  ${If} $0 != error
    ${NSD_SetText} $BOXO $0
  ${EndIf}
FunctionEnd

Function DiscLeave
  ${NSD_GetText} $BOX1 $DISC1
  ${NSD_GetText} $BOX2 $DISC2
  ${NSD_GetText} $BOXO $DEST
  Call CheckDiscs
  StrCmp $0 "" +3
    MessageBox MB_ICONEXCLAMATION $0
    Abort
  ${If} ${FileExists} "$DEST\${NAME1}.bin"
  ${OrIf} ${FileExists} "$DEST\${NAME2}.bin"
    MessageBox MB_YESNO|MB_ICONQUESTION "English images are already in $DEST. Replace them?" IDYES +2
      Abort
  ${EndIf}
FunctionEnd

Function Fail
  Call SilentError
  MessageBox MB_ICONSTOP $0 /SD IDOK
  Abort
FunctionEnd

!macro DISC N SRC NAME
  DetailPrint "Disc ${N}: patching the image (this takes a few minutes)"
  File "${DATA}\ToHeart_EN_Disc${N}.xdelta"
  File "${DATA}\fill${N}.bin"
  nsExec::ExecToLog '"$PLUGINSDIR\xdelta3.exe" -d -f -B ${WINDOW} -s "${SRC}" "$PLUGINSDIR\ToHeart_EN_Disc${N}.xdelta" "$DEST\${NAME}.bin"'
  Pop $0
  ${If} $0 != 0
    Delete "$DEST\${NAME}.bin"
    DetailPrint "xdelta3 failed ($0)."
    StrCpy $0 "Disc ${N} could not be patched ($0). Is it an untouched image of the Japanese disc, and is there enough free space?"
    Call Fail
  ${EndIf}
  Delete "$PLUGINSDIR\ToHeart_EN_Disc${N}.xdelta"
  DetailPrint "Disc ${N}: adding the English text from ToHeart (2025)"
  nsExec::ExecToLog '"$PLUGINSDIR\ps1fill.exe" "$DEST\${NAME}.bin" "$PLUGINSDIR\fill${N}.bin" "$REMAKE\Binary\Text\text.ttb"'
  Pop $0
  ${If} $0 == 2
    MessageBox MB_ICONEXCLAMATION "Disc ${N} is written, but your ToHeart (2025) text differs from the version the patch was made with, so some lines may read differently or stay blank." /SD IDOK
  ${ElseIf} $0 != 0
    Delete "$DEST\${NAME}.bin"
    StrCpy $0 "The English text could not be added to disc ${N} ($0)."
    Call Fail
  ${EndIf}
  FileOpen $9 "$DEST\${NAME}.cue" w
  FileWrite $9 'FILE "${NAME}.bin" BINARY$\r$\n  TRACK 01 MODE2/2352$\r$\n    INDEX 01 00:00:00$\r$\n'
  FileClose $9
  DetailPrint "Written: $DEST\${NAME}.cue"
!macroend

Section "-English disc images"
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  CreateDirectory "$DEST"
  DetailPrint "Unpacking the patch"
  File "${DATA}\xdelta3.exe"
  File "${DATA}\ps1fill.exe"
  !insertmacro DISC 1 $DISC1 "${NAME1}"
  !insertmacro DISC 2 $DISC2 "${NAME2}"
  DetailPrint "Disc 1: the opening with English lyrics"
  File "${DATA}\opening.xdelta"
  nsExec::ExecToLog '"$PLUGINSDIR\ps1fill.exe" cut "$DISC1" ${STR_ORIG_OFF} ${STR_LEN} "$PLUGINSDIR\op_jp.raw"'
  Pop $0
  ${If} $0 == 0
    nsExec::ExecToLog '"$PLUGINSDIR\xdelta3.exe" -d -f -s "$PLUGINSDIR\op_jp.raw" "$PLUGINSDIR\opening.xdelta" "$PLUGINSDIR\op_en.raw"'
    Pop $0
  ${EndIf}
  ${If} $0 == 0
    nsExec::ExecToLog '"$PLUGINSDIR\ps1fill.exe" splice "$DEST\${NAME1}.bin" ${STR_OFF} "$PLUGINSDIR\op_en.raw"'
    Pop $0
  ${EndIf}
  Delete "$PLUGINSDIR\op_jp.raw"
  Delete "$PLUGINSDIR\op_en.raw"
  ${If} $0 != 0
    StrCpy $0 "The opening's lyrics could not be added ($0); disc 1 keeps the original opening."
    Call SilentError
    MessageBox MB_ICONEXCLAMATION $0 /SD IDOK
  ${EndIf}
SectionEnd

Function .onInit
  Call FindRemake
  ${GetParameters} $1
  !insertmacro GETOPT $1 "/REMAKE=" $REMAKE
  !insertmacro GETOPT $1 "/DISC1=" $DISC1
  !insertmacro GETOPT $1 "/DISC2=" $DISC2
  !insertmacro GETOPT $1 "/OUTDIR=" $DEST
  !insertmacro NOSLASH $REMAKE
  !insertmacro NOSLASH $DEST
  ${If} ${Silent}
    Call CheckRemake
    StrCmp $0 "" 0 +2
      Call CheckDiscs
    ${If} $0 != ""
      Call SilentError
      Abort
    ${EndIf}
  ${EndIf}
FunctionEnd

Function GetOpt
  Exch $R1
  Exch
  Exch $R0
  Push $R2
  Push $R3
  Push $R4
  Push $R5
  Push $R6
  StrLen $R5 $R1
  StrCpy $R2 0
  next:
    StrCpy $R3 $R0 1 $R2
    StrCmp $R3 "" absent
    StrCmp $R3 " " 0 token
      IntOp $R2 $R2 + 1
      Goto next
  token:
    StrCpy $R4 ""
    StrCpy $R6 0
  char:
    StrCpy $R3 $R0 1 $R2
    StrCmp $R3 "" ended
    StrCmp $R3 '"' 0 notquote
      IntOp $R6 1 - $R6
      IntOp $R2 $R2 + 1
      Goto char
  notquote:
    StrCmp $R6 1 keep
    StrCmp $R3 " " ended
  keep:
    StrCpy $R4 "$R4$R3"
    IntOp $R2 $R2 + 1
    Goto char
  ended:
    StrCpy $R3 $R4 $R5
    StrCmp $R3 $R1 0 next
    StrCpy $R4 $R4 "" $R5
    ClearErrors
    Goto done
  absent:
    StrCpy $R4 ""
    SetErrors
  done:
  StrCpy $R0 $R4
  Pop $R6
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $R2
  Exch $R0
  Exch
  Pop $R1
FunctionEnd
