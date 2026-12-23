@echo off
rem Starts the MCDU bridge in its own minimised window, for MSFS Addon Linker or a double click.
rem Does nothing if a bridge is already running: two of them would fight over the Pico.
rem Close the bridge with Ctrl+C in its window: that also turns the key backlight off.
setlocal
cd /d "%~dp0"
powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe' and CommandLine like '%%mcdu_bridge.py%%'\") { exit 1 }"
if errorlevel 1 exit /b 0
start "MCDU bridge" /min "%~dp0.venv\Scripts\python.exe" "%~dp0mcdu_bridge.py" %*
