@echo off
title SaveBot
cd /d "%~dp0"
where python >nul 2>nul || (echo Instala Python desde https://www.python.org/downloads/ y marca "Add to PATH". & pause & exit /b)
where ffmpeg >nul 2>nul || (echo Instalando ffmpeg... & winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements)
where deno >nul 2>nul || (echo Instalando Deno, que YouTube necesita... & winget install -e --id DenoLand.Deno --accept-source-agreements --accept-package-agreements)
python -m pip install -q -U -r requirements.txt
start "" http://localhost:5000
python server.py
pause
