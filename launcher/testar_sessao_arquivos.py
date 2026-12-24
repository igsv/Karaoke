#!/usr/bin/env python3
"""Teste de sessão local + arquivos de música (regras do Igor, 2026-12-23).

Sobe o servidor real numa cópia temporária, com download/separação
simulados (arquivos pequenos no lugar do yt-dlp/ffmpeg), e exercita:
host logado cria sessão nomeada e vira dono → três modos de entrada
(código/QR/ambos) → limite de pessoas (0 e negativo viram 1, sala cheia
recusa) → temporário apaga a anterior ao entrar música nova e repetir
não rebaixa → fixo com aviso ao fechar (não salvar apaga, salvar mantém)
→ limite de gigas pequeno forçando a regra temporária → estrutura
Documentos/Músicas Karaokê/<título do vídeo>/ → botão pasta de músicas
(endpoint; abrir o explorador só o Igor confirma no Windows) → migração
do legado data/media sem perder fila/contas → launcher decidindo o
fechamento. Sai com código != 0 se algo falhar.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ORIGEM_REAL = RAIZ.parent / "karaoke-local"
sys.path.insert(0, str(RAIZ))
from launcher import Launcher  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="teste-sessao-"))
jogo = tmp / "jogo"
shutil.copytree(ORIGEM_REAL, jogo,
                ignore=shutil.ignore_patterns(
                    "python", "ffmpeg", "data", ".venv", "__pycache__"))
# segno (QR) é puro e vem embutido no portable; traz só ele para o teste
segno_origem = ORIGEM_REAL / "python" / "Lib" / "site-packages" / "segno"
if segno_origem.is_dir():
    destino = jogo / "python" / "Lib" / "site-packages" / "segno"
    destino.parent.mkdir(parents=True)
    shutil.copytree(segno_origem, destino)

PASTA_MUSICAS = tmp / "Documentos" / "Músicas Karaokê"
os.environ["KARAOKE_PASTA_MUSICAS"] = str(PASTA_MUSICAS)
os.environ["KARAOKE_NAO_ABRIR_EXPLORADOR"] = "1"

spec = importlib.util.spec_from_file_location("karaoke_app", jogo / "app.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)

# download/separação simulados: arquivos pequenos, contando os downloads
downloads = {}


def baixar_audio_fake(video_id, pasta):
    downloads[video_id] = downloads.get(video_id, 0) + 1
    arquivo = Path(pasta) / "original.wav"
    arquivo.write_bytes(b"RIFF" + b"x" * 3000)
    return arquivo


def separar_fake(original, pasta):
    (Path(pasta) / "instrumental.wav").write_bytes(b"RIFF" + b"i" * 2000)
    (Path(pasta) / "vocal.wav").write_bytes(b"RIFF" + b"v" * 2000)
    return True


app.baixar_audio = baixar_audio_fake
app.separar_fallback_ffmpeg = separar_fake
app.detectar_escala = lambda arquivo: "Lá menor"
app.buscar_letra = lambda artista, musica: [{
    "id": 1, "artista": artista, "musica": musica, "album": "Teste",
    "duracao": 200, "sincronizada": "[00:01.00]linha de teste"}]
app.buscar_arte = lambda termo: []
sys.modules["demucs"] = None  # força o fallback, sem IA neste teste

# origem da rede simulada: alterna host (PC) x convidado (celular)
origem = {"host": True}
app.eh_host = lambda endereco: origem["host"]


def ok(msg):
    print(f"  OK  {msg}")


servidor = ThreadingHTTPServer(("127.0.0.1", 0), app.Manipulador)
app._servidor = servidor
BASE = f"http://127.0.0.1:{servidor.server_address[1]}"
threading.Thread(target=servidor.serve_forever, daemon=True).start()


def chamar(rota, corpo=None, host=True):
    origem["host"] = host
    if corpo is None:
        req = urllib.request.Request(BASE + rota)
    else:
        req = urllib.request.Request(
            BASE + rota, data=json.dumps(corpo).encode("utf-8"),
            headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            bruto = r.read()
            try:
                return r.status, json.loads(bruto.decode("utf-8"))
            except ValueError:
                return r.status, bruto
    except urllib.error.HTTPError as e:
        bruto = e.read()
        try:
            return e.code, json.loads(bruto.decode("utf-8"))
        except ValueError:
            return e.code, bruto


def esperar_pronta(video_id, timeout=20):
    fim = time.time() + timeout
    while time.time() < fim:
        _, d = chamar("/api/fila")
        itens = [m for m in d["fila"] if m["video_id"] == video_id]
        if itens and all(m["estado"] in ("pronto", "erro") for m in itens):
            return itens
        time.sleep(0.2)
    raise AssertionError(f"música {video_id} não ficou pronta: {d}")


def pedir(codigo_sessao, video_id, titulo, quem="Leo", token="cel-leo"):
    codigo, d = chamar("/api/fila", {
        "video_id": video_id, "titulo": titulo, "canal": "Canal Teste",
        "duracao": 200, "thumb": "", "quem": quem,
        "codigo": codigo_sessao, "token": token}, host=False)
    assert codigo == 200, d
    return d["id"]


def pastas():
    return sorted(p.name for p in PASTA_MUSICAS.iterdir() if p.is_dir()) \
        if PASTA_MUSICAS.exists() else []


def meta_de(nome):
    return json.loads((PASTA_MUSICAS / nome / "meta.json").read_text("utf-8"))


def main():
    print("0) Migração do legado data/media sem perder fila/contas")
    app.carregar_fila(); app.carregar_historico(); app.carregar_sessao()
    app.carregar_usuarios(); app.carregar_contas(); app.carregar_palco()
    velha_id = uuid.uuid4().hex
    pasta_velha = jogo / "data" / "media" / velha_id
    pasta_velha.mkdir(parents=True)
    for nome in ("original.wav", "instrumental.wav", "vocal.wav"):
        (pasta_velha / nome).write_bytes(b"RIFF" + b"o" * 100)
    app._fila.append({"id": velha_id, "video_id": "velhavelha1",
                      "titulo": "Banda Velha - Música Antiga", "canal": "Banda",
                      "quem": "Igor", "token": "x", "estado": "pronto",
                      "sessao": None, "criado_em": app.agora()})
    app.salvar_fila()
    app.migrar_media_antiga()
    assert "Banda Velha - Música Antiga" in pastas(), pastas()
    item = app.achar(velha_id)
    assert item["pasta"] == "Banda Velha - Música Antiga"
    assert item["arquivo_estado"] == "salvo"
    assert not pasta_velha.exists()
    app._fila.clear(); app.salvar_fila()
    # a migrada é "salva": não entra no aviso de fechamento
    codigo, d = chamar("/api/fechar/estado")
    assert codigo == 200 and not d["precisa_aviso"], d
    ok("legado movido para Documentos/Músicas Karaokê/<título>/ como salvo")

    print("1) Host precisa logar; logado, cria sessão nomeada e vira dono")
    codigo, d = chamar("/api/sessao/criar", {"nome": "Noite do Leo"})
    assert codigo == 401 and "logar" in d["erro"], d
    codigo, d = chamar("/api/conta/criar",
                       {"usuario": "Igor", "senha": "segredo-teste"})
    assert codigo == 200, d
    token_host = d["conta_token"]
    codigo, d = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Noite do Leo",
        "entrada": "codigo", "limite_pessoas": 0, "modo_arquivos": "temporario"})
    assert codigo == 200, d
    assert d["nome"] == "Noite do Leo" and d["dono"] == "Igor", d
    assert d["mostrar_codigo"] and not d["mostrar_qr"], d
    assert d["limite_pessoas"] == 1, d  # 0 vira 1, sem crashar
    codigo_qr, _ = chamar("/api/qr.png")
    assert codigo_qr == 403  # sessão só código: QR desativado
    ok("sem login não cria; com login, dono registrado; limite 0 → 1")

    print("2) Três modos de entrada: código / QR / ambos")
    for entrada, mostrar_codigo, mostrar_qr in (
            ("qr", False, True), ("ambos", True, True), ("codigo", True, False)):
        codigo, d = chamar("/api/sessao/criar", {
            "conta_token": token_host, "nome": f"Sala {entrada}",
            "entrada": entrada, "limite_pessoas": -5,
            "modo_arquivos": "temporario"})
        assert codigo == 200, d
        assert d["mostrar_codigo"] is mostrar_codigo, d
        assert d["mostrar_qr"] is mostrar_qr, d
        assert d["limite_pessoas"] == 1, d  # negativo vira 1
        codigo_qr, corpo = chamar("/api/qr.png")
        if mostrar_qr:
            assert codigo_qr == 200 and corpo[:4] == b"\x89PNG", codigo_qr
        else:
            assert codigo_qr == 403
    # convidado nunca recebe o código pela API
    codigo, d = chamar("/api/sessao", host=False)
    assert d["ativa"] and d["codigo"] is None and d["nome"], d
    ok("só código, só QR e os dois; limite negativo → 1")

    print("3) Limite de pessoas: sala cheia recusa, quem entrou continua")
    codigo, sessao = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Sala pequena", "entrada": "ambos",
        "limite_pessoas": 1, "modo_arquivos": "temporario"})
    cod = sessao["codigo"]
    codigo, d = chamar("/api/entrar", {"quem": "Leo", "codigo": cod,
                                       "token": "cel-leo"}, host=False)
    assert codigo == 200, d
    codigo, d = chamar("/api/entrar", {"quem": "Ana", "codigo": cod,
                                       "token": "cel-ana"}, host=False)
    assert codigo == 403 and "cheia" in d["erro"], d
    codigo, d = chamar("/api/fila", {
        "video_id": "aaaaaaaaaaa", "titulo": "X - Y", "quem": "Ana",
        "codigo": cod, "token": "cel-ana"}, host=False)
    assert codigo == 403 and "cheia" in d["erro"], d
    codigo, d = chamar("/api/entrar", {"quem": "Leo", "codigo": cod,
                                       "token": "cel-leo"}, host=False)
    assert codigo == 200, d  # já estava dentro
    codigo, d = chamar("/api/sessao")
    assert d["ocupacao"] == 1 and d["limite_pessoas"] == 1, d
    ok("segunda pessoa recusada com mensagem clara; host não ocupa vaga")

    print("4) Temporário: repetir não rebaixa; música nova apaga a anterior")
    codigo, sessao = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Noite temporária",
        "entrada": "ambos", "limite_pessoas": 10, "modo_arquivos": "temporario"})
    cod = sessao["codigo"]
    pedir(cod, "aaaaaaaaaaa", "Artista A - Música A: Ao Vivo?")
    itens = esperar_pronta("aaaaaaaaaaa")
    pasta_a = itens[0]["pasta"]
    assert pasta_a == "Artista A - Música A Ao Vivo", pasta_a  # sanitizado p/ Windows
    assert (PASTA_MUSICAS / pasta_a / "instrumental.wav").exists()
    assert meta_de(pasta_a)["estado"] == "temporario"
    pedir(cod, "aaaaaaaaaaa", "Artista A - Música A: Ao Vivo?")
    esperar_pronta("aaaaaaaaaaa")
    assert downloads["aaaaaaaaaaa"] == 1, downloads  # repetir não rebaixou
    pedir(cod, "bbbbbbbbbbb", "Artista B - Música B")
    itens_b = esperar_pronta("bbbbbbbbbbb")
    assert not (PASTA_MUSICAS / pasta_a).exists(), pastas()  # anterior excluída
    assert (PASTA_MUSICAS / itens_b[0]["pasta"] / "vocal.wav").exists()
    _, d = chamar("/api/fila")
    itens_a = [m for m in d["fila"] if m["video_id"] == "aaaaaaaaaaa"]
    assert all(m["arquivo_excluido"] and m["estado"] == "aguardando"
               for m in itens_a), itens_a
    ok("só os arquivos da música nova ficam; repetida reusou sem baixar")

    print("5) Fixo: estrutura em Documentos + aviso ao fechar (não salvar)")
    codigo, sessao = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Noite fixa", "entrada": "ambos",
        "limite_pessoas": 10, "modo_arquivos": "fixo"})
    cod = sessao["codigo"]
    pedir(cod, "ccccccccccc", "Artista C - Música C")
    itens_c = esperar_pronta("ccccccccccc")
    pasta_c = PASTA_MUSICAS / itens_c[0]["pasta"]
    assert pasta_c.parent == PASTA_MUSICAS
    assert pasta_c.name == "Artista C - Música C"
    for arquivo in ("original.wav", "instrumental.wav", "vocal.wav",
                    "letra.lrc", "meta.json"):
        assert (pasta_c / arquivo).exists(), arquivo
    assert meta_de(pasta_c.name)["estado"] == "fixo_pendente"
    codigo, d = chamar("/api/fechar/estado")
    assert d["precisa_aviso"] and d["quantidade"] >= 1, d
    assert "Artista C - Música C" in d["musicas"], d
    codigo, d = chamar("/api/fechar/decidir", {"salvar": False})
    assert codigo == 200 and pasta_c.name in d["apagadas"], d
    assert not pasta_c.exists()
    # temporária da noite anterior também saiu no fechamento
    assert not any(meta_de(p).get("estado") == "temporario" for p in pastas())
    # a migrada/salva continua lá (deletar salvo é por conta do dono)
    assert "Banda Velha - Música Antiga" in pastas()
    ok("não salvar apaga as fixas da noite e as temporárias; salvas ficam")

    print("6) Fixo: salvar mantém para sempre no SSD")
    pedir(cod, "ddddddddddd", "Artista D - Música D")
    itens_d = esperar_pronta("ddddddddddd")
    pasta_d = PASTA_MUSICAS / itens_d[0]["pasta"]
    codigo, d = chamar("/api/fechar/decidir", {"salvar": True})
    assert pasta_d.name in d["salvas"], d
    assert pasta_d.exists() and meta_de(pasta_d.name)["estado"] == "salvo"
    codigo, d = chamar("/api/fechar/estado")
    assert not d["precisa_aviso"], d
    ok("salvar mantém a pastinha como salva; sem aviso pendente")

    print("7) Limite de gigas: batido o limite, a próxima entra temporária")
    # biblioteca salva já passa de 1 KB; limite de 0,000001 GB ≈ 1 KB
    codigo, sessao = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Noite com limite",
        "entrada": "ambos", "limite_pessoas": 10, "modo_arquivos": "fixo",
        "limite_gb": 0.000001})
    cod = sessao["codigo"]
    assert sessao["limite_gb"] == 0.000001
    pedir(cod, "eeeeeeeeeee", "Artista E - Música E")
    itens_e = esperar_pronta("eeeeeeeeeee")
    assert itens_e[0]["arquivo_estado"] == "temporario", itens_e
    assert meta_de(itens_e[0]["pasta"])["estado"] == "temporario"
    pedir(cod, "fffffffffff", "Artista F - Música F")
    itens_f = esperar_pronta("fffffffffff")
    assert itens_f[0]["arquivo_estado"] == "temporario"
    assert not (PASTA_MUSICAS / itens_e[0]["pasta"]).exists()  # regra temporária
    assert (PASTA_MUSICAS / itens_f[0]["pasta"]).exists()
    ok("acima do limite de GB, música nova é temporária e apaga a anterior")

    print("8) Botão pasta de músicas: endpoint só do host, caminho certo")
    codigo, d = chamar("/api/pasta-musicas/abrir", {})
    assert codigo == 200 and d["caminho"] == str(PASTA_MUSICAS), d
    assert d["aberto"] is False  # teste não abre explorador de verdade
    codigo, d = chamar("/api/pasta-musicas/abrir", {}, host=False)
    assert codigo == 403, d
    html = (jogo / "static" / "index.html").read_text("utf-8")
    for esperado in ("btn-pasta-menu", "btn-pasta-lobby", "Pasta de músicas",
                     "btn-encerrar-menu", "nova-sessao-nome", "nova-entrada",
                     "novo-modo", "beforeunload"):
        assert esperado in html, esperado
    ok("botões no menu principal e no lobby; convidado não abre a pasta")

    print("9) Launcher decide o fechamento (aviso salvar/apagar)")
    codigo, sessao = chamar("/api/sessao/criar", {
        "conta_token": token_host, "nome": "Noite do launcher",
        "entrada": "ambos", "limite_pessoas": 10, "modo_arquivos": "fixo"})
    pedir(sessao["codigo"], "ggggggggggg", "Artista G - Música G")
    itens_g = esperar_pronta("ggggggggggg")
    instalacao = tmp / "instalacao"
    instalacao.mkdir()
    (instalacao / "config.json").write_text(json.dumps(
        {"servidor": BASE, "porta": servidor.server_address[1]}), "utf-8")
    launcher = Launcher(instalacao, log=lambda *a: None)
    estado = launcher.estado_fechar()
    assert estado and estado["precisa_aviso"], estado
    resultado = launcher.decidir_fechar(salvar=True)
    assert itens_g[0]["pasta"] in resultado["salvas"], resultado
    assert meta_de(itens_g[0]["pasta"])["estado"] == "salvo"
    ok("launcher lê o aviso e salva as músicas da noite")

    print("10) Segurança: nunca apagar fora da pasta de músicas")
    fora = tmp / "nao-apagar.txt"
    fora.write_text("importante", "utf-8")
    assert app.apagar_pasta_musica("../nao-apagar.txt") is False
    assert app.apagar_pasta_musica("..") is False
    assert fora.exists()
    ok("caminhos fora da pasta de músicas são recusados")


if __name__ == "__main__":
    try:
        main()
    finally:
        servidor.shutdown()
    shutil.rmtree(tmp)
    print("\nTODOS OS TESTES PASSARAM ✔")
