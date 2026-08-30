@echo off
title JARVIS - Build Installer
cd /d "%~dp0frontend"

echo ============================================
echo   Building the JARVIS installer
echo ============================================
echo.
echo Tip: bump "version" in frontend\package.json before a release
echo so the new installer upgrades the old one cleanly.
echo.

echo [1/2] Building the web app...
call npm run build
if errorlevel 1 ( echo Build failed. & pause & exit /b 1 )

echo [2/2] Packaging the Windows installer (electron-builder)...
rem Output to C:\JarvisBuild — the in-project "release" folder gets locked by
rem OneDrive/Defender on this machine and fails with EPERM during packaging.
call npx electron-builder --win nsis -c.directories.output=C:/JarvisBuild
if errorlevel 1 ( echo Packaging failed. & pause & exit /b 1 )

echo.
echo ============================================
echo   Done. Installer is in:  C:\JarvisBuild\
echo ============================================
echo.
dir /b "C:\JarvisBuild\*.exe"
echo.
echo Run "JARVIS Setup ^<version^>.exe" to install or update.
pause
