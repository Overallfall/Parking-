@echo off
chcp 65001 >nul
title Serveur parking - barriere de sortie
cd /d "%~dp0"

echo ================================================
echo   Parking intelligent - serveur de la sortie
echo ================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python n'est pas installe ou pas dans le PATH.
    echo Installe Python depuis https://www.python.org/downloads/
    echo et coche bien "Add python.exe to PATH" pendant l'installation.
    echo.
    pause
    exit /b 1
)

python --version
echo.

if not exist ".installe" (
    echo Installation des bibliotheques - une seule fois, quelques minutes...
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo [ERREUR] L'installation a echoue. Verifie la connexion Internet.
        pause
        exit /b 1
    )
    echo ok> ".installe"
    echo.
)

echo Lancement du serveur... laisse cette fenetre ouverte
echo Tableau de bord : http://localhost:5000
echo.
python serveur_parking.py

echo.
echo Le serveur s'est arrete.
pause
