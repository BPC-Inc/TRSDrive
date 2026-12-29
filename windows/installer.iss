; By Steve Brown of 80retro.com with a solid assist from Claude.
; Makes TRSDrive-Setup.exe with Inno Setup 6. build.ps1 runs it.
#ifndef Version
  #error Run build.ps1
#endif

[Setup]
AppId={{B0E6A7C4-6C1B-4D0E-9E61-6F0A5F1D8B80}
AppName=TRSDrive
AppVersion={#Version}
AppVerName=TRSDrive {#Version}
AppPublisher=TRSDrive
DefaultDirName={autopf}\TRSDrive
DisableProgramGroupPage=yes
DisableDirPage=auto
; For the firewall rule
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
SetupIconFile=TRSDrive.ico
UninstallDisplayIcon={app}\TRSDrive.exe
SourceDir=.
OutputDir=..\dist
OutputBaseFilename=TRSDrive-Setup
UsedUserAreasWarning=no

[InstallDelete]
; Nothing of an older version stays behind
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\TRSDrive\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\TRSDrive"; Filename: "{app}\TRSDrive.exe"

[Registry]
; The program sets this itself. Here it's only for removing it
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "TRSDrive"; Flags: uninsdeletevalue

[Run]
; Only networks that Windows calls private, and only this program and port
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""TRSDrive"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""TRSDrive"" dir=in action=allow program=""{app}\TRSDrive.exe"" protocol=TCP localport=8089 profile=private"; Flags: runhidden; StatusMsg: "Letting the TRS-80 through the firewall..."
Filename: "{app}\TRSDrive.exe"; Description: "Start TRSDrive"; Flags: nowait postinstall

[UninstallRun]
Filename: "{app}\TRSDrive.exe"; Parameters: "--quit"; RunOnceId: "Quit"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""TRSDrive"""; Flags: runhidden; RunOnceId: "Firewall"

[Code]
{ A program that runs can't be replaced }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\TRSDrive.exe')) then
    Exec(ExpandConstant('{app}\TRSDrive.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
