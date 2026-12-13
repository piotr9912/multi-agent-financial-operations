@echo off
cd /d "%~dp0"
set "DATABASE_URL="
set "REDIS_URL="
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv
if not exist ".venv\Scripts\python.exe" goto fail
if not exist ".venv\ready" (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
  echo OK > ".venv\ready"
)
echo Po komunikacie Uvicorn running otworz http://127.0.0.1:8005
".venv\Scripts\python.exe" -m uvicorn ops.main:app --host 127.0.0.1 --port 8005
pause
exit /b
:fail
echo Sprawdz polecenie py -V i polaczenie z internetem.
pause
exit /b 1
