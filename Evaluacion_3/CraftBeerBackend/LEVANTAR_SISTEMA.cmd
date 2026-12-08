@echo off
REM Evaluacion 3 - levanta todo el sistema (Docker Desktop debe estar abierto)
set PYTHONUTF8=1
cd /d "%~dp0"
python scripts\eval3.py up
echo.
echo Listo. Ya puedes cerrar esta ventana.
pause
