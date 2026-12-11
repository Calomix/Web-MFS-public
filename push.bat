@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ===========================================
echo  Push automatico a GitHub / Render
echo ===========================================
echo.

echo Agregando cambios...
git add -A
if errorlevel 1 (
    echo Error al hacer git add.
    pause
    exit /b 1
)

echo.
set /p MENSAJE="Mensaje del commit (dejá vacío para usar 'update'): "
if "%MENSAJE%"=="" set MENSAJE=update

echo.
echo Creando commit...
git commit -m "%MENSAJE%"
if errorlevel 1 (
    echo No se pudo crear el commit. Puede que no haya cambios para commitear.
    pause
    exit /b 1
)

echo.
echo Haciendo push a origin main...
git push origin main
if errorlevel 1 (
    echo Error al hacer push.
    pause
    exit /b 1
)

echo.
echo ===========================================
echo  Push completado correctamente
echo ===========================================
pause
