#!/usr/bin/env python3
"""Ventana de PRESENTACIÓN de la demo (la que se graba). La abre demo_piloto.py; no se ejecuta a mano.

Espera órdenes del piloto (archivos en .demo_cola/), escribe el comando como si se tecleara, lo ejecuta de verdad
y muestra la salida con las líneas a explicar RESALTADAS y numeradas (▶1, ▶2, ...). El resto queda atenuado.
"""
import ctypes
import json
import os
import pathlib
import re
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
COLA = ROOT / ".demo_cola"
PROMPT = f"PS {ROOT}> "
RES = "\x1b[30;103m"      # negro sobre amarillo
DIM = "\x1b[90m"
TIT = "\x1b[1;96m"
CMD = "\x1b[97m"
FIN = "\x1b[0m"

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def preparar_ventana():
    """Colores ANSI, título, letra grande y ventana en la mitad derecha de la pantalla principal (Windows)."""
    if os.name != "nt":
        return
    os.system("")  # activa las secuencias de color en la consola clásica
    k32 = ctypes.windll.kernel32
    k32.SetConsoleTitleW("Windows PowerShell")

    class COORD(ctypes.Structure):
        _fields_ = [("X", ctypes.c_short), ("Y", ctypes.c_short)]

    class FONT(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("nFont", ctypes.c_ulong), ("dwFontSize", COORD),
                    ("FontFamily", ctypes.c_uint), ("FontWeight", ctypes.c_uint), ("FaceName", ctypes.c_wchar * 32)]
    try:
        f = FONT()
        f.cbSize = ctypes.sizeof(FONT)
        f.dwFontSize = COORD(0, int(os.environ.get("DEMO_FUENTE", "18")))
        f.FontFamily = 54
        f.FontWeight = 400
        f.FaceName = "Consolas"
        k32.SetCurrentConsoleFontEx(k32.GetStdHandle(-11), False, ctypes.byref(f))
    except Exception:
        pass
    try:
        u32 = ctypes.windll.user32
        ancho, alto = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
        x = int(ancho * 0.55)
        u32.MoveWindow(k32.GetConsoleWindow(), x, 0, ancho - x, alto - 40, True)
    except Exception:
        pass


def teclear(texto, con_prompt):
    if con_prompt:
        print(PROMPT, end="", flush=True)
    for ch in texto:
        print(CMD + ch + FIN, end="", flush=True)
        time.sleep(0.035)
    time.sleep(0.4)
    print()


def mostrar(salida, resaltar, ocultar, todas=()):
    n = 0
    usados = set()
    for linea in salida.splitlines():
        if any(o in linea for o in ocultar):
            continue
        linea = linea.replace(" info: ", " ").replace(" INFO: ", " ")
        if linea.startswith("=====") or linea.startswith("---"):
            print(TIT + linea + FIN)
            continue
        idx = next((i for i, p in enumerate(resaltar) if i not in usados and re.search(p, linea)), None)
        if idx is None and any(re.search(p, linea) for p in todas):
            idx = -1
        if idx is not None:
            if idx >= 0:
                usados.add(idx)
            n += 1
            print(f"{RES} ▶{n} {linea.strip()} {FIN}")
        else:
            print(DIM + linea + FIN)


def main():
    preparar_ventana()
    COLA.mkdir(exist_ok=True)
    os.system("cls" if os.name == "nt" else "clear")
    print(PROMPT, end="", flush=True)
    while True:
        ordenes = sorted(COLA.glob("*.json"))
        if not ordenes:
            time.sleep(0.2)
            continue
        f = ordenes[0]
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            time.sleep(0.2)
            continue
        f.unlink()
        if o.get("fin"):
            break
        if o.get("cls"):
            os.system("cls" if os.name == "nt" else "clear")
        teclear(o["mostrar"], con_prompt=bool(o.get("cls")))
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        p = subprocess.run(o["cmd"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        salida = (p.stdout or "") + (p.stderr or "")
        if o.get("filtro"):
            salida = "\n".join(l for l in salida.splitlines() if o["filtro"] in l)
        mostrar(salida, o.get("resaltar", []), o.get("ocultar", []), o.get("todas", []))
        print("\n" + PROMPT, end="", flush=True)
        (COLA / f"{f.stem}.hecho").write_text("ok", encoding="utf-8")


if __name__ == "__main__":
    main()
