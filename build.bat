@echo off
setlocal
REM Wallpaper Changer - one-step rebuild:
REM   1. lint + tests (stops here if anything fails)
REM   2. quits the running app (tray + any open Settings window)
REM   3. builds dist\WallpaperChanger.exe
REM   4. launches the fresh build
REM
REM Usage (from the project root):
REM   build.bat              full run
REM   build.bat nolaunch     build but don't start the app
REM   build.bat skipchecks   skip lint/tests (emergencies only)

cd /d "%~dp0"
set "LAUNCH=1"
set "CHECKS=1"
for %%A in (%*) do (
    if /i "%%A"=="nolaunch" set "LAUNCH=0"
    if /i "%%A"=="skipchecks" set "CHECKS=0"
)

echo ============================================
echo Wallpaper Changer - Build
echo ============================================

REM Use "python -m" everywhere: the Scripts folder isn't on PATH,
REM and this guarantees pip/ruff/pytest belong to the same Python.
if "%CHECKS%"=="1" (
    python -m ruff --version >nul 2>&1 || (
        echo Installing dev tools ^(ruff, pytest^)...
        python -m pip install -q -r requirements-dev.txt || goto :fail
    )
    echo.
    echo [1/4] Lint ^(ruff^)...
    python -m ruff check . || goto :fail
    echo.
    echo [2/4] Tests ^(pytest^)...
    python -m pytest || goto :fail
) else (
    echo [1-2/4] Skipping lint and tests.
)

echo.
echo [3/4] Stopping the running app...
taskkill /im WallpaperChanger.exe /f >nul 2>&1 && (
    REM give Windows a moment to release the .exe file
    ping -n 3 127.0.0.1 >nul
) || echo     ^(it wasn't running^)

python -m PyInstaller --version >nul 2>&1 || (
    echo Installing PyInstaller...
    python -m pip install -q -r requirements-build.txt || goto :fail
)

echo.
echo [4/4] Building dist\WallpaperChanger.exe...
python -m PyInstaller --noconfirm --log-level WARN ^
    --onefile ^
    --windowed ^
    --name "WallpaperChanger" ^
    --collect-all pystray ^
    --collect-all PIL ^
    --distpath dist ^
    --workpath build ^
    --specpath build ^
    src/main.py || goto :fail

echo.
echo ============================================
echo Build complete: dist\WallpaperChanger.exe
echo ============================================

if "%LAUNCH%"=="1" (
    echo Launching...
    start "" "%~dp0dist\WallpaperChanger.exe"
)
exit /b 0

:fail
echo.
echo BUILD STOPPED - see the errors above. The previous build was left in place.
pause
exit /b 1
