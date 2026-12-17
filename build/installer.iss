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

[Files]
Source: "..\dist\QRchek\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"
Name: "{group}\QR chek — kompyuter sozlamalari"; Filename: "{app}\QRchek.exe"; Parameters: "--local"
Name: "{autodesktop}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"; Tasks: desktopicon
Name: "{userstartup}\QR chek o'quvchi"; Filename: "{app}\QRchek.exe"; Parameters: "--background"; Tasks: autostart

[Run]
Filename: "{app}\QRchek.exe"; Description: "Dasturni ochish"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill"; Parameters: "/F /IM QRchek.exe"; Flags: runhidden; RunOnceId: "KillQRchek"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var R: Integer;
begin
  if CurStep = ssInstall then
    Exec('taskkill', '/F /IM QRchek.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
end;
