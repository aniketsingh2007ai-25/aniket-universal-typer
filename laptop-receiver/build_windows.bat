@echo off
setlocal enabledelayedexpansion

REM ========================================================================
REM Aniket Universal Typer — Windows Standalone Executable Build Script
REM Usage:
REM   build_windows.bat           (builds --onefile executable, default)
REM   build_windows.bat onefile   (builds --onefile executable)
REM   build_windows.bat onedir    (builds --onedir fallback folder)
REM ========================================================================

pushd "%~dp0"
if errorlevel 1 (
    echo [ERROR] Could not switch to script directory.
    exit /b 1
)

set "MODE=%~1"
if "%MODE%"=="" set "MODE=onefile"

if /I not "%MODE%"=="onefile" if /I not "%MODE%"=="onedir" (
    echo [ERROR] Invalid build mode: "%MODE%"
    echo Usage: build_windows.bat [onefile^|onedir]
    popd
    exit /b 1
)

echo ========================================================================
echo   Aniket Universal Typer - Windows Executable Build (%MODE%)
echo ========================================================================

REM 1. Check Python 3 installation
set "PY_CMD="
where py >nul 2>&1
if not errorlevel 1 (
    py -3 --version >nul 2>&1
    if not errorlevel 1 set "PY_CMD=py -3"
)

if not defined PY_CMD (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -c "import sys; raise SystemExit(0 if sys.version_info[0] == 3 else 1)" >nul 2>&1
        if not errorlevel 1 set "PY_CMD=python"
    )
)

if not defined PY_CMD (
    echo [ERROR] Python 3 is not installed or not in PATH.
    echo Please install Python 3.10+ from https://www.python.org/downloads/windows/
    echo and check "Add Python to PATH" during installation.
    popd
    exit /b 1
)

for /f "delims=" %%V in ('%PY_CMD% --version 2^>^&1') do echo [INFO] Using: %%V

REM 2. Check PyInstaller (install automatically if missing)
%PY_CMD% -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
    echo [INFO] PyInstaller not found. Installing PyInstaller...
    %PY_CMD% -m pip install --upgrade pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller. Check your internet connection or pip configuration.
        popd
        exit /b 1
    )
)

for /f "delims=" %%V in ('%PY_CMD% -m PyInstaller --version 2^>^&1') do echo [INFO] PyInstaller version: %%V

REM 3. Prepare predictable release and build directories
set "SPEC_FILE=AniketUniversalTyper.spec"
if not exist "%SPEC_FILE%" (
    echo [ERROR] Spec file "%SPEC_FILE%" not found in %CD%.
    popd
    exit /b 1
)

set "WORK_DIR=%CD%\build_pyinstaller\%MODE%"
set "DIST_DIR=%CD%\..\release\windows"

if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"
if errorlevel 1 (
    echo [ERROR] Failed to create output directory "%DIST_DIR%".
    popd
    exit /b 1
)

if /I "%MODE%"=="onefile" (
    if exist "%DIST_DIR%\AniketUniversalTyper.exe" del /f /q "%DIST_DIR%\AniketUniversalTyper.exe"
    set "EXPECTED_EXE=%DIST_DIR%\AniketUniversalTyper.exe"
) else (
    if exist "%DIST_DIR%\AniketUniversalTyper" rmdir /s /q "%DIST_DIR%\AniketUniversalTyper"
    set "EXPECTED_EXE=%DIST_DIR%\AniketUniversalTyper\AniketUniversalTyper.exe"
)

REM 4. Run PyInstaller using the shared spec file
set "AUT_BUILD_MODE=%MODE%"
echo [INFO] Running PyInstaller (%MODE% mode)...
%PY_CMD% -m PyInstaller --noconfirm --clean --workpath "%WORK_DIR%" --distpath "%DIST_DIR%" "%SPEC_FILE%"
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed (%MODE% mode).
    popd
    exit /b 1
)

REM 5. Verify output executable exists
if not exist "%EXPECTED_EXE%" (
    echo.
    echo [ERROR] Build finished but expected executable was not found:
    echo         %EXPECTED_EXE%
    popd
    exit /b 1
)

for %%I in ("%EXPECTED_EXE%") do set "FINAL_EXE=%%~fI"

echo.
echo ========================================================================
echo   BUILD SUCCESSFUL (%MODE% mode)
echo   Executable: %FINAL_EXE%
if /I "%MODE%"=="onedir" (
    echo   Note: Distribute the entire "AniketUniversalTyper" folder together.
)
echo ========================================================================
popd
exit /b 0
