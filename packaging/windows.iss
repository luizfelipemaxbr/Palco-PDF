; Inno Setup 6: iscc packaging\windows.iss
#define AppName "Palco PDF"
#define AppVersion "0.1.0"

[Setup]
AppId={{8F4C1B7E-3D52-4A0B-9C61-5B2E7A9D4F13}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
LicenseFile=EULA.txt
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\PalcoPDF.exe
OutputDir=..\dist
OutputBaseFilename=PalcoPDF-{#AppVersion}-instalador
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"

[Files]
Source: "..\dist\PalcoPDF\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\PalcoPDF.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\PalcoPDF.exe"; Tasks: desktopicon

[Run]
; libera NDI e controle remoto no firewall, só em redes privadas e de domínio
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""{#AppName}"" dir=in action=allow program=""{app}\PalcoPDF.exe"" profile=private,domain"; Flags: runhidden
Filename: "{app}\PalcoPDF.exe"; Description: "Abrir o {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""{#AppName}"""; Flags: runhidden; RunOnceId: "firewall"
