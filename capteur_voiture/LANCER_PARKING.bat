@echo off
cd /d "%~dp0"
start "Serveur parking" cmd /k node serveur.js
timeout /t 2 >nul
start "" http://localhost:3000
exit
