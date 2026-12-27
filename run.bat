@echo off
setlocal EnableExtensions
title BabilGemV5Lite
cd /d "%~dp0BabilGemV5Lite"

set "APP_DIR=%~dp0BabilGemV5Lite"
set "PY_DIR=%APP_DIR%\python"
set "PY=%PY_DIR%\python.exe"
set "PYW=%PY_DIR%\pythonw.exe"
set "NODE_DIR=%APP_DIR%\node"
set "NODE_EXE=%NODE_DIR%\node.exe"
set "NPM_CMD=%NODE_DIR%\npm.cmd"
set "DOTNET_DIR=%APP_DIR%\dotnet"

:: Strict isolation environment
set "HF_HOME=%APP_DIR%\models\.cache\huggingface"
set "TORCH_HOME=%APP_DIR%\models\.cache\torch"
set "PYTHONUNBUFFERED=1"

:: CLI & Updater flags
set "DEBUG_MODE=0"
set "NO_UPDATE=0"
set "FORCE_UPDATE=0"
set "UPDATE_CHECKED=0"
set "UPDATER_ARGS="
set "LAUNCH_ARGS="
if "%BABIL_NO_UPDATE%"=="1" set "NO_UPDATE=1"
if "%BABIL_FORCE_UPDATE%"=="1" set "FORCE_UPDATE=1"
for %%A in (%*) do (
    if /I "%%~A"=="--debug" (
        set "DEBUG_MODE=1"
        set "BABIL_DEBUG=1"
    )
    if /I "%%~A"=="--no-update" set "NO_UPDATE=1"
    if /I "%%~A"=="--force-update" set "FORCE_UPDATE=1"
)
if "%FORCE_UPDATE%"=="1" set "UPDATER_ARGS=--force"
if "%DEBUG_MODE%"=="1" set "LAUNCH_ARGS=%LAUNCH_ARGS% --debug"

:: =====================================================================
:: 0. Fast GitHub Auto-Update Check (when embedded Python is available)
:: =====================================================================
if "%NO_UPDATE%"=="1" goto :skip_pre_update
if not exist "%PY%" goto :skip_pre_update
if not exist "%APP_DIR%\core\updater.py" goto :skip_pre_update
set "UPDATE_CHECKED=1"
"%PY%" "%APP_DIR%\core\updater.py" %UPDATER_ARGS%
set "UPDATE_RC=%ERRORLEVEL%"
if "%UPDATE_RC%"=="42" (
    echo [UPDATER] Applying launcher update and restarting...
    start "" /min cmd /c call "%APP_DIR%\.cache\tmp\_apply_run_update.cmd"
    exit /b 0
)
:skip_pre_update

:: Fast check: skip setup console completely when all components are already installed
set "NEEDS_SETUP=0"
if not exist "%PY%" set "NEEDS_SETUP=1"
if not exist "%PYW%" set "NEEDS_SETUP=1"
if not exist "%PY_DIR%\.deps_done" set "NEEDS_SETUP=1"
if not exist "%SystemRoot%\System32\vcruntime140_1.dll" set "NEEDS_SETUP=1"
if not exist "%NODE_EXE%" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\node_modules\puppeteer\package.json" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\.setup_done" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\models\aot.onnx" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\models\lama_dml_opt.onnx" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_tiny_det_infer.onnx" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_small_det_infer.onnx" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_medium_det_infer.onnx" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\babil_ui\BabilUI.dll" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\babil_ui\BabilDesktop.Shared.dll" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\box_overlay\BabilBoxOverlay.dll" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\lunahook\LunaHook64.dll" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\Magpie.exe" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\ScaleForce.hlsl" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-8x16C-NVL.hlsl" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-4x8C-NVL-DN.hlsl" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-8x8C-NVL-DN.hlsl" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy2\CuNNy-8x32-NVL.hlsl" set "NEEDS_SETUP=1"
if not exist "%APP_DIR%\tools\magpie\effects\FSRCNNX\FSRCNNX_LineArt.hlsl" set "NEEDS_SETUP=1"

