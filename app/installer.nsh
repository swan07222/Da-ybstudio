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
!macroend
!macro customUnInstall
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.blend\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.ma\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.mb\shell\YBstudio"
  DeleteRegKey HKCU "Software\Classes\SystemFileAssociations\.fbx\shell\YBstudio"
!macroend
