#!/usr/bin/env python3
"""Teste de contas, favoritas e patch notes (roda em qualquer sistema).

Sobe o servidor do karaokê numa cópia temporária e exercita:
criar conta (usuário com qualquer caractere) → usuário repetido recusado →
senha errada recusada → login → favoritar → favorita direto na fila da
sessão → reiniciar o servidor e a conta/favoritas continuarem lá →
launcher criando/entrando na conta e lendo patch notes do manifesto.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from launcher import Launcher, formatar_patch_notes   # noqa: E402
import publicar                                       # noqa: E402

ORIGEM_REAL = Path(__file__).resolve().parent.parent / "karaoke-local"
PORTA = 18765
BASE = f"http://localhost:{PORTA}"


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


def subir_servidor(pasta_jogo):
    env = dict(os.environ)
    # músicas do teste nunca vão para os Documentos de verdade
    env["KARAOKE_PASTA_MUSICAS"] = str(pasta_jogo.parent / "Documentos" / "Músicas Karaokê")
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
    tmp = Path(tempfile.mkdtemp(prefix="teste-contas-"))
    jogo = tmp / "jogo"
    shutil.copytree(ORIGEM_REAL, jogo,
                    ignore=shutil.ignore_patterns(
                        "python", "ffmpeg", "data", ".venv", "__pycache__"))
    servidor = subir_servidor(jogo)
    try:
        print("1) Criar conta (qualquer caractere no usuário)")
        codigo, d = chamar("/api/conta/criar",
                           {"usuario": "Igor 🎤#1!", "senha": "segredo-teste"})
        assert codigo == 200, d
        token = d["conta_token"]
        assert d["conta"]["usuario"] == "Igor 🎤#1!"
        ok("conta criada e já logada")

        print("2) Usuário repetido é recusado (mesmo mudando a caixa)")
        codigo, d = chamar("/api/conta/criar",
                           {"usuario": "igor 🎤#1!", "senha": "outra-senha"})
        assert codigo == 409 and "já existe" in d["erro"], d
        ok("duplicado recusado com 409")

        print("3) Senha errada é recusada; senha certa entra")
        codigo, _ = chamar("/api/conta/entrar",
                           {"usuario": "Igor 🎤#1!", "senha": "errada"})
        assert codigo == 401
        codigo, d = chamar("/api/conta/entrar",
                           {"usuario": "Igor 🎤#1!", "senha": "segredo-teste"})
        assert codigo == 200, d
        token = d["conta_token"]
        ok("login ok, senha errada barrada")

        print("4) Senha nunca fica em texto puro no disco")
        bruto = (jogo / "data" / "contas.json").read_text(encoding="utf-8")
        assert "segredo-teste" not in bruto and "senha_hash" in bruto
        assert token not in bruto  # token também só como hash
        ok("contas.json só tem hash de senha e de token")

        print("5) Favoritar e mandar a favorita direto pra fila")
        codigo, d = chamar("/api/conta/favoritas", {
            "conta_token": token, "video_id": "abcdefghijk",
            "titulo": "Fresno - We'll Fight Together", "canal": "Fresno",
            "duracao": 239, "thumb": ""})
        assert codigo == 200 and len(d["conta"]["favoritas"]) == 1, d
        # host logado cria a sessão nomeada e fica registrado como dono
        codigo, sessao = chamar("/api/sessao/criar", {
            "conta_token": token, "nome": "Noite de teste",
            "entrada": "ambos", "limite_pessoas": 10,
            "modo_arquivos": "fixo"})
        assert sessao["nome"] == "Noite de teste" and sessao["dono"], sessao
        assert codigo == 200, sessao
        codigo, d = chamar("/api/conta/favoritas/fila", {
            "conta_token": token, "video_id": "abcdefghijk",
            "codigo": sessao["codigo"], "token": "aparelho-teste"})
        assert codigo == 200, d
        codigo, d = chamar("/api/fila?token=aparelho-teste")
        assert len(d["fila"]) == 1 and d["fila"][0]["quem"] == "Igor 🎤#1!", d
        ok("favorita entrou na fila com o nome da conta, sem pesquisar")

        print("6) Participante da sessão ligado à conta")
        codigo, d = chamar("/api/entrar", {
            "quem": "", "codigo": sessao["codigo"], "token": "aparelho-teste",
            "conta_token": token})
        assert codigo == 200 and d["usuario"]["conta"] == "Igor 🎤#1!", d
        ok("painel do host enxerga a conta do participante")
    finally:
        servidor.terminate()
        servidor.wait(timeout=10)

    print("7) Reiniciar o servidor: conta e favoritas persistem")
    servidor = subir_servidor(jogo)
    try:
        codigo, d = chamar("/api/conta/entrar",
                           {"usuario": "Igor 🎤#1!", "senha": "segredo-teste"})
        assert codigo == 200, d
        assert [f["video_id"] for f in d["conta"]["favoritas"]] == ["abcdefghijk"]
        ok("conta e favoritas sobreviveram ao reinício")

        print("8) Launcher: patch notes do manifesto + login de conta")
        releases = tmp / "releases"
        publicar.publicar(
            jogo, releases, "9.9.9", "teste", False, False, False,
            patch_notes={"novidades": ["Contas com favoritas ⭐"],
                         "alteradas": ["Launcher mais bonito"],
                         "removidas": ["Placar da noite"]})
        instalacao = tmp / "instalacao"
        instalacao.mkdir()
        (instalacao / "config.json").write_text(json.dumps({
            "fonte": {"tipo": "local", "pasta": str(releases)},
            "servidor": BASE, "porta": PORTA}), encoding="utf-8")
        launcher = Launcher(instalacao, log=lambda *a: None)
        manifesto, _ = launcher.verificar()
        texto = formatar_patch_notes(manifesto)
        for esperado in ("✨ Novidades", "Contas com favoritas ⭐",
                         "🔧 Alteradas", "Launcher mais bonito",
                         "🗑️ Removidas", "Placar da noite"):
            assert esperado in texto, texto
        ok("quadrinho de avisos lê as três seções do manifesto")

        salva = launcher.criar_conta("Leo", "senha-do-leo")
        assert salva["usuario"] == "Leo"
        assert launcher.conta_salva()["usuario"] == "Leo"
        bruto = (instalacao / ".launcher" / "conta.json").read_text(encoding="utf-8")
        assert "senha-do-leo" not in bruto  # launcher nunca guarda a senha
        launcher.sair_conta()
        assert launcher.conta_salva() is None
        salva = launcher.entrar_conta("Leo", "senha-do-leo")
        assert salva["usuario"] == "Leo"
        try:
            launcher.entrar_conta("Leo", "errada")
            raise AssertionError("senha errada deveria falhar no launcher")
        except RuntimeError as e:
            assert "não conferem" in str(e)
        ok("launcher cria, entra, sai e recusa senha errada")
    finally:
        servidor.terminate()
        servidor.wait(timeout=10)

    shutil.rmtree(tmp)
    print("\nTODOS OS TESTES PASSARAM ✔")


if __name__ == "__main__":
    main()
