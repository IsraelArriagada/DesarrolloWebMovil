@echo off
REM Regresion por API sobre la version final + verificacion de secretos + depuracion de evidencia
set PYTHONUTF8=1
cd /d "%~dp0"
python scripts\smoke_test.py --resiliencia
docker compose --profile test run --rm tester > evidencia\identidades.txt 2>&1
type evidencia\identidades.txt
python scripts\verificar_secretos.py
python scripts\prueba_outbox.py
python scripts\depurar_evidencia.py
echo.
echo Listo. Ya puedes cerrar esta ventana.
pause
