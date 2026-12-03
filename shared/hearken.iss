; Inno Setup recipe: turns dist\Hearken into Hearken-Setup.exe
[Setup]
AppName=Hearken
AppVersion=1.0
AppPublisher=Dan Landau
DefaultDirName={autopf}\Hearken
DefaultGroupName=Hearken
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\installer
OutputBaseFilename=Hearken-Setup
Compression=lzma2/max
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\Hearken.exe
WizardStyle=modern

[Files]
Source: "..\dist\Hearken\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Hearken"; Filename: "{app}\Hearken.exe"
Name: "{autodesktop}\Hearken"; Filename: "{app}\Hearken.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Put a Hearken icon on the desktop"

[Run]
Filename: "{app}\Hearken.exe"; Description: "Open Hearken now"; Flags: nowait postinstall skipifsilent
