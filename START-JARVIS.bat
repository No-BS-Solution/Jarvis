@echo off
title JARVIS Launcher
cd /d "%~dp0"

echo ============================================
echo   Starting JARVIS
echo ============================================
echo.

echo [1/3] Stopping any old JARVIS processes...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and $_.CommandLine -like '*main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; foreach ($p in 8000,5173) { Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }"

echo [2/3] Starting backend (http://localhost:8000)...
start "JARVIS Backend" cmd /k "cd /d %~dp0backend && python main.py"

echo       Waiting for backend to boot...
timeout /t 5 /nobreak >nul

echo [3/3] Starting the JARVIS desktop app...
echo.
echo   (This window runs the app. Close it or press Ctrl+C to stop.)
echo   The backend keeps running in its own window - close that too when done.
echo.
cd /d "%~dp0frontend"
call npm run electron:dev

echo.
echo JARVIS desktop app has closed.
pause
