@echo off
REM Paso 1 (antes de grabar): base limpia, sistema arriba y cuenta demo. Docker Desktop debe estar abierto.
set PYTHONUTF8=1
cd /d "%~dp0"
python scripts\demo_piloto.py preparar
echo.
pause
