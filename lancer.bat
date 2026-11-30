@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Verification des dependances...
python -m pip install --quiet -r requirements.txt
if errorlevel 1 (
  echo.
  echo Python est introuvable ou l'installation a echoue.
  echo Installe Python depuis python.org en cochant "Add python.exe to PATH".
  pause
  exit /b
)
python serveur.py
pause
