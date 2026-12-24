#!/usr/bin/env python3
"""Teste de estatísticas/recordes de usuário (roda em qualquer sistema).

Sobe o servidor do karaokê numa cópia temporária, com histórico antigo
semeado, e exercita: reconstrução honesta do histórico → host cria
sessões → contas/participantes diferentes entram (sem contar repetido)
→ recorde de simultâneos → pedidos e músicas cantadas (TUDO só vale
cantada até o final: cantadas, tocadas nas salas e maior sessão só
contam no fim natural — pular por voto ou skip forçado NÃO conta em
nenhum dos três, e recarregar/terminar de novo não duplica) →
reiniciar e continuar.
Sai com código != 0 se algo falhar.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ORIGEM_REAL = Path(__file__).resolve().parent.parent / "karaoke-local"
PORTA = 18766
BASE = f"http://localhost:{PORTA}"
DIA = 24 * 3600


def ok(msg):
    print(f"  OK  {msg}")


def chamar(rota, corpo=None):
    if corpo is None:
        req = urllib.request.Request(BASE + rota)
    else:
        req = urllib.request.Request(
            BASE + rota, data=json.dumps(corpo).encode("utf-8"),
            headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def recordes(token):
    codigo, d = chamar(f"/api/conta/recordes?conta_token={token}")
    assert codigo == 200, d
    return d["recordes"]


def subir_servidor(pasta_jogo):
    env = dict(os.environ)
    env["KARAOKE_PASTA_MUSICAS"] = str(
        pasta_jogo.parent / "Documentos" / "Músicas Karaokê")
    env["KARAOKE_NAO_ABRIR_EXPLORADOR"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(pasta_jogo / "app.py"), "--porta", str(PORTA)],
        cwd=pasta_jogo, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            codigo, _ = chamar("/api/info")
            if codigo == 200:
                return proc
        except Exception:
            pass
        time.sleep(0.25)
    proc.kill()
    raise RuntimeError("servidor não subiu")


def main():
    tmp = Path(tempfile.mkdtemp(prefix="teste-recordes-"))
    jogo = tmp / "jogo"
    shutil.copytree(ORIGEM_REAL, jogo,
                    ignore=shutil.ignore_patterns(
                        "python", "ffmpeg", "data", ".venv", "__pycache__"))
    # histórico antigo (antes dos recordes existirem): Igor pediu 2x a
    # mesma música em dias diferentes e cantou 1; outra pessoa pediu 1
    agora = int(time.time())
    (jogo / "data").mkdir()
    (jogo / "data" / "historico.json").write_text(json.dumps([
        {"id": "a" * 32, "video_id": "videoantigo1", "titulo": "Antiga do Igor",
         "canal": "X", "quem": "Igor", "sessao": "VELHA1",
         "pedido_em": agora - 10 * DIA, "estado_final": "pronta",
         "tocada_em": agora - 10 * DIA + 600},
        {"id": "b" * 32, "video_id": "videoantigo1", "titulo": "Antiga do Igor",
         "canal": "X", "quem": "igor", "sessao": "VELHA2",
         "pedido_em": agora - 3 * DIA, "estado_final": "pronta",
         "tocada_em": None},
        {"id": "c" * 32, "video_id": "videooutro12", "titulo": "De outra pessoa",
         "canal": "Y", "quem": "Outra", "sessao": "VELHA2",
         "pedido_em": agora - 3 * DIA, "estado_final": "pronta",
         "tocada_em": agora - 3 * DIA + 60},
        # tocou mas foi pulada: na reconstrução NÃO vira cantada
        {"id": "d" * 32, "video_id": "videopulada1", "titulo": "Pulada do Igor",
         "canal": "X", "quem": "Igor", "sessao": "VELHA2",
         "pedido_em": agora - 3 * DIA, "estado_final": "pulada",
         "tocada_em": agora - 3 * DIA + 120},
    ]), encoding="utf-8")

    servidor = subir_servidor(jogo)
    try:
        print("1) Recordes sem login são recusados")
        codigo, _ = chamar("/api/conta/recordes?conta_token=nada")
        assert codigo == 401
        ok("401 sem conta")

        print("2) Conta nova reconstrói o que o histórico permite")
        _, d = chamar("/api/conta/criar", {"usuario": "Igor", "senha": "senha-igor"})
        token_igor = d["conta_token"]
        r = recordes(token_igor)
        # 3 pedidas (incl. a pulada), mas só 1 cantada: pulada não conta
        assert r["musicas_pedidas"] == 3 and r["musicas_cantadas"] == 1, r
        assert r["noites_jogadas"] == 2, r
        assert r["musica_mais_pedida"]["vezes"] == 2, r
        assert r["reconstruido_do_historico"] is True, r
        assert r["sessoes_criadas"] == 0 and r["visitantes_contas"] == 0, r
        assert r["recorde_simultaneos"] == 0, r  # não dá pra reconstruir
        # tocadas/maior sessão também não: histórico não guarda o host
        assert r["musicas_tocadas_nas_salas"] == 0, r
        assert r["maior_sessao_musicas"] == 0, r
        ok("pedidas/cantadas/noites/mais pedida reconstruídas; resto do zero")

        _, d = chamar("/api/conta/criar", {"usuario": "Leo", "senha": "senha-leo"})
        token_leo = d["conta_token"]

        print("3) Host cria sessão; galera entra; visitantes e pico contam")
        codigo, sessao = chamar("/api/sessao/criar", {
            "conta_token": token_igor, "nome": "Noite dos recordes",
            "entrada": "ambos", "limite_pessoas": 10, "modo_arquivos": "fixo"})
        assert codigo == 200, sessao
        codigo_sessao = sessao["codigo"]
        chamar("/api/entrar", {"quem": "Igor", "codigo": codigo_sessao,
                               "token": "aparelho-igor",
                               "conta_token": token_igor})
        chamar("/api/entrar", {"quem": "Leo", "codigo": codigo_sessao,
                               "token": "aparelho-leo",
                               "conta_token": token_leo})
        chamar("/api/entrar", {"quem": "Ana", "codigo": codigo_sessao,
                               "token": "aparelho-ana"})
        # heartbeat/reentrada não conta visitante de novo
        chamar("/api/entrar", {"quem": "Leo", "codigo": codigo_sessao,
                               "token": "aparelho-leo",
                               "conta_token": token_leo})
        r = recordes(token_igor)
        assert r["sessoes_criadas"] == 1, r
        assert r["visitantes_contas"] == 1, r        # só o Leo tem conta
        assert r["visitantes_participantes"] == 2, r  # Leo + Ana
        assert r["recorde_simultaneos"] == 3, r       # Igor + Leo + Ana
        assert r["recorde_simultaneos_sessao"] == "Noite dos recordes", r
        ok("1 sessão, 1 conta visitante, 2 participantes, pico de 3")

        print("4) Pedidos e cantadas: só conta quem chega até o final")
        _, pedido_igor = chamar("/api/fila", {
            "video_id": "videonovo123", "titulo": "Nova do Igor", "canal": "X",
            "quem": "Igor", "codigo": codigo_sessao, "token": "aparelho-igor",
            "conta_token": token_igor})
        _, pedido_leo = chamar("/api/fila", {
            "video_id": "videodoleo12", "titulo": "Do Leo", "canal": "Y",
            "quem": "Leo", "codigo": codigo_sessao, "token": "aparelho-leo",
            "conta_token": token_leo})
        _, pedido_igor_pulo = chamar("/api/fila", {
            "video_id": "videoigor456", "titulo": "Igor vai pular", "canal": "X",
            "quem": "Igor", "codigo": codigo_sessao, "token": "aparelho-igor",
            "conta_token": token_igor})
        _, pedido_leo_pulo = chamar("/api/fila", {
            "video_id": "videoleo4567", "titulo": "Leo vai pular", "canal": "Y",
            "quem": "Leo", "codigo": codigo_sessao, "token": "aparelho-leo",
            "conta_token": token_leo})

        def no_palco(pedido):
            # carregar no palco: marca tocando + tocada (entrou no palco)
            chamar("/api/palco/tocando",
                   {"id": pedido["id"], "token": "aparelho-igor"})
            chamar("/api/historico/tocada", {"id": pedido["id"]})

        # Igor canta até o final: entrar no palco NÃO conta em nenhum
        # dos três (cantadas/tocadas/maior sessão), o fim conta nos três
        no_palco(pedido_igor)
        r = recordes(token_igor)
        assert r["musicas_cantadas"] == 1  # só a antiga reconstruída
        assert r["musicas_tocadas_nas_salas"] == 0, r
        assert r["maior_sessao_musicas"] == 0, r
        _, fim = chamar("/api/historico/cantada",
                        {"id": pedido_igor["id"], "token": "aparelho-igor"})
        assert fim["contada"] is True, fim
        r = recordes(token_igor)
        assert r["musicas_cantadas"] == 2, r
        assert r["musicas_tocadas_nas_salas"] == 1, r
        assert r["maior_sessao_musicas"] == 1, r
        # recarregar e terminar de novo não duplica em nenhum dos três
        chamar("/api/historico/tocada", {"id": pedido_igor["id"]})
        _, fim2 = chamar("/api/historico/cantada",
                         {"id": pedido_igor["id"], "token": "aparelho-igor"})
        assert fim2["contada"] is False and fim2["ja_contada"] is True, fim2
        r = recordes(token_igor)
        assert r["musicas_cantadas"] == 2, r
        assert r["musicas_tocadas_nas_salas"] == 1, r
        assert r["maior_sessao_musicas"] == 1, r
        # Leo também canta até o final: conta pra ele e pro host
        no_palco(pedido_leo)
        _, fim = chamar("/api/historico/cantada",
                        {"id": pedido_leo["id"], "token": "aparelho-igor"})
        assert fim["contada"] is True, fim
        assert recordes(token_leo)["musicas_cantadas"] == 1
        r = recordes(token_igor)
        assert r["musicas_tocadas_nas_salas"] == 2, r
        assert r["maior_sessao_musicas"] == 2, r
        ok("fim natural conta nos três 1x; só entrar no palco não conta")

        # Igor é pulado por voto da maioria: NÃO conta como cantada
        no_palco(pedido_igor_pulo)
        chamar("/api/palco/votar-pular", {
            "quem": "Ana", "codigo": codigo_sessao, "token": "aparelho-ana"})
        _, voto = chamar("/api/palco/votar-pular", {
            "quem": "Leo", "codigo": codigo_sessao, "token": "aparelho-leo"})
        assert voto["pulou"] is True, voto
        # mesmo um 'ended' atrasado depois do pulo não conta
        _, fim = chamar("/api/historico/cantada",
                        {"id": pedido_igor_pulo["id"], "token": "aparelho-igor"})
        assert fim["contada"] is False, fim
        r = recordes(token_igor)
        assert r["musicas_cantadas"] == 2  # antiga + a terminada de agora
        assert r["musicas_tocadas_nas_salas"] == 2, r  # pulada não conta
        assert r["maior_sessao_musicas"] == 2, r
        ok("vote skip não conta em nenhum dos três")

        # Leo é pulado à força pelo host: também NÃO conta
        no_palco(pedido_leo_pulo)
        _, pulo = chamar("/api/palco/pular", {"token": "aparelho-igor"})
        assert pulo["pulou"] is True, pulo
        _, fim = chamar("/api/historico/cantada",
                        {"id": pedido_leo_pulo["id"], "token": "aparelho-igor"})
        assert fim["contada"] is False, fim
        assert recordes(token_leo)["musicas_cantadas"] == 1
        r = recordes(token_igor)
        assert r["musicas_tocadas_nas_salas"] == 2, r  # pulada não conta
        assert r["maior_sessao_musicas"] == 2, r
        ok("skip forçado não conta em nenhum dos três")

        chamar("/api/conta/favoritas", {
            "conta_token": token_igor, "video_id": "videonovo123",
            "titulo": "Nova do Igor", "canal": "X"})
        r = recordes(token_igor)
        assert r["musicas_pedidas"] == 5 and r["musicas_cantadas"] == 2, r
        # tocadas/maior sessão: só as 2 terminadas (as 2 puladas fora)
        assert r["musicas_tocadas_nas_salas"] == 2, r
        assert r["maior_sessao_musicas"] == 2, r
        assert r["favoritas_salvas"] == 1, r
        r_leo = recordes(token_leo)
        assert r_leo["musicas_pedidas"] == 2 and r_leo["musicas_cantadas"] == 1, r_leo
        assert r_leo["sessoes_criadas"] == 0, r_leo
        ok("cantadas, tocadas e maior sessão: só as terminadas")

        print("5) Segunda sessão: sessões sobem, pico e visitantes não duplicam")
        codigo, sessao2 = chamar("/api/sessao/criar", {
            "conta_token": token_igor, "nome": "Outra noite",
            "entrada": "codigo", "limite_pessoas": 10, "modo_arquivos": "fixo"})
        assert codigo == 200, sessao2
        chamar("/api/entrar", {"quem": "Leo", "codigo": sessao2["codigo"],
                               "token": "aparelho-leo",
                               "conta_token": token_leo})
        r = recordes(token_igor)
        assert r["sessoes_criadas"] == 2, r
        assert r["visitantes_contas"] == 1 and r["visitantes_participantes"] == 2, r
        assert r["recorde_simultaneos"] == 3, r
        ok("2 sessões criadas; recordes antigos preservados")
    finally:
        servidor.terminate()
        servidor.wait(timeout=10)

    print("6) Reiniciar o servidor: recordes continuam lá")
    servidor = subir_servidor(jogo)
    try:
        _, d = chamar("/api/conta/entrar",
                      {"usuario": "Igor", "senha": "senha-igor"})
        r = recordes(d["conta_token"])
        assert r["sessoes_criadas"] == 2 and r["musicas_cantadas"] == 2, r
        assert r["recorde_simultaneos"] == 3 and r["maior_sessao_musicas"] == 2, r
        assert r["musicas_tocadas_nas_salas"] == 2, r
        assert (jogo / "data" / "recordes.json").exists()
        # fila/histórico/contas intactos
        codigo, hist = chamar("/api/historico")
        assert codigo == 200 and len(hist["historico"]) == 8, hist
        ok("persistência em data/recordes.json, resto intacto")
    finally:
        servidor.terminate()
        servidor.wait(timeout=10)
    print("\nTodos os testes de recordes passaram 🏆")


if __name__ == "__main__":
    main()
