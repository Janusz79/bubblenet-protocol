"""Compila la libreria di presenza per il PC, con gcc, clang o Visual Studio.

Uso: python compila.py            (il risultato va in build/)
"""
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

QUI = Path(__file__).resolve().parent
NOME = {"win32": "bubblenet.dll", "darwin": "libbubblenet.dylib"}.get(sys.platform, "libbubblenet.so")
USCITA = QUI / "build" / NOME
SORGENTI = [QUI / "src" / "bubblenet.c", QUI / "include" / "bubblenet.h"]


def _vcvars():
    for base in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
        trovati = sorted(glob.glob(f"{base}/Microsoft Visual Studio/*/*/VC/Auxiliary/Build/vcvars64.bat"))
        if base and trovati:
            return trovati[-1]
    return None


def compila(forza=False):
    if not forza and USCITA.exists() and USCITA.stat().st_mtime >= max(s.stat().st_mtime for s in SORGENTI):
        return USCITA
    USCITA.parent.mkdir(exist_ok=True)
    cc = next((c for c in ("gcc", "clang", "cc") if shutil.which(c)), None)
    if cc:
        cmd = [cc, "-std=c99", "-O2", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", "-DBN_SHARED",
               f"-I{QUI / 'include'}", str(SORGENTI[0]), "-o", str(USCITA)]
        r = subprocess.run(cmd, capture_output=True, text=True)
    elif sys.platform == "win32" and _vcvars():
        bat = USCITA.parent / "compila.bat"
        bat.write_text(
            "@echo off\r\n"
            f'call "{_vcvars()}" >nul || exit /b 1\r\n'
            f'cd /d "{USCITA.parent}"\r\n'
            f'cl /nologo /O2 /W4 /WX /LD /DBN_SHARED /I"{QUI / "include"}" "{SORGENTI[0]}" /Fe:"{USCITA}"\r\n')
        r = subprocess.run(["cmd", "/c", str(bat)], capture_output=True, text=True, errors="replace")
    else:
        sys.exit("Serve un compilatore C: gcc, clang o Visual Studio Build Tools.")
    if r.returncode:
        sys.exit(f"Compilazione fallita:\n{r.stdout}\n{r.stderr}")
    return USCITA


if __name__ == "__main__":
    print(compila(forza=True))
