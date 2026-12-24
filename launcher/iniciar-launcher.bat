@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Karaoke da Galera - Launcher

rem --- pacote com Python embutido: nao precisa instalar nada ---
if exist "python\python.exe" (
  python\python.exe launcher.py
  exit /b
)

rem --- sem o embutido: usa o Python instalado no PC ---
where python >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado.
  echo Baixe o pacote completo do Karaoke da Galera, que ja vem com
  echo Python e ffmpeg embutidos, sem instalar nada.
  echo Ou instale o Python 3.10+ em https://www.python.org/downloads/
  echo marcando "Add python.exe to PATH". Python: roda o programa.
  pause
  exit /b 1
)

python launcher.py
