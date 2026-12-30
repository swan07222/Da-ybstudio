; Ybtianke Studio installer: always for the current Windows user only (no administrator rights, no "for all users" page).
!macro customInstallMode
  StrCpy $isForceCurrentInstall "1"
!macroend

; The pages: welcome, folder, progress, finish. An update shows none: Studio starts it with /S --updated, and it goes where Studio is.
!macro customWelcomePage
  !insertmacro skipPageIfUpdated
  !insertmacro MUI_PAGE_WELCOME
!macroend

; An uninstall and every update empty the folder Studio is in. So it is always one of its own: a folder that holds other things (the
; Desktop, a drive, the Ybtianke Studio folder in Documents with all the work) gets a new folder in it.
!macro customPageAfterChangeDir
  Page custom ybOwnFolder
  Function ybOwnFolder
    StrCpy $R1 0
    ${DoWhile} $R1 < 9
      IntOp $R1 $R1 + 1
      ${If} ${FileExists} "$INSTDIR\${APP_EXECUTABLE_FILENAME}"
        ${Break}
      ${EndIf}
      Push "$INSTDIR"
      Call ybIsEmpty
      Pop $R0
      ${If} $R0 == "1"
        ${StrContains} $R0 "${APP_FILENAME}" $INSTDIR
        ${If} $R0 != ""
          ${Break}
        ${EndIf}
      ${EndIf}
      StrCpy $INSTDIR "$INSTDIR\${APP_FILENAME}"
    ${Loop}
    Abort ; nothing is shown
  FunctionEnd
  ; a folder -> "1" when it is not there or has nothing in it
  Function ybIsEmpty
    Exch $0
    Push $1
    Push $2
    StrCpy $2 "1"
    FindFirst $1 $0 "$0\*.*"
    ${DoWhile} $0 != ""
      ${If} $0 != "."
      ${AndIf} $0 != ".."
        StrCpy $2 "0"
        ${Break}
      ${EndIf}
      FindNext $1 $0
    ${Loop}
    FindClose $1
    StrCpy $0 $2
    Pop $2
    Pop $1
    Exch $0
  FunctionEnd
!macroend

; The Ybtianke desktop app looks for Studio where it is installed unless another folder is chosen. In another one, a link stands there
; for it (a junction: no administrator rights needed).
!define YB_USUAL "$LOCALAPPDATA\Programs\${APP_FILENAME}"
!macro ybDropLink
  ${GetFileAttributes} "${YB_USUAL}" "REPARSE_POINT" $R9
  ${If} $R9 == "1"
    RMDir "${YB_USUAL}" ; the link alone, never what it leads to
  ${EndIf}
!macroend
!macro ybMakeLink
  ${If} "${YB_USUAL}" != $INSTDIR
    !insertmacro ybDropLink
    ${IfNot} ${FileExists} "${YB_USUAL}\*.*"
      nsExec::Exec '"$SYSDIR\cmd.exe" /c mklink /J "${YB_USUAL}" "$INSTDIR"'
      Pop $R9
    ${EndIf}
  ${EndIf}
!macroend

; "Open with Ybtianke Studio" in the right-click menu of Blender, Maya and FBX files. What a double click opens stays as it is.
!macro ybMenu EXT
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio" "" $0
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio" "Icon" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}",0'
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio\command" "" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" "%1"'
!macroend
!macro customInstall
  !insertmacro ybMakeLink
  StrCpy $0 "Open with Ybtianke Studio"
  ${If} $LANGUAGE == 2052
    StrCpy $0 "用 Ybtianke Studio 打开"
  ${EndIf}
  !insertmacro ybMenu ".blend"
  !insertmacro ybMenu ".ma"
  !insertmacro ybMenu ".mb"
  !insertmacro ybMenu ".fbx"
  ; electron-builder keeps a copy of this installer for an updater of its own. Studio has another (app/studio/release.js) and never reads it
  Delete "$LOCALAPPDATA\${APP_INSTALLER_STORE_FILE}"
!macroend
!macro customUnInstall
  !insertmacro ybDropLink
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.blend\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.ma\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.mb\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.fbx\shell\YBstudio"
  ${IfNot} ${isUpdated}
    ; what Studio's updater fetched, by the names it gives, and the copy named above. Nothing else is taken away
    Delete "$APPDATA\${PRODUCT_NAME}\update\Ybtianke-Studio-Setup-*.exe"
    Delete "$APPDATA\${PRODUCT_NAME}\update\Ybtianke-Studio-Setup-*.exe.part"
    Delete "$APPDATA\${PRODUCT_NAME}\update\tried.json"
    RMDir "$APPDATA\${PRODUCT_NAME}\update"
    Delete "$LOCALAPPDATA\${APP_INSTALLER_STORE_FILE}"
    ${IfNot} ${Silent}
      StrCpy $0 "Your shots, your work and your settings are kept in the Ybtianke Studio folder in Documents (or where you moved it). Delete that folder yourself if you do not need it any more."
      ${If} $LANGUAGE == 2052
        StrCpy $0 "你的镜头、工作和设置会保留在“文档”里的 Ybtianke Studio 文件夹（或你移到的地方）。不再需要时，可以自己删除那个文件夹。"
      ${EndIf}
      MessageBox MB_OK|MB_ICONINFORMATION "$0"
    ${EndIf}
  ${EndIf}
!macroend
