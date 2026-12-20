@echo off
cd /d "%~dp0"
set "PY=goldenlink_working\venv\Scripts\python.exe"
if exist "%PY%" goto ready
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" py -3 -m venv .venv
if not exist "%PY%" goto failed
"%PY%" -m pip install -r backend\requirements.txt || goto failed
:ready
"%PY%" -c "import urllib.request; assert b'GoldenLINK' in urllib.request.urlopen('http://127.0.0.1:8001/',timeout=2).read()" 2>nul
if not errorlevel 1 goto show
"%PY%" -c "import threading,webbrowser,uvicorn; threading.Timer(2,lambda: [webbrowser.open_new_tab('http://127.0.0.1:8001/'+page) for page in ('hospital','')]).start(); uvicorn.run('app:app',host='127.0.0.1',port=8001)"
if errorlevel 1 goto failed
exit /b
:show
start "" http://127.0.0.1:8001/hospital
start "" http://127.0.0.1:8001/
exit /b
:failed
echo Install Python 3.14 with the Windows py launcher and check the errors above.
pause
