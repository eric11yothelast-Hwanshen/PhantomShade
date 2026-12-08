; #41 / #81 / #101 PhantomShade Windows Inno Setup Installer Script
; Modeled after PhantomCheckDesktop.iss
; Builds a per-user Windows installer (`PrivilegesRequired=lowest`) with seamless
; in-place upgrades, bilingual EN / zh-TW UI, graceful shutdown, Start Menu &
; optional desktop/autostart shortcuts, and user-data retention prompt on uninstall.

#ifndef MyAppVersion
  #define MyAppVersion "0.8.0"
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
ShowLanguageDialog=auto
LanguageDetectionMethod=uilanguage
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
Name: "chinesetraditional"; MessagesFile: "compiler:Default.isl,Languages\ChineseTraditional.isl"

[Messages]
english.ApplicationsFound=PhantomShade is currently running. Setup can close it automatically to complete the upgrade (your settings and history in %%LOCALAPPDATA%%\PhantomShade are preserved).
chinesetraditional.ApplicationsFound=偵測到 PhantomShade 正在執行，安裝程式將自動關閉以完成升級（%%LOCALAPPDATA%%\PhantomShade 中的設定、配對與歷史資料皆會完整保留）。
english.CloseApplications=&Automatically close the applications
chinesetraditional.CloseApplications=自動關閉應用程式(&A)

[CustomMessages]
english.AutostartTask=Start PhantomShade automatically when Windows starts
chinesetraditional.AutostartTask=開機時自動啟動 PhantomShade
english.StartupGroup=Startup
chinesetraditional.StartupGroup=開機啟動
english.DeleteUserDataPrompt=Do you also want to delete your PhantomShade user data (config.json, notification history, skins, logs) in:%n%1%n%nClick "No" (recommended) to keep your settings for future reinstallation.
chinesetraditional.DeleteUserDataPrompt=是否一併刪除 PhantomShade 使用者資料（設定檔、通知歷史、皮膚包與日誌）？%n%1%n%n建議點擊「否」以保留設定供日後重新安裝使用。
english.UpgradePreservedNote=Your existing settings, pairings, and history in %LOCALAPPDATA%\PhantomShade were preserved.
chinesetraditional.UpgradePreservedNote=已保留您位於 %LOCALAPPDATA%\PhantomShade 的設定、配對與歷史紀錄。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "{cm:AutostartTask}"; GroupDescription: "{cm:StartupGroup}"; Flags: unchecked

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
const
  WM_CLOSE = $0010;
  SHUTDOWN_TIMEOUT_MS = 4000;
  SHUTDOWN_POLL_MS = 200;

function FindRunningPhantomWindow(): HWND;
begin
  Result := FindWindowByWindowName('PhantomShade Desktop');
  if Result = 0 then
    Result := FindWindowByWindowName('PhantomShade 桌面端');
  if Result = 0 then
    Result := FindWindowByWindowName('PhantomShade');
  if Result = 0 then
    Result := FindWindowByWindowName('PhantomShade Console');
end;

procedure RequestAppGracefulShutdown();
var
  Wnd: HWND;
  Elapsed: Integer;
  ResultCode: Integer;
begin
  Wnd := FindRunningPhantomWindow();
  if Wnd <> 0 then
  begin
    Log('#81 Sending WM_CLOSE to running PhantomShade window');
    PostMessage(Wnd, WM_CLOSE, 0, 0);
    Elapsed := 0;
    while (Wnd <> 0) and (Elapsed < SHUTDOWN_TIMEOUT_MS) do
    begin
      Sleep(SHUTDOWN_POLL_MS);
      Elapsed := Elapsed + SHUTDOWN_POLL_MS;
      Wnd := FindRunningPhantomWindow();
    end;
  end;

  { Handle tray-resident or hidden instances cleanly before force fallback }
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(500);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM {#MyAppExeName} /T /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(300);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  NeedsRestart := False;
  Log('#81 PrepareToInstall: gracefully closing running PhantomShade before upgrade');
  RequestAppGracefulShutdown();
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.FinishedLabel.Caption :=
      WizardForm.FinishedLabel.Caption + #13#10#13#10 +
      CustomMessage('UpgradePreservedNote');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataDir: String;
  PromptText: String;
begin
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
  begin
    UserDataDir := ExpandConstant('{localappdata}\PhantomShade');
    if DirExists(UserDataDir) then
    begin
      PromptText := CustomMessage('DeleteUserDataPrompt');
      StringChange(PromptText, '%1', UserDataDir);
      StringChange(PromptText, '%n', #13#10);
      if MsgBox(PromptText, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(UserDataDir, True, True, True);
      end;
    end;
  end;
end;
