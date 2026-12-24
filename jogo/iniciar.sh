#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 nao encontrado. Instale o Python 3.10 ou mais novo: https://www.python.org/downloads/"
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "Primeira vez: preparando o ambiente, pode demorar um pouco..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo ""
  echo "AVISO: ffmpeg nao encontrado. Sem ele nao da para baixar e separar o audio. Veja o README."
  echo ""
fi

exec .venv/bin/python app.py --abrir
