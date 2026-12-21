#ifndef Portable
#define Portable "..\dist\REVERSE"
#endif
[Setup]
AppId={{5807E145-DC2B-4D7A-978D-A81939653808}
AppName=REVERSE
AppVersion=1.0.0
AppVerName=REVERSE 1.0.0
VersionInfoVersion=1.0.0.0
VersionInfoDescription=Scientific Event Reconstruction System
DefaultDirName={localappdata}\Programs\REVERSE
DefaultGroupName=REVERSE
OutputBaseFilename=REVERSE-Setup-1.0.0-Windows-x64
OutputDir=..\dist
SetupIconFile=..\src\reverse\ui\assets\reverse.ico
UninstallDisplayIcon={app}\REVERSE.exe
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
[Tasks]
Name: "desktop"; Description: "Create desktop shortcuts"; Flags: unchecked
[Files]
Source: "{#Portable}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{group}\REVERSE"; Filename: "{app}\REVERSE.exe"
Name: "{group}\REVERSE Demo"; Filename: "{app}\REVERSE Demo.exe"
Name: "{userdesktop}\REVERSE"; Filename: "{app}\REVERSE.exe"; Tasks: desktop
Name: "{userdesktop}\REVERSE Demo"; Filename: "{app}\REVERSE Demo.exe"; Tasks: desktop
[Run]
Filename: "{app}\REVERSE.exe"; Description: "Open REVERSE"; Flags: postinstall nowait skipifsilent unchecked
Filename: "{app}\REVERSE Demo.exe"; Description: "Open the synthetic demo"; Flags: postinstall nowait skipifsilent unchecked
