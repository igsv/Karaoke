#!/usr/bin/env python3
"""
Karaokê da Galera — servidor local caseiro.
Uso privado, em casa, com amigos na mesma rede Wi-Fi.

Somente biblioteca padrão do Python no servidor.
Dependências externas (ver requirements.txt): yt-dlp e segno (QR code).
Separação de vocal por IA (opcional, ver README): demucs.
"""
import base64
import argparse
import hashlib
import hmac
import io
import json
import math
import secrets
import os
import random
import re
import string
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
MEDIA = DATA / "media"  # legado (antes da biblioteca em Documentos); só migração

# pacote portable: dependências puras embutidas (ex.: segno do QR code)
for _pasta_deps in (ROOT / "vendor_app",
                    ROOT / "python" / "Lib" / "site-packages",
                    ROOT.parent / "python" / "Lib" / "site-packages"):
    if _pasta_deps.is_dir() and str(_pasta_deps) not in sys.path:
        sys.path.insert(0, str(_pasta_deps))
QUEUE_FILE = DATA / "fila.json"
HISTORY_FILE = DATA / "historico.json"
SESSION_FILE = DATA / "sessao.json"
USERS_FILE = DATA / "usuarios.json"
CONTAS_FILE = DATA / "contas.json"
RECORDES_FILE = DATA / "recordes.json"
PALCO_FILE = DATA / "palco.json"
PORT_PADRAO = 8765
VERSAO = "1.2.1.6"  # X.Y.Z do Igor: X = versão definitiva do jogo (1),
# Y = patch oficial/build publicado (0 — tudo que publicar agora é 1.0),
# Z = número interno de trabalho (0 após publicar). Versão publicada: 1.2.1.4 (2026-12-29, mute do mic + latência menor).

# pacote portable: ffmpeg embutido (pasta ffmpeg/) entra no PATH sozinho
_ffmpeg_local = ROOT / "ffmpeg"
if _ffmpeg_local.is_dir():
    os.environ["PATH"] = str(_ffmpeg_local) + os.pathsep + os.environ.get("PATH", "")


# ---------------------------------------------------------------------------
# Migração automática do launcher antigo (.bat) para o .exe (1.2.1)
#
# Limitação real: o launcher antigo só atualiza arquivos dentro de jogo/
# (o manifesto não pode escrever na pasta mãe). Então a atualização traz o
# .exe, o launcher novo e o ícone DENTRO de jogo/ (com hash no manifesto),
# e na primeira abertura o próprio jogo instala tudo na pasta mãe, cria o
# atalho na Área de Trabalho e aposenta o iniciar-launcher.bat. A pessoa
# abre pelo .bat uma última vez; daí em diante é só o .exe, sem console.
def _sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 256), b""):
            h.update(bloco)
    return h.hexdigest()


def _criar_atalho_windows(exe, pasta):
    """Atalho na Área de Trabalho via PowerShell oculto (sem console)."""
    desktop = Path.home() / "Desktop"
    if not desktop.is_dir():
        desktop = Path.home() / "Área de Trabalho"
    if not desktop.is_dir():
        return False
    atalho = desktop / "Karaokê da Galera.lnk"
    if atalho.exists():
        return True
    script = (
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut("
        f"'{atalho}');$s.TargetPath='{exe}';"
        f"$s.WorkingDirectory='{pasta}';"
        f"$s.IconLocation='{exe},0';$s.Save()")
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden",
             "-Command", script],
            capture_output=True, timeout=30,
            creationflags=0x08000000)  # CREATE_NO_WINDOW
        return atalho.exists()
    except Exception:
        return False


def _instalar_arquivo(origem, destino, registrar):
    """Copia origem->destino de forma robusta no Windows.

    Retorna True se destino ficou igual à origem. Nunca levanta:
    arquivo travado (ex.: .exe em uso/antivírus) não pode impedir os
    outros — foi assim que o launcher velho sobreviveu à 1.2.1.2.
    """
    try:
        if destino.exists() and _sha256(origem) == _sha256(destino):
            return True
    except Exception as e:
        registrar(f"{destino.name}: hash falhou {e!r}")
    temporario = destino.with_name(destino.name + ".novo")
    for tentativa in range(3):
        try:
            shutil.copyfile(origem, temporario)
            os.replace(temporario, destino)
            break
        except Exception as e:
            registrar(f"{destino.name}: tentativa {tentativa + 1} {e!r}")
            # destino travado: renomeia o velho para o lado (Windows
            # permite renomear arquivo em uso) e tenta de novo.
            try:
                velho = destino.with_name(destino.name + ".velho")
                if velho.exists():
                    velho.unlink()
                if destino.exists():
                    destino.rename(velho)
            except Exception as e2:
                registrar(f"{destino.name}: renomear velho {e2!r}")
            time.sleep(0.3)
    else:
        try:
            temporario.unlink()
        except Exception:
            pass
        return False
    try:
        ok = _sha256(origem) == _sha256(destino)
        registrar(f"{destino.name}: instalado, hash confere={ok}")
        return ok
    except Exception as e:
        registrar(f"{destino.name}: conferir hash {e!r}")
        return False


def instalar_exe_na_pasta_mae(raiz=None, forcar=False):
    """Instala launcher/.exe/ícone na pasta mãe. Retorna dict do que fez.

    Só age no layout do launcher (jogo/ dentro da pasta da instalação,
    com launcher.py e python/pythonw.exe ao lado). Fora disso (dev,
    portable solto) não faz nada. Cada arquivo é isolado e o
    launcher.py vai PRIMEIRO: se o .exe estiver travado, o launcher
    novo entra mesmo assim. Erros vão para .launcher/migracao.log
    (nunca silenciosos, nunca console).
    """
    raiz = Path(raiz or ROOT)
    mae = raiz.parent
    resultado = {"instalado": False, "atalho": False, "bat_aposentado": False,
                 "launcher": False, "erros": []}
    if not forcar and os.name != "nt":
        return resultado
    if not ((mae / "launcher.py").exists()
            or (mae / "python" / "pythonw.exe").exists()
            or (mae / "config.json").exists()):
        return resultado

    def registrar(msg):
        resultado["erros"].append(msg)
        try:
            pasta = mae / ".launcher"
            pasta.mkdir(exist_ok=True)
            with open(pasta / "migracao.log", "a", encoding="utf-8") as f:
                f.write(f"{VERSAO} {msg}\n")
        except Exception:
            pass

    cargas = [("launcher.py", "launcher.py"),
              ("karaoke.ico", "karaoke.ico"),
              ("Karaokê da Galera.exe", "Karaokê da Galera.exe"),
              ("Karaoke-da-Galera.exe", "Karaokê da Galera.exe")]
    vistos = set()
    for origem_nome, destino_nome in cargas:
        if destino_nome in vistos:
            continue
        origem, destino = raiz / origem_nome, mae / destino_nome
        if not origem.exists():
            continue
        vistos.add(destino_nome)
        if _instalar_arquivo(origem, destino, registrar):
            resultado["instalado"] = True
            if destino_nome == "launcher.py":
                resultado["launcher"] = True
    exe = mae / "Karaokê da Galera.exe"
    if exe.exists():
        try:
            if os.name == "nt":
                resultado["atalho"] = _criar_atalho_windows(exe, mae)
        except Exception as e:
            registrar(f"atalho: {e!r}")
        for nome in ("Karaoke-da-Galera.exe", "iniciar-launcher.bat"):
            antigo = mae / nome
            try:
                if antigo.exists() and antigo != exe:
                    antigo.unlink()
                    if nome.endswith(".bat"):
                        resultado["bat_aposentado"] = True
            except Exception as e:
                registrar(f"apagar {nome}: {e!r}")
        try:
            marcador = mae / ".launcher" / "exe-instalado.json"
            marcador.parent.mkdir(exist_ok=True)
            marcador.write_text(json.dumps(
                {"versao": VERSAO, **resultado}, ensure_ascii=False),
                encoding="utf-8")
        except Exception as e:
            registrar(f"marcador: {e!r}")
    return resultado


def garantir_vendor_app(raiz=None):
    """Extrai vendor_app.zip (janela do app) se faltar ou estiver velho.

    A release traz vendor_app como UM zip (asset único no GitHub, em vez
    de ~90 arquivos achatados). O launcher antigo (1.2.0) só copia o zip
    para jogo/; quem extrai na primeira abertura é o próprio jogo.
    Marcador com o sha256 do zip evita reextrair toda vez. Nunca levanta:
    se falhar, a janela cai no fallback (modo app/navegador).
    """
    raiz = Path(raiz or ROOT)
    pacote = raiz / "vendor_app.zip"
    destino = raiz / "vendor_app"
    if not pacote.exists():
        return {"extraido": False, "motivo": "sem vendor_app.zip"}
    try:
        hash_zip = _sha256(pacote)
        marcador = destino / ".extraido.json"
        if marcador.exists() and (destino / "webview" / "__init__.py").exists():
            try:
                if json.loads(marcador.read_text(encoding="utf-8")).get("sha256") == hash_zip:
                    return {"extraido": False, "motivo": "já extraído"}
            except Exception:
                pass
        temporario = raiz / "vendor_app.novo"
        shutil.rmtree(temporario, ignore_errors=True)
        temporario.mkdir(parents=True)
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
        (destino / ".extraido.json").write_text(
            json.dumps({"sha256": hash_zip, "versao": VERSAO},
                       ensure_ascii=False), encoding="utf-8")
        return {"extraido": True, "sha256": hash_zip}
    except Exception as e:
        shutil.rmtree(raiz / "vendor_app.novo", ignore_errors=True)
        return {"extraido": False, "motivo": repr(e)}


garantir_vendor_app()
# vendor_app pode ter acabado de ser extraído do zip: o sys.path do
# topo rodou antes de a pasta existir, então registra de novo — sem
# isto o import webview falhava e caía no Edge --app.
if (ROOT / "vendor_app").is_dir() and str(ROOT / "vendor_app") not in sys.path:
    sys.path.insert(0, str(ROOT / "vendor_app"))

try:
    instalar_exe_na_pasta_mae()  # síncrono: thread daemon podia morrer antes
except Exception:
    pass

DATA.mkdir(exist_ok=True)
MEDIA.mkdir(exist_ok=True)

_lock = threading.Lock()
_fila = []          # lista de dicts (músicas)
_historico = []     # histórico persistente de pedidos (sessões)
_sessao = None      # {'codigo': 'ABC123', 'criada_em': ts} ou None
_usuarios = []      # identidade persistente: token -> nome/dispositivo/tipo
_contas = []        # contas de verdade: usuário único + senha (hash) + favoritas
_contas_mtime = None
_recordes = {}      # estatísticas/recordes por conta_id (data/recordes.json)
_tocando_id = None  # música no palco agora (para voto de pular)
_votos_pular = set()  # tokens que votaram para pular a música atual
_pausado = False     # pausa do palco (host/moderador); congela a contagem
# Palco desprendido (ideia do Igor, 2026-12-24): notebook + TV. A janela
# desprendida (/palco) é quem TOCA o áudio; a principal só comanda
# (fila/QR/volumes/pausa/skip) — som num lugar só, sem duplicar.
# Heartbeat do "motor" do palco sincroniza fase/posição/contagem entre
# as janelas; fechou a desprendida, a principal retoma em ~6s.
_driver_palco = {"desprendido": False, "visto_em": 0, "fase": "livre",
                 "posicao": 0, "contagem_restante": 0, "musica_id": None}
_volumes_palco = {"inst": 100, "vocal": 0, "backing": 100}  # vocal mutado
_processando = False
_servidor = None    # servidor HTTP (para encerrar pela tela do host)


# ---------------------------------------------------------------- utilidades
def agora():
    return int(time.time())


