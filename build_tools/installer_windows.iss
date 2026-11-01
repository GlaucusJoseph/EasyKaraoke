; EasyKaraoke Inno Setup Script
; Builds dist\EasyKaraokeInstaller.exe: a light installer that ships the app
; source, FFmpeg and a small launcher, and downloads Python, the libraries and
; the Auto-sync models into the install folder during installation.
;
; Requirements:
;   - Inno Setup 6.3 or later (https://jrsoftware.org/isinfo.php)
;   - build\installer\ prepared by build_tools\build_windows_installer.py
;
; Usage:
;   python build_tools\build_windows_installer.py   (or ./publish.sh)

#define MyAppName "EasyKaraoke"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "EasyKaraoke Team"
#define MyAppURL "https://github.com/yourusername/easykaraoke"
#define MyAppExeName "EasyKaraoke.exe"
; Peak disk use of the downloads (runtime + models + uv cache), measured on a
; clean install: ~15 GB installed + ~4 GB cache deleted at the end.
#define DownloadedBytes "19000000000"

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
; C:\EasyKaraoke: users can write there without admin rights, which the
; downloads (and later model downloads from the app) need.
DefaultDirName={sd}\{#MyAppName}
DisableDirPage=no
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\LICENSE
InfoBeforeFile=installer\aviso_descargas.txt
OutputDir=..\dist
OutputBaseFilename=EasyKaraokeInstaller
UninstallDisplayIcon={app}\{#MyAppExeName}
ExtraDiskSpaceRequired={#DownloadedBytes}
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

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Runtime setup, extracted to {tmp} and run before the app files are copied
Source: "..\build\installer\uv.exe"; Flags: dontcopy
Source: "..\build\installer\requirements-runtime.txt"; Flags: dontcopy
Source: "installer\setup_runtime.cmd"; Flags: dontcopy
Source: "installer\prefetch_models.py"; Flags: dontcopy

; Launcher
Source: "..\build\installer\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

; App source and resources, as in the repo
Source: "..\src\*"; DestDir: "{app}\src"; Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\resources\*"; DestDir: "{app}\resources"; Excludes: "__pycache__,*.pyc,*.ts"; Flags: ignoreversion recursesubdirs createallsubdirs

; FFmpeg
Source: "..\ffmpeg\ffmpeg.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion
Source: "..\ffmpeg\ffprobe.exe"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion

; Documentation
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Downloaded during install, so Inno does not track them
Type: filesandordirs; Name: "{app}\runtime"
Type: filesandordirs; Name: "{app}\models"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\resources"

[Code]
const
  RuntimeSteps = 4;

var
  ProgressPage: TOutputProgressWizardPage;
  RuntimeReady: Boolean;
  LastOutputLine: String;

function StepLabel(Step: Integer): String;
begin
  case Step of
    1: Result := 'Descargando Python (1 de 4)...';
    2: Result := 'Preparando el entorno (2 de 4)...';
    3: Result := 'Descargando librerías: PyTorch, WhisperX, separador de voz (3 de 4)...';
    4: Result := 'Descargando modelos de Auto-sync (4 de 4)...';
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

procedure InitializeWizard;
begin
  ProgressPage := CreateOutputProgressPage(
    'Descargando componentes',
    'EasyKaraoke está descargando Python, las librerías y los modelos de Auto-sync. ' +
    'Esto puede tardar bastante según tu conexión.');
end;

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

// Silent installs skip the wizard pages, so the download runs here instead.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not RuntimeReady then
    if not SetupRuntimeWithRetry then
      Result := 'No se pudieron descargar los componentes de EasyKaraoke: ' + LastOutputLine;
end;
