@echo off
REM Ensayo rapido: recompila lo que cambio, levanta y corre la suite SIN reiniciar la base.
set PYTHONUTF8=1
set ENSAYO=ENSAYO%RANDOM%
if not "%1"=="" set ENSAYO=%1
cd /d "%~dp0"
python scripts\eval3.py up
python -m pip install --quiet playwright
python -m playwright install chromium
python scripts\e2e\run_all.py --runs %ENSAYO%:escritorio --sin-reset
echo.
echo Listo. Ya puedes cerrar esta ventana.
pause
