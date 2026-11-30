@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -m pip install --quiet -r requirements.txt
set "DOSSIER=%~dp0"
set "CIBLE=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\F1 Wheel.bat"
(
  echo @echo off
  echo cd /d "%DOSSIER%"
  echo start "F1 Wheel" /min python serveur.py
) > "%CIBLE%"
echo.
echo Demarrage automatique ACTIVE.
echo Le serveur F1 Wheel se lancera tout seul (fenetre reduite) a chaque ouverture de session Windows.
echo Pour l'arreter : ferme la fenetre "F1 Wheel" dans la barre des taches.
echo Pour annuler : double-clique sur demarrage_auto_desactiver.bat
echo.
pause
