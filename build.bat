@echo off
REM Build script for Reddit Wallpaper Changer - creates a standalone .exe
REM Run this from the project root: C:\Users\dwcha\Claude\reddit-wallpaper-changer

echo ============================================
echo Reddit Wallpaper Changer - Build
echo ============================================

REM Install PyInstaller if not already present
pip show pyinstaller >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    pip install pyinstaller
)

echo.
echo Building standalone executable...
echo.

python -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name "WallpaperChanger" ^
    --collect-all pystray ^
    --collect-all PIL ^
    --collect-all feedparser ^
    --collect-all bs4 ^
    --distpath dist ^
    --workpath build ^
    --specpath build ^
    src/main.py

if errorlevel 1 (
    echo.
    echo BUILD FAILED - see errors above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo Build complete!
echo Executable: dist\WallpaperChanger.exe
echo ============================================
echo.
echo You can copy dist\WallpaperChanger.exe anywhere and run it directly.
echo No Python installation required on the target machine.
echo.
pause