:: Check for .NET 10 Windows Desktop Runtime (portable or system-wide)
set "HAS_DOTNET10=0"
dir /b /ad "%DOTNET_DIR%\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1 && set "HAS_DOTNET10=1"
if "%HAS_DOTNET10%"=="0" dir /b /ad "%ProgramFiles%\dotnet\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1 && set "HAS_DOTNET10=1"
if "%HAS_DOTNET10%"=="0" set "NEEDS_SETUP=1"

:: Point DOTNET_ROOT to portable or system .NET 10 runtime before launch
dir /b /ad "%DOTNET_DIR%\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1
if not errorlevel 1 (
    set "DOTNET_ROOT=%DOTNET_DIR%"
    set "DOTNET_ROOT_X64=%DOTNET_DIR%"
) else (
    dir /b /ad "%ProgramFiles%\dotnet\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1
    if not errorlevel 1 (
        set "DOTNET_ROOT=%ProgramFiles%\dotnet"
        set "DOTNET_ROOT_X64=%ProgramFiles%\dotnet"
    )
)

if "%NEEDS_SETUP%"=="0" if "%DEBUG_MODE%"=="0" (
    start "" "%PYW%" main.py %LAUNCH_ARGS%
    exit /b 0
)

echo =====================================================================
echo             BabilGemV5Lite - Setup ^& Asset Verification
echo =====================================================================
echo.

:: =====================================================================
:: 1. Automated Embedded Python 3.10 & pip Setup
:: =====================================================================
if not exist "%PY%" (
    echo [1/5] Downloading and configuring embedded Python 3.10.11...
    echo   -^> URL: https://www.python.org/ftp/python/3.10.11/python-3.10.11-embed-amd64.zip
    echo   -^> URL: https://bootstrap.pypa.io/get-pip.py
    set "BABIL_PYDIR=%PY_DIR%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $pyDir=$env:BABIL_PYDIR; New-Item -Path $pyDir -ItemType Directory -Force | Out-Null; $zip=Join-Path $pyDir 'py.zip'; Write-Host '  -> Downloading portable Python...'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.10.11/python-3.10.11-embed-amd64.zip' -OutFile $zip; Write-Host '  -> Extracting Python...'; Expand-Archive -Path $zip -DestinationPath $pyDir -Force; Remove-Item $zip -Force; $pth=Join-Path $pyDir 'python310._pth'; Set-Content -Path $pth -Value ('python310.zip' + [Environment]::NewLine + '.' + [Environment]::NewLine + '..' + [Environment]::NewLine + 'Lib\site-packages' + [Environment]::NewLine + 'import site' + [Environment]::NewLine); $gp=Join-Path $pyDir 'get-pip.py'; Write-Host '  -> Downloading get-pip.py...'; Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile $gp; Write-Host '  -> Installing pip...'; & (Join-Path $pyDir 'python.exe') $gp --no-warn-script-location; if ($LASTEXITCODE -ne 0) { throw ('get-pip.py failed with exit code ' + $LASTEXITCODE) }; Remove-Item $gp -Force"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to initialize embedded Python! Check the error details above.
        pause
        exit /b 1
    )
    if not exist "%PY%" (
        echo [ERROR] Embedded python.exe is still missing after setup!
        pause
        exit /b 1
    )
    echo [OK] Embedded Python 3.10.11 and pip initialized.
)

:: Ensure python310._pth includes project root (..) and site-packages
if exist "%PY_DIR%\python310._pth" (
    set "BABIL_PTH=%PY_DIR%\python310._pth"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $p=$env:BABIL_PTH; $c=Get-Content $p; if (($c -notcontains '..') -or ($c -notcontains 'import site')) { Set-Content -Path $p -Value ('python310.zip' + [Environment]::NewLine + '.' + [Environment]::NewLine + '..' + [Environment]::NewLine + 'Lib\site-packages' + [Environment]::NewLine + 'import site' + [Environment]::NewLine) }"
)

