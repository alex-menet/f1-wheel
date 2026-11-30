@echo off
chcp 65001 >nul
rem --- demande les droits administrateur si besoin ---
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
echo Ouverture des ports F1 Wheel sur tous les types de reseaux (prive ET public)...
for /f "delims=" %%p in ('python -c "import sys;print(sys.executable)"') do set "PY=%%p"
if not defined PY (
  echo Python introuvable. Installe Python puis relance ce script.
  pause
  exit /b
)
rem Regles limitees au programme Python ET aux ports de F1 Wheel : le reste du PC reste protege
netsh advfirewall firewall delete rule name="F1 Wheel" >nul 2>&1
netsh advfirewall firewall delete rule name="F1 Wheel - bloque en public" >nul 2>&1
netsh advfirewall firewall add rule name="F1 Wheel" dir=in action=allow program="%PY%" protocol=TCP localport=8080,8443 profile=any >nul
netsh advfirewall firewall add rule name="F1 Wheel" dir=in action=allow program="%PY%" protocol=UDP localport=5353 profile=any >nul
rem Windows cree des regles "bloquer Python" sur les reseaux publics : elles passent avant tout, on les retire
powershell -NoProfile -Command "Get-NetFirewallRule -Direction Inbound -Action Block | Where-Object { ($_ | Get-NetFirewallApplicationFilter).Program -like '*python*' } | Remove-NetFirewallRule" >nul 2>&1
echo.
echo C'est fait. L'iPhone peut maintenant joindre le serveur meme sur un reseau "public".
echo Le code d'acces affiche par le serveur protege la manette des autres appareils du reseau.
echo Pour annuler : reseaux_publics_bloquer.bat
echo.
pause
