@echo off
REM Ensayo rapido de la suite (sin reiniciar la base). Sirve para detectar errores antes de las corridas oficiales.
set PYTHONUTF8=1
cd /d "%~dp0"
python -m pip install --quiet playwright
python -m playwright install chromium
python scripts\e2e\run_all.py --runs ENSAYO01:escritorio --sin-reset
echo.
echo Listo. Ya puedes cerrar esta ventana.
pause
