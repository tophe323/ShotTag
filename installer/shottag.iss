; Per-user install: no administrator password, no separate downloads.
[Setup]
AppName=ShotTag
AppVersion=0.2.0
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
ShowLanguageDialog=yes
LanguageDetectionMethod=none

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[CustomMessages]
en.OpenNow=Open ShotTag now
fr.OpenNow=Ouvrir ShotTag maintenant
nl.OpenNow=ShotTag nu openen

[Files]
Source: "..\dist\ShotTag\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\ShotTag"; Filename: "{app}\ShotTag.exe"
Name: "{userdesktop}\ShotTag"; Filename: "{app}\ShotTag.exe"

[Run]
Filename: "{app}\ShotTag.exe"; Description: "{cm:OpenNow}"; Flags: nowait postinstall skipifsilent
