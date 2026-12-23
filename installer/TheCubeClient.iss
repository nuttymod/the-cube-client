; The Cube Client - Fluent Windows installer (Inno Setup 6)
;
; Build it on Windows with:
;   python tools/build_client_installer.py
; or compile this file directly with ISCC.exe and /DPayloadDir=... /DOutputDir=...
; The silent setup needs /ACCEPTMIT=yes after the MIT License is reviewed.

#ifndef PayloadDir
  #define PayloadDir "..\build\client-installer\payload"
#endif
#ifndef OutputDir
  #define OutputDir "..\build\client-installer"
#endif

#define ClientName "The Cube Client"
#define ClientVersion "1.0.0"
#define ClientPublisher "nutty'inc"
#define ClientUrl "https://github.com/nuttymod/the-cube-client"
#define InstallerId "{{2C7F4E51-9B6A-4C1E-8A77-0F5A8D6C3E21}"

[Setup]
AppId={#InstallerId}
AppName={#ClientName}
AppVersion={#ClientVersion}
AppVerName={#ClientName} {#ClientVersion}
AppPublisher={#ClientPublisher}
AppPublisherURL={#ClientUrl}
AppSupportURL={#ClientUrl}
DefaultDirName={localappdata}\Programs\The Cube Client
DefaultGroupName=The Cube Client
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
LicenseFile={#PayloadDir}\licenses\The-Cube-Beta-LICENSE.txt
OutputDir={#OutputDir}
OutputBaseFilename=TheCubeClient-Setup
VersionInfoVersion=1.0.0.0
VersionInfoDescription=The Cube Client Fluent Setup
VersionInfoProductName=The Cube Client
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardBackColor=$1E120B
WizardImageBackColor=$1E120B
WizardSmallImageBackColor=$1E120B
WizardImageFile={#PayloadDir}\wizard.bmp
WizardSmallImageFile={#PayloadDir}\wizard-small.bmp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=no
RestartApplications=no
UninstallDisplayName={#ClientName} {#ClientVersion}
UsePreviousAppDir=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#PayloadDir}\the_cube_client.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\cube_client_launcher.py"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\Launch The Cube Client.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PayloadDir}\cube_client\*"; DestDir: "{app}\cube_client"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#PayloadDir}\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#PayloadDir}\game\*"; DestDir: "{app}\game"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\The Cube Client"; Filename: "{app}\Launch The Cube Client.cmd"; WorkingDir: "{app}"; Comment: "Open The Cube Client launcher"
Name: "{group}\The Cube Client folder"; Filename: "{app}"
Name: "{autodesktop}\The Cube Client"; Filename: "{app}\Launch The Cube Client.cmd"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut for The Cube Client"; Flags: unchecked

[Run]
Filename: "{app}\Launch The Cube Client.cmd"; Description: "Start {#ClientName}"; Flags: nowait postinstall skipifsilent

[Code]
function RunConsole(const Command: String): Integer;
var
  ResultCode: Integer;
begin
  if Exec(ExpandConstant('{cmd}'), '/C ' + Command, '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Result := ResultCode
  else
    Result := -1;
end;

function FindPython(): String;
begin
  if RunConsole('py -3 --version') = 0 then
    Result := 'py -3'
  else if RunConsole('python --version') = 0 then
    Result := 'python'
  else
    Result := '';
end;

function InitializeSetup: Boolean;
begin
  Result := True;
  if WizardSilent and (ExpandConstant('{param:ACCEPTMIT|no}') <> 'yes') then
  begin
    SuppressibleMsgBox('Silent setup requires /ACCEPTMIT=yes after the MIT License is reviewed.', mbError, MB_OK, IDOK);
    Result := False;
    Exit;
  end;
  if FindPython() = '' then
  begin
    SuppressibleMsgBox('The Cube Client needs Python 3.11 or newer. Install Python from https://www.python.org/downloads/ and run setup again.', mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

procedure InitializeWizard;
begin
  WizardForm.WelcomeLabel2.Caption := 'This will install The Cube Client, its Fluent launcher and the bundled The Cube Beta 6.4.3-nightly.3 source. Setup also installs the Python packages pygame-ce and Pymunk when Python is on this PC.';
  WizardForm.FinishedLabel.Caption := 'The Cube Client is ready. Open the launcher from the Start Menu, choose a game folder, and press Play. Press F8 in game for the mod menu.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Python: String;
  ExitCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    Python := FindPython();
    if Python <> '' then
    begin
      if Exec(ExpandConstant('{cmd}'),
              '/C ' + Python + ' -m pip install --disable-pip-version-check -r "' + ExpandConstant('{app}\requirements.txt') + '"',
              ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) then
      begin
        if ExitCode <> 0 then
          SuppressibleMsgBox('The Python packages did not install. Open a terminal in ' + ExpandConstant('{app}') + ' and run: python -m pip install -r requirements.txt', mbInformation, MB_OK, IDOK);
      end
      else
        SuppressibleMsgBox('The Python packages were not installed. Open a terminal in ' + ExpandConstant('{app}') + ' and run: python -m pip install -r requirements.txt', mbInformation, MB_OK, IDOK);
    end;
  end;
end;
