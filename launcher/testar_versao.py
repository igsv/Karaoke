#!/usr/bin/env python3
"""Fonte única de versão: VERSAO em karaoke-local/app.py.
Falha se header/footer do jogo, exe (.rc), changelog ou manifest
divergirem dela."""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
app = (RAIZ / "karaoke-local/app.py").read_text(encoding="utf-8")
versao = re.search(r'VERSAO\s*=\s*"([^"]+)"', app).group(1)
erros = []

html = (RAIZ / "karaoke-local/static/index.html").read_text(encoding="utf-8")
# nenhuma versão hardcoded visível no jogo (header/footer vêm de /api/info)
for m in re.finditer(r">v\d+\.\d+(\.\d+){0,2}<|Karaokê da Galera v\d", html):
    erros.append(f"index.html versão hardcoded: {m.group(0)}")
if 'id="versao-jogo"' not in html or "d.versao" not in html:
    erros.append("index.html não lê versão de /api/info")

rc = (RAIZ / "karaoke-launcher/exe/karaoke.rc").read_text(encoding="utf-8")
tupla = ",".join((versao.split(".") + ["0"] * 4)[:4])
if f"FILEVERSION {tupla}" not in rc or f'"{versao}"' not in rc:
    erros.append(f"karaoke.rc diverge de {versao}")

changelog = (RAIZ / "karaoke-local/CHANGELOG.md").read_text(encoding="utf-8")
if f"## {versao} " not in changelog:
    erros.append(f"CHANGELOG sem entrada {versao}")

manifest = RAIZ / f"karaoke-releases/github-assets/{versao}/manifest.json"
if manifest.exists():
    dados = json.loads(manifest.read_text(encoding="utf-8"))
    if dados.get("versao") != versao:
        erros.append(f"manifest {dados.get('versao')} != {versao}")

if erros:
    print("DIVERGÊNCIA DE VERSÃO:"); [print(" -", e) for e in erros]
    sys.exit(1)
print(f"versão única ok: {versao}")
