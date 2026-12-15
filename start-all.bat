@echo off
cd /d "%~dp0"
echo ============================================
echo  Starting services in 3 separate windows
echo  Backend : 127.0.0.1:5000
echo  Admin   : http://localhost:5173
echo  Client  : http://localhost:5174
echo ============================================
start "Backend-5000" cmd /k ".venv\Scripts\python.exe apps\server\run.py"
start "Admin-5173"   cmd /k "npm run dev:admin"
start "Client-5174"  cmd /k "npm run dev:client"
echo.
echo Done. You can close this window.
echo Close the 3 new windows to stop the services.
pause
