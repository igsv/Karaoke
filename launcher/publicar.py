#!/usr/bin/env python3
"""Ferramenta de publicação do Karaokê da Galera (uso nosso, não do jogador).

Gera uma release a partir da pasta do jogo: copia os arquivos e escreve o
manifesto (versão + caminho/tamanho/sha256 de cada arquivo) que o launcher
lê para baixar só o que mudou.

Fluxo de versões (combinado com o Igor):
  - Mini atualizações internas de teste (ex.: 1.2.1 … 1.2.19) são geradas
    com --interna: ficam guardadas, mas FORA do manifesto público — o
    launcher da galera não enxerga.
  - Depois de revisar e aprovar, publica-se a versão fechada (ex.: 1.3.0,
    ou 1.3.1 se foi correção de bug) sem --interna: aí sim o manifesto
    público passa a apontar para ela e o launcher oferece a atualização.

Exemplos:
    # release pública a partir da versão local atual
    python publicar.py --origem ../karaoke-local --destino ../karaoke-releases

    # mini versão interna de teste (não vai para a galera)
    python publicar.py --origem ../karaoke-local --destino ../karaoke-releases \
        --versao 1.3.1 --interna --notas "teste do vote skip"

    # preparar assets achatados para subir numa release do GitHub
    python publicar.py --origem ../karaoke-local --destino ../karaoke-releases --github

Patch notes (quadrinho de avisos do launcher): cada item vai para uma das
três seções — novidades, alteradas, removidas — e viaja no manifesto:
    python publicar.py --novidade "Contas com favoritas" \
        --alterada "Launcher mais bonito" --removida "Placar da noite"
    # ou de um JSON: {"novidades": [...], "alteradas": [...], "removidas": [...]}
    python publicar.py --patch-notes notas.json

Por padrão os binários embutidos (python/, ffmpeg/) NÃO entram na release —
eles já vão no pacote inicial e raramente mudam; use --com-binarios quando
precisarem atualizar. data/ (fila, histórico, usuários) nunca entra.

© 2026 Igor Gabriel de Souza Vieira
"""
import argparse
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from launcher import sha256_arquivo

IGNORAR = {"data", ".venv", "__pycache__", ".launcher", ".git"}
BINARIOS = {"python", "ffmpeg"}
# GitHub sanitiza nome de asset (espaço/acento viram ponto) e o launcher
# antigo monta a URL sem quoting: o nome de transporte do .exe é ASCII,
# mas o caminho instalado é o nome certo, com acento e espaços.
ASSET_TRANSPORTE = {"Karaokê da Galera.exe": "Karaoke-da-Galera.exe"}


def versao_do_app(origem: Path) -> str:
    texto = (origem / "app.py").read_text(encoding="utf-8")
    m = re.search(r'VERSAO\s*=\s*"([^"]+)"', texto)
    if not m:
        raise SystemExit("não achei VERSAO no app.py; informe --versao")
    return m.group(1)


def coletar(origem: Path, com_binarios: bool):
    arquivos = []
    for caminho in sorted(origem.rglob("*")):
        if not caminho.is_file():
            continue
        rel = caminho.relative_to(origem)
        if any(parte in IGNORAR for parte in rel.parts):
            continue
        if not com_binarios and rel.parts[0] in BINARIOS:
            continue
        arquivos.append(rel)
    return arquivos


def patch_notes_limpo(patch_notes) -> dict:
    """Normaliza as notas do patch nas três seções do quadrinho de avisos."""
    patch_notes = patch_notes or {}
    return {secao: [str(i).strip() for i in patch_notes.get(secao) or []
                    if str(i).strip()]
            for secao in ("novidades", "alteradas", "removidas")}


