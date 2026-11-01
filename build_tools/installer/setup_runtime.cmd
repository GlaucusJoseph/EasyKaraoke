@echo off
rem ===========================================================================
rem Downloads everything EasyKaraoke needs into the install folder.
rem Run by the installer (full and patch) before copying the app files, and by
rem the launcher's updater from the downloaded update.
rem
rem Usage: setup_runtime.cmd "<install folder>"
rem
rem Layout created inside the install folder:
rem   runtime\python  - Python 3.13 managed by uv (no system Python needed)
rem   runtime\venv    - same package versions as the dev venv
rem   runtime\uv.exe  - kept so the launcher can update the packages later
rem   models\         - Auto-sync models (Hugging Face, torch hub, separation)
rem
rem Re-runs are incremental: Python and the venv are kept, and the packages /
rem models are only touched when requirements-runtime.txt / prefetch_models.py
rem differ from the copies saved after the last successful run.
rem
rem Lines starting with "@@<n>" mark the step for the progress pages.
rem Keep the model env vars in sync with launcher\EasyKaraokeLauncher.cs.
rem ===========================================================================
setlocal

set "APP=%~1"
if "%APP%"=="" (
  echo Missing install folder argument.
  exit /b 2
)
set "HERE=%~dp0"
set "RUNTIME=%APP%\runtime"
set "PY=%RUNTIME%\venv\Scripts\python.exe"
set "REQ=%HERE%requirements-runtime.txt"
set "REQ_DONE=%RUNTIME%\requirements-runtime.txt"
set "PREFETCH=%HERE%prefetch_models.py"
set "PREFETCH_DONE=%APP%\models\.prefetched_with.py"

rem The installers ship uv.exe next to this script; the updater uses the copy
rem the installer left in runtime\.
set "UV=%HERE%uv.exe"
if not exist "%UV%" set "UV=%RUNTIME%\uv.exe"
if not exist "%UV%" (
  echo uv.exe not found.
  exit /b 2
)

rem Keep uv isolated from any user config or system Python.
set "UV_NO_CONFIG=1"
set "UV_NO_PROGRESS=1"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_PYTHON_INSTALL_DIR=%RUNTIME%\python"
set "UV_CACHE_DIR=%RUNTIME%\cache"

set "HF_HOME=%APP%\models\huggingface"
set "TORCH_HOME=%APP%\models\torch"
set "EASYKARAOKE_SEPARATION_MODELS=%APP%\models\separation"
set "HF_HUB_DISABLE_SYMLINKS=1"
set "PYTHONUTF8=1"

if not exist "%RUNTIME%" mkdir "%RUNTIME%"
if /i not "%UV%"=="%RUNTIME%\uv.exe" copy /y "%UV%" "%RUNTIME%\uv.exe" >nul

echo @@1
if exist "%PY%" (
  echo Python ya instalado.
) else (
  "%UV%" python install 3.13.3 --no-bin --no-registry || exit /b 1
)

echo @@2
if exist "%PY%" (
  echo Entorno ya creado.
) else (
  "%UV%" venv "%RUNTIME%\venv" --python 3.13.3 --allow-existing || exit /b 1
)

echo @@3
call :same "%REQ%" "%REQ_DONE%"
if errorlevel 1 (
  "%UV%" pip sync "%REQ%" --python "%PY%" --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cu128 || exit /b 1
  copy /y "%REQ%" "%REQ_DONE%" >nul
) else (
  echo Librerias sin cambios.
)

echo @@4
call :same "%PREFETCH%" "%PREFETCH_DONE%"
if errorlevel 1 (
  "%PY%" -u "%PREFETCH%" || exit /b 1
  copy /y "%PREFETCH%" "%PREFETCH_DONE%" >nul
) else (
  echo Modelos sin cambios.
)

rem The download cache is only needed while installing (several GB).
if exist "%UV_CACHE_DIR%" (
  "%UV%" cache clean >nul 2>&1
  rmdir /s /q "%UV_CACHE_DIR%"
)

echo @@done
exit /b 0

rem errorlevel 0 when both files exist and are byte-identical.
:same
if not exist "%~2" exit /b 1
fc /b "%~1" "%~2" >nul 2>&1
exit /b %errorlevel%
