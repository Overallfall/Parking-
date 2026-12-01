@echo off
rem Lance le serveur des abonnes (connecte a la base centrale de la Raspberry)
rem Le PC doit etre connecte au Wi-Fi "S22+ "
cd /d "%~dp0"
python -m pip install --quiet -r requirements.txt
python app.py
pause
