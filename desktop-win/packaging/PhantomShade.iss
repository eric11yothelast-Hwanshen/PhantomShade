; #41 PhantomShade Windows Inno Setup Installer Script
; Modeled after PhantomCheckDesktop.iss
; Builds a per-user Windows installer (`PrivilegesRequired=lowest`) with seamless
; in-place upgrades, Start Menu shortcuts, optional HKCU Run autostart ("PhantomShade"),
; and optional user-data cleanup on uninstall.

#ifndef MyAppVersion
  #define MyAppVersion "0.6.0"
#endif

#ifndef DistDir
  #define DistDir "..\..\dist"
#endif

#define MyAppName "PhantomShade"
#define MyAppPublisher "PhantomShade"
#define MyAppExeName "PhantomShade.exe"
#define MyAppIdGuid "{6E4F8B21-9A3C-4D7E-B1F2-8C5A0E7D4B93}"

[Setup]
AppId={{6E4F8B21-9A3C-4D7E-B1F2-8C5A0E7D4B93}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://github.com/eric11yothelast-Hwanshen/PhantomShade
AppSupportURL=https://github.com/eric11yothelast-Hwanshen/PhantomShade/issues
DefaultDirName={localappdata}\PhantomShade\app
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#DistDir}
OutputBaseFilename=PhantomShade-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=*.exe
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
ApplicationsFound=PhantomShade is currently running. Setup can close it automatically to complete the upgrade (your settings and history in %%LOCALAPPDATA%%\PhantomShade are preserved).%n%n偵測到 PhantomShade 正在執行，安裝程式將自動關閉以完成升級（設定與歷史資料皆會保留）。
CloseApplications=&Automatically close the applications (自動關閉應用程式)

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Start PhantomShade automatically when Windows starts (開機自動啟動)"; GroupDescription: "Startup"; Flags: unchecked

[Files]
Source: "{#DistDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\hooks\phantom_hook.py"; DestDir: "{app}\hooks"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autoprograms}\{#MyAppName}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Matches win32_utils.set_autostart key name "PhantomShade" under HKCU Run
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PhantomShade"; ValueData: """{app}\{#MyAppExeName}"""; Tasks: autostart; Flags: uninsdeletevalue
; Also clean up autostart value on uninstall even if enabled later inside the app
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "PhantomShade"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Clean up staging leftovers; user config/history in {localappdata}\PhantomShade is
; preserved by default unless the user opts in via CurUninstallStepChanged below.
Type: filesandordirs; Name: "{localappdata}\PhantomShade\update"
Type: files; Name: "{app}\*.old.exe"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    UserDataDir := ExpandConstant('{localappdata}\PhantomShade');
    if DirExists(UserDataDir) then
    begin
      if MsgBox(
        'Do you also want to delete your PhantomShade user data (config.json, notification history, logs) in:' + #13#10 +
        UserDataDir + #13#10#13#10 +
        '是否一併刪除使用者資料（設定檔、通知歷史與日誌）？',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2
      ) = IDYES then
      begin
        DelTree(UserDataDir, True, True, True);
      end;
    end;
  end;
end;
