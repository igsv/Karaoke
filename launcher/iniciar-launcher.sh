#!/usr/bin/env bash
# Launcher do Karaokê da Galera (Linux/Mac)
cd "$(dirname "$0")"
if [ -x "python/python3" ]; then
  exec python/python3 launcher.py
fi
exec python3 launcher.py
