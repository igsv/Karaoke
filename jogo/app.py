#!/usr/bin/env python3
"""
Karaokê da Galera — servidor local caseiro.
Uso privado, em casa, com amigos na mesma rede Wi-Fi.

Somente biblioteca padrão do Python no servidor.
Dependências externas (ver requirements.txt): yt-dlp e segno (QR code).
Separação de vocal por IA (opcional, ver README): demucs.
"""
import argparse
import hashlib
import hmac
import io
import json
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
import urllib.parse
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
MEDIA = DATA / "media"  # legado (antes da biblioteca em Documentos); só migração

# pacote portable: dependências puras embutidas (ex.: segno do QR code)
_site_embutido = ROOT / "python" / "Lib" / "site-packages"
if _site_embutido.is_dir() and str(_site_embutido) not in sys.path:
    sys.path.append(str(_site_embutido))
QUEUE_FILE = DATA / "fila.json"
HISTORY_FILE = DATA / "historico.json"
SESSION_FILE = DATA / "sessao.json"
USERS_FILE = DATA / "usuarios.json"
CONTAS_FILE = DATA / "contas.json"
RECORDES_FILE = DATA / "recordes.json"
PALCO_FILE = DATA / "palco.json"
PORT_PADRAO = 8765
VERSAO = "1.3.0"  # maior.menor.correção

# pacote portable: ffmpeg embutido (pasta ffmpeg/) entra no PATH sozinho
_ffmpeg_local = ROOT / "ffmpeg"
if _ffmpeg_local.is_dir():
    os.environ["PATH"] = str(_ffmpeg_local) + os.pathsep + os.environ.get("PATH", "")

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


def salvar_fila():
    with _lock:
        tmp = QUEUE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_fila, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(QUEUE_FILE)


def carregar_fila():
    global _fila
    if QUEUE_FILE.exists():
        try:
            _fila = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
            for m in _fila:  # o que estava no meio do caminho volta pra fila
                if m.get("estado") in ("baixando", "separando", "detectando"):
                    m["estado"] = "aguardando"
        except (ValueError, OSError):
            _fila = []


def salvar_historico():
    with _lock:
        tmp = HISTORY_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_historico, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(HISTORY_FILE)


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
        tmp = SESSION_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_sessao, ensure_ascii=False), encoding="utf-8")
        tmp.replace(SESSION_FILE)


def carregar_sessao():
    global _sessao
    if SESSION_FILE.exists():
        try:
            _sessao = normalizar_sessao(json.loads(SESSION_FILE.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            _sessao = None


# ---------------------------------------------------------------- sessão local
# Decisões do Igor (2026-12-23): por enquanto SÓ local (host online é ideia
# futura marcada, não implementar agora). O host loga com a conta dele e fica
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
    return sessao


def participantes_da_sessao():
    """Convidados que entraram na sessão atual (o host/dono não ocupa vaga)."""
    if not _sessao:
        return []
    codigo = _sessao.get("codigo")
    dono = _sessao.get("dono_conta_id")
    return [u for u in _usuarios
            if u.get("sessao") == codigo and not u.get("anfitriao")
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
        "pasta_musicas": str(pasta_musicas()) if sou_host else None,
        "eh_host": sou_host,
    }


# ---------------------------------------------------------------- usuários
def salvar_usuarios():
    with _lock:
        tmp = USERS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_usuarios, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(USERS_FILE)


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
        tmp = CONTAS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_contas, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(CONTAS_FILE)
        _contas_mtime = CONTAS_FILE.stat().st_mtime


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
        tmp = RECORDES_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_recordes, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        tmp.replace(RECORDES_FILE)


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
        tmp = PALCO_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"tocando_id": _tocando_id, "votos": sorted(_votos_pular)}),
                       encoding="utf-8")
        tmp.replace(PALCO_FILE)


def carregar_palco():
    global _tocando_id
    if PALCO_FILE.exists():
        try:
            dados = json.loads(PALCO_FILE.read_text(encoding="utf-8"))
            _tocando_id = dados.get("tocando_id")
            _votos_pular.update(dados.get("votos") or [])
        except (ValueError, OSError):
            _tocando_id = None


def presentes_na_sessao():
    codigo = _sessao.get("codigo") if _sessao else None
    if not codigo:
        return []
    return [u for u in _usuarios
            if u.get("sessao") == codigo and agora() - (u.get("visto_em") or 0) <= 90]


def maioria_para_pular():
    return len(presentes_na_sessao()) // 2 + 1


def estado_palco(token="", endereco=""):
    usuario = usuario_por_token(token)
    return {
        "tocando_id": _tocando_id,
        "votos": len(_votos_pular),
        "presentes": len(presentes_na_sessao()),
        "maioria": maioria_para_pular(),
        "meu_voto": str(token or "") in _votos_pular,
        "pode_forcar": eh_host(endereco) or bool(usuario and usuario.get("tipo") == "moderador"),
    }


