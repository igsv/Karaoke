@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Karaoke da Galera

rem --- pacote portable: Python embutido, sem instalar nada ---
if exist "python\python.exe" (
  set "PATH=%~dp0ffmpeg;%PATH%"
  python\python.exe app.py --abrir
  pause
  exit /b
)

rem --- sem o portable: usa o Python instalado no PC ---
where python >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado.
  echo Baixe o pacote portable (botao "Baixar versao local" no Karaoke da Galera),
  echo que ja vem com Python e ffmpeg embutidos, sem instalar nada.
  echo Ou instale o Python 3.10+ em https://www.python.org/downloads/
  echo marcando "Add python.exe to PATH". Python: roda o programa.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Primeira vez: preparando o ambiente, pode demorar um pouco...
  python -m venv .venv
  .venv\Scripts\python.exe -m pip install --upgrade pip
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo.
  echo AVISO: ffmpeg nao encontrado. ffmpeg: baixa e separa a musica.
  echo O pacote portable ja traz o ffmpeg embutido. Veja o README.
  echo.
)

.venv\Scripts\python.exe app.py --abrir
pause
