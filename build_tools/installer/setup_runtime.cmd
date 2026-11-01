@echo off
rem ===========================================================================
rem Downloads everything EasyKaraoke needs into the install folder.
rem Run by the Inno Setup installer before copying the app files.
rem
rem Usage: setup_runtime.cmd "<install folder>"
rem
rem Layout created inside the install folder:
rem   runtime\python  - Python 3.13 managed by uv (no system Python needed)
rem   runtime\venv    - same package versions as the dev venv
rem   models\         - Auto-sync models (Hugging Face, torch hub, separation)
rem
rem Lines starting with "@@<n>" mark the step for the installer progress page.
rem Keep the model env vars in sync with launcher\EasyKaraokeLauncher.cs.
rem ===========================================================================
setlocal

set "APP=%~1"
if "%APP%"=="" (
  echo Missing install folder argument.
  exit /b 2
)
set "HERE=%~dp0"
set "UV=%HERE%uv.exe"
set "RUNTIME=%APP%\runtime"
set "PY=%RUNTIME%\venv\Scripts\python.exe"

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

echo @@1
"%UV%" python install 3.13.3 --no-bin --no-registry || exit /b 1

echo @@2
"%UV%" venv "%RUNTIME%\venv" --python 3.13.3 --allow-existing || exit /b 1

echo @@3
"%UV%" pip sync "%HERE%requirements-runtime.txt" --python "%PY%" --index-strategy unsafe-best-match --extra-index-url https://download.pytorch.org/whl/cu128 || exit /b 1

echo @@4
"%PY%" -u "%HERE%prefetch_models.py" || exit /b 1

rem The download cache is only needed during install (several GB).
"%UV%" cache clean >nul 2>&1
if exist "%UV_CACHE_DIR%" rmdir /s /q "%UV_CACHE_DIR%"

echo @@done
exit /b 0