def pular_atual():
    """Tira a música atual da fila e aponta o palco para a próxima. Retorna a próxima ou None."""
    global _tocando_id
    atual = achar(_tocando_id) if _tocando_id else None
    proxima = None
    if atual:
        indice = _fila.index(atual)
        depois = _fila[indice + 1:]
        proxima = next((m for m in depois if m.get("estado") == "pronto"), None) or (depois[0] if depois else None)
        with _lock:
            _fila.remove(atual)
        salvar_fila()
        atualizar_historico(atual["id"], estado_final="pulada")
        descartar_arquivos_item(atual)
    _tocando_id = proxima["id"] if proxima else None
    _votos_pular.clear()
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


def rodar(cmd, timeout=None):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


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
def limpar_titulo(titulo):
    """Tira ruído comum de título de YouTube: (Official Video), [HD], etc."""
    t = re.sub(r"[\(\[][^\)\]]*(official|oficial|video|vídeo|audio|áudio|lyric|letra|hd|4k|remaster|clipe)[^\)\]]*[\)\]]",
               "", titulo, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -–—|")


def separar_artista_musica(titulo, canal=""):
    t = limpar_titulo(titulo)
    for sep in (" - ", " – ", " — ", " | "):
        if sep in t:
            a, m = t.split(sep, 1)
            return a.strip(), m.strip()
    return (canal or "").strip(), t


def buscar_letra(artista, musica):
    """Retorna lista de candidatos do LRCLib com letra sincronizada."""
    params = {}
    if artista:
        params["artist_name"] = artista
    if musica:
        params["track_name"] = musica
    url = "https://lrclib.net/api/search?" + urllib.parse.urlencode(params)
    try:
        dados = http_json(url)
    except Exception:
        dados = []
    if not dados and (artista or musica):  # tenta busca livre
        q = f"{artista} {musica}".strip()
        try:
            dados = http_json("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": q}))
        except Exception:
            dados = []
    saida = []
    for d in dados or []:
        if d.get("syncedLyrics"):
            saida.append({
                "id": d.get("id"),
                "artista": d.get("artistName"),
                "musica": d.get("trackName"),
                "album": d.get("albumName"),
                "duracao": d.get("duration"),
                "sincronizada": d["syncedLyrics"],
            })
    return saida[:8]


# ---------------------------------------------------------------- arte (iTunes)
def buscar_arte(termo):
    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
        {"term": termo, "media": "music", "entity": "album", "limit": 8})
    try:
        dados = http_json(url)
    except Exception:
        return []
    saida = []
    for r in dados.get("results", []):
        arte = r.get("artworkUrl100", "")
        if arte:
            saida.append({
                "album": r.get("collectionName"),
                "artista": r.get("artistName"),
                "arte": arte.replace("100x100", "1200x1200"),
                "arte_pequena": arte,
            })
    return saida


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
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / "meta.tmp"
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(pasta / "meta.json")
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


def _pastas_protegidas():
    """Pastinhas que a regra temporária não apaga: a do palco e a próxima."""
    protegidas = set()
    if _tocando_id:
        indice = next((i for i, m in enumerate(_fila) if m["id"] == _tocando_id), None)
        if indice is not None:
            for m in _fila[indice:indice + 2]:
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


