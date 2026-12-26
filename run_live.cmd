@echo off
rem Paper trading with live news and Yahoo prices, on this laptop only. Closing this window stops it.
cd /d "%~dp0"
for /f "usebackq eol=# tokens=1,* delims==" %%a in (".env") do set "%%a=%%b"
rem Close an older copy first, so that each day starts with a fresh ledger.
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*lab.server:app*--port 8765*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"
set LIVE_PRICES=yahoo
python -m uvicorn lab.server:app --host 127.0.0.1 --port 8765 --log-level warning
