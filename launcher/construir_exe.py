#!/usr/bin/env python3
"""Gera o "Karaokê da Galera.exe" (Windows, sem console/cmd).

O .exe é um stub nativo mínimo (exe/launcher_stub.c, WinMain, subsistema
WINDOWS) que sobe `python\\pythonw.exe launcher.py` — pythonw também não
abre console. Ícone e versão vêm de exe/karaoke.rc + exe/karaoke.ico.

Funciona no Linux (clang + lld-link + llvm-rc + llvm-dlltool, sem CRT)
e no Windows com as mesmas ferramentas LLVM no PATH. Não precisa de
PyInstaller nem de um Windows para compilar.

Uso:  python construir_exe.py [--saida "Karaokê da Galera.exe"]
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
EXE_DIR = AQUI / "exe"


def ferramenta(nome):
    caminho = shutil.which(nome)
    if not caminho:
        # instalações LLVM comuns fora do PATH
        for base in (Path("/usr/lib/llvm-23/bin"), Path("/usr/lib/llvm/bin")):
            if (base / nome).exists():
                return str(base / nome)
        raise SystemExit(f"ferramenta não encontrada: {nome} "
                         "(instale clang/lld/llvm ou ponha no PATH)")
    return caminho


def rodar(cmd):
    print("+", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True)


def construir(saida: Path):
    clang = ferramenta("clang")
    lld_link = ferramenta("lld-link")
    llvm_rc = ferramenta("llvm-rc")
    dlltool = ferramenta("llvm-dlltool")
    with tempfile.TemporaryDirectory(prefix="karaoke-exe-") as tmp:
        tmp = Path(tmp)
        for lib in ("kernel32", "user32"):
            rodar([dlltool, "-m", "i386:x86-64", "-d", EXE_DIR / f"{lib}.def",
                   "-l", tmp / f"{lib}.lib"])
        rodar([clang, "-target", "x86_64-windows-msvc", "-O2", "-fno-builtin", "-fshort-wchar",
               "-c", EXE_DIR / "launcher_stub.c", "-o", tmp / "launcher_stub.obj"])
        rodar([llvm_rc, "/C", "65001", "/fo", tmp / "karaoke.res", EXE_DIR / "karaoke.rc"])
        saida.parent.mkdir(parents=True, exist_ok=True)
        rodar([lld_link, "/subsystem:windows", "/entry:WinMain",
               "/nodefaultlib", f"/out:{saida}",
               tmp / "launcher_stub.obj", tmp / "karaoke.res",
               tmp / "kernel32.lib", tmp / "user32.lib"])
    print(f"Gerado: {saida} ({saida.stat().st_size} bytes)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Gerar Karaokê da Galera.exe")
    ap.add_argument("--saida", default=str(AQUI / "Karaokê da Galera.exe"))
    construir(Path(ap.parse_args().saida))
