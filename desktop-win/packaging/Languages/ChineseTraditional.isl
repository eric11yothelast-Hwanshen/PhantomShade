; Inno Setup 6 Traditional Chinese (zh-TW) Language Overlay for PhantomShade
; Chained after `compiler:Default.isl` in `[Languages]` so every system message
; has complete fallback coverage while presenting native Traditional Chinese UI.

[LangOptions]
LanguageName=繁體中文
LanguageID=$0404
LanguageCodePage=950
DialogFontName=Microsoft JhengHei UI
DialogFontSize=9
WelcomeFontName=Microsoft JhengHei UI
WelcomeFontSize=12
TitleFontName=Microsoft JhengHei UI
TitleFontSize=29
CopyrightFontName=Microsoft JhengHei UI
CopyrightFontSize=9

[Messages]
SetupWindowTitle=安裝 - %1
UninstallWindowTitle=解除安裝 - %1
ButtonNext=下一步(&N) >
ButtonBack=< 上一步(&B)
ButtonCancel=取消
ButtonFinish=完成(&F)
ButtonInstall=安裝(&I)
ButtonYes=是(&Y)
ButtonNo=否(&N)
ButtonBrowse=瀏覽(&R)...
ButtonOK=確定
ClickNext=請按「下一步」繼續，或按「取消」離開安裝程式。
SelectLanguageTitle=選擇安裝語言
SelectLanguageLabel=請選擇安裝過程中所使用的語言：
SetupAppTitle=安裝程式
SetupAppRunningError=安裝程式偵測到 %1 目前正在執行。%n%n請關閉所有執行中的執行個體，然後按「確定」繼續，或按「取消」離開。
UninstallAppTitle=解除安裝
UninstallAppFullTitle=解除安裝 %1
WizardWelcome=歡迎使用 %1 安裝精靈
WelcomeLabel1=歡迎使用 [name] 安裝精靈
WelcomeLabel2=本精靈將在您的電腦上安裝 [name/ver]。%n%n建議您在繼續之前先關閉其他應用程式。
WizardSelectDir=選擇目標位置
SelectDirDesc=您想將 [name] 安裝在何處？
SelectDirLabel3=安裝程式將把 [name] 安裝至下列資料夾。
SelectDirBrowseLabel=若要繼續請按「下一步」。如果您想選擇其他資料夾，請按「瀏覽」。
SelectTasksDesc=要執行哪些附加工作？
SelectTasksLabel2=請勾選安裝 [name] 時想要執行的附加工作，然後按「下一步」：
CreateDesktopIcon=建立桌面捷徑(&D)
AdditionalIcons=附加捷徑：
LaunchProgram=啟動 %1
WizardReady=準備就緒
ReadyLabel1=安裝程式已準備好在您的電腦上安裝 [name]。
ReadyLabel2a=按「安裝」開始安裝；若要檢視或變更任何設定，請按「上一步」。
WizardPreparing=準備安裝中
PreparingDesc=安裝程式正準備在您的電腦上安裝 [name]。
WizardInstalling=正在安裝
InstallingLabel=安裝程式正在您的電腦上安裝 [name]，請稍候。
WizardFinished=完成 [name] 安裝精靈
FinishedHeadingLabel=已完成 [name] 安裝
FinishedLabelNoIcons=安裝程式已完成在您的電腦上安裝 [name]。
FinishedLabel=安裝程式已完成在您的電腦上安裝 [name]。您可以點擊已建立的圖示來啟動程式。
ConfirmUninstall=您確定要完全移除 %1 及所有相關元件嗎？
UninstallStatusLabel=正在從您的電腦移除 %1，請稍候...
UninstalledAll=已成功從您的電腦移除 %1。
UninstalledMost=已完成 %1 的解除安裝。%n%n部分項目無法自動移除，若有需要可手動刪除。
ErrorCreatingDir=安裝程式無法建立目錄「%1」
ApplicationsFound=安裝程式偵測到仍有應用程式正在使用需要更新的檔案，建議讓安裝程式自動關閉這些應用程式。
ApplicationsFound2=安裝程式偵測到仍有應用程式正在使用需要更新的檔案，建議讓安裝程式自動關閉這些應用程式。安裝完成後，安裝程式會嘗試重新啟動它們。
CloseApplications=自動關閉應用程式(&A)
DoNotCloseApplications=不要關閉應用程式(&D)
