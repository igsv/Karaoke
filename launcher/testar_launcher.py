#!/usr/bin/env python3
"""Teste de ponta a ponta do launcher (roda em qualquer sistema).

Simula: publicar 1.3.0 → instalar do zero → dados da galera em data/ →
publicar 1.3.1 mexendo em 1 arquivo → launcher detecta, baixa SÓ o que
mudou, preserva data/ → release corrompida não quebra a instalação →
rollback volta para 1.3.0. Sai com código != 0 se algo falhar.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launcher import Launcher          # noqa: E402
import publicar                        # noqa: E402

ORIGEM_REAL = Path(__file__).resolve().parent.parent / "karaoke-local"


def ok(msg):
    print(f"  OK  {msg}")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="teste-launcher-"))
    fonte_jogo = tmp / "jogo-fonte"        # cópia editável do karaokê
    releases = tmp / "karaoke-releases"    # fonte de atualizações
    instalacao = tmp / "instalacao"        # PC do jogador
    shutil.copytree(ORIGEM_REAL, fonte_jogo,
                    ignore=shutil.ignore_patterns(
                        "python", "ffmpeg", "data", ".venv", "__pycache__"))
    instalacao.mkdir()
    (instalacao / "config.json").write_text(json.dumps(
        {"fonte": {"tipo": "local", "pasta": str(releases)}}), encoding="utf-8")
    launcher = Launcher(instalacao, log=lambda *a: None)

    print("1) Publicar 1.3.0 e instalar do zero")
    publicar.publicar(fonte_jogo, releases, "1.3.0", "teste", False, False, False)
    manifesto, tem = launcher.verificar()
    assert tem and manifesto["versao"] == "1.3.0"
    launcher.atualizar(manifesto)
    assert launcher.versao_instalada() == "1.3.0"
    assert (instalacao / "jogo" / "app.py").exists()
    ok("instalou 1.3.0 a partir da release")

    print("2) Dados da galera em data/ (não podem ser tocados)")
    dados = instalacao / "jogo" / "data"
    dados.mkdir()
    (dados / "historico.json").write_text('{"noite": "inesquecível"}',
                                          encoding="utf-8")

    print("3) Mini versão interna não aparece para o launcher")
    publicar.publicar(fonte_jogo, releases, "1.3.1", "teste interno",
                      True, False, False)
    manifesto, tem = launcher.verificar()
    assert not tem and manifesto["versao"] == "1.3.0"
    ok("1.3.1 interna ficou fora do manifesto público")

    print("4) Publicar 1.3.1 mexendo em 1 arquivo: baixa só o que mudou")
    alvo = fonte_jogo / "static" / "index.html"
    alvo.write_text(alvo.read_text(encoding="utf-8") + "\n<!-- v1.3.1 -->\n",
                    encoding="utf-8")
    publicar.publicar(fonte_jogo, releases, "1.3.1", "teste", False, False, False)
    manifesto, tem = launcher.verificar()
    assert tem and manifesto["versao"] == "1.3.1"
    alterados = launcher.arquivos_alterados(manifesto)
    assert [a["caminho"] for a in alterados] == ["static/index.html"], alterados
    ok(f"só {len(alterados)} de {len(manifesto['arquivos'])} arquivos p/ baixar")
    baixados = []
    launcher.atualizar(manifesto,
                       progresso=lambda f, t, n: baixados.append(n))
    assert baixados == ["static/index.html"]
    assert launcher.versao_instalada() == "1.3.1"
    assert "v1.3.1" in (instalacao / "jogo" / "static" / "index.html") \
        .read_text(encoding="utf-8")
    assert (dados / "historico.json").read_text(encoding="utf-8") \
        == '{"noite": "inesquecível"}'
    ok("atualizou p/ 1.3.1 baixando 1 arquivo e preservou data/")

    print("5) Release corrompida não quebra a instalação")
    alvo.write_text(alvo.read_text(encoding="utf-8") + "<!-- v1.3.2 -->\n",
                    encoding="utf-8")
    publicar.publicar(fonte_jogo, releases, "1.3.2", "teste", False, False, False)
    corrompido = releases / "arquivos" / "static" / "index.html"
    corrompido.write_bytes(corrompido.read_bytes() + b"lixo")
    manifesto, tem = launcher.verificar()
    try:
        launcher.atualizar(manifesto)
        raise AssertionError("atualização corrompida deveria ter falhado")
    except RuntimeError as e:
        assert "hash não confere" in str(e)
    assert launcher.versao_instalada() == "1.3.1"
    assert "v1.3.2" not in (instalacao / "jogo" / "static" / "index.html") \
        .read_text(encoding="utf-8")
    ok("hash barrou a atualização e a 1.3.1 seguiu intacta")

    print("6) Rollback volta para a versão anterior")
    assert launcher.rollback() == "1.3.0"
    assert "v1.3.1" not in (instalacao / "jogo" / "static" / "index.html") \
        .read_text(encoding="utf-8")
    assert (dados / "historico.json").exists()
    ok("rollback p/ 1.3.0 com data/ preservada")

    shutil.rmtree(tmp)
    print("\nTODOS OS TESTES PASSARAM ✔")


if __name__ == "__main__":
    main()
