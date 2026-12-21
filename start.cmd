@echo off
cd /d "%~dp0"
uv sync --frozen --python 3.12
if errorlevel 1 goto fail
start "Ziying" /b powershell.exe -NoProfile -Command "for ($i=0; $i -lt 25; $i++) { try { $r = Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:8080/api/settings' -TimeoutSec 1; if ($r.StatusCode -eq 200) { Start-Process 'http://127.0.0.1:8080'; exit } } catch { Start-Sleep -Milliseconds 400 } }"
".venv\Scripts\python.exe" app.py
if not errorlevel 1 exit /b 0
:fail
pause
exit /b 1
