#define AppVersion "0.1.4"

[Setup]
AppId={{A8B5E5D1-7A8F-49AF-B4B2-2BB4F5E83010}
AppName=ConfigLens
AppVersion={#AppVersion}
AppVerName=ConfigLens {#AppVersion}
DefaultDirName={localappdata}\Programs\ConfigLens
DefaultGroupName=ConfigLens
UninstallDisplayName=ConfigLens {#AppVersion}
UninstallDisplayIcon={app}\ConfigLens.exe
OutputDir=..\dist
OutputBaseFilename=ConfigLens-{#AppVersion}-windows-x64-Setup
ArchitecturesAllowed=x64compatible
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
Uninstallable=yes
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Optional shortcuts:"; Flags: unchecked
Name: "startmenuicon"; Description: "Create a Start Menu shortcut"; GroupDescription: "Optional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\ConfigLens-Portable\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\ConfigLens"; Filename: "{app}\ConfigLens.exe"; Tasks: desktopicon
Name: "{group}\ConfigLens"; Filename: "{app}\ConfigLens.exe"; Tasks: startmenuicon

; ConfigLens stores history and plugin state in %LOCALAPPDATA%\ConfigLens,
; outside {app}. No UninstallDelete entry is intentional: user data is preserved.
; This installer is unsigned and has not been submitted for certification.