:: Fallback GitHub Auto-Update Check on fresh install (right after embedded Python setup)
if "%NO_UPDATE%"=="1" goto :skip_post_py_update
if "%UPDATE_CHECKED%"=="1" goto :skip_post_py_update
if not exist "%PY%" goto :skip_post_py_update
if not exist "%APP_DIR%\core\updater.py" goto :skip_post_py_update
set "UPDATE_CHECKED=1"
"%PY%" "%APP_DIR%\core\updater.py" %UPDATER_ARGS%
set "UPDATE_RC=%ERRORLEVEL%"
if "%UPDATE_RC%"=="42" (
    echo [UPDATER] Applying launcher update and restarting...
    start "" /min cmd /c call "%APP_DIR%\.cache\tmp\_apply_run_update.cmd"
    exit /b 0
)
:skip_post_py_update

:: =====================================================================
:: 2. Visual C++ Redistributable Verification
:: =====================================================================
if not exist "%SystemRoot%\System32\vcruntime140_1.dll" (
    echo [2/5] Microsoft Visual C++ Runtime ^(vcruntime140_1.dll^) not found. Downloading...
    echo   -^> URL: https://aka.ms/vs/17/release/vc_redist.x64.exe
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $vcurl='https://aka.ms/vs/17/release/vc_redist.x64.exe'; $vcfile=Join-Path $env:TEMP 'vc_redist.x64.exe'; Write-Host '  -> Downloading vc_redist.x64.exe...'; Invoke-WebRequest -Uri $vcurl -OutFile $vcfile; Write-Host '  -> Running VC++ Redistributable installer...'; $proc=Start-Process -FilePath $vcfile -ArgumentList '/install','/passive','/norestart' -Wait -PassThru; Remove-Item $vcfile -Force -ErrorAction SilentlyContinue; if ($proc.ExitCode -notin @(0, 3010)) { throw ('VC++ installer exited with code ' + $proc.ExitCode) }"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] VC++ Redistributable installation failed! Please install VC++ 2015-2022 x64 manually.
        pause
        exit /b 1
    )
    if not exist "%SystemRoot%\System32\vcruntime140_1.dll" (
        echo [ERROR] vcruntime140_1.dll is still missing after installation! A reboot or administrator rights may be required.
        pause
        exit /b 1
    )
    echo [OK] Visual C++ Redistributable verified.
)

:: =====================================================================
:: 2b. Portable .NET 10 Windows Desktop Runtime (for BabilUI & BoxTranslate Overlay)
:: =====================================================================
if "%HAS_DOTNET10%"=="0" (
    echo [2b/5] .NET 10 Windows Desktop Runtime not found. Installing portable x64 runtime...
    echo   -^> URL: https://dot.net/v1/dotnet-install.ps1
    set "BABIL_DOTNETDIR=%DOTNET_DIR%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $dir=$env:BABIL_DOTNETDIR; New-Item -Path $dir -ItemType Directory -Force | Out-Null; $inst=Join-Path $env:TEMP 'dotnet-install.ps1'; Write-Host '  -> Downloading dotnet-install.ps1...'; Invoke-WebRequest -Uri 'https://dot.net/v1/dotnet-install.ps1' -OutFile $inst; Write-Host '  -> Installing .NET 10 Desktop Runtime (x64)...'; & $inst -Runtime windowsdesktop -Channel 10.0 -Architecture x64 -InstallDir $dir -NoPath; Remove-Item $inst -Force -ErrorAction SilentlyContinue"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to install portable .NET 10 Windows Desktop Runtime!
        pause
        exit /b 1
    )
    dir /b /ad "%DOTNET_DIR%\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] .NET 10 Windows Desktop Runtime still missing after setup!
        pause
        exit /b 1
    )
    set "HAS_DOTNET10=1"
    set "DOTNET_ROOT=%DOTNET_DIR%"
    set "DOTNET_ROOT_X64=%DOTNET_DIR%"
    echo [OK] Portable .NET 10 Desktop Runtime installed at dotnet\.
)

