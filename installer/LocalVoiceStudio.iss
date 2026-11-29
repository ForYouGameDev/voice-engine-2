; Built by CI:  ISCC /DAppVersion=0.1.0 installer\LocalVoiceStudio.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
[Setup]
AppId={{6B1C2F6E-3A57-4E5D-9F1B-5A7D10C0FFEE}
AppName=Local Voice Studio AI
AppVersion={#AppVersion}
DefaultDirName={autopf}\LocalVoiceStudio
DefaultGroupName=Local Voice Studio AI
OutputDir=..\dist-installer
OutputBaseFilename=LocalVoiceStudio-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\LocalVoiceStudio.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "..\dist\LocalVoiceStudio\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "setup_parler.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Local Voice Studio AI"; Filename: "{app}\LocalVoiceStudio.exe"
Name: "{autodesktop}\Local Voice Studio AI"; Filename: "{app}\LocalVoiceStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LocalVoiceStudio.exe"; Description: "Launch Local Voice Studio AI"; Flags: postinstall nowait skipifsilent
