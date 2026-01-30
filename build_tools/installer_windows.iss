; EasyKaraoke Inno Setup Script
; This script creates a Windows installer for EasyKaraoke
;
; Requirements:
;   - Inno Setup 6 or later (https://jrsoftware.org/isinfo.php)
;   - Build completed with PyInstaller (dist/EasyKaraoke/ exists)
;
; Usage:
;   1. Build the app: python build.py
;   2. Compile this script with Inno Setup
;   3. Installer will be created in dist/

#define MyAppName "EasyKaraoke"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "EasyKaraoke Team"
#define MyAppURL "https://github.com/yourusername/easykaraoke"
#define MyAppExeName "EasyKaraoke.exe"

[Setup]
; NOTE: The value of AppId uniquely identifies this application.
; Do not use the same AppId value in installers for other applications.
AppId={{8F3A4B2C-1D5E-4F6A-9B8C-2E3D4F5A6B7C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\LICENSE
InfoBeforeFile=..\README.md
OutputDir=..\dist
OutputBaseFilename=EasyKaraoke_Setup_{#MyAppVersion}
; SetupIconFile=..\resources\icons\app_icon.ico  ; Uncomment when app_icon.ico exists
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
DisableProgramGroupPage=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Main executable and dependencies
Source: "..\dist\EasyKaraoke\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; FFmpeg binaries (if bundled)
Source: "..\ffmpeg\ffmpeg.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion external skipifsourcedoesntexist
Source: "..\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion external skipifsourcedoesntexist

; Resources
Source: "..\resources\translations\*.qm"; DestDir: "{app}\resources\translations"; Flags: ignoreversion
Source: "..\resources\styles\*.qss"; DestDir: "{app}\resources\styles"; Flags: ignoreversion

; Documentation
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  // Add custom setup initialization code here if needed
end;
