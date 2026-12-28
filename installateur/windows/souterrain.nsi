; installateur/windows/souterrain.nsi
; Compilation : makensis -DVERSION=1.2.3 -DSOURCE=dossier -DSORTIE=fichier.exe souterrain.nsi
; Le mode silencieux (/S) est celui des mises à jour automatiques.
Unicode True
!include "MUI2.nsh"
!include "LogicLib.nsh"

!define NOM "Souterrain"
!define EXE "souterrain.exe"
!define EXE_UI "souterrain-ui.exe"
!define DESINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NOM}"
!define APP_PATHS "Software\Microsoft\Windows\CurrentVersion\App Paths"

Name "${NOM}"
OutFile "${SORTIE}"
InstallDir "$PROGRAMFILES64\${NOM}"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
BrandingText "${NOM} ${VERSION}"

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${NOM}"
VIAddVersionKey "FileDescription" "Installation de ${NOM}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Version modifiée de NetBird (BSD-3-Clause), (c) NetBird GmbH et auteurs"

!define MUI_ICON "${SOURCE}\icon.ico"
!define MUI_UNICON "${SOURCE}\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${SOURCE}\banner.bmp"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Ouvrir ${NOM}"
!define MUI_FINISHPAGE_RUN_FUNCTION OuvrirInterface
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${SOURCE}\LICENCE.txt"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

!macro Arreter
  ${If} ${FileExists} "$INSTDIR\${EXE}"
    nsExec::Exec '"$INSTDIR\${EXE}" service stop'
    Pop $0
  ${EndIf}
  nsExec::Exec 'taskkill.exe /im ${EXE_UI} /f'
  Pop $0
  Sleep 3000
!macroend

Section "Installer"
  SetShellVarContext all
  SetRegView 64
  DetailPrint "Arrêt de la version en place…"
  !insertmacro Arreter
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File "${SOURCE}\${EXE}"
  File "${SOURCE}\${EXE_UI}"
  File "${SOURCE}\wintun.dll"
  File "${SOURCE}\LICENCE.txt"
  WriteUninstaller "$INSTDIR\desinstaller.exe"

  WriteRegStr HKLM "${APP_PATHS}\${NOM}" "" "$INSTDIR\${EXE}"
  WriteRegStr HKLM "${APP_PATHS}\${EXE_UI}" "" "$INSTDIR\${EXE_UI}"
  WriteRegStr HKLM "${DESINSTALL}" "DisplayName" "${NOM}"
  WriteRegStr HKLM "${DESINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${DESINSTALL}" "DisplayIcon" "$INSTDIR\${EXE_UI}"
  WriteRegStr HKLM "${DESINSTALL}" "Publisher" "Crix"
  WriteRegStr HKLM "${DESINSTALL}" "UninstallString" '"$INSTDIR\desinstaller.exe"'
  CreateShortCut "$SMPROGRAMS\${NOM}.lnk" "$INSTDIR\${EXE_UI}"

  ; WebView2 affiche l'interface ; déjà présent sur Windows 10 et 11 à jour.
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "pv"
  ${If} $0 == ""
    DetailPrint "Installation de WebView2…"
    InitPluginsDir
    File "/oname=$PLUGINSDIR\webview2.exe" "${SOURCE}\MicrosoftEdgeWebview2Setup.exe"
    ExecWait '"$PLUGINSDIR\webview2.exe" /silent /install'
  ${EndIf}

  DetailPrint "Démarrage du service…"
  nsExec::ExecToLog '"$INSTDIR\${EXE}" service install'
  Pop $0 ; échoue si le service existe déjà : normal lors d'une mise à jour
  nsExec::ExecToLog '"$INSTDIR\${EXE}" service start'
  Pop $0
  ${If} $0 != 0
    DetailPrint "Le service n'a pas démarré (code $0)."
    SetErrorLevel 2
  ${EndIf}
SectionEnd

Function OuvrirInterface
  ; Par l'Explorateur : l'interface ne doit pas hériter des droits administrateur.
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\${EXE_UI}"'
FunctionEnd

Section "Uninstall"
  SetShellVarContext all
  SetRegView 64
  !insertmacro Arreter
  nsExec::Exec '"$INSTDIR\${EXE}" service uninstall'
  Pop $0
  Sleep 2000
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\${EXE_UI}"
  Delete "$INSTDIR\wintun.dll"
  Delete "$INSTDIR\LICENCE.txt"
  Delete "$INSTDIR\desinstaller.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\${NOM}.lnk"
  DeleteRegKey HKLM "${APP_PATHS}\${NOM}"
  DeleteRegKey HKLM "${APP_PATHS}\${EXE_UI}"
  DeleteRegKey HKLM "${DESINSTALL}"
  DeleteRegKey HKCU "Software\Classes\AppUserModelId\${NOM}"
  ; Les réglages (C:\ProgramData\Souterrain) sont conservés volontairement.
SectionEnd
