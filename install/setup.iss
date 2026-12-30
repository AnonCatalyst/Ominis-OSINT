; Modern Ominis-OSINT CLI installer (Inno Setup 6).
;
; This builds the COMMAND LINE installer:
;     dist\Ominis-OSINT-CLI-<version>-win64-setup.exe
; The desktop app installer is the separate install\workstation.iss, which
; builds dist\InsightHub-Workstation-<version>-win64-setup.exe.
;
; Option 1 (main installer, recommended) - build from the repository root after
; the wheel exists at dist\ominis_osint_suite-<version>-py3-none-any.whl:
;
;     ISCC.exe install\setup.iss
;
; Option 2 is plain pip: python -m pip install ominis-osint-suite
;
; The installer is per-user (no administrator rights), creates an isolated
; Python 3.11.5+ virtual environment under {app}\venv, installs hash-pinned
; dependencies plus the bundled wheel, writes an `ominis.cmd` launcher, adds
; {app} to the user PATH once and removes it again on uninstall.

#define MyAppName "Ominis-OSINT CLI"
#define MyAppVersion "1.7.1"
#define MyAppPublisher "WinterGate Intelligence Collective"
#define MyAppURL "https://wintergate.org"
#define MyAppExeName "ominis.cmd"

[Setup]
AppId={{4F97D4B7-4F3D-4C57-9A9B-4E7A6B2A1701}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL=https://github.com/AnonCatalyst/Ominis-OSINT/issues
AppUpdatesURL=https://github.com/AnonCatalyst/Ominis-OSINT/releases
AppComments=Ominis OSINT Identity Verification Engine command line suite. Requires Python 3.11.5+. Also available with: python -m pip install ominis-osint-suite
DefaultDirName={autopf}\Ominis-OSINT
DefaultGroupName=Ominis-OSINT CLI
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=Ominis-OSINT-CLI-{#MyAppVersion}-win64-setup
SetupIconFile=..\ominis_workstation\assets\icon.ico
UninstallDisplayIcon={app}\icon.ico
UninstallDisplayName={#MyAppName} {#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
DisableWelcomePage=no
VersionInfoVersion=1.7.1.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCopyright=MIT licensed. Maintained by AnonCatalyst with the WinterGate Intelligence Collective.

[Files]
Source: "..\dist\ominis_osint_suite-{#MyAppVersion}-py3-none-any.whl"; DestDir: "{app}\payload"; Flags: ignoreversion
Source: "requirements.txt"; DestDir: "{app}\payload"; Flags: ignoreversion
Source: "cli_install.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "cli_uninstall.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\ominis_workstation\assets\icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Ominis CLI Help"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--help"; WorkingDir: "{app}"; Comment: "Ominis CLI quick help"
Name: "{autoprograms}\Ominis-OSINT CLI on the web"; Filename: "https://github.com/AnonCatalyst/Ominis-OSINT"
Name: "{autoprograms}\Uninstall Ominis-OSINT CLI"; Filename: "{uninstallexe}"

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Write-Host 'Ominis CLI installed. Open a new terminal and run: ominis --version'"""; Description: "Open a new terminal and run: ominis --version"; Flags: runhidden nowait postinstall skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\cli_uninstall.ps1"" -AppDir ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoveOminisUserPath"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\venv"
Type: files; Name: "{app}\ominis.cmd"
Type: dirifempty; Name: "{app}\payload"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  Script: String;
  Params: String;
begin
  if CurStep = ssPostInstall then
  begin
    Script := ExpandConstant('{app}\cli_install.ps1');
    Params := '-NoProfile -ExecutionPolicy Bypass -File "' + Script + '" -AppDir "' + ExpandConstant('{app}') + '"';
    if (not Exec('powershell.exe', Params, ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
      MsgBox('Ominis CLI environment setup did not finish (exit code ' + IntToStr(ResultCode) + ').' + #13#10#13#10 +
             'The files were installed, but Python 3.11.5+ and internet access are required to finish.' + #13#10 +
             'Install Python from https://www.python.org/downloads/ and run:' + #13#10 +
             Script + ' -AppDir "' + ExpandConstant('{app}') + '"', mbError, MB_OK);
  end;
end;
