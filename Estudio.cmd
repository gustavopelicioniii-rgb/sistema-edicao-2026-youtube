@echo off
rem Dois cliques: abre o painel do estúdio no navegador. Feche esta janela para desligar o painel.
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
title fv - estudio
".venv\Scripts\python.exe" fv.py painel %*
if errorlevel 1 pause
