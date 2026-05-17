@echo off
setlocal

if /i "%~1"=="run" goto RUN

start "Baoke Agent" "%ComSpec%" /k ""%~f0" run"
exit /b

:RUN
chcp 65001 >nul
cd /d "%~dp0"
set "PORT=8768"
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if not errorlevel 1 set "PORT=8769"
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if not errorlevel 1 set "PORT=8770"
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul 2>nul
if not errorlevel 1 set "PORT=8771"
set "URL=http://127.0.0.1:%PORT%/"
set "PYTHON_CMD="

echo ========================================
echo BaoKe ZhiWen Windows Launcher
echo ========================================
echo.
echo Please keep this black window open.
echo If this window is closed, the local webpage will stop.
echo.
echo Web address:
echo %URL%
if not "%PORT%"=="8768" echo Port 8768 is occupied. The launcher switched to port %PORT%.
echo.

if not exist "app.py" goto MISSING_APP
if not exist "data\knowledge_index.json" goto MISSING_INDEX

py -3 --version >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=py -3"

if defined PYTHON_CMD goto FOUND_PYTHON

python --version >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=python"

if not defined PYTHON_CMD goto NO_PYTHON

:FOUND_PYTHON
echo Python detected: %PYTHON_CMD%
echo Starting BaoKe ZhiWen...
echo Browser will open in 2 seconds. If it does not open, copy this address:
echo %URL%
echo.
start "" cmd /c "timeout /t 2 >nul & start %URL%"
%PYTHON_CMD% app.py
echo.
echo The server has stopped.
echo If the browser says 127.0.0.1 refused to connect, please check the messages above.
echo Common causes: Python is not installed correctly, the local port is occupied, or this window was closed.
echo.
pause
exit /b

:NO_PYTHON
echo Python 3 was not detected.
echo.
echo Please open the Python installer folder and run:
echo Python-3.13.13-Windows-64bit.exe
echo.
echo Important: on the first installer page, tick:
echo Add python.exe to PATH
echo.
echo After installation, close this window and double-click 04_Windows电脑双击启动保科智问.bat again.
echo.
pause
exit /b

:MISSING_APP
echo app.py was not found.
echo Please make sure this file is inside the BaoKe ZhiWen project folder.
echo.
pause
exit /b

:MISSING_INDEX
echo data\knowledge_index.json was not found.
echo Please make sure the package was fully extracted before starting.
echo.
pause
exit /b
