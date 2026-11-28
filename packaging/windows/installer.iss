#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

#define AppName "ImageDesk"
#define AppPublisher "ImageDesk"
#define AppExeName "ImageDesk.exe"

[Setup]
AppId={{DAB6440B-70C8-4F74-83C7-4DEB809D5C20}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\ImageDesk
DefaultGroupName=ImageDesk
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
OutputBaseFilename=ImageDesk-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
Uninstallable=yes
CloseApplications=yes
RestartApplications=no
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\..\dist\ImageDesk\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\ImageDesk"

[Icons]
Name: "{autoprograms}\ImageDesk"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\ImageDesk"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch ImageDesk"; Flags: postinstall nowait skipifsilent

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  RunValue = 'ImageDesk';

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ExistingCommand, ExpectedCommand: string;
begin
  if CurUninstallStep = usUninstall then
  begin
    ExpectedCommand := '"' + ExpandConstant('{app}\{#AppExeName}') + '" --autostart';
    if RegQueryStringValue(HKEY_CURRENT_USER, RunKey, RunValue, ExistingCommand) and
       (CompareText(ExistingCommand, ExpectedCommand) = 0) then
      RegDeleteValue(HKEY_CURRENT_USER, RunKey, RunValue);
  end;
end;
