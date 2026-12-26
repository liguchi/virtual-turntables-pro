@echo off
chcp 65001 > nul
title Virtual Turntables Pro - Carrot Innovations Style
cd /d "%~dp0"
echo Iniciando Virtual Turntables Pro...
python "%~dp0vtt_main.py"
if errorlevel 1 (
    echo.
    echo Ocurrio un error al ejecutar la aplicacion.
    pause
)
