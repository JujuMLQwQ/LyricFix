; Inno Setup 6.3+ 安装器脚本
; 构建：ISCC.exe /DArch=x64 /DAppVersion=0.2.0 packaging\lyricfix.iss

#ifndef Arch
  #define Arch "x64"
#endif
#ifndef AppVersion
  #define AppVersion "0.4.0"
#endif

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
#if Arch == "x86"
ArchitecturesAllowed=x86compatible
ArchitecturesInstallIn64BitMode=x86compatible
#elif Arch == "arm64"
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
#else
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\portable-{#Arch}\LyricFix\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\LyricFix"; Filename: "{app}\LyricFix.exe"
Name: "{group}\Uninstall LyricFix"; Filename: "{uninstallexe}"
Name: "{autodesktop}\LyricFix"; Filename: "{app}\LyricFix.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\LyricFix.exe"; Description: "Launch LyricFix"; Flags: nowait postinstall skipifsilent
