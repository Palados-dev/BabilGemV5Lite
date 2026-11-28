@echo off
setlocal enabledelayedexpansion

echo ========================================================
echo   BabilBoxOverlay - Offline Build, Test and Publish
echo ========================================================
echo.

:: Override any user-level .NET 8-only DOTNET_ROOT so .NET 10 SDK & testhost resolve cleanly.
set "DOTNET_ROOT=C:\Program Files\dotnet"
set "PATH=C:\Program Files\dotnet;%PATH%"

where dotnet >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] dotnet CLI not found in C:\Program Files\dotnet or PATH.
    exit /b 1
)

echo [INFO] Using .NET SDK:
dotnet --version
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to query dotnet version.
    exit /b %ERRORLEVEL%
)

set "NUGET_CACHE=%USERPROFILE%\.nuget\packages"
set "PUBLISH_DIR=%~dp0..\BabilGemV5Lite\tools\box_overlay"

echo.
echo [1/4] Restoring packages from offline NuGet cache...
dotnet restore "%~dp0BabilBoxOverlay.sln" --source "%NUGET_CACHE%"
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Restore failed with exit code %ERRORLEVEL%.
    exit /b %ERRORLEVEL%
)

echo.
echo [2/4] Building solution in Release mode...
dotnet build "%~dp0BabilBoxOverlay.sln" -c Release --no-restore
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Build failed with exit code %ERRORLEVEL%.
    exit /b %ERRORLEVEL%
)

echo.
echo [3/4] Running xUnit test suite...
dotnet test "%~dp0tests\BabilBoxOverlay.Tests\BabilBoxOverlay.Tests.csproj" -c Release --no-build
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Tests failed with exit code %ERRORLEVEL%.
    exit /b %ERRORLEVEL%
)

echo.
echo [4/4] Publishing framework-dependent DLL (no .exe apphost)...
if exist "%PUBLISH_DIR%" rmdir /s /q "%PUBLISH_DIR%"
dotnet publish "%~dp0src\BabilBoxOverlay\BabilBoxOverlay.csproj" -c Release -r win-x64 --self-contained false -p:UseAppHost=false -p:DebugType=None -p:DebugSymbols=false --source "%NUGET_CACHE%" -o "%PUBLISH_DIR%"
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Publish failed with exit code %ERRORLEVEL%.
    exit /b %ERRORLEVEL%
)

echo.
echo ========================================================
echo   Build, Test, and Publish Succeeded!
echo   Output: %PUBLISH_DIR%\BabilBoxOverlay.dll
echo ========================================================
exit /b 0
