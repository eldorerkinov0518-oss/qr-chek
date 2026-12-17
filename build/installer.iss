; Inno Setup — QR chek o'quvchi o'rnatuvchisi
#define AppVer GetEnv("APP_VERSION")
#if AppVer == ""
  #define AppVer "1.0.0"
#endif

[Setup]
AppId=QRchekBayanMedical
AppName=QR chek o'quvchi
AppVersion={#AppVer}
AppPublisher=BAYAN MEDICAL
DefaultDirName={localappdata}\Programs\QR chek
DefaultGroupName=QR chek o'quvchi
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=QRchek-setup-{#AppVer}
Compression=lzma2
SolidCompression=yes
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\QRchek.exe
WizardStyle=modern

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Ish stolida yorliq"; GroupDescription: "Qo'shimcha:"
Name: "autostart"; Description: "Windows bilan birga ishga tushsin (Telegram bot doim ishlashi uchun)"; GroupDescription: "Qo'shimcha:"
Name: "server"; Description: "ICHKI SERVER sifatida o'rnatish (faqat ofis serveriga: umumiy baza, xodimlar login-parol bilan tarmoqdan kiradi)"; GroupDescription: "Ofis serveri uchun:"; Flags: unchecked

[Files]
Source: "..\dist\QRchek\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"
Name: "{group}\QR chek — kompyuter sozlamalari"; Filename: "{app}\QRchek.exe"; Parameters: "--local"
Name: "{autodesktop}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"; Tasks: desktopicon
Name: "{userstartup}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"; Parameters: "--background"; Tasks: autostart or server

[Run]
Filename: "{app}\QRchek.exe"; Description: "Dasturni ochish"; Flags: nowait postinstall skipifsilent
; Avtomatik yangilanish (ovozsiz o'rnatish) dan keyin dastur orqa fonda qayta ishga tushadi
Filename: "{app}\QRchek.exe"; Parameters: "--background"; Flags: nowait; Check: WizardSilent

[UninstallRun]
Filename: "taskkill"; Parameters: "/F /IM QRchek.exe"; Flags: runhidden; RunOnceId: "KillQRchek"

[UninstallDelete]
Type: files; Name: "{app}\server.mode"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var R: Integer;
begin
  if CurStep = ssInstall then
    Exec('taskkill', '/F /IM QRchek.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('server') then
    begin
      { Belgi fayli: shu kompyuterda dastur har doim ichki server rejimida ochiladi }
      SaveStringToFile(ExpandConstant('{app}\server.mode'), 'server', False);
      { Tarmoqdan kirish uchun 8765-portni ochish (administrator ruxsati so'raladi; avtomatik yangilanishda so'ralmaydi) }
      if not WizardSilent then ShellExec('runas', 'cmd.exe',
        '/c netsh advfirewall firewall delete rule name="QR chek server" & netsh advfirewall firewall add rule name="QR chek server" dir=in action=allow protocol=TCP localport=8765',
        '', SW_HIDE, ewWaitUntilTerminated, R);
    end
    else
      DeleteFile(ExpandConstant('{app}\server.mode'));
  end;
end;