def preparar_item_fila(musica):
    """Campos de arquivo da música, conforme o modo da sala em que entrou."""
    musica.setdefault("modo_arquivos",
                      (_sessao or {}).get("modo_arquivos") or "fixo")
    musica.setdefault("limite_gb", (_sessao or {}).get("limite_gb"))
    musica.setdefault("baixar_agora", True)
    musica.setdefault("arquivo_excluido", False)
    musica.setdefault("pasta", None)
    musica.setdefault("arquivo_estado", None)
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
    preparar_item_fila(musica)
    try:
        # repetir a mesma música não rebaixa: se já está na biblioteca, reusa
        nome_existente, meta_existente = achar_na_biblioteca(musica["video_id"])
        if nome_existente:
            musica["pasta"] = nome_existente
            musica["arquivo_estado"] = meta_existente.get("estado") or "salvo"
            musica["arquivo_excluido"] = False
            musica["baixar_agora"] = False
            for campo in ("letra", "letra_info", "arte", "escala", "modo_separacao"):
                if not musica.get(campo) and meta_existente.get(campo):
                    musica[campo] = meta_existente[campo]
            musica["estado"] = "pronto"
            musica["erro"] = None
            meta_existente["ultimo_uso_em"] = agora()
            salvar_meta(pasta_musicas() / nome_existente, meta_existente)
            salvar_fila()
            atualizar_historico(musica["id"], estado_final="pronta")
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

        # letra e arte automáticas (a pessoa pode trocar depois na tela)
        artista, nome = separar_artista_musica(musica["titulo"], musica.get("canal", ""))
        letras = buscar_letra(artista, nome)
        if letras:
            musica["letra"] = letras[0]["sincronizada"]
            musica["letra_info"] = f"{letras[0]['artista']} — {letras[0]['musica']}"
        artes = buscar_arte(f"{artista} {nome}".strip())
        if artes:
            musica["arte"] = artes[0]["arte"]

        # todos os arquivos da música ficam dentro da pastinha dela
        if musica.get("letra"):
            (pasta / "letra.lrc").write_text(musica["letra"], encoding="utf-8")
        capa = baixar_capa(musica.get("arte"), pasta)
        meta = ler_meta(pasta)
        meta.update({"letra": musica.get("letra"),
                     "letra_info": musica.get("letra_info"),
                     "arte": musica.get("arte"), "capa": capa,
                     "escala": musica.get("escala"),
                     "modo_separacao": musica.get("modo_separacao"),
                     "tamanho_bytes": tamanho_pasta(pasta),
                     "atualizada_em": agora()})
        salvar_meta(pasta, meta)

        musica["estado"] = "pronto"
        musica["erro"] = None
        musica["baixar_agora"] = False
    except Exception as e:  # mantém a fila viva mesmo se uma música falhar
        musica["estado"] = "erro"
        musica["erro"] = str(e)[:400]
        musica["baixar_agora"] = False
    salvar_fila()
    atualizar_historico(musica["id"],
                        estado_final="pronta" if musica["estado"] == "pronto" else "erro")


def trabalhador():
    global _processando
    while True:
        proxima = None
        with _lock:
            for m in _fila:
                # temporária excluída espera a vez dela (preparar), sem
                # rebaixar sozinha e apagar a música nova em seguida
                if m.get("estado") == "aguardando" and m.get("baixar_agora") is not False:
                    proxima = m
                    break
        if proxima is None:
            with _lock:
                _processando = False
            return
        processar(proxima)


def acordar_trabalhador():
    global _processando
    with _lock:
        if _processando:
            return
        _processando = True
    threading.Thread(target=trabalhador, daemon=True).start()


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
            if rota in ("/", "/index.html"):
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
                    fila_publica.append(item)
                return self.enviar(200, {"fila": fila_publica})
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
        global _sessao, _tocando_id
        rota = urllib.parse.urlparse(self.path).path
        dados = self.corpo_json()
        try:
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
                    salvar_palco()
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
                return self.enviar(200, {"ok": True})

            if rota == "/api/fila/atualizar":
                musica = achar(str(dados.get("id") or ""))
                if not musica:
                    return self.enviar(404, {"erro": "música não encontrada"})
                for campo in ("letra", "letra_info", "arte"):
                    if campo in dados:
                        musica[campo] = dados[campo]
                salvar_fila()
                return self.enviar(200, {"ok": True})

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
                conta = conta_por_token(dados.get("conta_token"))
                if not conta:
                    return self.enviar(401, {"erro": "o host precisa logar com a conta dele para criar a sessão"})
                entrada = str(dados.get("entrada") or "ambos").strip().lower()
                if entrada not in ENTRADAS_SESSAO:
                    return self.enviar(400, {"erro": "entrada inválida: use 'codigo', 'qr' ou 'ambos'"})
                modo = str(dados.get("modo_arquivos") or "fixo").strip().lower()
                if modo not in MODOS_ARQUIVOS:
                    return self.enviar(400, {"erro": "modo de arquivos inválido: use 'temporario' ou 'fixo'"})
                nome = str(dados.get("nome") or "").strip()[:80] \
                    or f"Noite de {conta['usuario']}"
                _sessao = {
                    "codigo": gerar_codigo_sessao(),
                    "criada_em": agora(),
                    "nome": nome,
                    "dono_conta_id": conta.get("id"),
                    "dono_usuario": conta.get("usuario"),
                    "entrada": entrada,
                    "limite_pessoas": normalizar_limite_pessoas(dados.get("limite_pessoas")),
                    "modo_arquivos": modo,
                    "limite_gb": normalizar_limite_gb(dados.get("limite_gb")),
                }
                salvar_sessao()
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


def main():
    global _servidor
    ap = argparse.ArgumentParser(description="Karaokê da Galera (servidor local)")
    ap.add_argument("--porta", type=int, default=PORT_PADRAO)
    ap.add_argument("--abrir", action="store_true", help="abre o navegador ao iniciar")
    args = ap.parse_args()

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
    servidor = ThreadingHTTPServer(("0.0.0.0", args.porta), Manipulador)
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
        threading.Timer(1.0, lambda: webbrowser.open(f"http://localhost:{args.porta}/")).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        aviso_ao_fechar_no_console()
        print("\nAté a próxima noite de karaokê!")


if __name__ == "__main__":
    main()
