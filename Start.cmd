@echo off
cd /d "%~dp0"
if not "%1"=="test" start "" powershell.exe -WindowStyle Hidden -NoProfile -Command "Start-Sleep -Seconds 4; Start-Process http://127.0.0.1:8517"
powershell.exe -NoProfile -Command "try { if ((Invoke-RestMethod http://127.0.0.1:8517/_stcore/health -TimeoutSec 2) -eq 'ok') {exit 0} } catch {} exit 1"
if not errorlevel 1 exit /b 0
".venv\Scripts\python.exe" -m streamlit run app.py --server.headless true --server.address 127.0.0.1 --server.port 8517 --browser.gatherUsageStats false
if errorlevel 1 pause
