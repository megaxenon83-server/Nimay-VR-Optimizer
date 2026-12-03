; Nimay VR Optimizer - Inno Setup 7
; Per-bruker installasjon (ingen admin), med GUI, CLI, MCP og dokumentasjon.

#define MyAppName "Nimay VR Optimizer"
#define MyAppVersion "1.1.1"
#define MyAppPublisher "Nimay"
#define MyAppExeName "NimayVROptimizer.exe"

[Setup]
AppId={{8F3A7C21-5B4E-4D2A-9C11-NIMAYVR00001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\NimayVR\NimayVROptimizer
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist-installer
OutputBaseFilename=NimayVROptimizer-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName}
DisableDirPage=no
SetupIconFile=..\assets\nimay.ico
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "norwegian"; MessagesFile: "compiler:Languages\Norwegian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Selvstendig GUI (PyInstaller onedir)
Source: "..\dist\NimayVROptimizer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Kildekode for CLI og MCP (bruker systemets Python)
Source: "..\src\nimay_vr\*"; DestDir: "{app}\src\nimay_vr"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "__pycache__\*"
; Dokumentasjon (kun tekst og det ene skjermbildet - ikke feilsokingsbildene)
Source: "..\docs\*.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\docs\gui-oversikt.png"; DestDir: "{app}\docs"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\docs\gui-vrklar.png"; DestDir: "{app}\docs"; Flags: ignoreversion skipifsourcedoesntexist
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Dokumentasjon"; Filename: "{app}\docs"
Name: "{group}\Avinstaller {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Start {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\docs"

[Code]
// Skriver hjelpefiler for CLI og MCP etter installasjon.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Cmd: String;
  AppDir: String;
begin
  if CurStep = ssPostInstall then
  begin
    AppDir := ExpandConstant('{app}');

    Cmd := '@echo off' + #13#10 +
           'set PYTHONPATH=' + AppDir + '\src' + #13#10 +
           'py -3.12 -m nimay_vr %*' + #13#10;
    SaveStringToFile(AppDir + '\vr-optimizer.cmd', Cmd, False);

    Cmd := '@echo off' + #13#10 +
           'set PYTHONPATH=' + AppDir + '\src' + #13#10 +
           'py -3.12 -m nimay_vr.mcp %*' + #13#10;
    SaveStringToFile(AppDir + '\nimay-mcp.cmd', Cmd, False);
  end;
end;
