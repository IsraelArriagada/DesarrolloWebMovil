@echo off
REM Evaluacion 3 - pruebas de extremo a extremo con evidencia (el sistema debe estar levantado)
set PYTHONUTF8=1
cd /d "%~dp0"
python -m pip install --quiet playwright
python -m playwright install chromium
python scripts\e2e\run_all.py %*
echo.
echo Listo. Ya puedes cerrar esta ventana.
pause