def publicar(origem: Path, destino: Path, versao: str, notas: str,
             interna: bool, com_binarios: bool, github: bool,
             patch_notes: dict = None):
    rels = coletar(origem, com_binarios)
    # vendor_app/ (janela do app, ~90 arquivos) vai como UM zip asset:
    # subir 90 arquivos achatados numa release do GitHub é inviável.
    # O jogo/launcher extrai vendor_app.zip na atualização/instalação.
    tem_vendor = (origem / "vendor_app").is_dir()
    if tem_vendor:
        rels = [r for r in rels if r.parts[0] != "vendor_app"
                and r.as_posix() != "vendor_app.zip"]
    if not rels:
        raise SystemExit("nenhum arquivo para publicar — confira --origem")

    pasta_release = destino / "internas" / versao if interna else destino
    pasta_arquivos = pasta_release / "arquivos"
    if pasta_arquivos.exists():
        shutil.rmtree(pasta_arquivos)

    itens = []
    for rel in rels:
        destino_arquivo = pasta_arquivos / rel
        destino_arquivo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origem / rel, destino_arquivo)
        itens.append({
            "caminho": rel.as_posix(),
            "tamanho": destino_arquivo.stat().st_size,
            "sha256": sha256_arquivo(destino_arquivo),
            "asset": ASSET_TRANSPORTE.get(rel.as_posix(), rel.as_posix().replace("/", "__")),
        })

    if tem_vendor:
        destino_zip = pasta_arquivos / "vendor_app.zip"
        destino_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(destino_zip, "w", zipfile.ZIP_DEFLATED) as z:
            for caminho in sorted((origem / "vendor_app").rglob("*")):
                if caminho.is_file() and "__pycache__" not in caminho.parts \
                        and caminho.name != ".extraido.json":
                    info = zipfile.ZipInfo(
                        caminho.relative_to(origem / "vendor_app").as_posix(),
                        date_time=(2026, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    z.writestr(info, caminho.read_bytes())
        itens.append({
            "caminho": "vendor_app.zip",
            "tamanho": destino_zip.stat().st_size,
            "sha256": sha256_arquivo(destino_zip),
            "asset": "vendor_app.zip",
            "extrair_para": "vendor_app",
        })
        itens.sort(key=lambda i: i["caminho"])

    manifesto = {
        "nome": "Karaokê da Galera",
        "versao": versao,
        "publicado_em": datetime.now(timezone.utc).isoformat(),
        "notas": notas,
        "patch_notes": patch_notes_limpo(patch_notes),
        "arquivos": itens,
    }
    pasta_release.mkdir(parents=True, exist_ok=True)
    (pasta_release / f"manifest-{versao}.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")
    if not interna:
        # Só a versão aprovada vira o manifesto público que o launcher lê.
        (destino / "manifest.json").write_text(
            json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")

    if github:
        assets = destino / "github-assets" / versao
        shutil.rmtree(assets, ignore_errors=True)
        assets.mkdir(parents=True)
        for item in itens:
            shutil.copyfile(pasta_arquivos / item["caminho"], assets / item["asset"])
        shutil.copyfile(pasta_release / f"manifest-{versao}.json",
                        assets / "manifest.json")
        print(f"Assets do GitHub em {assets} — suba todos numa release "
              f"v{versao} do repositório.")

    tipo = "interna (launcher não enxerga)" if interna else "PÚBLICA"
    print(f"Release {versao} {tipo}: {len(itens)} arquivo(s) em {pasta_release}")
    return manifesto


def main():
    ap = argparse.ArgumentParser(description="Publicar release do Karaokê da Galera")
    ap.add_argument("--origem", default="../karaoke-local")
    ap.add_argument("--destino", default="../karaoke-releases")
    ap.add_argument("--versao", default=None,
                    help="padrão: VERSAO do app.py da origem")
    ap.add_argument("--notas", default="")
    ap.add_argument("--interna", action="store_true",
                    help="mini versão de teste: fora do manifesto público")
    ap.add_argument("--com-binarios", action="store_true",
                    help="inclui python/ e ffmpeg/ embutidos na release")
    ap.add_argument("--github", action="store_true",
                    help="gera assets achatados para release do GitHub")
    ap.add_argument("--novidade", action="append", default=[],
                    help="item de patch note: novidade/atualização (repetível)")
    ap.add_argument("--alterada", action="append", default=[],
                    help="item de patch note: coisa alterada (repetível)")
    ap.add_argument("--removida", action="append", default=[],
                    help="item de patch note: coisa removida (repetível)")
    ap.add_argument("--patch-notes", default=None,
                    help='JSON com {"novidades": [], "alteradas": [], "removidas": []}')
    args = ap.parse_args()

    origem, destino = Path(args.origem), Path(args.destino)
    versao = args.versao or versao_do_app(origem)
    patch_notes = {"novidades": args.novidade, "alteradas": args.alterada,
                   "removidas": args.removida}
    if args.patch_notes:
        do_arquivo = json.loads(Path(args.patch_notes).read_text(encoding="utf-8"))
        for secao in patch_notes:
            patch_notes[secao] = list(do_arquivo.get(secao) or []) + patch_notes[secao]
    publicar(origem, destino, versao, args.notas, args.interna,
             args.com_binarios, args.github, patch_notes=patch_notes)


if __name__ == "__main__":
    main()
