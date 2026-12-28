#define MyAppName "Enhanced Godot Project"
#define MyAppVersion "4.9"
#define MyAppPublisher "Enhanced Godot Project"
#define MyAppURL "https://github.com/ZSG-Studios/EnhancedGodotProject"
#define MyAppExeName "godot.windows.editor.x86_64.mono.exe"
#define MyConsoleExeName "godot.windows.editor.x86_64.mono.console.exe"

[Setup]
AppId={{2ECFD7BA-177D-4B37-93C7-58CC0670273F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; Don't add "version {version}" to the installed app name in the Add/Remove Programs
; dialog as it's redundant with the Version field in that same dialog.
AppVerName={#MyAppName}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
AppComments=Enhanced Godot Project editor
ChangesEnvironment=yes
DefaultDirName={localappdata}\Enhanced Godot Project
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=..\..\..\platform\windows\godot.ico
OutputBaseFilename=enhanced-godot-project-setup-x86_64
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
Compression=lzma
SolidCompression=yes
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "modifypath"; Description: "Add Enhanced Godot Project to PATH"

[Files]
Source: "{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#MyConsoleExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "D3D12Core.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "d3d12SDKLayers.dll"; DestDir: "{app}"; Flags: ignoreversion
Source: "AgilitySDK-LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "GodotSharp\*"; DestDir: "{app}\GodotSharp"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\..\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\..\COPYRIGHT.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
const
    ModPathName = 'modifypath';
    ModPathType = 'user';

function ModPathDir(): TArrayOfString;
begin
    setArrayLength(Result, 1)
    Result[0] := ExpandConstant('{app}');
end;

#include "modpath.pas"
