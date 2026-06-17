@echo off
REM Lanzador del dictado por voz. Funciona desde cualquier carpeta donde clones el repo.
cd /d "%~dp0"
echo Iniciando dictado por voz...
echo (No cierres esta ventana mientras uses el dictado)
echo.
"venv\Scripts\python.exe" "app.py"
echo.
echo La app se cerro. Presiona una tecla para salir.
pause >nul
