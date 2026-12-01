@echo off
rem Lance le serveur des abonnes (connecte a la base centrale de la Raspberry)
rem Le PC doit etre connecte au Wi-Fi du projet (2,4 GHz)
cd /d "%~dp0"
python -m pip install --quiet -r requirements.txt
python app.py
pause
