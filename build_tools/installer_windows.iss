; EasyKaraoke Inno Setup Script
;
; One script, two installers:
;   (default)  dist\EasyKaraokeInstaller.exe — full, light installer: ships the
;              app source, FFmpeg and a small launcher, and downloads Python,
;              the libraries and the Auto-sync models into the install folder.
;   /DPATCH    dist\EasyKaraokeUpdate-<version>.exe — update for an existing
;              install: app source + launcher only (no FFmpeg). Libraries and
;              models are only downloaded if they changed.
;
; Both are incremental over an existing install (see setup_runtime.cmd).
;
; Requirements:
;   - Inno Setup 6.3 or later (https://jrsoftware.org/isinfo.php)
;   - build\installer\ prepared by build_tools\build_windows_installer.py
;
; Usage:
;   python build_tools\build_windows_installer.py   (or ./publish.sh)
;   The build script passes /DMyAppVersion (from src\__init__.py) and, for the
;   patch, the SHA-256 of the FFmpeg binaries it expects to find installed.

#define MyAppName "EasyKaraoke"
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif
#define MyAppPublisher "Joseph Ortega (GlaucusJoseph)"
#define MyAppURL "https://github.com/GlaucusJoseph/EasyKaraoke"
#define MyAppExeName "EasyKaraoke.exe"
#define AppGuid "8F3A4B2C-1D5E-4F6A-9B8C-2E3D4F5A6B7C"
; Keep in sync with src\utils\app_mutex.py and the launcher.
#define AppMutexName "EasyKaraokeRunningMutex"
#ifndef FfmpegSha256
  #define FfmpegSha256 ""
#endif
#ifndef FfprobeSha256
  #define FfprobeSha256 ""
#endif
; Peak disk use of the downloads on a clean install (runtime + models + uv
; cache): ~15 GB installed + ~4 GB cache deleted at the end. Checked in code,
; only when the folder has no runtime yet, so updates are not blocked by it.
#define DownloadedMB "18200"

[Setup]
; NOTE: The value of AppId uniquely identifies this application.
; Do not use the same AppId value in installers for other applications.
AppId={{{#AppGuid}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
AppMutex={#AppMutexName}
; C:\EasyKaraoke: users can write there without admin rights, which the
; downloads (and later model downloads / updates from the app) need.
DefaultDirName={sd}\{#MyAppName}
UsePreviousAppDir=yes
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\dist
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
; uv links Python folders with NTFS junctions, which RedirectionGuard (on by
; default since Inno 6.7) blocks for child processes. The guard protects
; elevated installs; this one never elevates.
RedirectionGuard=no
DisableProgramGroupPage=yes
#ifdef PATCH
OutputBaseFilename=EasyKaraokeUpdate-{#MyAppVersion}
; Always the existing install folder (found in InitializeSetup).
DisableDirPage=yes
#else
OutputBaseFilename=EasyKaraokeInstaller
LicenseFile=..\LICENSE
InfoBeforeFile=installer\aviso_descargas.txt
; Hidden when updating: a different folder would mean downloading ~15 GB again
; and orphaning the old one.
DisableDirPage=auto
#endif

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
#ifndef PATCH
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
#endif

[InstallDelete]
; The app folders are replaced as a whole so files removed from the repo do not
; linger between versions. Settings live in %APPDATA%, never here.
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\resources"
; Leftovers of the launcher's self-update.
Type: files; Name: "{app}\{#MyAppExeName}.old"
Type: filesandordirs; Name: "{app}\update\staging"

[Files]
; Runtime setup, extracted to {tmp} and run before the app files are copied
Source: "..\build\installer\uv.exe"; Flags: dontcopy
Source: "..\build\installer\requirements-runtime.txt"; Flags: dontcopy
Source: "installer\setup_runtime.cmd"; Flags: dontcopy
Source: "installer\prefetch_models.py"; Flags: dontcopy

; Launcher and installed-version manifest (read by the launcher's updater)
Source: "..\build\installer\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\installer\version.json"; DestDir: "{app}"; Flags: ignoreversion

; App source and resources, as in the repo
Source: "..\src\*"; DestDir: "{app}\src"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\resources\*"; DestDir: "{app}\resources"; Excludes: "__pycache__,*.pyc,*.ts"; Flags: ignoreversion recursesubdirs createallsubdirs

#ifndef PATCH
; FFmpeg (the patch checks the installed copy is this same build instead)
Source: "..\ffmpeg\ffmpeg.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion
Source: "..\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion
#endif

; Documentation
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
#ifndef PATCH
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
#endif

[Run]
Filename: "{app}\{#MyAppExeName}"; Parameters: "--skip-update-check"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Downloaded during install or by the updater, so Inno does not track them
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\resources"
Type: filesandordirs; Name: "{app}\ffmpeg"
Type: filesandordirs; Name: "{app}\update"
Type: files; Name: "{app}\{#MyAppExeName}.old"

[Code]
const
  RuntimeSteps = 4;
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{{#AppGuid}}_is1';

var
  ProgressPage: TOutputProgressWizardPage;
  RuntimeReady: Boolean;
  LastOutputLine: String;

function StepLabel(Step: Integer): String;
begin
  case Step of
    1: Result := 'Preparando Python (1 de 4)...';
    2: Result := 'Preparando el entorno (2 de 4)...';
    3: Result := 'Librerías: PyTorch, WhisperX, separador de voz (3 de 4)...';
    4: Result := 'Modelos de Auto-sync (4 de 4)...';
  else
    Result := 'Finalizando...';
  end;
end;

procedure OnRuntimeOutput(const S: String; const Error, FirstLine: Boolean);
var
  Step: Integer;
begin
  if Trim(S) = '' then
    Exit;
  if Copy(S, 1, 2) = '@@' then
  begin
    Step := StrToIntDef(Trim(Copy(S, 3, 4)), RuntimeSteps + 1);
    if ProgressPage <> nil then
    begin
      ProgressPage.SetText(StepLabel(Step), '');
      ProgressPage.SetProgress(Step - 1, RuntimeSteps);
    end;
    Exit;
  end;
  LastOutputLine := S;
  if ProgressPage <> nil then
    ProgressPage.SetText(ProgressPage.Msg1Label.Caption, S);
end;

function RunRuntimeSetup: Boolean;
var
  ResultCode: Integer;
  Params: String;
begin
  ExtractTemporaryFile('uv.exe');
  ExtractTemporaryFile('requirements-runtime.txt');
  ExtractTemporaryFile('setup_runtime.cmd');
  ExtractTemporaryFile('prefetch_models.py');

  LastOutputLine := '';
  Params := '/c ""' + ExpandConstant('{tmp}\setup_runtime.cmd') + '" "' + WizardDirValue + '""';
  Log('Running runtime setup: ' + Params);
  Result := ExecAndLogOutput(ExpandConstant('{cmd}'), Params, ExpandConstant('{tmp}'),
    SW_HIDE, ewWaitUntilTerminated, ResultCode, @OnRuntimeOutput) and (ResultCode = 0);
  if not Result then
    Log(Format('Runtime setup failed (exit code %d)', [ResultCode]));
end;

// Downloads with Retry until it works or the user gives up. Downloads resume
// from the uv cache, so a retry does not start from zero.
function SetupRuntimeWithRetry: Boolean;
var
  Answer: Integer;
begin
  repeat
    Result := RunRuntimeSetup;
    if Result then
      Break;
    Answer := SuppressibleMsgBox(
      'No se pudo completar la descarga de los componentes de EasyKaraoke.' + #13#10#13#10 +
      'Revisa tu conexión a internet y el espacio libre en disco.' + #13#10#13#10 +
      'Último mensaje: ' + LastOutputLine,
      mbError, MB_RETRYCANCEL, IDCANCEL);
  until Answer <> IDRETRY;
  RuntimeReady := Result;
end;

function HasRuntime(const Dir: String): Boolean;
begin
  Result := FileExists(AddBackslash(Dir) + 'runtime\venv\Scripts\python.exe');
end;

procedure InitializeWizard;
begin
  ProgressPage := CreateOutputProgressPage(
    'Preparando componentes',
    'EasyKaraoke descarga solo lo que falta o cambió (Python, librerías, modelos de Auto-sync). ' +
    'En una instalación nueva puede tardar bastante según tu conexión.');
end;

#ifdef PATCH
// ---------------------------------------------------------------- patch only
function PreviousAppDir: String;
begin
  Result := '';
  if not RegQueryStringValue(HKCU, UninstallKey, 'Inno Setup: App Path', Result) then
    if not RegQueryStringValue(HKLM, UninstallKey, 'Inno Setup: App Path', Result) then
      Result := '';
end;

function SameSha256(const FileName, Expected: String): Boolean;
begin
  try
    Result := CompareText(GetSHA256OfFile(FileName), Expected) = 0;
  except
    Result := False;
  end;
end;

function InitializeSetup: Boolean;
var
  Dir: String;
begin
  Result := False;
  Dir := PreviousAppDir;
  if (Dir = '') or not HasRuntime(Dir) then
  begin
    SuppressibleMsgBox(
      'No se encontró una instalación de EasyKaraoke en este equipo.' + #13#10#13#10 +
      'Esta es una actualización: instala primero con EasyKaraokeInstaller.exe.',
      mbError, MB_OK, IDOK);
    Exit;
  end;
  if not SameSha256(AddBackslash(Dir) + 'ffmpeg\ffmpeg.exe', '{#FfmpegSha256}') or
     not SameSha256(AddBackslash(Dir) + 'ffmpeg\ffprobe.exe', '{#FfprobeSha256}') then
  begin
    SuppressibleMsgBox(
      'Esta versión de EasyKaraoke trae un FFmpeg distinto al instalado.' + #13#10#13#10 +
      'Usa el instalador completo (EasyKaraokeInstaller.exe) sobre la misma carpeta: ' +
      'conserva Python, las librerías y los modelos ya descargados.',
      mbError, MB_OK, IDOK);
    Exit;
  end;
  Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and not RuntimeReady then
  begin
    ProgressPage.SetText(StepLabel(1), '');
    ProgressPage.SetProgress(0, RuntimeSteps);
    ProgressPage.Show;
    try
      Result := SetupRuntimeWithRetry;
    finally
      ProgressPage.Hide;
    end;
  end;
end;
#else
// ----------------------------------------------------------- full installer only
function IsFolderWritable(const Dir: String): Boolean;
var
  Created: Boolean;
  Probe: String;
begin
  Created := not DirExists(Dir);
  Result := ForceDirectories(Dir);
  if Result then
  begin
    Probe := AddBackslash(Dir) + '.easykaraoke_write_test';
    Result := SaveStringToFile(Probe, 'ok', False);
    DeleteFile(Probe);
  end;
  if Created then
    RemoveDir(Dir);
end;

// Only a clean install needs room for the whole download.
function HasRoomForDownload(const Dir: String): Boolean;
var
  FreeMB, TotalMB: Cardinal;
begin
  Result := True;
  if HasRuntime(Dir) then
    Exit;
  if GetSpaceOnDisk(AddBackslash(ExtractFileDrive(Dir)), True, FreeMB, TotalMB) then
    Result := FreeMB >= {#DownloadedMB};
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if not IsFolderWritable(WizardDirValue) then
    begin
      MsgBox('No se puede escribir en esa carpeta sin permisos de administrador.' + #13#10 +
        'Elige otra, por ejemplo ' + ExpandConstant('{sd}') + '\EasyKaraoke.', mbError, MB_OK);
      Result := False;
    end
    else if not HasRoomForDownload(WizardDirValue) then
    begin
      MsgBox('EasyKaraoke necesita unos 19 GB libres en esa unidad para la descarga ' +
        '(unos 15 GB quedan instalados).', mbError, MB_OK);
      Result := False;
    end;
  end
  else if (CurPageID = wpReady) and not RuntimeReady then
  begin
    ProgressPage.SetText(StepLabel(1), '');
    ProgressPage.SetProgress(0, RuntimeSteps);
    ProgressPage.Show;
    try
      Result := SetupRuntimeWithRetry;
    finally
      ProgressPage.Hide;
    end;
  end;
end;
#endif

// Silent installs skip the wizard pages, so the download runs here instead.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not RuntimeReady then
    if not SetupRuntimeWithRetry then
      Result := 'No se pudieron descargar los componentes de EasyKaraoke: ' + LastOutputLine;
end;
