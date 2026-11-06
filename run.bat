@echo off
title BabilGemV5Lite
cd /d "%~dp0BabilGemV5Lite"

:: =====================================================================
:: 1. Automated Embedded Python & Dependency Setup
:: =====================================================================
if not exist "%~dp0BabilGemV5Lite\python\python.exe" (
    echo =====================================================================
    echo             BabilGemV5Lite - Portable One-Time Setup
    echo =====================================================================
    echo.
    echo [1/4] Preparing embedded Python 3.10...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$pyDir='%~dp0BabilGemV5Lite\python'; New-Item -Path $pyDir -ItemType Directory -Force | Out-Null; $zip='$pyDir\py.zip'; Write-Host '  -> Downloading portable Python...'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.10.11/python-3.10.11-embed-amd64.zip' -OutFile $zip; Expand-Archive -Path $zip -DestinationPath $pyDir -Force; Remove-Item $zip -Force; Set-Content -Path '$pyDir\python310._pth' -Value ('python310.zip' + [Environment]::NewLine + '.' + [Environment]::NewLine + '..' + [Environment]::NewLine + 'Lib\site-packages' + [Environment]::NewLine + 'import site' + [Environment]::NewLine); $gp='$pyDir\get-pip.py'; Write-Host '  -> Initializing pip package manager...'; Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile $gp; & '$pyDir\python.exe' $gp --no-warn-script-location --quiet; Remove-Item $gp -Force"
    if not exist "%~dp0BabilGemV5Lite\python\python.exe" (
        echo [ERROR] Failed to initialize embedded Python! Please check your internet connection.
        pause
        exit /b 1
    )
)

:: Ensure python310._pth includes project root (..) for module resolution
if exist "%~dp0BabilGemV5Lite\python\python310._pth" (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$p='%~dp0BabilGemV5Lite\python\python310._pth'; $c=Get-Content $p; if ($c -notcontains '..') { Set-Content -Path $p -Value ('python310.zip' + [Environment]::NewLine + '.' + [Environment]::NewLine + '..' + [Environment]::NewLine + 'Lib\site-packages' + [Environment]::NewLine + 'import site' + [Environment]::NewLine) }"
)

:: =====================================================================
:: 2. Visual C++ Redistributable Verification
:: =====================================================================
if not exist "%SystemRoot%\System32\vcruntime140.dll" (
    echo [INFO] Microsoft Visual C++ Runtime not found. Installing automatically...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$vcurl='https://aka.ms/vs/17/release/vc_redist.x64.exe'; $vcfile=\"$env:TEMP\vc_redist.x64.exe\"; Write-Host '  -> Downloading VC++ Redistributable...'; Invoke-WebRequest -Uri $vcurl -OutFile $vcfile; Write-Host '  -> Installing...'; Start-Process -FilePath $vcfile -ArgumentList '/install', '/quiet', '/norestart' -Wait; Remove-Item $vcfile -Force"
)

:: =====================================================================
:: 3. Python Libraries & GPU Acceleration Verification
:: =====================================================================
if not exist "%~dp0BabilGemV5Lite\python\Lib\site-packages\PySide6" (
    echo [2/4] Installing required libraries...
    "%~dp0BabilGemV5Lite\python\python.exe" -m pip install -r "%~dp0BabilGemV5Lite\requirements.txt"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to install required libraries! Please check your internet connection.
        pause
        exit /b 1
    )
    
    echo [3/4] Installing Vulkan GPU acceleration module...
    "%~dp0BabilGemV5Lite\python\python.exe" -m pip install https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.35-vulkan/llama_cpp_python-0.3.35-py3-none-win_amd64.whl
    if %ERRORLEVEL% NEQ 0 (
        echo [WARN] Vulkan acceleration wheel installation skipped.
    )
)

:: =====================================================================
:: 4. Verify AI Models, LunaHook, and Magpie Assets
:: =====================================================================
if not exist "%~dp0BabilGemV5Lite\.setup_done" (
    echo [4/4] Verifying AI models and tools...
    "%~dp0BabilGemV5Lite\python\python.exe" "%~dp0BabilGemV5Lite\core\bootstrap.py"
    if %ERRORLEVEL% NEQ 0 (
        echo.
        echo [ERROR] Preflight asset verification failed!
        pause
        exit /b 1
    )
    echo Setup completed successfully. > "%~dp0BabilGemV5Lite\.setup_done"
)

:: =====================================================================
:: 5. Strict Isolation Environment
:: =====================================================================
set HF_HOME=%~dp0BabilGemV5Lite\models\.cache\huggingface
set TORCH_HOME=%~dp0BabilGemV5Lite\models\.cache\torch
set PYTHONUNBUFFERED=1

:: =====================================================================
:: 6. Launch Application
:: =====================================================================
set PYW="%~dp0BabilGemV5Lite\python\pythonw.exe"
set PY="%~dp0BabilGemV5Lite\python\python.exe"

if "%1"=="--debug" (
    echo [DEBUG] Launching in console debug mode...
    %PY% main.py
    pause
    exit /b %ERRORLEVEL%
)

if exist %PYW% (
    start "" %PYW% main.py
    exit /b 0
) else (
    %PY% main.py
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Application closed unexpectedly. Check crash.log for details.
    echo.
    pause
)