def ip_local():
    """Descobre o IP da máquina na rede local (para o QR code)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def _salvar_json_seguro(caminho, dados, indent=1):
    """Grava JSON de forma atômica e NUNCA levanta exceção.

    Disco cheio/erro de escrita (fragilidade real do teste de
    2026-12-24) não pode derrubar o trabalhador de download nem o
    servidor: o estado continua valendo em memória, o erro vai para
    o stderr e a próxima gravação tenta de novo. Retorna True/False.
    """
    caminho = Path(caminho)
    tmp = caminho.with_suffix(".tmp")
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=indent),
                       encoding="utf-8")
        tmp.replace(caminho)
        return True
    except Exception as e:  # disco cheio, permissão, serialização...
        print(f"[karaoke] não consegui salvar {caminho.name}: {e}",
              file=sys.stderr)
        try:
            tmp.unlink()
        except OSError:
            pass
        return False

def salvar_fila():
    with _lock:
        return _salvar_json_seguro(QUEUE_FILE, _fila)


def carregar_fila():
    global _fila
    if QUEUE_FILE.exists():
        try:
            _fila = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
            for m in _fila:  # o que estava no meio do caminho volta pra fila
                if m.get("estado") in ("baixando", "separando", "detectando"):
                    m["estado"] = "aguardando"
                if m.get("estado") == "pronto" and m.get("pasta"):
                    try:  # faltou letra/capa/escala? completa depois
                        _marcar_metadados_pendentes(m)
                    except Exception:
                        pass
        except (ValueError, OSError):
            _fila = []


def salvar_historico():
    with _lock:
        return _salvar_json_seguro(HISTORY_FILE, _historico)


def carregar_historico():
    global _historico
    if HISTORY_FILE.exists():
        try:
            _historico = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            _historico = []


def registrar_historico(musica):
    entrada = {
        "id": musica["id"],
        "video_id": musica["video_id"],
        "titulo": musica.get("titulo") or "",
        "canal": musica.get("canal") or "",
        "duracao": musica.get("duracao"),
        "thumb": musica.get("thumb") or "",
        "quem": musica.get("quem") or "",
        "conta_id": musica.get("conta_id"),
        "sessao": musica.get("sessao"),
        "pedido_em": musica.get("criado_em") or agora(),
        "estado_final": "processando",
        "tocada_em": None,    # entrou no palco (começou a tocar)
        "cantada_em": None,   # terminou naturalmente (pular NÃO conta)
        "atualizada_em": agora(),
    }
    with _lock:
        _historico.append(entrada)
    salvar_historico()
    return entrada


def atualizar_historico(mid, **campos):
    achou = False
    with _lock:
        for e in _historico:
            if e.get("id") == mid:
                e.update(campos)
                e["atualizada_em"] = agora()
                achou = True
    if achou:
        salvar_historico()
    return achou


def salvar_sessao():
    with _lock:
        return _salvar_json_seguro(SESSION_FILE, _sessao, indent=None)


def carregar_sessao():
    global _sessao
    if SESSION_FILE.exists():
        try:
            _sessao = normalizar_sessao(json.loads(SESSION_FILE.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            _sessao = None


# ---------------------------------------------------------------- sessão local
# Decisões do Igor (2026-12-23): por enquanto SÓ local (host online é ideia
# futura marcada, não implementar agora). O host fica
# registrado como dono; a sessão tem nome; a entrada aparece só código, só
# QR Code ou os dois; limite de pessoas escolhido pelo host (mínimo 1, sem
# máximo — 0 ou negativo vira 1 automaticamente, sem crashar).
ENTRADAS_SESSAO = ("codigo", "qr", "ambos")
MODOS_ARQUIVOS = ("temporario", "fixo")


def normalizar_limite_pessoas(valor):
    """Limite de pessoas: mínimo 1, sem máximo; 0/negativo/inválido não crasha."""
    if valor is None or valor == "":
        return 20
    try:
        return max(1, int(float(valor)))
    except (TypeError, ValueError):
        return 20


def normalizar_limite_gb(valor):
    """Limite de gigas das músicas salvas; vazio/0/negativo = sem limite."""
    if valor is None or valor == "":
        return None
    try:
        gb = float(str(valor).replace(",", "."))
    except (TypeError, ValueError):
        return None
    return gb if gb > 0 else None


def normalizar_sessao(sessao):
    """Completa sessões antigas (só código) com os campos novos, sem perder nada."""
    if not isinstance(sessao, dict) or not sessao.get("codigo"):
        return None
    sessao.setdefault("nome", "")
    sessao.setdefault("dono_conta_id", None)
    sessao.setdefault("dono_usuario", None)
    if sessao.get("entrada") not in ENTRADAS_SESSAO:
        sessao["entrada"] = "ambos"
    if "limite_pessoas" in sessao and sessao["limite_pessoas"] is not None:
        sessao["limite_pessoas"] = normalizar_limite_pessoas(sessao["limite_pessoas"])
    else:
        sessao.setdefault("limite_pessoas", None)  # sessão antiga: sem limite
    if sessao.get("modo_arquivos") not in MODOS_ARQUIVOS:
        sessao["modo_arquivos"] = "fixo"
    sessao["limite_gb"] = normalizar_limite_gb(sessao.get("limite_gb"))
    sessao["permitir_importacao_setlist"] = bool(
        sessao.get("permitir_importacao_setlist"))
    return sessao


def participantes_da_sessao():
    """Convidados que entraram na sessão atual (o host/dono não ocupa vaga).

    Só o dono (conta que criou a sessão) fica fora da conta. Antes, todo
    mundo marcado "anfitriao" (quem um dia entrou pelo PC do host) também
    ficava fora, e a ocupação aparecia 0/20 mesmo com gente no painel.
    """
    if not _sessao:
        return []
    codigo = _sessao.get("codigo")
    dono = _sessao.get("dono_conta_id")
    return [u for u in _usuarios
            if u.get("sessao") == codigo
            and not (dono and u.get("conta_id") == dono)]


def erro_limite_pessoas(token, endereco):
    """Mensagem se a sala está cheia para um novo convidado; senão None."""
    if not _sessao or eh_host(endereco):
        return None
    limite = _sessao.get("limite_pessoas")
    if not limite:
        return None
    usuario = usuario_por_token(token)
    if usuario and usuario.get("sessao") == _sessao.get("codigo"):
        return None  # quem já entrou continua dentro, mesmo com a sala cheia
    if len(participantes_da_sessao()) >= limite:
        nome = _sessao.get("nome") or "da noite"
        return (f"a sala “{nome}” está cheia ({limite} "
                f"{'pessoa' if limite == 1 else 'pessoas'}) — "
                "peça para o host aumentar o limite")
    return None


def sessao_publica(sou_host):
    if not _sessao:
        return {"ativa": False, "eh_host": sou_host}
    entrada = _sessao.get("entrada") or "ambos"
    return {
        "ativa": True,
        "nome": _sessao.get("nome") or "",
        "dono": _sessao.get("dono_usuario"),
        "entrada": entrada,
        "mostrar_codigo": entrada in ("codigo", "ambos"),
        "mostrar_qr": entrada in ("qr", "ambos"),
        # o código só vai para a tela do PC (host); convidado nunca recebe
        "codigo": _sessao.get("codigo") if sou_host else None,
        "criada_em": _sessao.get("criada_em"),
        "limite_pessoas": _sessao.get("limite_pessoas"),
        "ocupacao": len(participantes_da_sessao()),
        "modo_arquivos": _sessao.get("modo_arquivos") or "fixo",
        "limite_gb": _sessao.get("limite_gb"),
        "permitir_importacao_setlist": bool(
            _sessao.get("permitir_importacao_setlist")),
        "pasta_musicas": str(pasta_musicas()) if sou_host else None,
        "eh_host": sou_host,
    }


# ---------------------------------------------------------------- usuários
def salvar_usuarios():
    with _lock:
        return _salvar_json_seguro(USERS_FILE, _usuarios)


def carregar_usuarios():
    global _usuarios
    if USERS_FILE.exists():
        try:
            _usuarios = json.loads(USERS_FILE.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            _usuarios = []


def usuario_por_token(token):
    token = str(token or "")
    if not token:
        return None
    for u in _usuarios:
        if u.get("token") == token:
            return u
    return None


def dispositivo_do_user_agent(ua):
    """Nome identificável do aparelho a partir do navegador, sem inventar modelo.

    Android costuma expor o modelo no user agent (ex.: SM-S911B); iPhone/iPad
    não expõem o modelo, então fica só o tipo + navegador.
    """
    ua = str(ua or "")
    navegador = ""
    for marca, nome in (("SamsungBrowser", "Samsung Internet"), ("Edg/", "Edge"),
                        ("Firefox", "Firefox"), ("Chrome", "Chrome"), ("Safari", "Safari")):
        if marca in ua:
            navegador = nome
            break
    m = re.search(r"Android [^;]*;\s*([^;)]+)", ua)
    if m:
        modelo = re.sub(r"\s+Build/.*$", "", m.group(1)).strip()
        if modelo and modelo.lower() not in ("k", "android"):
            return modelo
        return "Android" + (f" · {navegador}" if navegador else "")
    for aparelho in ("iPhone", "iPad"):
        if aparelho in ua:
            return aparelho + (f" · {navegador}" if navegador else "")
    if "Windows" in ua:
        return "PC Windows" + (f" · {navegador}" if navegador else "")
    if "Macintosh" in ua or "Mac OS" in ua:
        return "Mac" + (f" · {navegador}" if navegador else "")
    if "Linux" in ua:
        return "Linux" + (f" · {navegador}" if navegador else "")
    return navegador or "aparelho desconhecido"


def registrar_usuario(token, nome, dispositivo="", user_agent="", conta=None,
                      anfitriao=False):
    """Cria ou reconhece a pessoa pelo token do navegador (identidade persistente).

    Ao voltar pelo mesmo celular, é o mesmo usuário e o tipo
    (comum/moderador) é mantido. Nome e dispositivo são atualizados.
    Logado numa conta, o participante se liga a ela (conta_id) e o nome
    exibido passa a ser o usuário da conta.
    """
    if conta:
        nome = conta.get("usuario") or nome
    token = str(token or "").strip()
    if not token:
        return None
    nome = str(nome or "").strip()[:40]
    dispositivo = str(dispositivo or "").strip()[:60] or dispositivo_do_user_agent(user_agent)
    usuario = usuario_por_token(token)
    if usuario is None:
        usuario = {
            "id": uuid.uuid4().hex,
            "token": token,
            "nome": nome,
            "dispositivo": dispositivo,
            "tipo": "comum",
            "anfitriao": bool(anfitriao),
            "conta_id": conta.get("id") if conta else None,
            "criado_em": agora(),
            "visto_em": agora(),
            "sessao": _sessao.get("codigo") if _sessao else None,
        }
        with _lock:
            _usuarios.append(usuario)
    else:
        if nome:
            usuario["nome"] = nome
        if dispositivo:
            usuario["dispositivo"] = dispositivo
        if conta:
            usuario["conta_id"] = conta.get("id")
        if anfitriao:
            usuario["anfitriao"] = True
        usuario["visto_em"] = agora()
        if _sessao:
            usuario["sessao"] = _sessao.get("codigo")
    salvar_usuarios()
    recorde_visita_e_pico(usuario)  # visitante distinto + pico simultâneo
    if conta:
        entrada = garantir_recordes(conta)
        if entrada and _dia(agora()) not in entrada["noites"]:
            _marcar_noite(entrada)
            salvar_recordes()
    return usuario


def usuario_publico(u):
    """Como o usuário aparece no painel do host (sem o token secreto)."""
    nome = u.get("nome") or "Sem nome"
    dispositivo = u.get("dispositivo") or "aparelho desconhecido"
    # modelo do aparelho vira "S23 de Leo"; descrição genérica fica como está
    rotulo = dispositivo if "·" in dispositivo else f"{dispositivo} de {nome}"
    return {
        "id": u.get("id"),
        "nome": nome,
        "dispositivo": dispositivo,
        "dispositivo_rotulo": rotulo,
        "tipo": u.get("tipo") or "comum",
        "conta": next((c.get("usuario") for c in _contas
                       if c.get("id") == u.get("conta_id")), None),
        "online": agora() - (u.get("visto_em") or 0) <= 90,
        "criado_em": u.get("criado_em"),
        "visto_em": u.get("visto_em"),
        "sessao": u.get("sessao"),
    }


def eh_host(endereco):
    return endereco in ("127.0.0.1", "::1")


def pode_apagar(musica, token, endereco):
    """Host apaga qualquer uma; moderador também; comum só as próprias."""
    if eh_host(endereco):
        return True
    token = str(token or "")
    if token and musica.get("token") == token:
        return True
    usuario = usuario_por_token(token)
    return bool(usuario and usuario.get("tipo") == "moderador")


def pode_cantar(token, endereco):
    """Quem comanda o palco (host ou moderador) vê o botão Cantar na fila."""
    if eh_host(endereco):
        return True
    usuario = usuario_por_token(token)
    return bool(usuario and usuario.get("tipo") == "moderador")


def pode_embaralhar(token, endereco):
    """Shuffle da fila: só host ou moderador (comum não mexe na ordem)."""
    return pode_cantar(token, endereco)


def fundo_palco(musica):
    """Imagem de fundo do palco: capa do álbum salva na biblioteca
    (capa.jpg/capa.png) primeiro; sem capa, a arte buscada (iTunes);
    sem arte, a thumbnail do vídeo original. Nada disso: None (fundo
    escuro atual, sem erro)."""
    pasta = _pasta_segura(musica.get("pasta"))
    if pasta is not None:
        for nome in ("capa.jpg", "capa.png"):
            arquivo = pasta / nome
            try:
                if arquivo.is_file() and arquivo.stat().st_size > 0:
                    return f"/media/{musica['id']}/{nome}"
            except OSError:
                pass
    return musica.get("arte") or musica.get("thumb") or None


# ---------------------------------------------------------------- contas
# Conta de verdade (decisão do Igor, 2026-12-23): usuário único — qualquer
# caractere aceito, não pode repetir — + senha. Sem recuperação de senha por
# enquanto (plano futuro com e-mail). Nesta fase a conta mora no host (este
# PC), em data/contas.json, que o launcher nunca sobrescreve. O registro já
# nasce com id estável e origem "host-local" para, depois da migração ao
# GitHub, um servidor de contas global poder importar essas contas.
# Senha NUNCA em texto puro: pbkdf2-hmac-sha256 com salt por conta.
# Token de sessão da conta também é guardado só como hash (sha256).
PBKDF2_ITERACOES = 200_000
TOKEN_CONTA_VALIDADE = 90 * 24 * 3600  # 90 dias


def _hash_senha(senha, salt_hex):
    return hashlib.pbkdf2_hmac(
        "sha256", str(senha).encode("utf-8"),
        bytes.fromhex(salt_hex), PBKDF2_ITERACOES).hex()


def _hash_token(token):
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def salvar_contas():
    global _contas_mtime
    with _lock:
        if _salvar_json_seguro(CONTAS_FILE, _contas):
            try:
                _contas_mtime = CONTAS_FILE.stat().st_mtime
            except OSError:
                pass


def carregar_contas():
    global _contas, _contas_mtime
    if CONTAS_FILE.exists():
        try:
            _contas = json.loads(CONTAS_FILE.read_text(encoding="utf-8"))
            _contas_mtime = CONTAS_FILE.stat().st_mtime
            return
        except (ValueError, OSError):
            pass
    _contas, _contas_mtime = [], None


def _recarregar_contas_se_mudou():
    """Se outro processo (ex.: launcher) mexeu no arquivo, relê antes de usar."""
    try:
        mtime = CONTAS_FILE.stat().st_mtime if CONTAS_FILE.exists() else None
    except OSError:
        mtime = None
    if mtime != _contas_mtime:
        carregar_contas()


def conta_por_usuario(usuario):
    alvo = str(usuario or "").strip().casefold()
    if not alvo:
        return None
    for c in _contas:
        if str(c.get("usuario") or "").casefold() == alvo:
            return c
    return None


def conta_por_token(token):
    token = str(token or "")
    if not token:
        return None
    _recarregar_contas_se_mudou()
    alvo = _hash_token(token)
    for c in _contas:
        for t in c.get("tokens") or []:
            if hmac.compare_digest(t.get("hash") or "", alvo) \
                    and (t.get("expira_em") or 0) > agora():
                return c
    return None


def _novo_token_conta(conta):
    token = secrets.token_urlsafe(32)
    conta["tokens"] = [t for t in conta.get("tokens") or []
                       if (t.get("expira_em") or 0) > agora()]
    conta["tokens"].append({"hash": _hash_token(token), "criado_em": agora(),
                             "expira_em": agora() + TOKEN_CONTA_VALIDADE})
    salvar_contas()
    return token


def conta_publica(conta):
    """Conta como aparece para o dono dela (sem hash de senha nem tokens)."""
    return {
        "id": conta.get("id"),
        "usuario": conta.get("usuario"),
        "criado_em": conta.get("criado_em"),
        "favoritas": conta.get("favoritas") or [],
        "setlists": conta.get("setlists") or [],
    }


def criar_conta(usuario, senha):
    """Retorna (conta, token) ou levanta ValueError com a mensagem p/ a tela."""
    _recarregar_contas_se_mudou()
    usuario = str(usuario or "").strip()[:40]
    if not usuario:
        raise ValueError("escolha um nome de usuário")
    if len(str(senha or "")) < 4:
        raise ValueError("a senha precisa ter pelo menos 4 caracteres")
    if conta_por_usuario(usuario):
        raise ValueError("esse usuário já existe — escolha outro")
    salt = secrets.token_bytes(16).hex()
    conta = {
        "id": uuid.uuid4().hex,
        "usuario": usuario,
        "senha_salt": salt,
        "senha_hash": _hash_senha(senha, salt),
        "algoritmo": f"pbkdf2-hmac-sha256:{PBKDF2_ITERACOES}",
        "origem": "host-local",
        "criado_em": agora(),
        "favoritas": [],
        "setlists": [],
        "tokens": [],
    }
    with _lock:
        _contas.append(conta)
    salvar_contas()
    garantir_recordes(conta)  # recordes já nascem (reconstrói do histórico)
    return conta, _novo_token_conta(conta)


def entrar_conta(usuario, senha):
    """Retorna (conta, token) ou (None, None) se usuário/senha não conferem."""
    _recarregar_contas_se_mudou()
    conta = conta_por_usuario(usuario)
    if not conta:
        _hash_senha(senha or "", "00" * 16)  # mesmo custo: não vaza se existe
        return None, None
    if not hmac.compare_digest(_hash_senha(senha or "", conta["senha_salt"]),
                               conta["senha_hash"]):
        return None, None
    return conta, _novo_token_conta(conta)


def favorita_limpa(dados):
    video_id = str(dados.get("video_id") or "")
    if not re.fullmatch(r"[\w-]{6,20}", video_id):
        return None
    return {
        "video_id": video_id,
        "titulo": str(dados.get("titulo") or "")[:200],
        "canal": str(dados.get("canal") or "")[:120],
        "duracao": dados.get("duracao"),
        "thumb": str(dados.get("thumb") or "")
                 or f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
        "favoritada_em": agora(),
    }


# ---------------------------------------------------------------- setlists
# Pastinhas nomeadas de músicas na conta (ideia do Igor, 2026-12-24),
# ex.: "músicas do rolê de Natal". Guardam só a referência da música
# (video_id/título/canal/duração/thumbnail) — criar a pasta NÃO baixa
# nada; baixar só quando importar para uma sala que permita importação.
def musica_referencia_limpa(dados):
    ref = favorita_limpa(dados or {})
    if not ref:
        return None
    ref["adicionada_em"] = ref.pop("favoritada_em", agora())
    return ref


def setlist_por_id(conta, setlist_id):
    return next((sl for sl in conta.get("setlists") or []
                 if sl.get("id") == str(setlist_id or "")), None)


def criar_setlist(conta, nome):
    nome = str(nome or "").strip()[:80]
    if not nome:
        raise ValueError("dê um nome para a setlist (ex.: músicas do rolê de Natal)")
    conta.setdefault("setlists", [])
    if any(str(sl.get("nome") or "").casefold() == nome.casefold()
           for sl in conta["setlists"]):
        raise ValueError("você já tem uma setlist com esse nome")
    setlist = {"id": uuid.uuid4().hex, "nome": nome,
               "criada_em": agora(), "atualizada_em": agora(), "musicas": []}
    conta["setlists"].append(setlist)
    salvar_contas()
    return setlist


def adicionar_musica_fila(ref, quem, token, usuario, conta, origem=None):
    """Um pedido na fila (busca/favorita/setlist/histórico usam o mesmo
    caminho): entra aguardando e o trabalhador baixa em segundo plano."""
    musica = {
        "id": uuid.uuid4().hex,
        "sessao": _sessao["codigo"],
        "video_id": ref["video_id"],
        "titulo": ref.get("titulo") or "",
        "canal": ref.get("canal") or "",
        "duracao": ref.get("duracao"),
        "thumb": ref.get("thumb") or "",
        "quem": quem,
        "token": str(token or ""),
        "usuario_id": usuario.get("id") if usuario else None,
        "conta_id": conta.get("id") if conta else None,
        "origem": origem,
        "estado": "aguardando",
        "erro": None, "letra": None, "letra_info": None,
        "arte": None, "escala": None, "modo_separacao": None,
        "criado_em": agora(),
    }
    preparar_item_fila(musica)
    with _lock:
        _fila.append(musica)
    salvar_fila()
    registrar_historico(musica)
    recorde_pedido(conta, musica)
    return musica


# ---------------------------------------------------------------- recordes
# Estatísticas/recordes pessoais por conta (ideia do Igor, 2026-12-23):
# sessões criadas como host, contas/participantes diferentes que já
# entraram nas salas desse host, músicas cantadas, recorde de gente
# simultânea numa sala dele, músicas tocadas nas salas dele, maior
# sessão, noites jogadas e música mais pedida. É estatística, NÃO
# pontuação de karaokê (o Igor não quer sistema de pontuação).
# Regra do Igor (2026-12-23): TUDO só vale se a música for cantada
# até o final naturalmente — "cantadas", "tocadas nas salas" e
# "maior sessão" só contam música que terminou; pular (voto ou skip
# forçado) NÃO conta em nenhum dos três.
# Mora em data/recordes.json (o launcher nunca sobrescreve data/).
# Contas que já existiam: o que o histórico permite reconstruir
# (pedidos/cantadas/noites/música mais pedida, pelo nome ou conta_id)
# é reconstruído uma única vez e marcado como reconstruído; sessões
# criadas, visitantes e simultâneos não dá para reconstruir e começam
# do zero a partir daqui.
def salvar_recordes():
    with _lock:
        return _salvar_json_seguro(RECORDES_FILE, _recordes)


def carregar_recordes():
    global _recordes
    if RECORDES_FILE.exists():
        try:
            dados = json.loads(RECORDES_FILE.read_text(encoding="utf-8"))
            _recordes = dados if isinstance(dados, dict) else {}
            return
        except (ValueError, OSError):
            pass
    _recordes = {}


def conta_por_id(conta_id):
    if not conta_id:
        return None
    _recarregar_contas_se_mudou()
    return next((c for c in _contas if c.get("id") == conta_id), None)


def _dia(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts or agora()))


def _recordes_vazios():
    return {
        "sessoes_criadas": 0,
        "visitantes_contas": [],         # conta_ids distintos nas salas do host
        "visitantes_participantes": [],  # aparelhos/participantes distintos
        "musicas_cantadas": 0,
        "musicas_pedidas": 0,
        "musicas_tocadas_nas_salas": 0,
        "recorde_simultaneos": 0,
        "recorde_simultaneos_em": None,
        "recorde_simultaneos_sessao": None,
        "maior_sessao_musicas": 0,
        "sessao_atual_codigo": None,     # p/ contar a maior sessão em andamento
        "musicas_na_sessao_atual": 0,
        "noites": [],                    # datas distintas jogadas
        "pedidos_por_video": {},         # video_id -> {titulo, vezes}
        "reconstruido_do_historico": False,
        "criado_em": agora(),
    }


def garantir_recordes(conta):
    """Entrada de recordes da conta; na primeira vez, reconstrói do histórico.

    Chamar ANTES de registrar o evento atual no histórico, para o evento
    de agora não ser contado duas vezes (reconstrução + incremento).
    """
    if not conta:
        return None
    entrada = _recordes.get(conta.get("id"))
    if entrada is not None:
        return entrada
    entrada = _recordes_vazios()
    nome = str(conta.get("usuario") or "").casefold()
    for e in _historico:
        if e.get("conta_id"):
            if e["conta_id"] != conta.get("id"):
                continue
        elif str(e.get("quem") or "").casefold() != nome:
            continue
        entrada["musicas_pedidas"] += 1
        # Cantada = terminou naturalmente; pulada não conta em nenhum
        # contador. Histórico antigo (sem o campo cantada_em) não sabe
        # se terminou ou foi pulada no meio: a tocada que não consta
        # como pulada segue contando como cantada, como antes desta
        # regra. "Tocadas nas salas"/"maior sessão" não são
        # reconstruídas: o histórico antigo não guarda quem era o host
        # da sala, então esses dois começam do zero.
        if e.get("cantada_em") or (
                "cantada_em" not in e and e.get("tocada_em")
                and e.get("estado_final") != "pulada"):
            entrada["musicas_cantadas"] += 1
        for ts in (e.get("pedido_em"), e.get("tocada_em"),
                   e.get("cantada_em")):
            if ts and _dia(ts) not in entrada["noites"]:
                entrada["noites"].append(_dia(ts))
        video_id = e.get("video_id")
        if video_id:
            item = entrada["pedidos_por_video"].setdefault(
                video_id, {"titulo": e.get("titulo") or "", "vezes": 0})
            item["vezes"] += 1
            if e.get("titulo"):
                item["titulo"] = e["titulo"]
    if entrada["musicas_pedidas"]:
        entrada["reconstruido_do_historico"] = True
    with _lock:
        _recordes[conta["id"]] = entrada
    salvar_recordes()
    return entrada


def _marcar_noite(entrada, ts=None):
    dia = _dia(ts)
    if dia not in entrada["noites"]:
        entrada["noites"].append(dia)


def recorde_sessao_criada(conta):
    entrada = garantir_recordes(conta)
    if entrada:
        entrada["sessoes_criadas"] += 1
        _marcar_noite(entrada)
        salvar_recordes()


def recorde_pedido(conta, musica):
    entrada = garantir_recordes(conta)
    if not entrada:
        return
    entrada["musicas_pedidas"] += 1
    _marcar_noite(entrada)
    video_id = musica.get("video_id")
    if video_id:
        item = entrada["pedidos_por_video"].setdefault(
            video_id, {"titulo": musica.get("titulo") or "", "vezes": 0})
        item["vezes"] += 1
        if musica.get("titulo"):
            item["titulo"] = musica["titulo"]
    salvar_recordes()


def recorde_visita_e_pico(usuario):
    """Visitante novo nas salas do host + pico de gente simultânea.

    Chamado a cada entrada/heartbeat validado (registrar_usuario):
    conjuntos tornam a contagem idempotente, e o pico só sobe.
    """
    if not _sessao or not usuario:
        return
    dono = conta_por_id(_sessao.get("dono_conta_id"))
    if not dono:
        return
    entrada = garantir_recordes(dono)
    mudou = False
    eh_o_dono = usuario.get("conta_id") == dono.get("id") or (
        usuario.get("anfitriao") and not usuario.get("conta_id")
        and str(usuario.get("nome") or "").casefold()
        == str(dono.get("usuario") or "").casefold())
    if not eh_o_dono:
        if usuario.get("id") and usuario["id"] not in entrada["visitantes_participantes"]:
            entrada["visitantes_participantes"].append(usuario["id"])
            mudou = True
        conta_id = usuario.get("conta_id")
        if conta_id and conta_id not in entrada["visitantes_contas"]:
            entrada["visitantes_contas"].append(conta_id)
            mudou = True
    presentes = len(presentes_na_sessao())
    if presentes > entrada["recorde_simultaneos"]:
        entrada["recorde_simultaneos"] = presentes
        entrada["recorde_simultaneos_em"] = agora()
        entrada["recorde_simultaneos_sessao"] = _sessao.get("nome") or None
        mudou = True
    if mudou:
        salvar_recordes()


def recorde_musica_terminada(entrada_historico, musica_fila=None):
    """Música cantada ATÉ O FINAL: conta para quem pediu e para o host.

    Regra do Igor (2026-12-23): TUDO só vale se for cantada até o
    final — só deve ser chamado quando a música do palco termina
    naturalmente (fim da reprodução). Pular — por voto ou skip
    forçado — nunca chama isto, então não conta nem como "cantada"
    (quem pediu), nem em "tocadas nas salas"/"maior sessão" (host).
    A idempotência (recarregar/repetir não conta de novo) é garantida
    pelo campo cantada_em no histórico, checado antes de chamar.
    """
    mudou = False
    conta_id = (entrada_historico.get("conta_id")
                or (musica_fila or {}).get("conta_id"))
    cantor = conta_por_id(conta_id)
    if not cantor:  # pedido antigo, sem conta: casa pelo nome
        cantor = conta_por_usuario(entrada_historico.get("quem"))
    if cantor:
        entrada = garantir_recordes(cantor)
        entrada["musicas_cantadas"] += 1
        _marcar_noite(entrada)
        mudou = True
    # contadores do host: só música terminada na sessão atual dele
    if _sessao and entrada_historico.get("sessao") == _sessao.get("codigo"):
        dono = conta_por_id(_sessao.get("dono_conta_id"))
        if dono:
            entrada = garantir_recordes(dono)
            entrada["musicas_tocadas_nas_salas"] += 1
            if entrada.get("sessao_atual_codigo") != _sessao.get("codigo"):
                entrada["sessao_atual_codigo"] = _sessao.get("codigo")
                entrada["musicas_na_sessao_atual"] = 0
            entrada["musicas_na_sessao_atual"] += 1
            entrada["maior_sessao_musicas"] = max(
                entrada["maior_sessao_musicas"],
                entrada["musicas_na_sessao_atual"])
            _marcar_noite(entrada)
            mudou = True
    if mudou:
        salvar_recordes()


def recordes_publicos(conta):
    entrada = garantir_recordes(conta)
    mais_pedida = None
    for video_id, item in (entrada.get("pedidos_por_video") or {}).items():
        if not mais_pedida or item.get("vezes", 0) > mais_pedida["vezes"]:
            mais_pedida = {"video_id": video_id,
                           "titulo": item.get("titulo") or "",
                           "vezes": item.get("vezes", 0)}
    return {
        "sessoes_criadas": entrada["sessoes_criadas"],
        "visitantes_contas": len(entrada["visitantes_contas"]),
        "visitantes_participantes": len(entrada["visitantes_participantes"]),
        "musicas_cantadas": entrada["musicas_cantadas"],
        "musicas_pedidas": entrada["musicas_pedidas"],
        "musicas_tocadas_nas_salas": entrada["musicas_tocadas_nas_salas"],
        "recorde_simultaneos": entrada["recorde_simultaneos"],
        "recorde_simultaneos_em": entrada["recorde_simultaneos_em"],
        "recorde_simultaneos_sessao": entrada["recorde_simultaneos_sessao"],
        "maior_sessao_musicas": entrada["maior_sessao_musicas"],
        "noites_jogadas": len(entrada["noites"]),
        "favoritas_salvas": len(conta.get("favoritas") or []),
        "musica_mais_pedida": mais_pedida,
        "reconstruido_do_historico": bool(entrada["reconstruido_do_historico"]),
    }


# ---------------------------------------------------------------- palco / voto de pular
def salvar_palco():
    with _lock:
        return _salvar_json_seguro(
            PALCO_FILE,
            {"tocando_id": _tocando_id, "votos": sorted(_votos_pular),
             "pausado": _pausado},
            indent=None)


def carregar_palco():
    global _tocando_id, _pausado
    if PALCO_FILE.exists():
        try:
            dados = json.loads(PALCO_FILE.read_text(encoding="utf-8"))
            _tocando_id = dados.get("tocando_id")
            _votos_pular.update(dados.get("votos") or [])
            _pausado = bool(dados.get("pausado"))
        except (ValueError, OSError):
            _tocando_id = None


def presentes_na_sessao():
    codigo = _sessao.get("codigo") if _sessao else None
    if not codigo:
        return []
    return [u for u in _usuarios
            if u.get("sessao") == codigo and agora() - (u.get("visto_em") or 0) <= 90]


def maioria_para_pular():
    """Vote skip (regra do Igor, 2026-12-24): 60% dos presentes,
    sempre arredondando para cima — 3 presentes = 2 votos, 4 = 3,
    5 = 3, 6 = 4, 10 = 6. Substitui a maioria simples anterior."""
    presentes = len(presentes_na_sessao())
    return max(1, math.ceil(presentes * 0.6))


def estado_palco(token="", endereco=""):
    usuario = usuario_por_token(token)
    return {
        "tocando_id": _tocando_id,
        "votos": len(_votos_pular),
        "presentes": len(presentes_na_sessao()),
        "maioria": maioria_para_pular(),
        "meu_voto": str(token or "") in _votos_pular,
        "pode_forcar": eh_host(endereco) or bool(usuario and usuario.get("tipo") == "moderador"),
        # fluxo automático: sem botão Cantar; acabou uma, contagem de
        # 10s com capa/nome da próxima e play sozinho (tela do host).
        "pausado": _pausado,
        "pode_pausar": eh_host(endereco) or bool(
            usuario and usuario.get("tipo") == "moderador"),
        "contagem_segundos": 10,
        "votos_necessarios": maioria_para_pular(),
        "desprendido_ativo": bool(_driver_palco.get("desprendido")
                                  and agora() - (_driver_palco.get("visto_em") or 0) <= 6),
        "driver": dict(_driver_palco),
        "volumes": dict(_volumes_palco),
        "regra_voto": "60% dos presentes, arredondando para cima",
    }


def pular_atual():
    """Tira a música atual da fila e aponta o palco para a próxima. Retorna a próxima ou None."""
    global _tocando_id, _pausado
    atual = achar(_tocando_id) if _tocando_id else None
    proxima = None
    if atual:
        indice = _fila.index(atual)
        depois = _fila[indice + 1:]
        # próxima da fila, pronta ou não: a contagem espera ela ficar
        # pronta mostrando o estado, sem travar a noite
        proxima = depois[0] if depois else None
        with _lock:
            _fila.remove(atual)
        salvar_fila()
        atualizar_historico(atual["id"], estado_final="pulada")
        descartar_arquivos_item(atual)
    _tocando_id = proxima["id"] if proxima else None
    _votos_pular.clear()
    _pausado = False
    salvar_palco()
    if proxima and proxima.get("arquivo_excluido"):
        # a próxima era temporária excluída: baixa de novo para o palco
        proxima["estado"] = "aguardando"
        proxima["baixar_agora"] = True
        salvar_fila()
        acordar_trabalhador()
    if proxima:
        return {k: v for k, v in proxima.items() if k != "token"}
    return None


def avancar_atual():
    """Fim natural (ou erro) da música do palco: tira ela da fila e
    aponta para a próxima, que entra pela contagem de 10s no host.
    Não marca pulada — quem terminou já foi contado em /cantada."""
    global _tocando_id, _pausado
    atual = achar(_tocando_id) if _tocando_id else None
    proxima = None
    if atual:
        indice = _fila.index(atual)
        depois = _fila[indice + 1:]
        proxima = depois[0] if depois else None
        with _lock:
            _fila.remove(atual)
        salvar_fila()
        descartar_arquivos_item(atual)
    elif _fila:
        proxima = _fila[0]
    _tocando_id = proxima["id"] if proxima else None
    _votos_pular.clear()
    _pausado = False
    salvar_palco()
    if proxima and proxima.get("arquivo_excluido"):
        proxima["estado"] = "aguardando"
        proxima["baixar_agora"] = True
        salvar_fila()
    acordar_trabalhador()  # próximas duas engatilham em segundo plano
    if proxima:
        return {k: v for k, v in proxima.items() if k != "token"}
    return None


def gerar_codigo_sessao():
    # formato do exemplo do Igor: 3 letras + 3 dígitos (ABC123), 6 caracteres
    letras = "".join(random.choices(string.ascii_uppercase, k=3))
    digitos = "".join(random.choices(string.digits, k=3))
    return letras + digitos


def erro_sessao(dados):
    """None se o código confere com a sessão atual; senão, a mensagem de erro."""
    if not _sessao:
        return "o dono da festa precisa clicar em 'Criar nova sessão' primeiro"
    codigo = str(dados.get("codigo") or "").strip().upper()
    if codigo != _sessao.get("codigo"):
        return "código de sessão inválido — confira o código na tela do PC"
    return None


def achar(mid):
    for m in _fila:
        if m["id"] == mid:
            return m
    return None


# No Windows, nenhum processo filho (ffmpeg/yt-dlp) pode abrir console:
# o Igor não quer cmd aparecendo nunca. CREATE_NO_WINDOW garante isso
# mesmo rodando a partir do .exe/pythonw (subsistema GUI).
_SEM_CONSOLE = {"creationflags": 0x08000000} if os.name == "nt" else {}


def rodar(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True,
                          timeout=timeout, **_SEM_CONSOLE)


def tem_comando(nome):
    return shutil.which(nome) is not None


def ytdlp_cmd():
    """yt-dlp instalado como comando ou como módulo do Python atual."""
    if tem_comando("yt-dlp"):
        return ["yt-dlp"]
    return [sys.executable, "-m", "yt_dlp"]


def http_json(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "KaraokeDaGalera/1.0 (uso caseiro)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# ---------------------------------------------------------------- busca YouTube
def buscar_youtube(termo, limite=5):
    cmd = ytdlp_cmd() + [
        "--flat-playlist", "--dump-single-json", "--no-warnings",
        f"ytsearch{limite}:{termo}",
    ]
    p = rodar(cmd, timeout=60)
    if p.returncode != 0:
        raise RuntimeError("yt-dlp falhou na busca: " + (p.stderr or "")[-300:])
    dados = json.loads(p.stdout)
    resultados = []
    for e in dados.get("entries") or []:
        if not e or not e.get("id"):
            continue
        resultados.append({
            "video_id": e["id"],
            "titulo": e.get("title") or "(sem título)",
            "canal": e.get("channel") or e.get("uploader") or "",
            "duracao": e.get("duration"),
            "thumb": f"https://i.ytimg.com/vi/{e['id']}/mqdefault.jpg",
        })
    return resultados


# ---------------------------------------------------------------- letra (LRCLib)
# Título sujo de YouTube (fragilidade real do teste de 2026-12-24):
# "Fresno - We'll Fight Together (sua alegria foi cancelada |||||)",
# "Like a Stone | Lyrics", "Legião Urbana · Tempo perdido",
# "Pitty - Máscara (Deck)" quebravam a separação artista/música e a
# letra/capa não vinham. A limpeza tira sufixos de ruído (parênteses/
# colchetes no fim, trecho depois de "|" quando é ruído, official
# video/lyrics/clipe/ao vivo/remaster...) sem apagar o miolo do título,
# e a busca tenta combinações (artista+música, canal como artista, só
# música) ranqueando os candidatos — até 5 letras candidatas ficam
# guardadas na música para trocar na hora no palco (pedido do Igor).
_RUIDO_TITULO = (
    "official video", "official audio", "official music video",
    "video oficial", "clipe oficial", "audio oficial", "lyric video",
    "lyrics video", "official lyric", "official lyrics", "lyrics",
    "lyric", "letra", "visualizer", "official visualizer", "karaoke",
    "instrumental", "ao vivo", "live", "remaster", "remastered",
    "remasterizado", "hd", "4k", "8k", "full hd", "video", "audio",
    "clipe", "official", "oficial", "vevo", "topic",
)
_CANAIS_GENERICOS = {
    "lyrics", "lyric", "music", "musica", "official", "oficial",
    "vevo", "topic", "karaoke", "audio", "video", "records",
    "som livre", "deck",
}
MAX_CANDIDATAS_LETRA = 5


def _normalizar_texto(texto):
    """Minúsculas, sem acento/pontuação — para comparar nomes."""
    t = unicodedata.normalize("NFKD", str(texto or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def _eh_ruido(segmento):
    n = _normalizar_texto(segmento)
    if not n:
        return True
    if n in _RUIDO_TITULO:
        return True
    # "official video hd", "lyric video oficial" etc.: só palavras de ruído
    palavras_ruido = set()
    for frase in _RUIDO_TITULO:
        palavras_ruido.update(frase.split())
    return all(p in palavras_ruido for p in n.split())


def _limpar_ruido(titulo, remover_sufixos=True):
    t = str(titulo or "").strip()
    t = re.sub(r"#\S+", " ", t)  # hashtags
    # grupos (parênteses/colchetes) com ruído, em qualquer posição
    def _grupo(m):
        return " " if _eh_ruido(m.group(1)) or any(
            frase in _normalizar_texto(m.group(1))
            for frase in ("official", "oficial", "lyric", "clipe",
                          "remaster", "visualizer")) else m.group(0)
    t = re.sub(r"[\(\[]([^\(\)\[\]]*)[\)\]]", _grupo, t)
    if remover_sufixos:
        # sufixo entre parênteses/colchetes no fim: "(Deck)",
        # "(sua alegria foi cancelada |||||)", "(feat. ...)" — para
        # buscar letra/capa ele só atrapalha; o título original fica
        # como combinação reserva em candidatos_artista_musica().
        while True:
            novo = re.sub(r"\s*[\(\[][^\(\)\[\]]*[\)\]]\s*$", "", t).strip()
            if novo == t:
                break
            t = novo
    # trecho depois de "|": cai se for ruído ("| Lyrics"); se não for,
    # fica para separar_artista_musica tratar como separador
    if "|" in t:
        partes = [p.strip() for p in t.split("|")]
        partes = [p for p in partes if p and not _eh_ruido(p)]
        t = " | ".join(partes)
    # sufixo depois de " - " quando é ruído: "- Official Video"
    while " - " in t:
        antes, _, depois = t.rpartition(" - ")
        if _eh_ruido(depois):
            t = antes.strip()
        else:
            break
    t = re.sub(r"\s+", " ", t).strip(" -–—·•|")
    return t


def limpar_titulo(titulo):
    """Tira ruído comum de título de YouTube: (Official Video), [HD],
    sufixo entre parênteses, "| Lyrics", etc. — sem apagar o miolo."""
    return _limpar_ruido(titulo, remover_sufixos=True)


def limpar_canal(canal):
    """Nome do canal como artista candidato: sem ' - Topic', VEVO etc."""
    c = str(canal or "").strip()
    c = re.sub(r"\s*[-–—]\s*topic\s*$", "", c, flags=re.I)
    c = re.sub(r"(?i)\bvevo\s*$", "", c).strip()
    c = re.sub(r"(?i)vevo$", "", c).strip()  # "FresnoVEVO" -> "Fresno"
    c = re.sub(r"(?i)\s+(official|oficial)\s*$", "", c).strip()
    if _normalizar_texto(c) in _CANAIS_GENERICOS:
        return ""
    return c


_SEPARADORES_TITULO = re.compile(r"\s+[-–—·•]\s+")


def separar_artista_musica(titulo, canal=""):
    """(artista, música) a partir do título do vídeo.

    Aceita "-", "–", "—", "·", "•" e "|" como separadores. Sem
    separador, o canal vira o artista candidato ("Like a Stone |
    Lyrics" no canal Audioslave -> Audioslave / Like a Stone).
    """
    t = limpar_titulo(titulo)
    if " | " in t:
        partes = [p.strip() for p in t.split(" | ") if p.strip()]
        if len(partes) >= 2:
            return limpar_canal(partes[0]), limpar_titulo(" | ".join(partes[1:]))
        t = partes[0] if partes else t
    m = _SEPARADORES_TITULO.search(t)
    if m:
        artista = limpar_canal(t[:m.start()])
        musica = limpar_titulo(t[m.end():])
        if artista and musica:
            return artista, musica
    return limpar_canal(canal), t


def candidatos_artista_musica(titulo, canal=""):
    """Combinações (artista, música) para tentar, da melhor para a reserva.

    Inclui o título sem a limpeza de sufixo (parte legítima entre
    parênteses não se perde) e a forma invertida por último.
    """
    artista, musica = separar_artista_musica(titulo, canal)
    canal_limpo = limpar_canal(canal)
    # música "original": só ruído óbvio fora, sufixo entre parênteses fica
    bruto = _limpar_ruido(titulo, remover_sufixos=False)
    musica_original = bruto
    m = _SEPARADORES_TITULO.search(bruto)
    if m:
        musica_original = bruto[m.end():].strip()
    elif " | " in bruto:
        musica_original = bruto.split(" | ")[-1].strip()
    combinacoes = [
        (artista, musica),
        (canal_limpo, musica),
        ("", musica),
        (artista, musica_original),
        (canal_limpo, musica_original),
        ("", musica_original),
        ("", limpar_titulo(titulo)),
        (musica, artista),  # título invertido "Música - Artista"
    ]
    saida, vistos = [], set()
    for a, mu in combinacoes:
        a, mu = (a or "").strip(), (mu or "").strip()
        chave = (_normalizar_texto(a), _normalizar_texto(mu))
        if mu and chave not in vistos and chave[0] != chave[1]:
            vistos.add(chave)
            saida.append((a, mu))
    return saida


def _similaridade(a, b):
    """0..1 entre dois nomes normalizados (exato, contém, palavras)."""
    na, nb = _normalizar_texto(a), _normalizar_texto(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if na in nb or nb in na:
        return 0.8
    pa, pb = set(na.split()), set(nb.split())
    if not pa or not pb:
        return 0.0
    return len(pa & pb) / max(len(pa), len(pb))


def _pontuar_candidata_letra(c, artista, musica, duracao=None):
    pontos = 50 * _similaridade(c.get("musica"), musica)
    if artista:
        pontos += 40 * _similaridade(c.get("artista"), artista)
    else:
        pontos += 10
    try:
        dur_c = float(c.get("duracao") or 0)
        dur_m = float(duracao or 0)
    except (TypeError, ValueError):
        dur_c = dur_m = 0
    if dur_c and dur_m:
        diferenca = abs(dur_c - dur_m)
        if diferenca <= 3:
            pontos += 20
        elif diferenca <= 10:
            pontos += 10
        elif diferenca > 45:
            pontos -= 20
    return pontos


def _deduplicar_candidatas(candidatas):
    """Sem repetir a mesma letra: LRCLib devolve muita duplicata."""
    saida, vistos = [], set()
    for c in candidatas:
        texto = c.get("sincronizada") or ""
        chave = (c.get("id") or
                 hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16])
        chave_texto = hashlib.sha256(
            re.sub(r"\s+", " ", texto).strip().encode("utf-8")).hexdigest()
        if chave in vistos or chave_texto in vistos:
            continue
        vistos.add(chave)
        vistos.add(chave_texto)
        saida.append(c)
    return saida


def buscar_letra(artista, musica, duracao=None):
    """Candidatas do LRCLib com letra sincronizada, ranqueadas.

    Tenta artista+música, busca livre e só a música, parando quando
    aparece candidata boa o bastante. Retorna até 8 (quem guarda na
    música fica com as 5 melhores).
    """
    artista = limpar_canal(artista)
    musica = limpar_titulo(musica)
    if not musica:
        return []
    tentativas = []
    if artista:
        tentativas.append({"artist_name": artista, "track_name": musica})
        tentativas.append({"q": f"{artista} {musica}"})
    tentativas.append({"q": musica})
    candidatas = []
    for params in tentativas:
        url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(params)
        try:
            dados = http_json(url)
        except Exception:
            dados = []
        for d in dados or []:
            if d.get("syncedLyrics"):
                candidatas.append({
                    "id": d.get("id"),
                    "artista": d.get("artistName"),
                    "musica": d.get("trackName"),
                    "album": d.get("albumName"),
                    "duracao": d.get("duration"),
                    "sincronizada": d["syncedLyrics"],
                })
        candidatas = _deduplicar_candidatas(candidatas)
        candidatas.sort(
            key=lambda c: _pontuar_candidata_letra(c, artista, musica, duracao),
            reverse=True)
        if candidatas and _pontuar_candidata_letra(
                candidatas[0], artista, musica, duracao) >= 70:
            break
    return candidatas[:8]


def buscar_letra_para_musica(titulo, canal="", duracao=None):
    """Letra para uma música da fila, tentando as combinações do título.

    Retorna até 5 candidatas ranqueadas (a melhor primeiro, já é a
    aplicada por padrão; as outras ficam guardadas para trocar na
    hora no palco, sem baixar de novo).
    """
    melhor = []
    melhor_pontos = -1
    for artista, musica in candidatos_artista_musica(titulo, canal)[:6]:
        try:
            candidatas = buscar_letra(artista, musica, duracao)
        except TypeError:  # dublês de teste antigos: (artista, musica)
            candidatas = buscar_letra(artista, musica)
        if not candidatas:
            continue
        pontos = _pontuar_candidata_letra(
            candidatas[0], artista, musica, duracao)
        if pontos > melhor_pontos:
            melhor, melhor_pontos = candidatas, pontos
        if pontos >= 70:
            break
    return _deduplicar_candidatas(melhor)[:MAX_CANDIDATAS_LETRA]


def aplicar_candidatas_letra(musica, candidatas, indice=0):
    """Guarda até 5 candidatas na música e aplica a escolhida."""
    candidatas = _deduplicar_candidatas(
        [c for c in (candidatas or []) if c.get("sincronizada")]
    )[:MAX_CANDIDATAS_LETRA]
    musica["letra_candidatas"] = candidatas
    if candidatas:
        indice = max(0, min(int(indice or 0), len(candidatas) - 1))
        musica["letra_indice"] = indice
        escolhida = candidatas[indice]
        musica["letra"] = escolhida["sincronizada"]
        musica["letra_info"] = (f"{escolhida.get('artista') or ''} — "
                                f"{escolhida.get('musica') or ''}").strip(" —")
    else:
        musica["letra_indice"] = 0
    return candidatas


def candidatas_da_musica(musica_ou_meta):
    """Candidatas guardadas; música antiga só com letra vira 1 candidata."""
    candidatas = [c for c in (musica_ou_meta.get("letra_candidatas") or [])
                  if isinstance(c, dict) and c.get("sincronizada")]
    if candidatas:
        return candidatas[:MAX_CANDIDATAS_LETRA]
    if musica_ou_meta.get("letra"):
        info = musica_ou_meta.get("letra_info") or ""
        artista, _, nome = info.partition(" — ")
        return [{"id": None, "artista": artista or None,
                 "musica": nome or None, "album": None, "duracao": None,
                 "sincronizada": musica_ou_meta["letra"]}]
    return []


# ---------------------------------------------------------------- arte (iTunes)
def buscar_arte(termo):
    """Capas no iTunes. Busca por música (entity=song) primeiro: por
    álbum, "Fresno We'll Fight Together" e "Pitty Máscara" voltavam
    vazios e "Audioslave Like a Stone" trazia capa de cover alheio."""
    termo = str(termo or "").strip()
    if not termo:
        return []
    for entity, country in (("song", None), ("album", None),
                            ("song", "BR"), ("album", "BR")):
        params = {"term": termo, "media": "music", "entity": entity,
                  "limit": 8}
        if country:
            params["country"] = country
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(params)
        try:
            dados = http_json(url)
        except Exception:
            continue
        saida = []
        for r in dados.get("results", []):
            arte = r.get("artworkUrl100", "")
            if arte:
                saida.append({
                    "album": r.get("collectionName"),
                    "artista": r.get("artistName"),
                    "musica": r.get("trackName"),
                    "arte": arte.replace("100x100", "1200x1200"),
                    "arte_pequena": arte,
                })
        if saida:
            return saida
    return []


def buscar_arte_para_musica(titulo, canal=""):
    """Capa para uma música da fila, tentando as combinações do título
    e preferindo resultado cujo artista/música conferem (capa errada
    de cover é pior que thumbnail do vídeo)."""
    combinacoes = candidatos_artista_musica(titulo, canal)
    artista_ref = combinacoes[0][0] if combinacoes else ""
    musica_ref = combinacoes[0][1] if combinacoes else ""
    termos = []
    for a, mu in combinacoes[:4]:
        termos.append(f"{a} {mu}".strip())
    termos.append(musica_ref)
    melhor, melhor_pontos = [], -1
    vistos = set()
    for termo in termos:
        chave = _normalizar_texto(termo)
        if not termo or chave in vistos:
            continue
        vistos.add(chave)
        resultados = buscar_arte(termo)
        if not resultados:
            continue
        def pontos(r):
            p = 0.0
            if artista_ref:
                p += 50 * _similaridade(r.get("artista"), artista_ref)
            if r.get("musica"):
                p += 40 * _similaridade(r.get("musica"), musica_ref)
            p += 10 * _similaridade(r.get("album"), musica_ref)
            return p
        resultados.sort(key=pontos, reverse=True)
        if pontos(resultados[0]) > melhor_pontos:
            melhor, melhor_pontos = resultados, pontos(resultados[0])
        if melhor_pontos >= 50:
            break
    # sem conferir artista nem música, não inventa capa: fica a thumb
    return melhor if melhor_pontos >= 25 else []


# ---------------------------------------------------------------- nota / escala
NOTAS = ["Dó", "Dó#", "Ré", "Ré#", "Mi", "Fá", "Fá#", "Sol", "Sol#", "Lá", "Lá#", "Si"]
# Perfis de Krumhansl-Schmuckler
PERFIL_MAIOR = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
PERFIL_MENOR = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]


def _correlacao(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((a[i] - ma) * (b[i] - mb) for i in range(n))
    da = sum((x - ma) ** 2 for x in a) ** 0.5
    db = sum((x - mb) ** 2 for x in b) ** 0.5
    return num / (da * db) if da and db else 0.0


def _escala_do_croma(croma):
    melhor, rotulo = -2, None
    for tonica in range(12):
        rot = [croma[(tonica + i) % 12] for i in range(12)]
        for perfil, modo in ((PERFIL_MAIOR, "maior"), (PERFIL_MENOR, "menor")):
            c = _correlacao(rot, perfil)
            if c > melhor:
                melhor, rotulo = c, f"{NOTAS[tonica]} {modo}"
    return rotulo


def detectar_escala(arquivo_wav):
    """Detecta tom/escala. Usa librosa se houver; senão, croma via FFT (numpy)."""
    try:
        import librosa  # opcional
        y, sr = librosa.load(str(arquivo_wav), sr=22050, mono=True, duration=120)
        croma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(axis=1).tolist()
        return _escala_do_croma(croma)
    except Exception:
        pass
    try:
        import wave as wavemod
        import numpy as np
        with wavemod.open(str(arquivo_wav), "rb") as w:
            sr, n, canais, largura = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
            bruto = w.readframes(min(n, sr * 120))
        if largura != 2:
            return None
        audio = np.frombuffer(bruto, dtype=np.int16).astype(float)
        if canais > 1:
            audio = audio.reshape(-1, canais).mean(axis=1)
        croma = np.zeros(12)
        janela = 4096
        for inicio in range(0, len(audio) - janela, janela * 4):
            trecho = audio[inicio:inicio + janela] * np.hanning(janela)
            espectro = np.abs(np.fft.rfft(trecho))
            freqs = np.fft.rfftfreq(janela, 1 / sr)
            for f, mag in zip(freqs, espectro):
                if 50 <= f <= 2000 and mag > 0:
                    midi = int(round(69 + 12 * np.log2(f / 440.0)))
                    croma[midi % 12] += mag
        if croma.sum() == 0:
            return None
        return _escala_do_croma((croma / croma.sum()).tolist())
    except Exception:
        return None


# ---------------------------------------------------------------- biblioteca de músicas
# Decisões do Igor (2026-12-23): as músicas moram em Documentos, na pasta
# "Músicas Karaokê", cada uma numa pastinha com o nome/título do vídeo e
# todos os arquivos dela dentro (original, instrumental, vocal, letra, capa).
# Dois modos, escolhidos pelo host ao criar a sala:
# - temporário: baixa, toca, repetir a mesma não rebaixa; ao entrar uma
#   música nova, os arquivos da anterior são excluídos (a que está tocando
#   e a próxima da fila são protegidas, senão um pedido novo apagaria a
#   música no meio do palco). Objetivo: não encher o armazenamento.
# - baixado/fixo: as músicas da noite ficam no disco; ao fechar o jogo, o
#   aviso pergunta se deseja salvar neste dispositivo (sim = ficam para
#   sempre no SSD, deletar depois é por conta do dono nos arquivos;
#   não = são apagadas).
# Limite de gigas (host define): batido o limite das salvas, as próximas
# músicas entram na regra temporária. NUNCA apagar fora da pasta de músicas.
ESTADOS_ARQUIVO = ("temporario", "fixo_pendente", "salvo")


def _pasta_documentos():
    forcada = os.environ.get("KARAOKE_DOCUMENTOS")
    if forcada:
        return Path(forcada)
    if os.name == "nt":  # Documentos pode estar redirecionado (OneDrive etc.)
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            # FOLDERID_Documents = {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            guid = (ctypes.c_byte * 16).from_buffer_copy(bytes.fromhex(
                "d0a939fd8f2346afadb46c85480369c7"))
            if ctypes.windll.shell32.SHGetKnownFolderPath(
                    ctypes.byref(guid), 0, None, ctypes.byref(buf)) == 0 and buf.value:
                return Path(buf.value)
        except Exception:
            pass
    return Path.home() / "Documents"


def pasta_musicas():
    forcada = os.environ.get("KARAOKE_PASTA_MUSICAS")
    pasta = Path(forcada) if forcada else _pasta_documentos() / "Músicas Karaokê"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


_RESERVADOS_WINDOWS = {"CON", "PRN", "AUX", "NUL"} | {
    f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10)}


def sanitizar_nome_pasta(titulo):
    """Nome de pastinha seguro no Windows, mantendo o título reconhecível."""
    nome = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(titulo or ""))
    nome = re.sub(r"\s+", " ", nome).strip(" .")
    nome = nome[:100].strip(" .")
    if not nome:
        nome = "Música sem título"
    if nome.split(".")[0].upper() in _RESERVADOS_WINDOWS:
        nome += " (karaokê)"
    return nome


def _pasta_segura(nome):
    """Path da pastinha se (e somente se) ela estiver dentro da pasta de músicas."""
    nome = str(nome or "")
    if not nome or nome in (".", "..") or "/" in nome or "\\" in nome:
        return None
    base = pasta_musicas().resolve()
    destino = (base / nome).resolve()
    return destino if destino.parent == base else None


def ler_meta(pasta):
    try:
        return json.loads((Path(pasta) / "meta.json").read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def salvar_meta(pasta, meta):
    _salvar_json_seguro(Path(pasta) / "meta.json", meta)
    return meta


def arquivos_prontos(pasta):
    pasta = Path(pasta)
    return all((pasta / nome).is_file() and (pasta / nome).stat().st_size > 0
               for nome in ("instrumental.wav", "vocal.wav"))


def tamanho_pasta(pasta):
    total = 0
    for arquivo in Path(pasta).rglob("*"):
        if arquivo.is_file() and not arquivo.is_symlink():
            try:
                total += arquivo.stat().st_size
            except OSError:
                pass
    return total


def listar_biblioteca():
    """[(nome_da_pastinha, meta)] de tudo que está na pasta de músicas."""
    saida = []
    for pasta in sorted(pasta_musicas().iterdir()):
        if pasta.is_dir() and not pasta.is_symlink():
            saida.append((pasta.name, ler_meta(pasta)))
    return saida


def achar_na_biblioteca(video_id):
    """Pastinha já baixada desse vídeo (repetir não rebaixa), ou (None, {})."""
    candidatas = [(nome, meta) for nome, meta in listar_biblioteca()
                  if meta.get("video_id") == video_id
                  and arquivos_prontos(pasta_musicas() / nome)]
    if not candidatas:
        return None, {}
    ordem = {"salvo": 0, "fixo_pendente": 1, "temporario": 2}
    candidatas.sort(key=lambda nm: ordem.get(nm[1].get("estado"), 3))
    return candidatas[0]


# Música de fundo do menu (pedido do Igor, 2026-12-24, estilo Clone Hero):
# ao entrar no jogo, a tela do host olha as músicas já baixadas na
# biblioteca e deixa uma tocando baixinho enquanto a galera está no menu.
# Sem nenhuma música baixada: silêncio, sem erro. Instrumental é o
# preferido (é o clima do karaokê); se a pastinha só tiver original ou
# vocal, usa o que existir.
AUDIO_MENU_PREFERENCIA = ("instrumental.wav", "original.wav",
                          "vocal.wav", "backing.wav")


def musicas_do_menu():
    """Músicas da biblioteca com arquivo tocável, para o fundo do menu."""
    saida = []
    for nome, meta in listar_biblioteca():
        pasta = pasta_musicas() / nome
        arquivo = next((a for a in AUDIO_MENU_PREFERENCIA
                        if (pasta / a).is_file()
                        and not (pasta / a).is_symlink()
                        and (pasta / a).stat().st_size > 0), None)
        if arquivo:
            saida.append({
                "pasta": nome,
                "titulo": meta.get("titulo") or nome,
                "canal": meta.get("canal") or "",
                "arquivo": arquivo,
                "url": "/api/menu-musica/audio?pasta="
                       + urllib.parse.quote(nome, safe="")
                       + "&arquivo=" + urllib.parse.quote(arquivo, safe=""),
            })
    return saida


def arquivo_menu_seguro(nome_pasta, arquivo):
    """Path do áudio do menu, só se estiver dentro da pasta de músicas.

    Recusa qualquer caminho fora da biblioteca: nome de pastinha com
    barra/.. , arquivo fora da lista de áudios conhecidos e link
    simbólico apontando para fora.
    """
    if arquivo not in AUDIO_MENU_PREFERENCIA:
        return None
    pasta = _pasta_segura(nome_pasta)
    if pasta is None:
        return None
    destino = (pasta / arquivo).resolve()
    return destino if destino.parent == pasta else None


def tamanho_biblioteca_salva():
    """Bytes ocupados pelas músicas fixas/salvas (temporárias não contam)."""
    return sum(tamanho_pasta(pasta_musicas() / nome)
               for nome, meta in listar_biblioteca()
               if meta.get("estado") in ("salvo", "fixo_pendente"))


def escolher_pasta_musica(video_id, titulo):
    nome_existente, _ = achar_na_biblioteca(video_id)
    if nome_existente:
        return nome_existente
    base = sanitizar_nome_pasta(titulo)
    nome, n = base, 1
    while (pasta_musicas() / nome).exists():
        meta = ler_meta(pasta_musicas() / nome)
        if meta.get("video_id") == video_id:
            return nome
        n += 1
        nome = f"{base} ({video_id})" if n == 2 else f"{base} ({video_id} {n})"
    return nome


def apagar_pasta_musica(nome):
    """Apaga uma pastinha — só dentro da pasta de músicas, nunca fora dela."""
    destino = _pasta_segura(nome)
    if destino is None or not destino.exists():
        return False
    if destino.is_symlink():
        destino.unlink()  # apaga só o atalho, nunca o alvo
        return True
    shutil.rmtree(destino)
    return True


def _indice_tocando():
    return next((i for i, m in enumerate(_fila) if m["id"] == _tocando_id), None)


def _ids_engatilhadas():
    """As próximas duas da fila (depois da do palco; sem palco, as duas
    primeiras): são as que têm que estar prontas/engatilhadas primeiro."""
    indice = _indice_tocando()
    inicio = indice + 1 if indice is not None else 0
    return {m["id"] for m in _fila[inicio:inicio + 2]}


def _pastas_protegidas():
    """Pastinhas que a regra temporária não apaga: a do palco e as
    próximas duas engatilhadas (senão baixar em segundo plano apagaria
    justamente a música que precisa estar pronta para trocar)."""
    protegidas = set()
    indice = _indice_tocando()
    inicio = indice if indice is not None else 0
    fim = inicio + 3 if indice is not None else 2
    for m in _fila[inicio:fim]:
        if m.get("pasta"):
            protegidas.add(m["pasta"])
    return protegidas


def limpar_temporarias(exceto_video_id=None):
    """Regra temporária: entrou música nova, os arquivos da anterior saem."""
    protegidas = _pastas_protegidas()
    apagadas = []
    for nome, meta in listar_biblioteca():
        if meta.get("estado") != "temporario" or nome in protegidas:
            continue
        if exceto_video_id and meta.get("video_id") == exceto_video_id:
            continue
        if apagar_pasta_musica(nome):
            apagadas.append(nome)
    if apagadas:
        for m in _fila:
            if m.get("pasta") in apagadas and m["id"] != _tocando_id:
                m["estado"] = "aguardando"
                m["baixar_agora"] = False  # só rebaixa quando for a vez dela
                m["arquivo_excluido"] = True
                m["pasta"] = None
                m["arquivo_estado"] = None
        salvar_fila()
    return apagadas


def pendentes_para_salvar():
    """Músicas fixas da noite ainda sem a decisão salvar/apagar ao fechar."""
    return [(nome, meta) for nome, meta in listar_biblioteca()
            if meta.get("estado") == "fixo_pendente"]


def decidir_salvar_ao_fechar(salvar):
    """Aplica a decisão do aviso de fechamento. Temporárias sempre saem."""
    salvas, apagadas = [], []
    for nome, meta in pendentes_para_salvar():
        if salvar:
            meta["estado"] = "salvo"
            meta["salva_em"] = agora()
            salvar_meta(pasta_musicas() / nome, meta)
            salvas.append(nome)
        elif apagar_pasta_musica(nome):
            apagadas.append(nome)
    temporarias = [nome for nome, meta in listar_biblioteca()
                   if meta.get("estado") == "temporario" and apagar_pasta_musica(nome)]
    removidas = set(apagadas + temporarias)
    if removidas:
        for m in _fila:
            if m.get("pasta") in removidas:
                m["estado"] = "aguardando"
                m["baixar_agora"] = False
                m["arquivo_excluido"] = True
                m["pasta"] = None
                m["arquivo_estado"] = None
        salvar_fila()
    for m in _fila:
        if m.get("pasta") in salvas:
            m["arquivo_estado"] = "salvo"
    if salvas:
        salvar_fila()
    return {"salvas": salvas, "apagadas": apagadas, "temporarias_apagadas": temporarias}


def descartar_arquivos_item(musica):
    """Ao pular/apagar: temporária sai do disco; fixa/salva fica na biblioteca.

    Se outra música da fila usa a mesma pastinha (mesmo vídeo repetido),
    os arquivos ficam para ela.
    """
    nome = musica.get("pasta")
    if not nome or musica.get("arquivo_estado") != "temporario":
        return
    if any(m is not musica and m.get("pasta") == nome for m in _fila):
        return
    apagar_pasta_musica(nome)


def baixar_capa(url, pasta):
    """Guarda a capa do álbum dentro da pastinha (melhor esforço)."""
    if not url:
        return None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "KaraokeDaGalera/1.0"})
        with urllib.request.urlopen(req, timeout=15) as r:
            dados = r.read()
            tipo = r.headers.get_content_type()
        ext = ".png" if tipo == "image/png" else ".jpg"
        (Path(pasta) / f"capa{ext}").write_bytes(dados)
        return f"capa{ext}"
    except Exception:
        return None


def _arquivo_com_conteudo(pasta, nome):
    try:
        arquivo = Path(pasta) / nome
        return arquivo.is_file() and arquivo.stat().st_size > 0
    except OSError:
        return False


def metadados_faltando(musica, meta=None):
    """O que falta completar numa música já baixada: letra (e as
    candidatas guardadas), capa e escala. Reuso silencioso não pode
    voltar "pronta" sem completar o que faltou (teste real 2026-12-24)."""
    meta = meta or {}
    pasta = _pasta_segura(musica.get("pasta"))
    faltando = []
    tem_letra = bool(musica.get("letra") or meta.get("letra")
                     or (pasta and _arquivo_com_conteudo(pasta, "letra.lrc")))
    candidatas = candidatas_da_musica(musica) or candidatas_da_musica(meta)
    if not tem_letra:
        faltando.append("letra")
    elif not (musica.get("letra_candidatas") or meta.get("letra_candidatas")):
        # letra existe (música antiga/manual), mas sem as alternativas
        # guardadas para trocar na hora: completa em segundo plano
        faltando.append("letra_candidatas")
    tem_capa_arquivo = bool(pasta and (_arquivo_com_conteudo(pasta, "capa.jpg")
                                       or _arquivo_com_conteudo(pasta, "capa.png")))
    if not tem_capa_arquivo:
        faltando.append("capa")
    if not (musica.get("escala") or meta.get("escala")):
        if pasta and (_arquivo_com_conteudo(pasta, "original.wav")
                      or _arquivo_com_conteudo(pasta, "instrumental.wav")):
            faltando.append("escala")
    return faltando


def _marcar_metadados_pendentes(musica, meta=None):
    faltando = metadados_faltando(musica, meta)
    musica["metadados_pendentes"] = bool(faltando)
    return faltando


def completar_metadados(musica):
    """Completa letra/candidatas/capa/escala de música já baixada.

    Roda em segundo plano (trabalhador), sem rebaixar o áudio, sem
    avisar o jogador e sem marcar erro na música — ela já toca; isto
    só preenche o que faltou. Se não achar, tenta mais uma vez depois
    de um tempo e para (não fica martelando a rede a noite toda).
    """
    pasta = _pasta_segura(musica.get("pasta"))
    if pasta is None or not pasta.is_dir():
        musica["metadados_pendentes"] = False
        return False
    try:
        meta = ler_meta(pasta)
        for campo in ("letra", "letra_info", "arte", "escala",
                      "modo_separacao", "letra_candidatas", "letra_indice"):
            if not musica.get(campo) and meta.get(campo):
                musica[campo] = meta[campo]
        if not musica.get("letra") and _arquivo_com_conteudo(pasta, "letra.lrc"):
            try:
                musica["letra"] = (pasta / "letra.lrc").read_text(
                    encoding="utf-8")
            except OSError:
                pass
        faltando = metadados_faltando(musica, meta)
        if not faltando:
            musica["metadados_pendentes"] = False
            return True
        titulo = musica.get("titulo") or meta.get("titulo") or ""
        canal = musica.get("canal") or meta.get("canal") or ""
        duracao = musica.get("duracao") or meta.get("duracao")
        if "letra" in faltando or "letra_candidatas" in faltando:
            novas = buscar_letra_para_musica(titulo, canal, duracao)
            if novas:
                if musica.get("letra") and not musica.get("letra_candidatas"):
                    # letra que já estava valendo continua a escolhida;
                    # as novas entram como alternativas para trocar
                    atual = candidatas_da_musica(musica)
                    aplicar_candidatas_letra(musica, atual + novas, indice=0)
                elif not musica.get("letra"):
                    aplicar_candidatas_letra(musica, novas, indice=0)
        capa = next((nome for nome in ("capa.jpg", "capa.png")
                     if _arquivo_com_conteudo(pasta, nome)), None)
        if "capa" in faltando:
            if not musica.get("arte"):
                artes = buscar_arte_para_musica(titulo, canal)
                if artes:
                    musica["arte"] = artes[0]["arte"]
            capa = baixar_capa(musica.get("arte"), pasta) or capa
        if "escala" in faltando:
            original = pasta / "original.wav"
            if not _arquivo_com_conteudo(pasta, "original.wav"):
                original = pasta / "instrumental.wav"
            musica["escala"] = detectar_escala(original)
        if musica.get("letra"):
            try:
                (pasta / "letra.lrc").write_text(musica["letra"],
                                                encoding="utf-8")
            except OSError:
                pass
        meta.update({"letra": musica.get("letra"),
                     "letra_info": musica.get("letra_info"),
                     "letra_candidatas": musica.get("letra_candidatas") or [],
                     "letra_indice": musica.get("letra_indice") or 0,
                     "arte": musica.get("arte"), "capa": capa,
                     "escala": musica.get("escala"),
                     "atualizada_em": agora()})
        salvar_meta(pasta, meta)
    except Exception as e:  # completar nunca derruba a música nem o trabalhador
        print(f"[karaoke] completar metadados falhou: {e}", file=sys.stderr)
    # ainda falta algo (não achou/rede caiu)? mais uma tentativa depois
    tentativas = int(musica.get("metadados_tentativas") or 0)
    if metadados_faltando(musica, ler_meta(pasta)) and tentativas < 1:
        musica["metadados_tentativas"] = tentativas + 1
        musica["metadados_retry_apos"] = agora() + 120
        musica["metadados_pendentes"] = True
    else:
        musica["metadados_pendentes"] = False
    salvar_fila()
    return not musica["metadados_pendentes"]


def _persistir_letra_musica(musica):
    """Letra escolhida fica salva na pastinha (letra.lrc + meta.json,
    com as candidatas), para a troca valer nas próximas noites."""
    pasta = _pasta_segura(musica.get("pasta"))
    if pasta is None or not pasta.is_dir():
        return
    if musica.get("letra"):
        try:
            (pasta / "letra.lrc").write_text(musica["letra"],
                                            encoding="utf-8")
        except OSError:
            pass
    meta = ler_meta(pasta)
    meta.update({"letra": musica.get("letra"),
                 "letra_info": musica.get("letra_info"),
                 "letra_candidatas": musica.get("letra_candidatas") or [],
                 "letra_indice": musica.get("letra_indice") or 0,
                 "atualizada_em": agora()})
    salvar_meta(pasta, meta)


def preparar_item_fila(musica):
    """Campos de arquivo da música, conforme o modo da sala em que entrou."""
    musica.setdefault("modo_arquivos",
                      (_sessao or {}).get("modo_arquivos") or "fixo")
    musica.setdefault("limite_gb", (_sessao or {}).get("limite_gb"))
    musica.setdefault("baixar_agora", True)
    musica.setdefault("arquivo_excluido", False)
    musica.setdefault("pasta", None)
    musica.setdefault("arquivo_estado", None)
    musica.setdefault("letra_candidatas", [])
    musica.setdefault("letra_indice", 0)
    musica.setdefault("metadados_pendentes", False)
    # Regra do Igor (2026-12-24): pediu música que já está baixada na
    # biblioteca, o programa pega a já baixada em silêncio e lança na
    # fila já pronta — sem avisar o jogador, sem baixar de novo e sem
    # pasta duplicada. Vale pra todo caminho de entrada (busca,
    # favorita, setlist, histórico), porque todos passam por aqui.
    if musica.get("video_id") and musica.get("estado") in (None, "aguardando"):
        nome_existente, meta_existente = achar_na_biblioteca(
            musica["video_id"])
        if nome_existente:
            musica["pasta"] = nome_existente
            musica["arquivo_estado"] = (meta_existente.get("estado")
                                        or "salvo")
            musica["arquivo_excluido"] = False
            musica["baixar_agora"] = False
            musica["estado"] = "pronto"
            musica["erro"] = None
            for campo in ("letra", "letra_info", "arte", "escala",
                          "modo_separacao", "letra_candidatas",
                          "letra_indice"):
                if not musica.get(campo) and meta_existente.get(campo):
                    musica[campo] = meta_existente[campo]
            if not musica.get("letra_candidatas"):
                musica["letra_candidatas"] = candidatas_da_musica(
                    meta_existente)
            # já toca, mas se faltou letra/capa/escala na vez anterior,
            # o trabalhador completa em segundo plano (sem avisar)
            _marcar_metadados_pendentes(musica, meta_existente)
    return musica


def migrar_media_antiga():
    """Move o legado data/media/<id>/ para Documentos/Músicas Karaokê/<título>/.

    Sem perder fila/histórico/contas/favoritas: só os arquivos de áudio
    mudam de lugar e o item da fila passa a apontar para a pastinha nova.
    O que já estava guardado vira "salvo" (não é apagado em fechamento).
    """
    if not MEDIA.is_dir():
        return
    por_id = {m["id"]: m for m in _fila}
    for antiga in sorted(MEDIA.iterdir()):
        if not antiga.is_dir():
            continue
        musica = por_id.get(antiga.name)
        titulo = (musica or {}).get("titulo") or antiga.name
        video_id = (musica or {}).get("video_id")
        nome = escolher_pasta_musica(video_id, titulo) if video_id \
            else sanitizar_nome_pasta(titulo)
        destino = pasta_musicas() / nome
        destino.mkdir(parents=True, exist_ok=True)
        for arquivo in antiga.iterdir():
            if arquivo.is_file() and not (destino / arquivo.name).exists():
                shutil.move(str(arquivo), str(destino / arquivo.name))
        meta = ler_meta(destino)
        meta.update({"video_id": video_id, "titulo": titulo,
                     "canal": (musica or {}).get("canal") or meta.get("canal") or "",
                     "estado": "salvo", "origem": "migracao-data-media",
                     "atualizada_em": agora()})
        meta.setdefault("criada_em", agora())
        salvar_meta(destino, meta)
        if musica is not None:
            musica["pasta"] = nome
            musica["arquivo_estado"] = "salvo"
            musica.setdefault("modo_arquivos", "fixo")
            musica.setdefault("baixar_agora", musica.get("estado") == "aguardando")
            musica.setdefault("arquivo_excluido", False)
        shutil.rmtree(antiga, ignore_errors=True)
    salvar_fila()


# ---------------------------------------------------------------- processamento
def baixar_audio(video_id, pasta):
    destino = pasta / "original.%(ext)s"
    cmd = ytdlp_cmd() + [
        "-f", "bestaudio/best", "--no-playlist", "--no-warnings",
        "-x", "--audio-format", "wav",
        "-o", str(destino),
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    p = rodar(cmd, timeout=900)
    arquivo = pasta / "original.wav"
    if p.returncode != 0 or not arquivo.exists():
        raise RuntimeError("Falha ao baixar o áudio: " + (p.stderr or "")[-300:])
    return arquivo


def separar_com_demucs(original, pasta):
    """Demucs (IA). Gera instrumental.wav e vocal.wav. Retorna True se deu certo."""
    saida = pasta / "demucs"
    cmd = [sys.executable, "-m", "demucs", "--two-stems=vocals",
           "-o", str(saida), str(original)]
    p = rodar(cmd, timeout=3600)
    if p.returncode != 0:
        return False
    vocais = list(saida.rglob("vocals.wav"))
    instrumental = list(saida.rglob("no_vocals.wav"))
    if not vocais or not instrumental:
        return False
    shutil.copyfile(instrumental[0], pasta / "instrumental.wav")
    shutil.copyfile(vocais[0], pasta / "vocal.wav")
    shutil.rmtree(saida, ignore_errors=True)
    return True


def separar_fallback_ffmpeg(original, pasta):
    """
    Sem IA: redução de canal central (o vocal costuma estar no centro do estéreo).
    instrumental = L-R (tira o centro); vocal ≈ centro (L+R).
    Qualidade varia muito com a mixagem — é o quebra-galho documentado.
    """
    inst = pasta / "instrumental.wav"
    voc = pasta / "vocal.wav"
    p1 = rodar(["ffmpeg", "-y", "-i", str(original),
                "-af", "pan=stereo|c0=c0-c1|c1=c1-c0", str(inst)], timeout=600)
    p2 = rodar(["ffmpeg", "-y", "-i", str(original),
                "-af", "pan=mono|c0=0.5*c0+0.5*c1", str(voc)], timeout=600)
    return p1.returncode == 0 and p2.returncode == 0 and inst.exists() and voc.exists()


def processar(musica):
    try:
        preparar_item_fila(musica)
        # repetir a mesma música não rebaixa: se já está na biblioteca, reusa
        nome_existente, meta_existente = achar_na_biblioteca(musica["video_id"])
        if nome_existente:
            musica["pasta"] = nome_existente
            musica["arquivo_estado"] = meta_existente.get("estado") or "salvo"
            musica["arquivo_excluido"] = False
            musica["baixar_agora"] = False
            for campo in ("letra", "letra_info", "arte", "escala",
                          "modo_separacao", "letra_candidatas",
                          "letra_indice"):
                if not musica.get(campo) and meta_existente.get(campo):
                    musica[campo] = meta_existente[campo]
            if not musica.get("letra_candidatas"):
                musica["letra_candidatas"] = candidatas_da_musica(
                    meta_existente)
            musica["estado"] = "pronto"
            musica["erro"] = None
            meta_existente["ultimo_uso_em"] = agora()
            salvar_meta(pasta_musicas() / nome_existente, meta_existente)
            salvar_fila()
            atualizar_historico(musica["id"], estado_final="pronta")
            # reuso não volta incompleto: completa o que faltou
            # (letra/candidatas/capa/escala) aqui no segundo plano
            if _marcar_metadados_pendentes(musica, meta_existente):
                completar_metadados(musica)
            return

        # modo da sala; no fixo, batido o limite de gigas das salvas, a
        # música nova entra na regra temporária
        estado_arquivo = "fixo_pendente"
        if musica.get("modo_arquivos") == "temporario":
            estado_arquivo = "temporario"
        elif musica.get("limite_gb") and \
                tamanho_biblioteca_salva() >= musica["limite_gb"] * 1_000_000_000:
            estado_arquivo = "temporario"
        if estado_arquivo == "temporario":
            limpar_temporarias(exceto_video_id=musica["video_id"])

        nome_pasta = escolher_pasta_musica(musica["video_id"], musica.get("titulo"))
        pasta = pasta_musicas() / nome_pasta
        pasta.mkdir(parents=True, exist_ok=True)
        musica["pasta"] = nome_pasta
        musica["arquivo_estado"] = estado_arquivo
        musica["arquivo_excluido"] = False
        meta = ler_meta(pasta)
        meta.update({"video_id": musica["video_id"],
                     "titulo": musica.get("titulo") or "",
                     "canal": musica.get("canal") or "",
                     "duracao": musica.get("duracao"),
                     "estado": estado_arquivo,
                     "sessao": musica.get("sessao"),
                     "atualizada_em": agora()})
        meta.setdefault("criada_em", agora())
        salvar_meta(pasta, meta)

        musica["estado"] = "baixando"
        salvar_fila()
        original = baixar_audio(musica["video_id"], pasta)

        musica["estado"] = "separando"
        salvar_fila()
        modo = None
        try:
            import demucs  # noqa: F401
            if separar_com_demucs(original, pasta):
                modo = "ia (Demucs)"
        except ImportError:
            pass
        if modo is None:
            if not tem_comando("ffmpeg"):
                raise RuntimeError("ffmpeg não encontrado. Instale o ffmpeg (ver README).")
            if not separar_fallback_ffmpeg(original, pasta):
                raise RuntimeError("Falha na separação de vocal.")
            modo = "redução de centro (sem IA)"
        musica["modo_separacao"] = modo

        musica["estado"] = "detectando"
        salvar_fila()
        musica["escala"] = detectar_escala(original)

        # letra e arte automáticas, já tentando as combinações do
        # título sujo; guarda até 5 letras candidatas ranqueadas
        # (melhor aplicada; trocar na hora no palco, sem rebaixar).
        # Falha aqui NÃO marca a música como erro: ela já toca, e o
        # que faltou completa depois em segundo plano.
        try:
            letras = buscar_letra_para_musica(
                musica.get("titulo") or "", musica.get("canal", ""),
                musica.get("duracao"))
            if letras:
                aplicar_candidatas_letra(musica, letras, indice=0)
        except Exception as e:
            print(f"[karaoke] buscar letra falhou: {e}", file=sys.stderr)
        try:
            artes = buscar_arte_para_musica(
                musica.get("titulo") or "", musica.get("canal", ""))
            if artes:
                musica["arte"] = artes[0]["arte"]
        except Exception as e:
            print(f"[karaoke] buscar capa falhou: {e}", file=sys.stderr)

        # todos os arquivos da música ficam dentro da pastinha dela
        if musica.get("letra"):
            try:
                (pasta / "letra.lrc").write_text(musica["letra"],
                                                encoding="utf-8")
            except OSError:
                pass
        capa = baixar_capa(musica.get("arte"), pasta)
        meta = ler_meta(pasta)
        meta.update({"letra": musica.get("letra"),
                     "letra_info": musica.get("letra_info"),
                     "letra_candidatas": musica.get("letra_candidatas") or [],
                     "letra_indice": musica.get("letra_indice") or 0,
                     "arte": musica.get("arte"), "capa": capa,
                     "escala": musica.get("escala"),
                     "modo_separacao": musica.get("modo_separacao"),
                     "tamanho_bytes": tamanho_pasta(pasta),
                     "atualizada_em": agora()})
        salvar_meta(pasta, meta)

        musica["estado"] = "pronto"
        musica["erro"] = None
        musica["baixar_agora"] = False
        if _marcar_metadados_pendentes(musica, meta):
            # faltou letra/capa/escala: tenta completar daqui a pouco,
            # sem segurar a fila nem avisar o jogador
            musica["metadados_retry_apos"] = agora() + 120
    except Exception as e:  # mantém a fila viva mesmo se uma música falhar
        musica["estado"] = "erro"
        musica["erro"] = str(e)[:400]
        musica["baixar_agora"] = False
    salvar_fila()
    atualizar_historico(musica["id"],
                        estado_final="pronta" if musica["estado"] == "pronto" else "erro")


def proxima_para_processar():
    """Download em segundo plano pra sempre (pedido do Igor, 2026-12-24):
    um trabalhador só (não pesa), mas sempre priorizando as próximas
    duas da fila — elas têm que estar engatilhadas para trocar — e
    depois continua o resto em segundo plano, inclusive enquanto a
    música da vez toca. Temporária excluída fora da janela espera a
    vez; dentro das próximas duas, rebaixa sozinha.

    Música reaproveitada pronta mas incompleta (letra/capa/escala
    faltando) também entra aqui para completar em segundo plano:
    completar a do palco/próximas duas vem antes (é rapidinho),
    depois os downloads engatilhados, depois completar o resto e
    por fim baixar o resto.
    """
    engatilhadas = _ids_engatilhadas()
    candidatas = []
    for i, m in enumerate(_fila):
        urgente = m["id"] in engatilhadas or m["id"] == _tocando_id
        if m.get("estado") == "pronto" and m.get("metadados_pendentes"):
            if (m.get("metadados_retry_apos") or 0) > agora():
                continue
            candidatas.append((0 if urgente else 2, i, m))
        elif m.get("estado") == "aguardando":
            if m.get("baixar_agora") is False and m["id"] not in engatilhadas:
                continue
            candidatas.append((1 if m["id"] in engatilhadas else 3, i, m))
    if not candidatas:
        return None
    candidatas.sort(key=lambda c: (c[0], c[1]))
    return candidatas[0][2]


def trabalhador():
    """Trabalhador de download/completação — resiliente por desenho.

    Fragilidade real do teste de 2026-12-24: uma exceção (disco cheio
    ao salvar a fila) matava o trabalhador com _processando travado
    em True e nada reacordava. Agora: exceção numa música marca erro
    nela e segue para a próxima; o estado de processamento é sempre
    liberado no finally; e se entrar trabalho enquanto ele encerra,
    ele mesmo reacorda.
    """
    global _processando
    try:
        while True:
            with _lock:
                proxima = proxima_para_processar()
            if proxima is None:
                with _lock:
                    # confere de novo dentro da trava: pedido que chegou
                    # nesse instante não fica esperando o próximo acordar
                    proxima = proxima_para_processar()
                if proxima is None:
                    return
            try:
                if (proxima.get("estado") == "pronto"
                        and proxima.get("metadados_pendentes")):
                    completar_metadados(proxima)
                else:
                    processar(proxima)
            except Exception as e:  # rede de segurança: nunca morre aqui
                print(f"[karaoke] trabalhador: música falhou: {e}",
                      file=sys.stderr)
                try:
                    if proxima.get("estado") == "pronto":
                        proxima["metadados_pendentes"] = False
                    else:
                        proxima["estado"] = "erro"
                        proxima["erro"] = str(e)[:400]
                        proxima["baixar_agora"] = False
                    salvar_fila()
                    atualizar_historico(
                        proxima["id"],
                        estado_final=("pronta"
                                      if proxima.get("estado") == "pronto"
                                      else "erro"))
                except Exception:
                    pass
                time.sleep(0.2)  # sem loop apertado se algo estiver feio
    finally:
        with _lock:
            _processando = False
            tem_trabalho = proxima_para_processar() is not None
        if tem_trabalho:
            acordar_trabalhador()


def acordar_trabalhador():
    global _processando
    with _lock:
        if _processando:
            return
        _processando = True
    try:
        threading.Thread(target=trabalhador, daemon=True).start()
    except Exception as e:
        print(f"[karaoke] não consegui acordar o trabalhador: {e}",
              file=sys.stderr)
        with _lock:
            _processando = False


# ---------------------------------------------------------------- QR code
def qr_png(url):
    try:
        import segno
        buf = io.BytesIO()
        segno.make(url, error="m").save(buf, kind="png", scale=8, border=2)
        return buf.getvalue()
    except Exception:
        return None


# ---------------------------------------------------------------- HTTP
TIPOS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".wav": "audio/wav", ".mp3": "audio/mpeg",
         ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml",
         ".lrc": "text/plain; charset=utf-8"}



# ---------------------------------------------------------------- feedback
FEEDBACK_DIR = DATA / "feedback"
def salvar_feedback(dados):
    texto = str(dados.get("texto") or "").strip()
    if not texto: raise ValueError("escreva o feedback")
    if len(texto) > 5000: raise ValueError("feedback passa de 5000 caracteres")
    imagens = dados.get("imagens") or []
    if not isinstance(imagens, list) or len(imagens) > 5:
        raise ValueError("no máximo 5 prints")
    import datetime, secrets
    agora_dt = datetime.datetime.now()
    fid = agora_dt.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
    pasta = FEEDBACK_DIR / fid; pasta.mkdir(parents=True, exist_ok=True)
    salvas=[]
    for i, img in enumerate(imagens,1):
        if not isinstance(img, dict): raise ValueError("print inválido")
        b64 = str(img.get("dados") or "")
        if "," in b64: b64=b64.split(",",1)[1]
        try: bruto=base64.b64decode(b64, validate=True)
        except Exception: raise ValueError("print inválido")
        if len(bruto) > 5*1024*1024: raise ValueError("print passa de 5 MB")
        if bruto[:8]==b"\x89PNG\r\n\x1a\n": ext=".png"
        elif bruto[:3]==b"\xff\xd8\xff": ext=".jpg"
        elif bruto[:6] in (b"GIF87a",b"GIF89a"): ext=".gif"
        elif bruto[:4]==b"RIFF" and bruto[8:12]==b"WEBP": ext=".webp"
        else: raise ValueError("só imagens PNG, JPG, GIF ou WebP")
        nome=f"print-{i}{ext}"; (pasta/nome).write_bytes(bruto); salvas.append(nome)
    meta={"id":fid,"criado_em":agora_dt.isoformat(timespec="seconds"),"versao":VERSAO,
          "nome":str(dados.get("nome") or "")[:80],"texto":texto,"prints":salvas}
    (pasta/"feedback.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding="utf-8")
    (pasta/"feedback.txt").write_text(texto,encoding="utf-8")
    titulo="Feedback Karaokê v"+VERSAO+": "+texto.splitlines()[0][:80]
    corpo=texto+"\n\n---\nVersão: "+VERSAO+"\nNome: "+(meta["nome"] or "-")
    if salvas: corpo+="\n\nPrints salvos localmente em data/feedback/"+fid+"/ ("+", ".join(salvas)+") — arraste os arquivos para esta issue antes de enviar."
    url="https://github.com/igsv/Karaoke/issues/new?"+urllib.parse.urlencode({"title":titulo,"body":corpo})
    return {"ok":True,"id":fid,"pasta":"data/feedback/"+fid,"prints":salvas,"issue_url":url}


class Manipulador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # -- respostas
    def enviar(self, codigo, corpo, tipo="application/json; charset=utf-8"):
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo, ensure_ascii=False).encode("utf-8")
        elif isinstance(corpo, str):
            corpo = corpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def corpo_json(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not tamanho:
            return {}
        try:
            return json.loads(self.rfile.read(tamanho).decode("utf-8"))
        except ValueError:
            return {}

    def arquivo(self, caminho):
        caminho = Path(caminho)
        if not caminho.is_file():
            return self.enviar(404, {"erro": "não encontrado"})
        tamanho = caminho.stat().st_size
        tipo = TIPOS.get(caminho.suffix.lower(), "application/octet-stream")
        faixa = self.headers.get("Range")
        inicio, fim = 0, tamanho - 1
        codigo = 200
        if faixa:
            m = re.match(r"bytes=(\d*)-(\d*)", faixa)
            if m:
                if m.group(1):
                    inicio = int(m.group(1))
                if m.group(2):
                    fim = min(int(m.group(2)), tamanho - 1)
                codigo = 206
        fim = max(inicio, fim)
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fim - inicio + 1))
        if codigo == 206:
            self.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
        self.end_headers()
        with open(caminho, "rb") as f:
            f.seek(inicio)
            restante = fim - inicio + 1
            while restante > 0:
                bloco = f.read(min(65536, restante))
                if not bloco:
                    break
                self.wfile.write(bloco)
                restante -= len(bloco)

    # -- rotas
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        rota, qs = url.path, urllib.parse.parse_qs(url.query)
        try:
            if rota in ("/", "/index.html", "/palco"):
                # /palco = janela desprendida só do palco (pra TV);
                # mesma página, modo desprendido pelo caminho
                return self.arquivo(STATIC / "index.html")
            if rota == "/api/info":
                ip = ip_local()
                porta = self.server.server_address[1]
                return self.enviar(200, {"versao": VERSAO, "ip": ip, "porta": porta,
                                         "url": f"http://{ip}:{porta}/"})
            if rota == "/api/sessao":
                return self.enviar(200, sessao_publica(eh_host(self.client_address[0])))
            if rota == "/api/qr.png":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "QR code só na tela do PC"})
                if not _sessao:
                    return self.enviar(404, {"erro": "nenhuma sessão criada ainda"})
                if (_sessao.get("entrada") or "ambos") == "codigo":
                    return self.enviar(403, {"erro": "esta sessão é só com código (QR desativado pelo host)"})
                ip = ip_local()
                porta = self.server.server_address[1]
                png = qr_png(f"http://{ip}:{porta}/?sessao={_sessao['codigo']}")
                if png is None:
                    return self.enviar(404, {"erro": "segno não instalado"})
                return self.enviar(200, png, "image/png")
            if rota == "/api/menu-musica":
                # fundo do menu estilo Clone Hero: o que já está baixado
                # na biblioteca. Biblioteca vazia = lista vazia, silêncio.
                return self.enviar(200, {"musicas": musicas_do_menu()})
            if rota == "/api/menu-musica/audio":
                caminho = arquivo_menu_seguro((qs.get("pasta") or [""])[0],
                                              (qs.get("arquivo") or [""])[0])
                if caminho is None:
                    return self.enviar(403, {"erro": "caminho fora da pasta de músicas"})
                return self.arquivo(caminho)  # serve com Range; 404 se sumiu
            if rota == "/api/fila":
                # fila inteira visível pra todo mundo, com posição e "a seguir";
                # o token de quem pediu NÃO vai na resposta (é a chave da pessoa)
                token = (qs.get("token") or [""])[0]
                fila_publica = []
                for i, m in enumerate(_fila):
                    item = {k: v for k, v in m.items() if k != "token"}
                    item["posicao"] = i + 1
                    item["tocando"] = m["id"] == _tocando_id
                    indice_tocando = next((j for j, x in enumerate(_fila) if x["id"] == _tocando_id), -1)
                    item["a_seguir"] = i == indice_tocando + 1
                    item["minha"] = bool(token) and m.get("token") == token
                    item["pode_apagar"] = pode_apagar(m, token, self.client_address[0])
                    item["pode_preparar"] = item["pode_apagar"]
                    item["pode_cantar"] = pode_cantar(token, self.client_address[0])
                    item["fundo"] = fundo_palco(m)
                    # miniatura da fila: capa baixada/arte primeiro,
                    # thumbnail do vídeo como reserva (placeholder na tela)
                    item["capa"] = item["fundo"]
                    item["engatilhada"] = m["id"] in _ids_engatilhadas()
                    if item.get("letra_candidatas"):
                        # texto das candidatas não vai pra todo celular
                        # a cada poll; palco/host busca no endpoint próprio
                        item["letra_candidatas"] = [
                            {k: c.get(k) for k in
                             ("id", "artista", "musica", "album", "duracao")}
                            for c in item["letra_candidatas"]
                            if isinstance(c, dict)]
                    fila_publica.append(item)
                if proxima_para_processar() is not None:
                    acordar_trabalhador()  # segundo plano sempre vivo
                return self.enviar(200, {
                    "fila": fila_publica,
                    "pode_embaralhar": pode_embaralhar(
                        token, self.client_address[0]),
                    "permitir_importacao_setlist": bool(
                        (_sessao or {}).get("permitir_importacao_setlist")),
                })
            if rota == "/api/palco":
                token = (qs.get("token") or [""])[0]
                return self.enviar(200, estado_palco(token, self.client_address[0]))
            if rota == "/api/conta":
                conta = conta_por_token((qs.get("conta_token") or [""])[0])
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                return self.enviar(200, {"ok": True, "conta": conta_publica(conta)})
            if rota == "/api/conta/recordes":
                conta = conta_por_token((qs.get("conta_token") or [""])[0])
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                return self.enviar(200, {"ok": True,
                                         "recordes": recordes_publicos(conta)})
            if rota == "/api/usuarios":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "o painel de usuários é só no PC do host"})
                codigo = _sessao.get("codigo") if _sessao else None
                na_sessao = [u for u in _usuarios if codigo and u.get("sessao") == codigo]
                na_sessao.sort(key=lambda u: u.get("visto_em") or 0, reverse=True)
                return self.enviar(200, {"usuarios": [usuario_publico(u) for u in na_sessao],
                                         "sessao": codigo})
            if rota == "/api/historico":
                termo = (qs.get("q") or [""])[0].strip().lower()
                itens = list(reversed(_historico))
                if termo:
                    itens = [e for e in itens
                             if termo in (e.get("quem") or "").lower()
                             or termo in (e.get("titulo") or "").lower()
                             or termo in (e.get("canal") or "").lower()]
                return self.enviar(200, {"historico": itens})
            if rota == "/api/buscar":
                termo = (qs.get("q") or [""])[0].strip()
                if not termo:
                    return self.enviar(400, {"erro": "digite o nome da música"})
                return self.enviar(200, {"resultados": buscar_youtube(termo)})
            if rota == "/api/letra":
                artista = (qs.get("artista") or [""])[0]
                musica = (qs.get("musica") or [""])[0]
                return self.enviar(200, {"candidatos": buscar_letra(artista, musica)})
            if rota == "/api/fila/letra-candidatas":
                if not pode_cantar((qs.get("token") or [""])[0],
                                   self.client_address[0]):
                    return self.enviar(403, {"erro": "trocar a letra é no palco/host ou moderador"})
                musica = achar((qs.get("id") or [""])[0])
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                return self.enviar(200, {
                    "candidatas": candidatas_da_musica(musica),
                    "indice": musica.get("letra_indice") or 0})
            if rota == "/api/arte":
                termo = (qs.get("q") or [""])[0]
                return self.enviar(200, {"resultados": buscar_arte(termo)})
            if rota == "/api/fechar/estado":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "só o host no PC encerra a noite"})
                pendentes = pendentes_para_salvar()
                return self.enviar(200, {
                    "precisa_aviso": bool(pendentes),
                    "quantidade": len(pendentes),
                    "musicas": [meta.get("titulo") or nome for nome, meta in pendentes],
                    "pasta_musicas": str(pasta_musicas()),
                    "modo_arquivos": (_sessao or {}).get("modo_arquivos"),
                })
            if rota.startswith("/media/"):
                partes = rota.split("/")
                if len(partes) == 4 and re.fullmatch(r"[a-f0-9]{32}", partes[2]) \
                        and partes[3] in ("instrumental.wav", "vocal.wav", "original.wav",
                                          "backing.wav", "capa.jpg", "capa.png", "letra.lrc"):
                    musica = achar(partes[2])
                    pasta = _pasta_segura(musica.get("pasta")) if musica else None
                    if pasta is not None:
                        return self.arquivo(pasta / partes[3])
                    return self.arquivo(MEDIA / partes[2] / partes[3])  # legado
                return self.enviar(404, {"erro": "não encontrado"})
            return self.enviar(404, {"erro": "rota não encontrada"})
        except Exception as e:
            return self.enviar(500, {"erro": str(e)[:400]})

    def do_POST(self):
        global _sessao, _tocando_id, _pausado
        rota = urllib.parse.urlparse(self.path).path
        dados = self.corpo_json()
        try:
            if rota == "/api/feedback":
                try: return self.enviar(200, salvar_feedback(dados))
                except ValueError as e: return self.enviar(400, {"erro": str(e)})
            if rota == "/api/conta/criar":
                try:
                    conta, token_conta = criar_conta(dados.get("usuario"),
                                                     dados.get("senha"))
                except ValueError as e:
                    codigo = 409 if "já existe" in str(e) else 400
                    return self.enviar(codigo, {"erro": str(e)})
                return self.enviar(200, {"ok": True, "conta_token": token_conta,
                                         "conta": conta_publica(conta)})

            if rota == "/api/conta/entrar":
                conta, token_conta = entrar_conta(dados.get("usuario"),
                                                  dados.get("senha"))
                if not conta:
                    return self.enviar(401, {"erro": "usuário ou senha não conferem"})
                return self.enviar(200, {"ok": True, "conta_token": token_conta,
                                         "conta": conta_publica(conta)})

            if rota == "/api/conta/sair":
                conta = conta_por_token(dados.get("conta_token"))
                if conta:
                    alvo = _hash_token(dados.get("conta_token"))
                    conta["tokens"] = [t for t in conta.get("tokens") or []
                                       if t.get("hash") != alvo]
                    salvar_contas()
                return self.enviar(200, {"ok": True})

            if rota == "/api/conta/favoritas":
                conta = conta_por_token(dados.get("conta_token"))
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                fav = favorita_limpa(dados)
                if not fav:
                    return self.enviar(400, {"erro": "vídeo inválido"})
                conta["favoritas"] = [f for f in conta.get("favoritas") or []
                                      if f.get("video_id") != fav["video_id"]]
                conta["favoritas"].insert(0, fav)
                salvar_contas()
                return self.enviar(200, {"ok": True, "conta": conta_publica(conta)})

            if rota == "/api/conta/favoritas/remover":
                conta = conta_por_token(dados.get("conta_token"))
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                conta["favoritas"] = [f for f in conta.get("favoritas") or []
                                      if f.get("video_id") != str(dados.get("video_id") or "")]
                salvar_contas()
                return self.enviar(200, {"ok": True, "conta": conta_publica(conta)})

            if rota == "/api/conta/favoritas/fila":
                # favorita direto pra fila da sessão, sem pesquisar de novo
                conta = conta_por_token(dados.get("conta_token"))
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                erro = erro_sessao(dados) or erro_limite_pessoas(
                    dados.get("token"), self.client_address[0])
                if erro:
                    return self.enviar(403, {"erro": erro})
                fav = next((f for f in conta.get("favoritas") or []
                            if f.get("video_id") == str(dados.get("video_id") or "")), None)
                if not fav:
                    return self.enviar(404, {"erro": "essa música não está nas suas favoritas"})
                usuario = registrar_usuario(dados.get("token"), conta["usuario"],
                                            dados.get("dispositivo"),
                                            self.headers.get("User-Agent", ""),
                                            conta=conta,
                                            anfitriao=eh_host(self.client_address[0]))
                musica = {
                    "id": uuid.uuid4().hex,
                    "sessao": _sessao["codigo"],
                    "video_id": fav["video_id"],
                    "titulo": fav.get("titulo") or "",
                    "canal": fav.get("canal") or "",
                    "duracao": fav.get("duracao"),
                    "thumb": fav.get("thumb") or "",
                    "quem": conta["usuario"],
                    "token": str(dados.get("token") or ""),
                    "usuario_id": usuario.get("id") if usuario else None,
                    "conta_id": conta.get("id"),
                    "estado": "aguardando",
                    "erro": None, "letra": None, "letra_info": None,
                    "arte": None, "escala": None, "modo_separacao": None,
                    "criado_em": agora(),
                }
                preparar_item_fila(musica)
                with _lock:
                    _fila.append(musica)
                salvar_fila()
                registrar_historico(musica)
                recorde_pedido(conta, musica)
                acordar_trabalhador()
                return self.enviar(200, {"ok": True, "id": musica["id"]})


            if rota.startswith("/api/conta/setlists"):
                conta = conta_por_token(dados.get("conta_token"))
                if not conta:
                    return self.enviar(401, {"erro": "entre na sua conta primeiro"})
                conta.setdefault("setlists", [])
                if rota == "/api/conta/setlists/criar":
                    try:
                        setlist = criar_setlist(conta, dados.get("nome"))
                    except ValueError as e:
                        codigo = 409 if "já tem" in str(e) else 400
                        return self.enviar(codigo, {"erro": str(e)})
                    return self.enviar(200, {"ok": True, "setlist": setlist,
                                             "conta": conta_publica(conta)})
                setlist = setlist_por_id(conta, dados.get("setlist_id")
                                         or dados.get("id"))
                if not setlist:
                    return self.enviar(404, {"erro": "setlist não encontrada na sua conta"})
                if rota == "/api/conta/setlists/renomear":
                    nome = str(dados.get("nome") or "").strip()[:80]
                    if not nome:
                        return self.enviar(400, {"erro": "dê um nome para a setlist"})
                    if any(sl is not setlist and
                           str(sl.get("nome") or "").casefold() == nome.casefold()
                           for sl in conta["setlists"]):
                        return self.enviar(409, {"erro": "você já tem uma setlist com esse nome"})
                    setlist["nome"] = nome
                    setlist["atualizada_em"] = agora()
                    salvar_contas()
                    return self.enviar(200, {"ok": True, "setlist": setlist,
                                             "conta": conta_publica(conta)})
                if rota == "/api/conta/setlists/apagar":
                    conta["setlists"] = [sl for sl in conta["setlists"]
                                         if sl is not setlist]
                    salvar_contas()
                    return self.enviar(200, {"ok": True,
                                             "conta": conta_publica(conta)})
                if rota == "/api/conta/setlists/musicas":
                    ref = musica_referencia_limpa(dados)
                    if not ref:
                        return self.enviar(400, {"erro": "vídeo inválido"})
                    ja = any(m.get("video_id") == ref["video_id"]
                             for m in setlist.get("musicas") or [])
                    if not ja:
                        setlist.setdefault("musicas", []).append(ref)
                        setlist["atualizada_em"] = agora()
                        salvar_contas()
                    return self.enviar(200, {"ok": True, "ja_estava": ja,
                                             "setlist": setlist,
                                             "conta": conta_publica(conta)})
                if rota == "/api/conta/setlists/musicas/remover":
                    setlist["musicas"] = [
                        m for m in setlist.get("musicas") or []
                        if m.get("video_id") != str(dados.get("video_id") or "")]
                    setlist["atualizada_em"] = agora()
                    salvar_contas()
                    return self.enviar(200, {"ok": True, "setlist": setlist,
                                             "conta": conta_publica(conta)})
                if rota == "/api/conta/setlists/importar":
                    # subir a setlist inteira pra sala: só se o host ligou
                    # "permitir importação de setlist" ao criar a sessão
                    erro = erro_sessao(dados) or erro_limite_pessoas(
                        dados.get("token"), self.client_address[0])
                    if erro:
                        return self.enviar(403, {"erro": erro})
                    if not _sessao.get("permitir_importacao_setlist"):
                        return self.enviar(403, {"erro": "o host não permitiu "
                            "importação de setlist nesta sala — peça para ele "
                            "ligar a opção ao criar a sessão"})
                    if not str(dados.get("token") or "").strip():
                        return self.enviar(400, {"erro": "identificação do aparelho não recebida"})
                    musicas = [musica_referencia_limpa(m)
                               for m in setlist.get("musicas") or []]
                    musicas = [m for m in musicas if m]
                    if not musicas:
                        return self.enviar(400, {"erro": "essa setlist está vazia"})
                    usuario = registrar_usuario(
                        dados.get("token"), conta["usuario"],
                        dados.get("dispositivo"),
                        self.headers.get("User-Agent", ""), conta=conta,
                        anfitriao=eh_host(self.client_address[0]))
                    ids = []
                    for ref in musicas:
                        musica = adicionar_musica_fila(
                            ref, conta["usuario"], dados.get("token"),
                            usuario, conta,
                            origem={"tipo": "setlist", "id": setlist["id"],
                                    "nome": setlist.get("nome") or ""})
                        ids.append(musica["id"])
                    acordar_trabalhador()  # já baixa em segundo plano
                    return self.enviar(200, {"ok": True, "ids": ids,
                                             "quantidade": len(ids),
                                             "setlist": setlist.get("nome")})
                return self.enviar(404, {"erro": "rota não encontrada"})

            if rota == "/api/fila/embaralhar":
                if not pode_embaralhar(dados.get("token"),
                                       self.client_address[0]):
                    return self.enviar(403, {"erro": "só o host ou um moderador "
                        "pode dar shuffle na fila"})
                indice = _indice_tocando()
                inicio = indice + 1 if indice is not None else 0
                resto = _fila[inicio:]
                if len(resto) >= 2:
                    antes = [m["id"] for m in resto]
                    for _ in range(10):  # garante misturar de verdade
                        random.shuffle(resto)
                        if [m["id"] for m in resto] != antes:
                            break
                    with _lock:
                        _fila[inicio:] = resto
                    salvar_fila()
                    acordar_trabalhador()  # novas próximas duas engatilham
                return self.enviar(200, {"ok": True,
                                         "embaralhadas": len(resto)})

            if rota == "/api/entrar":
                conta = conta_por_token(dados.get("conta_token"))
                quem = str(dados.get("quem") or "").strip()[:40]
                if conta:
                    quem = conta["usuario"]
                if not quem:
                    return self.enviar(400, {"erro": "coloque seu nome para entrar na sessão"})
                if not str(dados.get("token") or "").strip():
                    return self.enviar(400, {"erro": "identificação do aparelho não recebida"})
                erro = erro_sessao(dados) or erro_limite_pessoas(
                    dados.get("token"), self.client_address[0])
                if erro:
                    return self.enviar(403, {"erro": erro})
                usuario = registrar_usuario(dados.get("token"), quem,
                                            dados.get("dispositivo"),
                                            self.headers.get("User-Agent", ""),
                                            conta=conta,
                                            anfitriao=eh_host(self.client_address[0]))
                return self.enviar(200, {"ok": True, "usuario": usuario_publico(usuario)})

            if rota == "/api/usuarios/tipo":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "só o host no PC pode trocar o tipo de usuário"})
                tipo = str(dados.get("tipo") or "").strip().lower()
                if tipo not in ("comum", "moderador"):
                    return self.enviar(400, {"erro": "tipo inválido: use 'comum' ou 'moderador'"})
                usuario = next((u for u in _usuarios if u.get("id") == str(dados.get("id") or "")), None)
                if not usuario:
                    return self.enviar(404, {"erro": "usuário não encontrado"})
                usuario["tipo"] = tipo
                salvar_usuarios()
                return self.enviar(200, {"ok": True, "usuario": usuario_publico(usuario)})

            if rota == "/api/palco/tocando":
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador comanda o palco"})
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                if _tocando_id != musica["id"]:
                    _tocando_id = musica["id"]
                    _votos_pular.clear()
                    _pausado = False
                    salvar_palco()
                    acordar_trabalhador()  # próximas duas engatilham
                return self.enviar(200, {"ok": True, **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/votar-pular":
                quem = str(dados.get("quem") or "").strip()[:40]
                if not quem:
                    return self.enviar(400, {"erro": "coloque seu nome para votar"})
                if not str(dados.get("token") or "").strip():
                    return self.enviar(400, {"erro": "identificação do aparelho não recebida"})
                erro = erro_sessao(dados) or erro_limite_pessoas(
                    dados.get("token"), self.client_address[0])
                if erro:
                    return self.enviar(403, {"erro": erro})
                if not _tocando_id or not achar(_tocando_id):
                    return self.enviar(400, {"erro": "nenhuma música tocando agora"})
                registrar_usuario(dados.get("token"), quem, dados.get("dispositivo"),
                                  self.headers.get("User-Agent", ""),
                                  anfitriao=eh_host(self.client_address[0]))
                _votos_pular.add(str(dados.get("token")))
                salvar_palco()
                if len(_votos_pular) >= maioria_para_pular():
                    proxima = pular_atual()
                    return self.enviar(200, {"ok": True, "pulou": True, "proxima": proxima,
                                             **estado_palco(dados.get("token"), self.client_address[0])})
                return self.enviar(200, {"ok": True, "pulou": False, "proxima": None,
                                         **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/pular":
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador pode pular à força — vote para pular"})
                if not _tocando_id or not achar(_tocando_id):
                    return self.enviar(400, {"erro": "nenhuma música tocando agora"})
                proxima = pular_atual()
                return self.enviar(200, {"ok": True, "pulou": True, "proxima": proxima,
                                         **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/pausar":
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador pode pausar/retomar o palco"})
                _pausado = bool(dados.get("pausado"))
                salvar_palco()
                return self.enviar(200, {"ok": True,
                    **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/avancar":
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador comanda o palco"})
                proxima = avancar_atual()
                return self.enviar(200, {"ok": True, "proxima": proxima,
                    **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/heartbeat":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "o motor do palco é a tela do host"})
                desprendido = bool(dados.get("desprendido"))
                # desprendido manda: heartbeat da principal não rouba o
                # motor enquanto a janela da TV estiver viva
                if desprendido or not (
                        _driver_palco.get("desprendido")
                        and agora() - (_driver_palco.get("visto_em") or 0) <= 6):
                    _driver_palco.update({
                        "desprendido": desprendido, "visto_em": agora(),
                        "fase": str(dados.get("fase") or "livre")[:20],
                        "posicao": float(dados.get("posicao") or 0),
                        "contagem_restante": float(
                            dados.get("contagem_restante") or 0),
                        "musica_id": dados.get("musica_id")})
                return self.enviar(200, {"ok": True,
                    **estado_palco(dados.get("token"), self.client_address[0])})

            if rota == "/api/palco/volumes":
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador mexe nos volumes"})
                for campo in ("inst", "vocal", "backing"):
                    if campo in dados:
                        try:
                            _volumes_palco[campo] = max(
                                0, min(100, int(float(dados[campo]))))
                        except (TypeError, ValueError):
                            pass
                return self.enviar(200, {"ok": True,
                                         "volumes": dict(_volumes_palco)})

            if rota == "/api/fila":
                video_id = str(dados.get("video_id") or "")
                if not re.fullmatch(r"[\w-]{6,20}", video_id):
                    return self.enviar(400, {"erro": "vídeo inválido"})
                conta = conta_por_token(dados.get("conta_token"))
                quem = str(dados.get("quem") or "").strip()[:40]
                if conta:
                    quem = conta["usuario"]
                if not quem:
                    return self.enviar(400, {"erro": "coloque seu nome para pedir uma música"})
                erro = erro_sessao(dados) or erro_limite_pessoas(
                    dados.get("token"), self.client_address[0])
                if erro:
                    return self.enviar(403, {"erro": erro})
                usuario = registrar_usuario(dados.get("token"), quem,
                                            dados.get("dispositivo"),
                                            self.headers.get("User-Agent", ""),
                                            conta=conta,
                                            anfitriao=eh_host(self.client_address[0]))
                musica = {
                    "id": uuid.uuid4().hex,
                    "sessao": _sessao["codigo"],
                    "video_id": video_id,
                    "titulo": str(dados.get("titulo") or "")[:200],
                    "canal": str(dados.get("canal") or "")[:120],
                    "duracao": dados.get("duracao"),
                    "thumb": str(dados.get("thumb") or ""),
                    "quem": quem,
                    "token": str(dados.get("token") or ""),
                    "usuario_id": usuario.get("id") if usuario else None,
                    "conta_id": conta.get("id") if conta else None,
                    "estado": "aguardando",
                    "erro": None, "letra": None, "letra_info": None,
                    "arte": None, "escala": None, "modo_separacao": None,
                    "criado_em": agora(),
                }
                preparar_item_fila(musica)
                with _lock:
                    _fila.append(musica)
                salvar_fila()
                registrar_historico(musica)
                recorde_pedido(conta, musica)
                acordar_trabalhador()
                return self.enviar(200, {"ok": True, "id": musica["id"]})

            if rota == "/api/fila/apagar":
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                if not pode_apagar(musica, dados.get("token"), self.client_address[0]):
                    return self.enviar(403, {"erro": "você só pode apagar as suas músicas (moderador e host apagam qualquer uma)"})
                with _lock:
                    _fila.remove(musica)
                salvar_fila()
                atualizar_historico(musica["id"], estado_final="apagada")
                descartar_arquivos_item(musica)
                acordar_trabalhador()
                return self.enviar(200, {"ok": True})

            if rota == "/api/fila/atualizar":
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                for campo in ("letra", "letra_info", "arte"):
                    if campo in dados:
                        musica[campo] = dados[campo]
                if dados.get("letra"):
                    info = str(dados.get("letra_info") or "")
                    artista_i, _, nome_i = info.partition(" — ")
                    nova = {"id": None, "artista": artista_i or None,
                            "musica": nome_i or None, "album": None,
                            "duracao": None,
                            "sincronizada": dados["letra"]}
                    aplicar_candidatas_letra(
                        musica, [nova] + candidatas_da_musica(musica),
                        indice=0)
                    _persistir_letra_musica(musica)
                if "arte" in dados:
                    # fundo escolhido na mão manda: atualiza a capa salva na
                    # biblioteca (senão o fundo voltava pra capa antiga)
                    pasta = _pasta_segura(musica.get("pasta"))
                    if pasta is not None and pasta.is_dir():
                        capa = baixar_capa(dados.get("arte"), pasta)
                        for nome in ("capa.jpg", "capa.png"):
                            if nome != capa:
                                try:
                                    (pasta / nome).unlink()
                                except OSError:
                                    pass
                salvar_fila()
                return self.enviar(200, {"ok": True})

            if rota == "/api/fila/letra":
                # trocar entre as até 5 candidatas guardadas, na hora,
                # sem baixar de novo; a escolha fica salva na música
                if not pode_cantar(dados.get("token"),
                                   self.client_address[0]):
                    return self.enviar(403, {"erro": "trocar a letra é no palco/host ou moderador"})
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                candidatas = candidatas_da_musica(musica)
                nova = dados.get("candidata")
                if isinstance(nova, dict) and nova.get("sincronizada"):
                    candidatas = [nova] + candidatas
                    indice = 0
                else:
                    try:
                        indice = int(dados.get("indice"))
                    except (TypeError, ValueError):
                        return self.enviar(400, {"erro": "escolha uma candidata"})
                    if not candidatas or not 0 <= indice < len(candidatas):
                        return self.enviar(400, {"erro": "candidata inválida"})
                aplicar_candidatas_letra(musica, candidatas, indice=indice)
                _persistir_letra_musica(musica)
                salvar_fila()
                return self.enviar(200, {
                    "ok": True, "letra": musica.get("letra"),
                    "letra_info": musica.get("letra_info"),
                    "indice": musica.get("letra_indice") or 0,
                    "candidatas": [
                        {k: c.get(k) for k in
                         ("id", "artista", "musica", "album", "duracao")}
                        for c in musica.get("letra_candidatas") or []]})

            if rota == "/api/fila/tentar-de-novo":
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                musica["estado"] = "aguardando"
                musica["erro"] = None
                musica["baixar_agora"] = True
                salvar_fila()
                atualizar_historico(musica["id"], estado_final="processando")
                acordar_trabalhador()
                return self.enviar(200, {"ok": True})

            if rota == "/api/fila/preparar":
                # baixa (de novo) uma música cuja temporária foi excluída
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                if not pode_apagar(musica, dados.get("token"), self.client_address[0]):
                    return self.enviar(403, {"erro": "só o host, um moderador ou quem pediu prepara a música"})
                if musica.get("estado") != "pronto":
                    musica["estado"] = "aguardando"
                    musica["erro"] = None
                    musica["baixar_agora"] = True
                    salvar_fila()
                    acordar_trabalhador()
                return self.enviar(200, {"ok": True, "estado": musica.get("estado")})

            if rota == "/api/pasta-musicas/abrir":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "a pasta de músicas é só no PC do host"})
                pasta = pasta_musicas()
                aberto = False
                if not os.environ.get("KARAOKE_NAO_ABRIR_EXPLORADOR"):
                    try:
                        if os.name == "nt":
                            os.startfile(str(pasta))  # explorador do Windows
                        elif sys.platform == "darwin":
                            subprocess.Popen(["open", str(pasta)])
                        else:
                            subprocess.Popen(["xdg-open", str(pasta)])
                        aberto = True
                    except OSError:
                        aberto = False
                return self.enviar(200, {"ok": True, "caminho": str(pasta),
                                         "aberto": aberto})

            if rota == "/api/fechar/decidir":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "só o host no PC encerra a noite"})
                resultado = decidir_salvar_ao_fechar(bool(dados.get("salvar")))
                if dados.get("encerrar") and _servidor is not None:
                    threading.Timer(0.3, _servidor.shutdown).start()
                return self.enviar(200, {"ok": True, **resultado,
                                         "encerrando": bool(dados.get("encerrar"))})

            if rota == "/api/sessao/criar":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "só quem está no PC (host) pode criar uma nova sessão — por enquanto é só local, nada de host online"})
                if _sessao:
                    return self.enviar(409, {"erro": "Já existe uma sessão ativa. Encerre a sessão atual (Encerrar noite) antes de criar outra."})
                # Conta NÃO é obrigatória (Igor, 2026-12-29): conta é
                # só da fase online. Host local cria sessão sem login,
                # com nome simples opcional; se vier logado, vincula.
                conta = conta_por_token(dados.get("conta_token"))
                entrada = str(dados.get("entrada") or "ambos").strip().lower()
                if entrada not in ENTRADAS_SESSAO:
                    return self.enviar(400, {"erro": "entrada inválida: use 'codigo', 'qr' ou 'ambos'"})
                modo = str(dados.get("modo_arquivos") or "fixo").strip().lower()
                if modo not in MODOS_ARQUIVOS:
                    return self.enviar(400, {"erro": "modo de arquivos inválido: use 'temporario' ou 'fixo'"})
                host_nome = str(dados.get("host_nome") or "").strip()[:40] \
                    or (conta.get("usuario") if conta else "Host")
                nome = str(dados.get("nome") or "").strip()[:80] \
                    or f"Noite de {host_nome}"
                _sessao = {
                    "codigo": gerar_codigo_sessao(),
                    "criada_em": agora(),
                    "nome": nome,
                    "dono_conta_id": conta.get("id") if conta else None,
                    "dono_usuario": host_nome,
                    "entrada": entrada,
                    "limite_pessoas": normalizar_limite_pessoas(dados.get("limite_pessoas")),
                    "modo_arquivos": modo,
                    "limite_gb": normalizar_limite_gb(dados.get("limite_gb")),
                    "permitir_importacao_setlist": bool(
                        dados.get("permitir_importacao_setlist")),
                }
                salvar_sessao()
                if conta:
                    recorde_sessao_criada(conta)
                return self.enviar(200, {"ok": True, **sessao_publica(True)})

            if rota == "/api/historico/tocada":
                # Entrou no palco (começou a tocar). Isto NÃO conta em
                # nenhum recorde — cantadas, tocadas nas salas e maior
                # sessão só contam no fim natural, em /cantada abaixo.
                mid = str(dados.get("id") or "")
                entrada = next((e for e in _historico if e.get("id") == mid), None)
                if not entrada:
                    return self.enviar(404, {"erro": "música não encontrada no histórico"})
                # cantada_em presente (None) marca que esta música já está
                # sob a regra nova: reconstrução não a conta como cantada
                # só por ter tocado.
                atualizar_historico(mid, tocada_em=agora(),
                                    cantada_em=entrada.get("cantada_em"))
                return self.enviar(200, {"ok": True})

            if rota == "/api/historico/cantada":
                # Fim natural da reprodução no palco (evento 'ended' do
                # áudio): só aqui a música conta nos recordes — cantada
                # para quem pediu, tocadas nas salas e maior sessão
                # para o host. Skip (voto ou forçado) nunca passa por
                # aqui — e mesmo se um 'ended' atrasado chegar depois
                # do pulo, a música pulada/fora do palco não conta.
                usuario = usuario_por_token(dados.get("token"))
                if not eh_host(self.client_address[0]) and not (usuario and usuario.get("tipo") == "moderador"):
                    return self.enviar(403, {"erro": "só o host ou um moderador comanda o palco"})
                mid = str(dados.get("id") or "")
                entrada = next((e for e in _historico if e.get("id") == mid), None)
                if not entrada:
                    return self.enviar(404, {"erro": "música não encontrada no histórico"})
                if entrada.get("cantada_em"):
                    # recarregar/repetir e terminar de novo não duplica
                    return self.enviar(200, {"ok": True, "contada": False,
                                             "ja_contada": True})
                if entrada.get("estado_final") == "pulada":
                    return self.enviar(200, {"ok": True, "contada": False,
                                             "motivo": "pulada não conta nos recordes"})
                if not entrada.get("tocada_em"):
                    return self.enviar(400, {"erro": "música não estava no palco"})
                if _tocando_id != mid:
                    return self.enviar(200, {"ok": True, "contada": False,
                                             "motivo": "música não está mais no palco"})
                # garantir recordes antes de marcar cantada (reconstrução
                # do histórico não pode contar esta música de novo)
                conta_cantor = conta_por_id(entrada.get("conta_id")) \
                    or conta_por_usuario(entrada.get("quem"))
                if conta_cantor:
                    garantir_recordes(conta_cantor)
                if _sessao:
                    dono = conta_por_id(_sessao.get("dono_conta_id"))
                    if dono:
                        garantir_recordes(dono)
                atualizar_historico(mid, cantada_em=agora(),
                                    estado_final="cantada")
                recorde_musica_terminada(entrada, achar(mid))
                acordar_trabalhador()
                return self.enviar(200, {"ok": True, "contada": True})

            if rota == "/api/historico/readicionar":
                conta = conta_por_token(dados.get("conta_token"))
                quem = str(dados.get("quem") or "").strip()[:40]
                if conta:
                    quem = conta["usuario"]
                if not quem:
                    return self.enviar(400, {"erro": "coloque seu nome para pedir uma música"})
                erro = erro_sessao(dados) or erro_limite_pessoas(
                    dados.get("token"), self.client_address[0])
                if erro:
                    return self.enviar(403, {"erro": erro})
                entrada = next((e for e in _historico if e.get("id") == str(dados.get("id") or "")), None)
                if not entrada:
                    return self.enviar(404, {"erro": "música não encontrada no histórico"})
                usuario = registrar_usuario(dados.get("token"), quem,
                                            dados.get("dispositivo"),
                                            self.headers.get("User-Agent", ""),
                                            conta=conta,
                                            anfitriao=eh_host(self.client_address[0]))
                musica = {
                    "id": uuid.uuid4().hex,
                    "sessao": _sessao["codigo"],
                    "video_id": entrada["video_id"],
                    "titulo": entrada.get("titulo") or "",
                    "canal": entrada.get("canal") or "",
                    "duracao": entrada.get("duracao"),
                    "thumb": entrada.get("thumb") or "",
                    "quem": quem,
                    "token": str(dados.get("token") or ""),
                    "usuario_id": usuario.get("id") if usuario else None,
                    "conta_id": conta.get("id") if conta else None,
                    "estado": "aguardando",
                    "erro": None, "letra": None, "letra_info": None,
                    "arte": None, "escala": None, "modo_separacao": None,
                    "criado_em": agora(),
                }
                preparar_item_fila(musica)
                with _lock:
                    _fila.append(musica)
                salvar_fila()
                registrar_historico(musica)
                recorde_pedido(conta, musica)
                acordar_trabalhador()
                return self.enviar(200, {"ok": True, "id": musica["id"]})

            if rota == "/api/historico/limpar":
                if not eh_host(self.client_address[0]):
                    return self.enviar(403, {"erro": "só quem está no PC pode limpar o histórico"})
                with _lock:
                    _historico.clear()
                salvar_historico()
                return self.enviar(200, {"ok": True})

            return self.enviar(404, {"erro": "rota não encontrada"})
        except Exception as e:
            return self.enviar(500, {"erro": str(e)[:400]})


def aviso_ao_fechar_no_console():
    """Aviso de fechamento no console (Ctrl+C / encerrar o servidor).

    No modo fixo, antes de fechar de vez: pergunta se deseja manter as
    músicas salvas neste dispositivo. Sem console interativo, nada é
    apagado — a decisão fica pendente para a próxima abertura.
    """
    pendentes = pendentes_para_salvar()
    if not pendentes:
        decidir_salvar_ao_fechar(True)  # só limpa as temporárias
        return
    print(f"\nVocê está saindo do jogo sem manter as músicas salvas neste "
          f"dispositivo ({len(pendentes)} música(s) de hoje em "
          f"{pasta_musicas()}).")
    if not sys.stdin.isatty():
        print("Nada foi apagado: decida ao abrir o jogo de novo "
              "(botão Encerrar noite na tela do host).")
        return
    try:
        resposta = input("Deseja salvar as músicas tocadas hoje? [S/n] ").strip().lower()
    except EOFError:
        resposta = ""
    salvar = resposta not in ("n", "nao", "não", "no")
    decidir_salvar_ao_fechar(salvar)
    print("Músicas salvas para sempre neste dispositivo 🎶" if salvar
          else "Músicas de hoje apagadas. Até a próxima noite!")



def _registrar_janela(msg):
    try:
        DATA.mkdir(exist_ok=True)
        with open(DATA / "janela.log", "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except OSError:
        pass


def esperar_servidor(porta, timeout=15):
    """Healthcheck: só abre a janela quando /api/info responde 200."""
    limite = time.time() + timeout
    ultimo = None
    while time.time() < limite:
        try:
            with urllib.request.urlopen(
                    f"http://localhost:{porta}/api/info", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception as e:
            ultimo = e
        time.sleep(0.2)
    _registrar_janela(f"healthcheck falhou porta {porta}: {ultimo!r}")
    return False


def _aviso_erro_amigavel(texto):
    """Caixinha de erro visível (Tk), sem console. Nunca levanta."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        raiz = tk.Tk(); raiz.withdraw()
        messagebox.showerror("Karaokê da Galera", texto)
        raiz.destroy()
    except Exception:
        pass


def abrir_janela_app(url, ao_encerrar=None):
    """Janela de aplicativo própria (pywebview/WebView2), sem navegador
    externo e sem console. O servidor local continua por trás para os
    convidados no Wi-Fi. Fallback só se a janela falhar: Edge/Chrome em
    modo app (--app, janela sem abas/barra) e, em último caso, navegador,
    sempre registrando o motivo em data/janela.log."""
    registrar = _registrar_janela
    # garante vendor_app no caminho mesmo se extraído agora
    garantir_vendor_app()
    if (ROOT / "vendor_app").is_dir() and str(ROOT / "vendor_app") not in sys.path:
        sys.path.insert(0, str(ROOT / "vendor_app"))
    if os.name == "nt":
        # CAUSA RAIZ do fallback pro Edge: o pywebview adiciona ao PATH
        # "webview/lib/win-x64" (inexistente); a WebView2Loader.dll de
        # verdade fica em lib/runtimes/win-x64/native. Sem ela no caminho
        # de DLLs, criar o WebView2 falhava e caía no Edge --app.
        for pasta_dll in (ROOT / "vendor_app/webview/lib/runtimes/win-x64/native",
                          ROOT / "vendor_app/webview/lib"):
            if pasta_dll.is_dir():
                os.environ["PATH"] = str(pasta_dll) + os.pathsep + os.environ.get("PATH", "")
                try:
                    os.add_dll_directory(str(pasta_dll))
                except (OSError, AttributeError):
                    pass
        # Ícone nosso na barra de tarefas (não o do pythonw/Edge):
        # identidade própria do app no Windows antes de criar a janela.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Igor.KaraokeDaGalera")
        except Exception as e:
            registrar(f"AppUserModelID falhou: {e!r}")
    try:
        import importlib
        importlib.invalidate_caches()
        import webview
        icone = ROOT.parent / "karaoke.ico"
        if not icone.exists():
            icone = ROOT / "karaoke.ico"
        janela_app = webview.create_window(
            "Karaokê da Galera", url, width=1280, height=820,
            min_size=(900, 600), background_color="#0a1128")
        encerrando = {"sim": False}

        def ao_clicar_x():
            # Aviso imediato: segura a janela aberta mostrando
            # "Encerrando servidor..." enquanto encerra/salva em
            # segundo plano; só fecha de verdade no fim. Sem travar
            # a interface e sem console.
            if encerrando["sim"]:
                return False
            encerrando["sim"] = True
            try:
                janela_app.evaluate_js(
                    "(()=>{const d=document.createElement('div');"
                    "d.textContent='Encerrando servidor...';"
                    "d.style.cssText='position:fixed;inset:0;z-index:99999;"
                    "display:flex;align-items:center;justify-content:center;"
                    "background:#0a1128;color:#fff;"
                    "font:600 28px Segoe UI,sans-serif';"
                    "document.body.appendChild(d);})()")
            except Exception:
                pass

            def encerrar_e_fechar():
                try:
                    if ao_encerrar:
                        ao_encerrar()
                except Exception as e:
                    registrar(f"encerrar servidor falhou: {e!r}")
                finally:
                    try:
                        janela_app.destroy()
                    except Exception:
                        pass

            threading.Thread(target=encerrar_e_fechar, daemon=True).start()
            return False  # não fecha ainda: o aviso fica visível

        def ao_mostrar():
            # pywebview só aceita icon= em GTK/Qt; no Windows o ícone da
            # janela/taskbar vem do Form WinForms. Seta o nosso .ico.
            try:
                if icone.exists() and getattr(janela_app, "native", None):
                    import clr  # noqa
                    clr.AddReference("System.Drawing")
                    from System.Drawing import Icon as IconeWin
                    janela_app.native.Icon = IconeWin(str(icone))
            except Exception as e:
                registrar(f"ícone da janela falhou: {e!r}")
        try:
            janela_app.events.shown += ao_mostrar
        except Exception:
            pass
        try:
            janela_app.events.closing += ao_clicar_x
        except Exception:
            pass
        # Só WebView2 (janela própria). Nada de gui padrão/mshtml/Edge:
        # se falhar, o except abaixo mostra erro claro.
        webview.start(gui="edgechromium" if os.name == "nt" else None,
                      icon=str(icone) if icone.exists() else None)
        return "pywebview"
    except Exception as e:
        import traceback
        registrar("janela própria falhou (sem fallback pro Edge)\n"
                  + traceback.format_exc())
        # Sem fallback silencioso pro Edge: erro claro pro jogador.
        _aviso_erro_amigavel(
            "Não consegui abrir a janela do Karaokê da Galera.\n\n"
            "O jogo NÃO foi aberto no Edge. Feche e tente de novo; "
            "se continuar, mande o arquivo data/janela.log pro Igor.\n\n"
            f"Detalhe: {e}")
        if ao_encerrar:
            ao_encerrar()
        return "erro-janela"

def main():
    global _servidor
    ap = argparse.ArgumentParser(description="Karaokê da Galera (servidor local)")
    ap.add_argument("--porta", type=int, default=PORT_PADRAO)
    ap.add_argument("--abrir", action="store_true",
                    help="abre a janela do aplicativo (sem navegador externo)")
    ap.add_argument("--janela", default=None,
                    help="só abre a janela do aplicativo nesta URL (sem subir servidor)")
    args = ap.parse_args()
    if args.janela:
        abrir_janela_app(args.janela)
        return

    carregar_fila()
    carregar_historico()
    carregar_sessao()
    carregar_usuarios()
    carregar_contas()
    carregar_recordes()
    for conta in list(_contas):  # contas antigas: reconstrói do histórico 1x
        garantir_recordes(conta)
    carregar_palco()
    migrar_media_antiga()
    try:
        servidor = ThreadingHTTPServer(("0.0.0.0", args.porta), Manipulador)
    except OSError as e:
        _registrar_janela(f"servidor não subiu na porta {args.porta}: {e!r}")
        if esperar_servidor(args.porta, timeout=3):
            # já tem um servidor nosso de pé (abertura anterior)
            if args.abrir:
                abrir_janela_app(f"http://localhost:{args.porta}/")
            return
        _aviso_erro_amigavel(
            "Não consegui subir o servidor do Karaokê "
            f"(porta {args.porta} ocupada ou bloqueada).\n\n"
            "Feche outras aberturas do Karaokê e tente de novo. "
            "Detalhes em data/janela.log.")
        return
    _servidor = servidor
    ip = ip_local()
    print("=" * 60)
    print("  KARAOKE DA GALERA rodando!")
    print(f"  Neste PC:        http://localhost:{args.porta}/")
    print(f"  Celular (Wi-Fi): http://{ip}:{args.porta}/")
    print("  Mostre o QR code na tela para a galera entrar.")
    print(f"  Músicas em: {pasta_musicas()}")
    print("  Para parar: botão Encerrar noite na tela, ou Ctrl+C aqui.")
    print("=" * 60)
    acordar_trabalhador()
    if args.abrir:
        # servidor em segundo plano; a janela do app é a tela principal.
        # Fechar a janela encerra o servidor (convidados caem junto).
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        encerrado = threading.Event()

        def encerrar_servidor():
            if encerrado.is_set():
                return
            encerrado.set()
            servidor.shutdown()
            servidor.server_close()

        if not esperar_servidor(args.porta):
            _aviso_erro_amigavel(
                "O servidor do Karaokê não respondeu a tempo.\n\n"
                "Tente abrir de novo; detalhes em data/janela.log.")
            encerrar_servidor()
            return
        try:
            abrir_janela_app(f"http://localhost:{args.porta}/",
                             ao_encerrar=encerrar_servidor)
        finally:
            encerrar_servidor()
        return
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        aviso_ao_fechar_no_console()
        print("\nAté a próxima noite de karaokê!")


if __name__ == "__main__":
    main()
