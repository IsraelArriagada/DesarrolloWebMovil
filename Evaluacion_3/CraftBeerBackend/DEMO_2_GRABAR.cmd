@echo off
REM Paso 2: piloto automatico de la demo. Presiona Enter en esta ventana para avanzar cada paso.
set PYTHONUTF8=1
cd /d "%~dp0"
mode con: cols=110 lines=60
python scripts\demo_piloto.py grabar
pause
