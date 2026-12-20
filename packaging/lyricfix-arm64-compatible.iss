; ARM64 兼容版安装器：x64 载荷，经 Windows 11 ARM 的 x64 模拟运行
; 不是原生 ARM64 包。原生包请用 packaging\lyricfix.iss /DArch=arm64 构建。

#define Arch "arm64-compatible"
#define AppVersion "0.4.0"

[Setup]
AppName=LyricFix
AppVersion={#AppVersion}
AppPublisher=JujuMLQwQ
AppUpdatesURL=https://github.com/JujuMLQwQ/LyricFix
DefaultDirName={autopf}\LyricFix-{#Arch}
DefaultGroupName=LyricFix
LicenseFile=..\LICENSE
SetupIconFile=..\assets\app.ico
WizardStyle=modern
WizardImageFile=..\assets\wizard-image.bmp
WizardSmallImageFile=..\assets\wizard-small-image.bmp
WizardImageBackColor=$281D1A
WizardSmallImageBackColor=$281D1A
OutputDir=..\dist\installer
OutputBaseFilename=LyricFix-{#AppVersion}-setup-win-{#Arch}
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\LyricFix.exe
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\portable-arm64-compatible\LyricFix\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LyricFix"; Filename: "{app}\LyricFix.exe"
Name: "{group}\Uninstall LyricFix"; Filename: "{uninstallexe}"
Name: "{autodesktop}\LyricFix"; Filename: "{app}\LyricFix.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LyricFix.exe"; Description: "Launch LyricFix"; Flags: nowait postinstall skipifsilent
