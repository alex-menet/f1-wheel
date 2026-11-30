@echo off
chcp 65001 >nul
net session >nul 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
for /f "delims=" %%p in ('python -c "import sys;print(sys.executable)"') do set "PY=%%p"
netsh advfirewall firewall delete rule name="F1 Wheel" >nul 2>&1
netsh advfirewall firewall delete rule name="F1 Wheel - bloque en public" >nul 2>&1
netsh advfirewall firewall add rule name="F1 Wheel" dir=in action=allow program="%PY%" protocol=TCP localport=8080,8443 profile=private >nul
netsh advfirewall firewall add rule name="F1 Wheel" dir=in action=allow program="%PY%" protocol=UDP localport=5353 profile=private >nul
netsh advfirewall firewall add rule name="F1 Wheel - bloque en public" dir=in action=block program="%PY%" profile=public >nul
echo.
echo C'est fait. F1 Wheel ne fonctionne plus que sur les reseaux prives.
echo.
pause