:: =====================================================================
:: 3. Python Libraries, DirectML & Vulkan GPU Acceleration
:: =====================================================================
if not exist "%PY_DIR%\.deps_done" (
    echo [3/5] Installing Python dependencies from requirements.txt...
    "%PY%" -m pip uninstall -y PySide6 PySide6-Addons PySide6-Essentials shiboken6 >nul 2>&1
    "%PY%" -m pip install -r "%APP_DIR%\requirements.txt"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to install Python dependencies from requirements.txt!
        pause
        exit /b 1
    )

    echo [3b/5] Enforcing DirectML ONNX Runtime ^(removing conflicting CPU onnxruntime^)...
    "%PY%" -m pip uninstall -y onnxruntime >nul 2>&1
    "%PY%" -m pip install --force-reinstall --no-deps "onnxruntime-directml>=1.16.0"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to install onnxruntime-directml!
        pause
        exit /b 1
    )

    echo [3c/5] Installing Vulkan GPU acceleration module ^(llama-cpp-python^)...
    echo   -^> URL: https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.38-vulkan/llama_cpp_python-0.3.38-py3-none-win_amd64.whl
    "%PY%" -m pip install https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.38-vulkan/llama_cpp_python-0.3.38-py3-none-win_amd64.whl
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to download/install Vulkan llama-cpp-python wheel!
        pause
        exit /b 1
    )

    echo [3d/5] Verifying installed Python modules and DirectML provider...
    "%PY%" -c "import onnxruntime as ort; provs = ort.get_available_providers(); print('  -> ONNX Providers:', provs); assert 'DmlExecutionProvider' in provs, f'DmlExecutionProvider missing: {provs}'; import win32gui, rapidocr_onnxruntime, cv2, llama_cpp, dxcam, PIL, ctranslate2, sentencepiece; print('  -> Core modules verified OK')"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Python dependency or DirectML verification failed!
        pause
        exit /b 1
    )
    echo deps_ok > "%PY_DIR%\.deps_done"
    echo [OK] All Python libraries, DirectML, and Vulkan modules verified.
)

:: =====================================================================
:: 4. Portable Node.js & Puppeteer Setup (for Chrome JS Translation)
:: =====================================================================
if not exist "%NODE_EXE%" (
    echo [4/5] Downloading portable Node.js LTS ^(win-x64^)...
    set "BABIL_NODEDIR=%NODE_DIR%"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $nodeDir=$env:BABIL_NODEDIR; $fallback='https://nodejs.org/dist/v26.13.1/node-v26.13.1-win-x64.zip'; $url=$fallback; try { $idx=Invoke-RestMethod -Uri 'https://nodejs.org/dist/index.json' -TimeoutSec 15; $lts=$idx | Where-Object { $_.lts -ne $false -and $_.files -contains 'win-x64-zip' } | Select-Object -First 1; if ($lts) { $url=('https://nodejs.org/dist/' + $lts.version + '/node-' + $lts.version + '-win-x64.zip') } } catch { Write-Host ('  -> Node index lookup failed, using fallback LTS: ' + $_) }; Write-Host ('  -> URL: ' + $url); $tmpDir=Join-Path ([System.IO.Path]::GetDirectoryName($nodeDir)) '_node_tmp'; if (Test-Path $tmpDir) { Remove-Item $tmpDir -Recurse -Force }; New-Item -Path $tmpDir -ItemType Directory -Force | Out-Null; $zip=Join-Path $tmpDir 'node.zip'; Invoke-WebRequest -Uri $url -OutFile $zip; Write-Host '  -> Extracting Node.js...'; Expand-Archive -Path $zip -DestinationPath $tmpDir -Force; Remove-Item $zip -Force; $extracted=Get-ChildItem -Path $tmpDir -Directory | Select-Object -First 1; if (-not $extracted) { throw 'Node.js archive did not contain an extracted folder' }; if (Test-Path $nodeDir) { Remove-Item $nodeDir -Recurse -Force }; Move-Item -Path $extracted.FullName -Destination $nodeDir; Remove-Item $tmpDir -Recurse -Force"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to download or extract portable Node.js!
        pause
        exit /b 1
    )
    if not exist "%NODE_EXE%" (
        echo [ERROR] node.exe missing after extraction!
        pause
        exit /b 1
    )
    echo [OK] Portable Node.js installed at node\node.exe.
)

