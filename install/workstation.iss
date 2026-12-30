; Inno Setup script for the InsightHub WORKSTATION / DESKTOP app installer
; (formerly Ominis Investigation Workstation).
;
; This builds the DESKTOP installer:
;     dist\InsightHub-Workstation-<version>-win64-setup.exe
; The command line installer is the separate install\setup.iss, which builds
; dist\Ominis-OSINT-CLI-<version>-win64-setup.exe.
;
; Build from the repository root after PyInstaller has produced
; dist\InsightHub.exe:
;
;     "C:\Users\<you>\AppData\Local\Programs\Inno Setup 6\ISCC.exe" install\workstation.iss
;
; Per-user, unsigned, and adds Desktop and Start-menu shortcuts. It never
; bundles the StyxNet key or any case data. Same AppId as earlier Workstation
; releases so upgrading removes the old Workstation build and replaces it
; cleanly with InsightHub in its own folder.

#define MyAppName "InsightHub"
#define MyAppDisplayName "InsightHub Workstation"
#define MyAppVersion "1.3.1"
#define MyAppPublisher "WinterGate Intelligence Collective"
#define MyAppURL "https://wintergate.org"
#define MyAppExeName "InsightHub.exe"

[Setup]
AppId={{B535CB39-1EDF-4E8C-B86C-2AD06C80E1EC}
AppName={#MyAppDisplayName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppDisplayName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL=https://github.com/AnonCatalyst/Ominis-OSINT/issues
AppUpdatesURL=https://github.com/AnonCatalyst/Ominis-OSINT/releases
AppComments=InsightHub Workstation is the native Qt investigation desk (desktop app) powered by the Ominis OSINT Identity Verification Engine 1.7.2 (onedir build). This is NOT the command line installer; the CLI installer is Ominis-OSINT-CLI-1.7.2-win64-setup.exe.
DefaultDirName={autopf}\InsightHub
UsePreviousAppDir=no
UsePreviousGroup=no
UsePreviousTasks=no
DefaultGroupName=InsightHub
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=InsightHub-Workstation-{#MyAppVersion}-win64-setup
SetupIconFile=..\ominis_workstation\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppDisplayName} {#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
DisableWelcomePage=no
VersionInfoVersion=1.3.1.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCopyright=MIT licensed. Maintained by AnonCatalyst with the WinterGate Intelligence Collective.

[Tasks]
; Tasks are checked by default; UsePreviousTasks=no keeps them checked on
; upgrades instead of inheriting an old Workstation task selection.
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startmenuicon"; Description: "Create a Start Menu shortcut"; GroupDescription: "{cm:AdditionalIcons}"
Name: "launchapp"; Description: "Launch InsightHub now"; GroupDescription: "After install:"; Flags: unchecked

[Files]
Source: "..\dist\InsightHub\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\docs\workstation\README.md"; DestDir: "{app}"; DestName: "README.md"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\legal\TRADEMARKS.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\legal\CODE_SIGNING.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\ominis_workstation\assets\insight-hub.umbra"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\InsightHub"; Filename: "{app}\{#MyAppExeName}"; Comment: "InsightHub - OSINT investigation desk"; Tasks: startmenuicon
Name: "{autodesktop}\InsightHub"; Filename: "{app}\{#MyAppExeName}"; Comment: "InsightHub - OSINT investigation desk"; Tasks: desktopicon
Name: "{autoprograms}\Uninstall InsightHub"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,InsightHub}"; Flags: nowait postinstall skipifsilent; Tasks: launchapp

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  OldDir, Uninstaller: String;
  ResultCode: Integer;
begin
  // Clean upgrade from an older Workstation / InsightHub install that used the
  // same AppId but a different folder and executable name. Run the previous
  // uninstaller silently so old shortcuts, Start-menu entries and registry
  // values do not linger next to the new InsightHub install.
  if CurStep = ssInstall then
  begin
    if RegQueryStringValue(HKCU,
        'Software\Microsoft\Windows\CurrentVersion\Uninstall\{B535CB39-1EDF-4E8C-B86C-2AD06C80E1EC}_is1',
        'InstallLocation', OldDir) then
    begin
      OldDir := RemoveBackslashUnlessRoot(OldDir);
      if CompareText(OldDir, RemoveBackslashUnlessRoot(ExpandConstant('{app}'))) <> 0 then
      begin
        Uninstaller := AddBackslash(OldDir) + 'unins000.exe';
        if FileExists(Uninstaller) then
        begin
          Exec(Uninstaller, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '',
               SW_HIDE, ewWaitUntilTerminated, ResultCode);
          DelTree(OldDir, True, True, True);
        end;
        DeleteFile(ExpandConstant('{autodesktop}\Ominis Investigation Workstation.lnk'));
        DeleteFile(ExpandConstant('{autoprograms}\Ominis Investigation Workstation.lnk'));
      end;
    end;
  end;
end;
