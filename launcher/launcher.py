#!/usr/bin/env python3
"""Launcher do Karaokê da Galera — modelo Clone Hero.

A pessoa baixa o launcher uma única vez. Ao abrir, ele confere se há uma
versão publicada mais nova; se houver, avisa "seu jogo está desatualizado,
deseja atualizar?" e, ao confirmar, baixa só os arquivos que mudaram
(comparação por hash sha256), sem baixar tudo de novo.

Layout da instalação (pasta do launcher):
    Karaokê da Galera.exe  launcher.py  config.json  karaoke.ico
    (o .exe é um stub GUI sem console: sobe python\\pythonw.exe
     launcher.py — nenhum cmd abre, nunca; ver construir_exe.py)
    python/  ffmpeg/          (embutidos no pacote, quando houver)
    jogo/                     (o karaokê em si: app.py, static/, ...)
        data/                 (dados da galera — NUNCA tocados)
    .launcher/                (estado, temporários e backup p/ rollback)

Fonte de atualizações configurável em config.json: pasta local, HTTP ou
GitHub Releases — trocar a fonte não exige baixar um launcher novo.

Uso:
    python launcher.py              abre a janelinha (interface gráfica)
    python launcher.py status       versão instalada x publicada
    python launcher.py verificar    só confere se há atualização
    python launcher.py atualizar    atualiza (pergunta antes; --sim confirma)
    python launcher.py novidades    patch notes do último patch publicado
    python launcher.py conta        quem está logado neste launcher
    python launcher.py conta-criar  cria conta (usuário único + senha)
    python launcher.py conta-entrar entra na conta
    python launcher.py conta-sair   sai da conta
    python launcher.py jogar        sobe o karaokê e abre o navegador
    python launcher.py como-jogar   abre o guia "Como jogar" no navegador
    python launcher.py rollback     volta para a versão anterior (backup)

Conta: nesta fase ela mora no host — o servidor do karaokê neste PC
(data/contas.json, senha só como hash). O launcher conversa com esse
servidor (sobe ele em segundo plano se preciso) e guarda só o token da
sessão em .launcher/conta.json, nunca a senha. Depois da migração ao
GitHub, um servidor de contas global assume sem mudar a tela.

© 2026 Igor Gabriel de Souza Vieira
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from datetime import date, datetime
from pathlib import Path

NOME = "Karaokê da Galera"
COPYRIGHT = "© 2026 Igor Gabriel de Souza Vieira"
TEXTO_ENCERRANDO = "Encerrando servidor..."
# Windows: nenhum processo filho abre console/cmd, nunca.
SEM_CONSOLE = {"creationflags": 0x08000000} if os.name == "nt" else {}
# Pastas que nunca entram em atualização nem são sobrescritas.
PROTEGIDAS = ("data",)


# ---------------------------------------------------------------- utilidades
def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 256), b""):
            h.update(bloco)
    return h.hexdigest()


def versao_tupla(v: str):
    partes = []
    for p in str(v).strip().lstrip("v").split("."):
        digitos = "".join(c for c in p if c.isdigit())
        partes.append(int(digitos) if digitos else 0)
    return tuple(partes + [0] * max(0, 4 - len(partes)))


def data_publicacao(manifesto):
    """Data em que a versão publicada saiu (manifesto 'publicado_em').
    Manifesto antigo sem data -> None (não mostra data nem atraso)."""
    bruto = (manifesto or {}).get("publicado_em") or (manifesto or {}).get("data")
    if not bruto:
        return None
    try:
        return datetime.fromisoformat(str(bruto).replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(str(bruto)[:10])
        except ValueError:
            return None


def formatar_data(d):
    return d.strftime("%d/%m/%Y") if d else ""


def atraso_atualizacao(manifesto, hoje=None):
    """Há quanto tempo a versão nova está publicada (a pessoa atrasada):
    meses, semanas e dias corridos desde a publicação. None sem data."""
    publicada = data_publicacao(manifesto)
    if publicada is None:
        return None
    hoje = hoje or date.today()
    total = max(0, (hoje - publicada).days)
    # meses de calendário cheios, resto em semanas e dias
    meses = (hoje.year - publicada.year) * 12 + (hoje.month - publicada.month)
    ancora = publicada
    for _ in range(max(0, meses)):
        ano = ancora.year + (ancora.month == 12)
        mes = 1 if ancora.month == 12 else ancora.month + 1
        try:
            ancora = ancora.replace(year=ano, month=mes)
        except ValueError:  # ex.: 31/jan -> fev
            ancora = ancora.replace(year=ano, month=mes, day=28)
    if ancora > hoje:
        meses -= 1
        ano = ancora.year - (ancora.month == 1)
        mes = 12 if ancora.month == 1 else ancora.month - 1
        ancora = ancora.replace(year=ano, month=mes)
    resto = max(0, (hoje - ancora).days)
    return {"meses": max(0, meses), "semanas": resto // 7,
            "dias": resto % 7, "total_dias": total,
            "publicada_em": publicada}


def texto_atraso(manifesto, hoje=None):
    """'2 meses, 1 semana e 3 dias' (ou '' sem data/atraso)."""
    a = atraso_atualizacao(manifesto, hoje)
    if not a or a["total_dias"] == 0:
        return ""
    partes = []
    for valor, singular, plural in ((a["meses"], "mês", "meses"),
                                    (a["semanas"], "semana", "semanas"),
                                    (a["dias"], "dia", "dias")):
        if valor:
            partes.append(f"{valor} {singular if valor == 1 else plural}")
    if len(partes) > 1:
        return ", ".join(partes[:-1]) + " e " + partes[-1]
    return partes[0] if partes else ""


def caminho_seguro(rel: str) -> Path:
    """Valida caminho relativo do manifesto (sem escapar da pasta do jogo)."""
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise ValueError(f"caminho inválido no manifesto: {rel!r}")
    if p.parts[0] in PROTEGIDAS:
        raise ValueError(f"manifesto tentou mexer em pasta protegida: {rel!r}")
    return p


SECOES_PATCH = (("novidades", "✨ Novidades"),
                ("alteradas", "🔧 Alteradas"),
                ("removidas", "🗑️ Removidas"))


def patch_notes_do_manifesto(manifesto: dict) -> dict:
    """Notas do último patch nas três seções (com reserva p/ manifesto antigo)."""
    notas = (manifesto or {}).get("patch_notes") or {}
    secoes = {secao: [str(i) for i in notas.get(secao) or []]
              for secao, _ in SECOES_PATCH}
    if not any(secoes.values()) and (manifesto or {}).get("notas"):
        secoes["novidades"] = [str(manifesto["notas"])]
    return secoes


def formatar_patch_notes(manifesto: dict) -> str:
    """Texto do quadrinho de avisos: novidades / alteradas / removidas."""
    versao = (manifesto or {}).get("versao") or "?"
    linhas = [f"Patch notes — v{versao}"]
    secoes = patch_notes_do_manifesto(manifesto)
    if not any(secoes.values()):
        linhas.append("\nSem notas neste patch.")
        return "\n".join(linhas)
    for secao, titulo in SECOES_PATCH:
        if secoes[secao]:
            linhas.append(f"\n{titulo}")
            linhas += [f"  • {item}" for item in secoes[secao]]
    return "\n".join(linhas)


# ------------------------------------------------------------------- fontes
class Fonte:
    """De onde vêm o manifesto e os arquivos da versão publicada."""

    def __init__(self, cfg: dict, raiz: Path):
        self.cfg = cfg
        self.raiz = raiz
        self.tipo = cfg.get("tipo", "local")
        self.tag_publicada = None

    def _base_http(self) -> str:
        if self.tipo == "github":
            repo = self.cfg["repositorio"].strip("/")
            return f"https://github.com/{repo}/releases/latest/download"
        return self.cfg["url"].rstrip("/")

    def _get_json(self, url):
        # Anti-cache: o redirect releases/latest/download do GitHub pode
        # vir cacheado logo após publicar e servir o manifesto anterior.
        sep = "&" if "?" in url else "?"
        req = urllib.request.Request(
            f"{url}{sep}t={int(time.time() * 1000)}",
            headers={"Cache-Control": "no-cache", "Pragma": "no-cache",
                     "Accept": "application/vnd.github+json",
                     "User-Agent": "Karaoke-da-Galera-Launcher"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def _tag_latest_github(self):
        repo = self.cfg["repositorio"].strip("/")
        dados = self._get_json(
            f"https://api.github.com/repos/{repo}/releases/latest")
        return dados.get("tag_name")

    def ler_manifesto(self) -> dict:
        if self.tipo == "local":
            pasta = Path(self.cfg["pasta"])
            if not pasta.is_absolute():
                pasta = (self.raiz / pasta).resolve()
            return json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))
        if self.tipo == "github":
            # Pela API pegamos a tag latest de verdade e baixamos o
            # manifesto DAQUELA tag (sem depender do redirect cacheado).
            try:
                tag = self._tag_latest_github()
            except Exception:
                tag = None
            if tag:
                self.tag_publicada = tag
                repo = self.cfg["repositorio"].strip("/")
                return self._get_json(
                    f"https://github.com/{repo}/releases/download/"
                    f"{urllib.parse.quote(tag)}/manifest.json")
        return self._get_json(self._base_http() + "/manifest.json")

    def baixar(self, item: dict, destino: Path):
        destino.parent.mkdir(parents=True, exist_ok=True)
        if self.tipo == "local":
            pasta = Path(self.cfg["pasta"])
            if not pasta.is_absolute():
                pasta = (self.raiz / pasta).resolve()
            origem = pasta / "arquivos" / item["caminho"]
            shutil.copyfile(origem, destino)
            return
        if self.tipo == "github":
            # Assets de release do GitHub são arquivos soltos (sem pastas):
            # o nome do asset achata o caminho (static/index.html -> static__index.html).
            asset = item.get("asset") or item["caminho"].replace("/", "__")
            tag = getattr(self, "tag_publicada", None)
            if tag:
                repo = self.cfg["repositorio"].strip("/")
                base = (f"https://github.com/{repo}/releases/download/"
                        f"{urllib.parse.quote(tag)}")
            else:
                base = self._base_http()
            url = f"{base}/{urllib.parse.quote(asset)}"
        else:  # http
            url = f"{self._base_http()}/arquivos/{item['caminho']}"
        with urllib.request.urlopen(url, timeout=120) as r, open(destino, "wb") as f:
            shutil.copyfileobj(r, f, length=1024 * 256)


# ----------------------------------------------------------------- launcher
class Launcher:
    def __init__(self, raiz: Path, config: Path = None, log=print):
        self.raiz = Path(raiz).resolve()
        self.jogo = self.raiz / "jogo"
        self.estado_dir = self.raiz / ".launcher"
        self.log = log
        self.precisa_reiniciar = False
        cfg_path = config or (self.raiz / "config.json")
        self.config = json.loads(Path(cfg_path).read_text(encoding="utf-8")) \
            if Path(cfg_path).exists() else {"fonte": {"tipo": "local", "pasta": "../karaoke-releases"}}
        self.fonte = Fonte(self.config.get("fonte", {}), self.raiz)

    # estado instalado -----------------------------------------------------
    @property
    def _instalado_path(self):
        return self.estado_dir / "instalado.json"

    def instalado(self):
        if self._instalado_path.exists():
            return json.loads(self._instalado_path.read_text(encoding="utf-8"))
        return None

    def versao_instalada(self):
        inst = self.instalado()
        return inst["versao"] if inst else None

    # verificação ----------------------------------------------------------
    def verificar(self):
        """Retorna (manifesto, tem_atualizacao)."""
        manifesto = self.fonte.ler_manifesto()
        atual = self.versao_instalada()
        tem = atual is None or versao_tupla(manifesto["versao"]) > versao_tupla(atual)
        return manifesto, tem

    def arquivos_alterados(self, manifesto):
        """Só o que mudou de verdade (hash local != hash do manifesto)."""
        alterados = []
        for item in manifesto["arquivos"]:
            rel = caminho_seguro(item["caminho"])
            local = self.jogo / rel
            if not local.exists() or sha256_arquivo(local) != item["sha256"]:
                alterados.append(item)
        return alterados

    def arquivos_removidos(self, manifesto):
        """Arquivos da instalação anterior que não existem mais na nova."""
        inst = self.instalado()
        if not inst:
            return []
        novos = {i["caminho"] for i in manifesto["arquivos"]}
        return [i["caminho"] for i in inst.get("arquivos", [])
                if i["caminho"] not in novos]

    # atualização ----------------------------------------------------------
    def atualizar(self, manifesto=None, progresso=None):
        """Baixa só o que mudou, verifica hash e só então aplica.

        Se qualquer download/hash falhar, nada é aplicado e a instalação
        atual continua intacta. Antes de aplicar, guarda backup da versão
        anterior para rollback. data/ nunca é tocada.
        """
        if manifesto is None:
            manifesto, _ = self.verificar()
        alterados = self.arquivos_alterados(manifesto)
        removidos = self.arquivos_removidos(manifesto)
        total = len(alterados)
        self.log(f"Versão publicada: {manifesto['versao']} · "
                 f"{total} arquivo(s) para baixar de {len(manifesto['arquivos'])}.")

        tmp = Path(tempfile.mkdtemp(prefix="download-", dir=self._garantir_estado()))
        try:
            baixados = []
            for i, item in enumerate(alterados, 1):
                rel = caminho_seguro(item["caminho"])
                destino = tmp / rel
                self.fonte.baixar(item, destino)
                if destino.stat().st_size != item["tamanho"] or \
                        sha256_arquivo(destino) != item["sha256"]:
                    raise RuntimeError(
                        f"hash não confere em {item['caminho']} — "
                        "atualização cancelada, instalação intacta.")
                baixados.append((item, destino))
                if progresso:
                    progresso(i, total, item["caminho"])
                self.log(f"  [{i}/{total}] {item['caminho']} ok")

            self._fazer_backup(manifesto)
            for item, origem in baixados:
                destino = self.jogo / caminho_seguro(item["caminho"])
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(origem, destino)
            for rel in removidos:
                alvo = self.jogo / caminho_seguro(rel)
                if alvo.exists():
                    alvo.unlink()
            for item, _origem in baixados:
                if item.get("extrair_para"):
                    self._extrair_pacote(item)
                    self.log(f"  extraído: {item['caminho']} -> "
                             f"{item['extrair_para']}/")
            self.precisa_reiniciar = self.instalar_na_raiz()
            self._salvar_instalado(manifesto)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.log(f"Atualizado para {manifesto['versao']}. Bora cantar!")
        return manifesto["versao"]


    def instalar_na_raiz(self):
        """Instala launcher/.exe/ícone de jogo/ na raiz da instalação.

        A atualização só escreve em jogo/; sem isto o launcher da raiz
        (o que o .exe executa) fica velho para sempre. Cada arquivo é
        isolado e o launcher.py vai primeiro: .exe travado no Windows
        (em uso/antivírus) não impede o launcher novo de entrar.
        Retorna True se o launcher.py da raiz mudou.
        """
        mudou_launcher = False
        for nome in ("launcher.py", "karaoke.ico", "Karaokê da Galera.exe"):
            origem, destino = self.jogo / nome, self.raiz / nome
            if not origem.exists():
                continue
            try:
                if destino.exists() and sha256_arquivo(origem) == sha256_arquivo(destino):
                    continue
            except Exception:
                pass
            temporario = destino.with_name(destino.name + ".novo")
            for tentativa in range(3):
                try:
                    shutil.copyfile(origem, temporario)
                    os.replace(temporario, destino)
                    break
                except Exception as e:
                    self.log(f"  instalar {nome}: tentativa {tentativa + 1} falhou ({e})")
                    try:
                        velho = destino.with_name(destino.name + ".velho")
                        if velho.exists():
                            velho.unlink()
                        if destino.exists():
                            destino.rename(velho)
                    except Exception:
                        pass
                    time.sleep(0.3)
            else:
                continue
            if nome == "launcher.py":
                mudou_launcher = True
            self.log(f"  instalado na raiz: {nome}")
        antigo = self.raiz / "Karaoke-da-Galera.exe"
        try:
            if antigo.exists() and (self.raiz / "Karaokê da Galera.exe").exists():
                antigo.unlink()
        except Exception:
            pass
        return mudou_launcher


    def _extrair_pacote(self, item):
        """Extrai um item zip do manifesto (ex.: vendor_app.zip -> vendor_app/).

        A release traz pastas grandes como UM zip asset; o launcher baixa,
        confere o hash e extrai aqui. Caminhos perigosos são recusados.
        """
        rel_zip = caminho_seguro(item["caminho"])
        rel_destino = caminho_seguro(item["extrair_para"])
        pacote = self.jogo / rel_zip
        destino = self.jogo / rel_destino
        temporario = self.jogo / (rel_destino.name + ".novo")
        shutil.rmtree(temporario, ignore_errors=True)
        temporario.mkdir(parents=True)
        try:
            with zipfile.ZipFile(pacote) as z:
                for info in z.infolist():
                    nome = info.filename.replace("\\", "/")
                    partes = Path(nome).parts
                    if nome.startswith("/") or ".." in partes or not partes:
                        raise ValueError(f"caminho perigoso no zip: {nome!r}")
                    alvo = temporario / nome
                    if info.is_dir():
                        alvo.mkdir(parents=True, exist_ok=True)
                    else:
                        alvo.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(info) as origem, open(alvo, "wb") as saida:
                            shutil.copyfileobj(origem, saida)
            shutil.rmtree(destino, ignore_errors=True)
            temporario.replace(destino)
            (destino / ".extraido.json").write_text(json.dumps(
                {"sha256": item["sha256"]}, ensure_ascii=False),
                encoding="utf-8")
        except Exception:
            shutil.rmtree(temporario, ignore_errors=True)
            raise

    def _garantir_estado(self):
        self.estado_dir.mkdir(parents=True, exist_ok=True)
        return self.estado_dir

    def _salvar_instalado(self, manifesto):
        self._garantir_estado()
        self._instalado_path.write_text(
            json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8")

    def _fazer_backup(self, manifesto_novo):
        """Guarda os arquivos atuais que serão trocados/removidos."""
        inst = self.instalado()
        if not inst:
            return
        backup = self.estado_dir / "backup"
        shutil.rmtree(backup, ignore_errors=True)
        (backup / "arquivos").mkdir(parents=True)
        for item in inst.get("arquivos", []):
            rel = caminho_seguro(item["caminho"])
            atual = self.jogo / rel
            if atual.exists():
                destino = backup / "arquivos" / rel
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(atual, destino)
        (backup / "instalado.json").write_text(
            json.dumps(inst, ensure_ascii=False, indent=2), encoding="utf-8")

    def rollback(self):
        backup = self.estado_dir / "backup"
        manifesto_antigo_path = backup / "instalado.json"
        if not manifesto_antigo_path.exists():
            raise RuntimeError("não há backup de versão anterior para voltar.")
        antigo = json.loads(manifesto_antigo_path.read_text(encoding="utf-8"))
        atuais = {i["caminho"] for i in (self.instalado() or {}).get("arquivos", [])}
        antigos = {i["caminho"] for i in antigo.get("arquivos", [])}
        for rel in atuais - antigos:  # arquivos que a versão nova trouxe
            alvo = self.jogo / caminho_seguro(rel)
            if alvo.exists():
                alvo.unlink()
        for item in antigo.get("arquivos", []):
            rel = caminho_seguro(item["caminho"])
            origem = backup / "arquivos" / rel
            if origem.exists():
                destino = self.jogo / rel
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(origem, destino)
        for item in antigo.get("arquivos", []):
            if item.get("extrair_para") and \
                    (self.jogo / caminho_seguro(item["caminho"])).exists():
                self._extrair_pacote(item)
        self.precisa_reiniciar = self.instalar_na_raiz()
        self._salvar_instalado(antigo)
        self.log(f"Rollback feito: voltou para {antigo['versao']}.")
        return antigo["versao"]

    # jogar ------------------------------------------------------------------
    def jogar(self):
        app = self.jogo / "app.py"
        if not app.exists():
            raise RuntimeError("o karaokê ainda não está instalado — atualize primeiro.")
        env = dict(os.environ)
        for pasta in (self.raiz / "ffmpeg", self.jogo / "ffmpeg"):
            if pasta.is_dir():
                env["PATH"] = str(pasta) + os.pathsep + env.get("PATH", "")
        self.log("Abrindo o Karaokê da Galera…")
        with self._log_jogo() as log:
            return subprocess.call([self._python(), str(app), "--abrir"],
                                   cwd=self.jogo, env=env,
                                   stdout=log, stderr=log, **SEM_CONSOLE)

    def abrir_como_jogar(self):
        """Guia "Como jogar" na janela do aplicativo (sem navegador)."""
        self.garantir_servidor()
        url = self._url_servidor() + "/#como-jogar"
        self.log("Abrindo o guia Como jogar na janela do aplicativo…")
        app = self.jogo / "app.py"
        with self._log_jogo() as log:
            subprocess.Popen([self._python(), str(app), "--janela", url],
                             cwd=self.jogo, stdout=log, stderr=log,
                             **SEM_CONSOLE)
        return url

    # conta (mora no host; o launcher só guarda o token da sessão) ----------
    @property
    def _conta_path(self):
        return self.estado_dir / "conta.json"

    def conta_salva(self):
        if self._conta_path.exists():
            try:
                return json.loads(self._conta_path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                return None
        return None

    def _url_servidor(self):
        return str(self.config.get("servidor")
                   or f"http://localhost:{self.config.get('porta', 8765)}").rstrip("/")

    def _python(self):
        # pythonw.exe = variante GUI, sem console. É ele que sobe o jogo.
        if os.name == "nt":
            for nome in ("pythonw.exe", "python.exe"):
                python = self.raiz / "python" / nome
                if python.exists():
                    return str(python)
            # rodando pelo .exe/pythonw, sys.executable já é sem console;
            # se for python.exe, troca pelo irmão pythonw.exe quando houver.
            atual = Path(sys.executable)
            irmao = atual.with_name("pythonw.exe")
            return str(irmao) if irmao.exists() else sys.executable
        python = self.raiz / "python" / "python3"
        return str(python) if python.exists() else sys.executable

    def _log_jogo(self):
        """Saída do jogo vai para arquivo, nunca para um console."""
        self._garantir_estado()
        return open(self.estado_dir / "jogo.log", "ab")

    def _servidor_responde(self):
        try:
            with urllib.request.urlopen(self._url_servidor() + "/api/info",
                                        timeout=2) as r:
                return r.status == 200
        except Exception:
            return False

    def garantir_servidor(self):
        """A conta mora no servidor do host: sobe ele se ainda não estiver de pé."""
        if self._servidor_responde():
            return
        app = self.jogo / "app.py"
        if not app.exists():
            raise RuntimeError("o karaokê ainda não está instalado — atualize primeiro.")
        porta = str(self.config.get("porta", 8765))
        subprocess.Popen([self._python(), str(app), "--porta", porta],
                         cwd=self.jogo,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         **SEM_CONSOLE)
        for _ in range(50):
            if self._servidor_responde():
                return
            time.sleep(0.2)
        raise RuntimeError("o servidor do karaokê não subiu para o login.")

    def _conta_api(self, rota, corpo=None):
        self.garantir_servidor()
        dados = json.dumps(corpo or {}).encode("utf-8")
        req = urllib.request.Request(
            self._url_servidor() + rota, data=dados,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                erro = json.loads(e.read().decode("utf-8")).get("erro")
            except Exception:
                erro = None
            raise RuntimeError(erro or f"o servidor respondeu {e.code}") from None

    def _salvar_conta(self, resposta):
        self._garantir_estado()
        salva = {"usuario": resposta["conta"]["usuario"],
                 "conta_token": resposta["conta_token"]}
        self._conta_path.write_text(json.dumps(salva, ensure_ascii=False),
                                    encoding="utf-8")
        return salva

    def criar_conta(self, usuario, senha):
        return self._salvar_conta(self._conta_api(
            "/api/conta/criar", {"usuario": usuario, "senha": senha}))

    def entrar_conta(self, usuario, senha):
        return self._salvar_conta(self._conta_api(
            "/api/conta/entrar", {"usuario": usuario, "senha": senha}))

    # fechar o jogo: aviso das músicas fixas da noite ---------------------
    def _api_sem_subir(self, rota, corpo=None):
        """GET (corpo None) ou POST no servidor, sem subir ele se estiver fora."""
        if not self._servidor_responde():
            return None
        if corpo is None:
            req = urllib.request.Request(self._url_servidor() + rota)
        else:
            req = urllib.request.Request(
                self._url_servidor() + rota,
                data=json.dumps(corpo).encode("utf-8"),
                headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return None

    def estado_fechar(self):
        """{'precisa_aviso': bool, ...} ou None se o servidor não está de pé."""
        return self._api_sem_subir("/api/fechar/estado")

    def decidir_fechar(self, salvar, encerrar=False):
        """Aplica a decisão do aviso: salvar mantém as músicas da noite no
        SSD para sempre; não salvar apaga as fixas pendentes (temporárias
        sempre saem)."""
        return self._api_sem_subir(
            "/api/fechar/decidir", {"salvar": bool(salvar),
                                    "encerrar": bool(encerrar)})

    def sair_conta(self):
        salva = self.conta_salva()
        if salva:
            try:
                self._conta_api("/api/conta/sair",
                                {"conta_token": salva.get("conta_token")})
            except Exception:
                pass  # sair localmente vale mesmo se o servidor estiver fora
            self._conta_path.unlink(missing_ok=True)


# ---------------------------------------------------------------- interface
def interface_grafica(launcher: Launcher):
    """Janelinha nos moldes do Clone Hero, mas bonita: tema escuro
    azul-marinho, tudo num quadradão só — botões em cima e o patch
    notes (novidades / alteradas / removidas) embaixo. Sem conta por
    enquanto (conta volta na fase online)."""
    import threading
    import tkinter as tk
    from tkinter import messagebox, ttk

    FUNDO, CARTAO, DESTAQUE = "#0a1128", "#14213d", "#2f6fed"
    CAMPO, BORDA, TEXTO, SUAVE = "#0d1730", "#24365e", "#eaf0ff", "#93a5cc"
    janela = tk.Tk()
    janela.title(NOME)
    janela.configure(bg=FUNDO)
    janela.geometry("860x620")
    janela.minsize(760, 540)
    for icone in (launcher.raiz / "karaoke.ico",
                  launcher.raiz / "exe" / "karaoke.ico"):
        if icone.exists():
            try:
                janela.iconbitmap(str(icone))
            except Exception:
                pass
            break
    # faixa dourada no topo, combinando com o ícone (microfone dourado)
    tk.Frame(janela, bg="#f2b705", height=5).pack(fill="x")

    def rotulo(pai, texto, tamanho=11, cor=TEXTO, negrito=False, **kw):
        return tk.Label(pai, text=texto, bg=pai["bg"], fg=cor,
                        font=("Segoe UI", tamanho, "bold" if negrito else "normal"),
                        **kw)

    def botao(pai, texto, comando, principal=False, dourado=False, fundo_proprio=None):
        # Atualizar é dourado com texto escuro: azul com texto apagado
        # (estado disabled) ficava ilegível.
        fundo = fundo_proprio or ("#f2b705" if dourado else (DESTAQUE if principal else CARTAO))
        frente = "#1a1400" if dourado else ("white" if principal else TEXTO)
        b = tk.Button(pai, text=texto, command=comando, relief="flat",
                      cursor="hand2", font=("Segoe UI", 12, "bold"),
                      bg=fundo, fg=frente,
                      activebackground="#ffd23f" if dourado else "#4a84f5",
                      activeforeground="#1a1400" if dourado else "white",
                      disabledforeground="#5c4a00" if dourado else "#c7d4f5",
                      borderwidth=0, highlightthickness=0,
                      padx=18, pady=10)
        b.bind("<Enter>", lambda _e: b.config(
            bg="#ffd23f" if dourado else "#4a84f5",
            fg="#1a1400" if dourado else "white"))
        b.bind("<Leave>", lambda _e: b.config(bg=fundo, fg=frente))
        return b


    # ---- quadradão único: título, botões em cima, patch embaixo
    corpo = tk.Frame(janela, bg=CARTAO, padx=22, pady=18)
    corpo.pack(fill="both", expand=True, padx=20, pady=(18, 6))

    rotulo(corpo, NOME, 24, negrito=True).pack(anchor="w")
    rotulo(corpo, "Cante com a galera, sem depender de vídeo genérico.",
           10, SUAVE).pack(anchor="w", pady=(2, 0))
    rotulo_versoes = rotulo(corpo, "", 11, SUAVE)
    rotulo_versoes.pack(anchor="w", pady=(2, 2))
    rotulo_atraso = rotulo(corpo, "", 11, "#ff5a5a", negrito=True,
                           wraplength=760, justify="left")
    rotulo_atraso.pack(anchor="w", pady=(0, 12))

    linha_acoes = tk.Frame(corpo, bg=CARTAO)
    linha_acoes.pack(fill="x", pady=(0, 12))
    btn_atualizar = botao(linha_acoes, "Jogo atualizado",
                          lambda: atualizar(), dourado=True)
    btn_atualizar.config(state="disabled")
    btn_atualizar.pack(side="left", fill="x", expand=True, padx=(0, 8))
    btn_jogar = botao(linha_acoes, "▶ Jogar", lambda: jogar(),
                      principal=True)
    btn_jogar.pack(side="left", fill="x", expand=True, padx=(0, 8))
    botao(linha_acoes, "Como jogar?",
          lambda: threading.Thread(target=launcher.abrir_como_jogar,
                                   daemon=True).start(), fundo_proprio="#24365e").pack(
        side="left", fill="x", expand=True)

    rotulo_status = rotulo(corpo, "", 11, wraplength=760, justify="left")
    rotulo_status.pack(anchor="w", pady=(0, 6))
    barra = ttk.Progressbar(corpo, mode="determinate")
    barra.pack(fill="x", pady=(0, 14))

    rotulo(corpo, "📋 Patch notes", 14, negrito=True).pack(anchor="w")
    texto_notas = tk.Text(corpo, bg=CARTAO, fg=TEXTO, relief="flat",
                          font=("Segoe UI", 11), wrap="word",
                          highlightthickness=0, cursor="arrow")
    texto_notas.pack(fill="both", expand=True, pady=(8, 0))
    texto_notas.tag_configure("titulo", font=("Segoe UI", 13, "bold"))
    texto_notas.tag_configure("secao", font=("Segoe UI", 12, "bold"),
                              foreground="#7db4ff", spacing1=10, spacing3=4)
    texto_notas.tag_configure("item", lmargin1=14, lmargin2=14, spacing3=3)

    rotulo(janela, COPYRIGHT, 8, SUAVE).pack(side="bottom", pady=8)

    estado = {"manifesto": None}

    def mostrar_notas(manifesto):
        secoes = patch_notes_do_manifesto(manifesto)
        texto_notas.config(state="normal")
        texto_notas.delete("1.0", "end")
        texto_notas.insert("end", f"Último patch — v{manifesto.get('versao', '?')}\n",
                           "titulo")
        if not any(secoes.values()):
            texto_notas.insert("end", "Sem notas neste patch.", "item")
        for secao, titulo in SECOES_PATCH:
            if secoes[secao]:
                texto_notas.insert("end", titulo + "\n", "secao")
                for item in secoes[secao]:
                    texto_notas.insert("end", f"• {item}\n", "item")
        texto_notas.config(state="disabled")

    def mostrar_versoes(publicada="…", manifesto=None):
        instalada = launcher.versao_instalada() or "não instalado"
        data_txt = formatar_data(data_publicacao(manifesto))
        rotulo_versoes.config(
            text=f"Instalado: {instalada}   ·   Publicado: {publicada}"
                 + (f" ({data_txt})" if data_txt else ""))
        # atrasada: vermelho embaixo, há quanto tempo
        tem = bool(manifesto and launcher.versao_instalada() and
                   versao_tupla(manifesto.get("versao", "0")) >
                   versao_tupla(launcher.versao_instalada()))
        atraso = texto_atraso(manifesto) if tem else ""
        rotulo_atraso.config(
            text=(f"⚠ Você está atrasado há {atraso} na atualização."
                  if atraso else
                  ("⚠ Há uma versão mais nova publicada." if tem else "")))

    def conferir():
        btn_atualizar.config(state="disabled", text="Conferindo…")
        rotulo_status.config(text="Conferindo se há atualização…")
        try:
            manifesto, tem = launcher.verificar()
        except Exception as e:  # sem internet, fonte fora do ar etc.
            btn_atualizar.config(state="normal", text="Atualizar")
            rotulo_status.config(text=f"Não consegui conferir atualizações ({e}). "
                                      "Clique em Atualizar para tentar de novo; "
                                      "você ainda pode jogar a versão instalada.")
            mostrar_versoes("?")
            instalado = launcher.instalado()
            if instalado:
                mostrar_notas(instalado)
            return
        estado["manifesto"] = manifesto
        estado["tem_atualizacao"] = tem
        mostrar_versoes(manifesto["versao"], manifesto)
        mostrar_notas(manifesto)
        if tem:
            btn_atualizar.config(state="normal", text="Atualizar")
            rotulo_status.config(
                text="Seu jogo está desatualizado. Deseja atualizar?")
            if messagebox.askyesno(
                    NOME, f"Seu jogo está desatualizado "
                          f"({launcher.versao_instalada() or '—'} → {manifesto['versao']}).\n"
                          "Deseja atualizar agora?"):
                atualizar()
        else:
            btn_atualizar.config(state="disabled", text="Jogo atualizado")
            rotulo_status.config(text="Você já está na versão mais nova. Bora cantar!")


    def reiniciar_launcher():
        rotulo_status.config(text="Atualizado! Reabrindo o launcher novo…")
        janela.update_idletasks()
        try:
            subprocess.Popen(
                [launcher._python(), str(launcher.raiz / "launcher.py")],
                cwd=launcher.raiz, **SEM_CONSOLE)
        except Exception:
            pass
        janela.destroy()

    def atualizar():
        # Clique sempre reconfere na fonte (nunca reutiliza manifesto
        # velho da abertura) e sempre dá feedback visível.
        btn_atualizar.config(state="disabled", text="Conferindo…")
        btn_jogar.config(state="disabled")
        rotulo_status.config(text="Conferindo se há atualização…")
        janela.update_idletasks()
        try:
            manifesto, tem = launcher.verificar()
        except Exception as e:
            btn_atualizar.config(state="normal", text="Atualizar")
            btn_jogar.config(state="normal")
            rotulo_status.config(
                text=f"Não consegui conferir atualizações ({e}). "
                     "Confira a internet e clique em Atualizar de novo.")
            return
        estado["manifesto"] = manifesto
        estado["tem_atualizacao"] = tem
        mostrar_versoes(manifesto["versao"], manifesto)
        mostrar_notas(manifesto)
        if not tem:
            btn_atualizar.config(state="disabled", text="Jogo atualizado")
            btn_jogar.config(state="normal")
            rotulo_status.config(
                text=f"Você já está na versão mais nova "
                     f"({manifesto['versao']}). Bora cantar!")
            return
        rotulo_status.config(
            text=f"Atualizando para {manifesto['versao']}…")

        def progresso(feitos, total, nome):
            barra.config(maximum=max(total, 1), value=feitos)
            rotulo_status.config(text=f"Baixando {nome} ({feitos}/{total})…")

        def trabalho():
            try:
                launcher.atualizar(estado["manifesto"], progresso=progresso)
                if launcher.precisa_reiniciar:
                    # launcher novo instalado na raiz: reinicia a janela
                    # para a tela nova valer já, sem fechar/abrir na mão.
                    janela.after(0, reiniciar_launcher)
                    return
                janela.after(0, lambda: (mostrar_versoes(estado["manifesto"]["versao"], estado["manifesto"]),
                                         btn_atualizar.config(state="disabled", text="Jogo atualizado"),
                                         rotulo_status.config(text="Atualizado! Bora cantar 🎤")))
            except Exception as e:
                janela.after(0, lambda: rotulo_status.config(
                    text=f"A atualização falhou e nada foi alterado: {e}"))
            finally:
                janela.after(0, lambda: btn_jogar.config(state="normal"))

        threading.Thread(target=trabalho, daemon=True).start()

    def jogar():
        manifesto = estado.get("manifesto")
        if manifesto and estado.get("tem_atualizacao"):
            # pode jogar na antiga, mas escolhendo conscientemente:
            # aviso claro do que a nova traz e por que a antiga é ruim
            atraso = texto_atraso(manifesto)
            data_txt = formatar_data(data_publicacao(manifesto))
            secoes = patch_notes_do_manifesto(manifesto)
            novidades = secoes["novidades"] + secoes["alteradas"]
            dialogo = tk.Toplevel(janela)
            dialogo.title("Versão desatualizada")
            dialogo.configure(bg=FUNDO)
            dialogo.transient(janela)
            dialogo.grab_set()
            caixa = tk.Frame(dialogo, bg=FUNDO, padx=22, pady=18)
            caixa.pack(fill="both", expand=True)
            rotulo(caixa, "⚠ Você vai jogar numa versão antiga", 16,
                   "#ff5a5a", negrito=True).pack(anchor="w")
            texto = (f"Instalada: {launcher.versao_instalada() or '—'}   ·   "
                     f"Publicada: {manifesto.get('versao', '?')}"
                     + (f" em {data_txt}" if data_txt else "")
                     + (f"\nVocê está atrasado há {atraso}." if atraso else "")
                     + "\n\nO que a versão nova acrescenta:\n"
                     + ("\n".join(f"• {n}" for n in novidades[:8])
                        if novidades else "• Melhorias e correções do patch.")
                     + "\n\nJogando na antiga você fica sem isso tudo, "
                       "pode bater em bugs já corrigidos e a noite pode "
                       "se comportar diferente do que a galera espera "
                       "(regras, telas e comandos mudam entre versões). "
                       "Atualizar baixa só os arquivos que mudaram e "
                       "não mexe nas suas músicas, contas nem favoritas.")
            rotulo(caixa, texto, 11, wraplength=520,
                   justify="left").pack(anchor="w", pady=(10, 16))
            linha = tk.Frame(caixa, bg=FUNDO)
            linha.pack(anchor="e")

            def continuar():
                dialogo.destroy()
                janela.destroy()
                launcher.jogar()

            def atualizar_e_ficar():
                dialogo.destroy()
                atualizar()

            botao(linha, "Continuar mesmo assim", continuar).pack(
                side="left", padx=(0, 8))
            botao(linha, "Atualizar", atualizar_e_ficar,
                  principal=True).pack(side="left", padx=(0, 8))
            botao(linha, "Cancelar", dialogo.destroy).pack(side="left")
            return
        janela.destroy()
        launcher.jogar()

    def mostrar_encerrando():
        """Janelinha imediata ao clicar no X: o jogador vê que está
        encerrando (a checagem/decisão pode demorar um pouquinho)."""
        aviso = tk.Toplevel(janela)
        aviso.title(NOME)
        aviso.configure(bg=FUNDO)
        aviso.transient(janela)
        aviso.resizable(False, False)
        aviso.protocol("WM_DELETE_WINDOW", lambda: None)
        rotulo(aviso, TEXTO_ENCERRANDO, 14, negrito=True).pack(padx=36, pady=24)
        aviso.update_idletasks()
        x = janela.winfo_x() + max(0, (janela.winfo_width() - aviso.winfo_width()) // 2)
        y = janela.winfo_y() + max(0, (janela.winfo_height() - aviso.winfo_height()) // 2)
        aviso.geometry(f"+{x}+{y}")
        aviso.lift()
        aviso.update()  # pinta na tela já, antes de qualquer espera
        return aviso

    def ao_fechar():
        aviso = mostrar_encerrando()
        try:
            # modo fixo: antes de fechar de vez, o aviso de salvar as músicas
            estado = launcher.estado_fechar()
            if estado and estado.get("precisa_aviso"):
                aviso.destroy()
                resposta = messagebox.askyesnocancel(
                    NOME,
                    "Você está saindo do jogo sem manter as músicas salvas "
                    "neste dispositivo.\n\n"
                    f"Deseja salvar as {estado.get('quantidade', 0)} música(s) "
                    f"tocadas hoje em:\n{estado.get('pasta_musicas', '')}\n\n"
                    "Sim = salvar para sempre neste SSD\n"
                    "Não = apagar as músicas de hoje\n"
                    "Cancelar = voltar ao jogo")
                if resposta is None:
                    return
                aviso = mostrar_encerrando()
                launcher.decidir_fechar(salvar=resposta)
        finally:
            try:
                aviso.destroy()
            except Exception:
                pass
        janela.destroy()

    janela.protocol("WM_DELETE_WINDOW", ao_fechar)

    mostrar_versoes()
    janela.after(300, conferir)
    janela.mainloop()


# ---------------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser(description="Launcher do Karaokê da Galera")
    ap.add_argument("comando", nargs="?", default="gui",
                    choices=["gui", "status", "verificar", "atualizar",
                             "novidades", "conta", "conta-criar",
                             "conta-entrar", "conta-sair",
                             "jogar", "como-jogar", "rollback", "fechar"])
    ap.add_argument("--usuario", default=None, help="usuário da conta")
    _aqui = Path(__file__).resolve().parent
    _raiz_padrao = _aqui.parent if (_aqui.name == "jogo" and
                                    ((_aqui.parent / "config.json").exists() or
                                     (_aqui.parent / "python").is_dir())) else _aqui
    ap.add_argument("--raiz", default=str(_raiz_padrao),
                    help="pasta da instalação (padrão: pasta do launcher)")
    ap.add_argument("--config", default=None, help="caminho do config.json")
    ap.add_argument("--sim", action="store_true",
                    help="confirma a atualização sem perguntar")
    ap.add_argument("--salvar", action="store_true",
                    help="fechar: salvar as músicas de hoje neste dispositivo")
    ap.add_argument("--nao-salvar", action="store_true",
                    help="fechar: apagar as músicas fixas de hoje")
    ap.add_argument("--encerrar", action="store_true",
                    help="fechar: também encerra o servidor do jogo")
    args = ap.parse_args()

    launcher = Launcher(Path(args.raiz), Path(args.config) if args.config else None)

    if args.comando == "gui":
        # Auto-cura: se jogo/launcher.py difere do da raiz (atualização
        # feita por launcher antigo), instala na raiz e reabre já novo.
        if not os.environ.get("KARAOKE_LAUNCHER_REINICIADO"):
            try:
                if launcher.instalar_na_raiz():
                    env = dict(os.environ, KARAOKE_LAUNCHER_REINICIADO="1")
                    subprocess.Popen(
                        [launcher._python(), str(launcher.raiz / "launcher.py")],
                        cwd=launcher.raiz, env=env, **SEM_CONSOLE)
                    return
            except Exception:
                pass  # nunca impedir abrir o launcher
        interface_grafica(launcher)
    elif args.comando == "status":
        manifesto, tem = launcher.verificar()
        data_txt = formatar_data(data_publicacao(manifesto))
        if data_txt:
            print(f"Última versão publicada em {data_txt}.")
        if tem and texto_atraso(manifesto):
            print(f"Você está atrasado há {texto_atraso(manifesto)} "
                  "na atualização.")
        print(f"Instalado: {launcher.versao_instalada() or 'não instalado'}")
        print(f"Publicado: {manifesto['versao']}")
        print("Há atualização disponível." if tem else "Já está na versão mais nova.")
    elif args.comando == "verificar":
        manifesto, tem = launcher.verificar()
        print(f"Publicado: {manifesto['versao']} · "
              + ("seu jogo está desatualizado." if tem else "tudo atualizado."))
    elif args.comando == "atualizar":
        manifesto, tem = launcher.verificar()
        if not tem and not args.sim:
            print(f"Já está na versão mais nova ({manifesto['versao']}).")
            return
        if not args.sim:
            resposta = input(
                f"Seu jogo está desatualizado "
                f"({launcher.versao_instalada() or '—'} → {manifesto['versao']}). "
                "Deseja atualizar? [s/N] ").strip().lower()
            if resposta not in ("s", "sim", "y", "yes"):
                print("Atualização cancelada.")
                return
        launcher.atualizar(manifesto)
    elif args.comando == "novidades":
        manifesto, _ = launcher.verificar()
        print(formatar_patch_notes(manifesto))
    elif args.comando == "conta":
        salva = launcher.conta_salva()
        print(f"Logado como {salva['usuario']} ⭐" if salva
              else "Ninguém logado neste launcher.")
    elif args.comando in ("conta-criar", "conta-entrar"):
        import getpass
        usuario = args.usuario or input("Usuário: ").strip()
        senha = getpass.getpass("Senha: ")
        try:
            salva = (launcher.criar_conta if args.comando == "conta-criar"
                     else launcher.entrar_conta)(usuario, senha)
        except RuntimeError as e:
            raise SystemExit(str(e)) from None
        print(f"Bem-vindo, {salva['usuario']}! ⭐")
    elif args.comando == "conta-sair":
        launcher.sair_conta()
        print("Você saiu da conta neste launcher.")
    elif args.comando == "jogar":
        raise SystemExit(launcher.jogar())
    elif args.comando == "como-jogar":
        launcher.abrir_como_jogar()
    elif args.comando == "rollback":
        launcher.rollback()
    elif args.comando == "fechar":
        estado = launcher.estado_fechar()
        if estado is None:
            print("O servidor do jogo não está de pé — nada a decidir aqui. "
                  "Se havia músicas pendentes, a decisão aparece ao abrir "
                  "o jogo de novo.")
            return
        if not estado.get("precisa_aviso"):
            print("Nenhuma música pendente de decisão. Pode fechar tranquilo 🌙")
            if args.encerrar:
                launcher.decidir_fechar(salvar=True, encerrar=True)
            return
        print("Você está saindo do jogo sem manter as músicas salvas neste "
              f"dispositivo ({estado.get('quantidade', 0)} música(s) de hoje "
              f"em {estado.get('pasta_musicas', '')}).")
        if args.salvar and args.nao_salvar:
            raise SystemExit("Use só um: --salvar ou --nao-salvar.")
        if not (args.salvar or args.nao_salvar):
            resposta = input("Deseja salvar as músicas tocadas hoje? [S/n] ")\
                .strip().lower()
            salvar = resposta not in ("n", "nao", "não", "no")
        else:
            salvar = args.salvar
        resultado = launcher.decidir_fechar(salvar=salvar,
                                            encerrar=args.encerrar)
        print("Músicas salvas para sempre neste dispositivo 🎶" if salvar
              else "Músicas de hoje apagadas. Até a próxima noite!")
        if resultado:
            print(f"Salvas: {len(resultado.get('salvas', []))} · "
                  f"apagadas: {len(resultado.get('apagadas', []))} · "
                  f"temporárias apagadas: "
                  f"{len(resultado.get('temporarias_apagadas', []))}")


if __name__ == "__main__":
    main()
