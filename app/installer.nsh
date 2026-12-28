; Ybtianke Studio installer: always for the current Windows user only (no administrator rights, no "for all users" page).
!macro customInstallMode
  StrCpy $isForceCurrentInstall "1"
!macroend

; "Open with Ybtianke Studio" in the right-click menu of Blender, Maya and FBX files. What a double click opens stays as it is.
!macro ybMenu EXT
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio" "" $0
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio" "Icon" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}",0'
  WriteRegStr HKCU "Software\Classes\SystemFileAssociations\${EXT}\shell\YBstudio\command" "" '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" "%1"'
!macroend
!macro customInstall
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