if not exist "%APP_DIR%\node_modules\puppeteer\package.json" (
    echo [4b/5] Installing Puppeteer JS package ^(PUPPETEER_SKIP_DOWNLOAD=1, no Chromium^)...
    set "PUPPETEER_SKIP_DOWNLOAD=1"
    set "PATH=%NODE_DIR%;%PATH%"
    call "%NPM_CMD%" install --no-save --no-audit --no-fund --prefix "%APP_DIR%" puppeteer
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Failed to install Puppeteer JS package via npm!
        pause
        exit /b 1
    )
    "%NODE_EXE%" -e "require('puppeteer'); console.log('  -> Puppeteer verified OK')"
    if %ERRORLEVEL% NEQ 0 (
        echo [ERROR] Puppeteer require verification failed!
        pause
        exit /b 1
    )
    echo [OK] Puppeteer verified in node_modules.
)

:: =====================================================================
:: 5. Verify AI Models, LunaHook, and Magpie Assets
:: =====================================================================
set "NEED_BOOTSTRAP=0"
if not exist "%APP_DIR%\.setup_done" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\models\aot.onnx" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\models\lama_dml_opt.onnx" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_tiny_det_infer.onnx" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_small_det_infer.onnx" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\models\PP-OCRv6_medium_det_infer.onnx" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\lunahook\LunaHook64.dll" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\Magpie.exe" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\ScaleForce.hlsl" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-8x16C-NVL.hlsl" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-4x8C-NVL-DN.hlsl" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy\CuNNy-8x8C-NVL-DN.hlsl" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\CuNNy2\CuNNy-8x32-NVL.hlsl" set "NEED_BOOTSTRAP=1"
if not exist "%APP_DIR%\tools\magpie\effects\FSRCNNX\FSRCNNX_LineArt.hlsl" set "NEED_BOOTSTRAP=1"

if "%NEED_BOOTSTRAP%"=="1" (
    if exist "%APP_DIR%\.setup_done" del /f /q "%APP_DIR%\.setup_done" >nul 2>&1
    echo [5/5] Verifying / downloading AI models, LunaHook, and Magpie shaders...
    "%PY%" "%APP_DIR%\core\bootstrap.py"
    if %ERRORLEVEL% NEQ 0 (
        echo.
        echo [ERROR] Preflight asset verification failed! Setup is incomplete.
        pause
        exit /b 1
    )
    echo Setup completed successfully. > "%APP_DIR%\.setup_done"
    echo [OK] All AI models and tools verified.
)

:: =====================================================================
:: 6. Launch Application
:: =====================================================================
if not exist "%APP_DIR%\tools\babil_ui\BabilUI.dll" (
    echo.
    echo [ERROR] Native UI binary ^(tools\babil_ui\BabilUI.dll^) is missing!
    echo         Run run.bat --force-update to restore application files.
    pause
    exit /b 1
)

dir /b /ad "%DOTNET_DIR%\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1
if not errorlevel 1 (
    set "DOTNET_ROOT=%DOTNET_DIR%"
    set "DOTNET_ROOT_X64=%DOTNET_DIR%"
) else (
    dir /b /ad "%ProgramFiles%\dotnet\shared\Microsoft.WindowsDesktop.App\10.*" >nul 2>&1
    if not errorlevel 1 (
        set "DOTNET_ROOT=%ProgramFiles%\dotnet"
        set "DOTNET_ROOT_X64=%ProgramFiles%\dotnet"
    )
)

if "%DEBUG_MODE%"=="1" (
    echo [DEBUG] Launching in console debug mode...
    "%PY%" main.py %LAUNCH_ARGS%
    echo.
    echo [DEBUG] Application exited with code %ERRORLEVEL%.
    pause
    exit /b %ERRORLEVEL%
)

if exist "%PYW%" (
    start "" "%PYW%" main.py %LAUNCH_ARGS%
    exit /b 0
)

"%PY%" main.py %LAUNCH_ARGS%
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Application closed unexpectedly ^(exit code %ERRORLEVEL%^). Check crash.log for details.
    echo.
    pause
)
