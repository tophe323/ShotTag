; Per-user install: no administrator password, no separate downloads.
[Setup]
AppName=ShotTag
AppVersion=0.7.2
AppPublisher=ShotTag
DefaultDirName={localappdata}\Programs\ShotTag
DefaultGroupName=ShotTag
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=ShotTag-Setup
Compression=lzma2
SolidCompression=yes
LZMAUseSeparateProcess=yes
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
UninstallDisplayIcon={app}\ShotTag.exe
WizardStyle=modern
SetupIconFile=..\assets\shottag.ico

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

; The app's own parts, all of them: an update leaves nothing of the older version behind (0.6's picture model, 390 MB).
; Your data is elsewhere, in the data folder you chose.
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\ShotTag\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\ShotTag"; Filename: "{app}\ShotTag.exe"
Name: "{userdesktop}\ShotTag"; Filename: "{app}\ShotTag.exe"

[Run]
Filename: "{app}\ShotTag.exe"; Description: "Open ShotTag now"; Flags: nowait postinstall skipifsilent
