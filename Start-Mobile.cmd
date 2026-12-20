@echo off
cd /d "%~dp0"
set "PY=goldenlink_working\venv\Scripts\python.exe"
if exist "%PY%" goto ready
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" py -3 -m venv .venv
if not exist "%PY%" goto failed
"%PY%" -m pip install -r backend\requirements.txt || goto failed
:ready
echo Training only. Use a trusted Wi-Fi network. Anyone with access can change demo data.
ipconfig | findstr "IPv4"
set /p "ADDRESS=Enter this computer's Wi-Fi IPv4 address from above: "
"%PY%" -c "import os,ipaddress,uvicorn; ip=ipaddress.IPv4Address(os.environ['ADDRESS']); assert ip.is_private; print('Phone: http://'+str(ip)+':8011/mobile   Dashboard: http://'+str(ip)+':8011/hospital'); uvicorn.run('app:app',host=str(ip),port=8011)"
if not errorlevel 1 exit /b
:failed
echo Check Python 3.14, the Wi-Fi address and whether port 8011 is already running.
pause
