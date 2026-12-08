#!/usr/bin/env python3
"""Revisa TODA la carpeta evidencia/ antes de entregarla: reemplaza JWT, credenciales de Vault y cualquier valor de
./secrets por "<... depurado>" y luego verifica que no quede ninguno. Uso: python scripts/depurar_evidencia.py"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "e2e"))
from infra import ROOT, limpiar  # noqa: E402

evi = ROOT / "evidencia"
cambiados = 0
for f in evi.rglob("*"):
    if f.is_file() and f.suffix.lower() in (".log", ".json", ".md", ".txt"):
        t = f.read_text(encoding="utf-8", errors="replace")
        l = limpiar(t)
        if l != t:
            f.write_text(l, encoding="utf-8")
            cambiados += 1
            print("depurado:", f.relative_to(ROOT))
# verificación final: ningún valor de ./secrets en ningún archivo (también binarios: capturas)
fugas = 0
valores = [(p.name, p.read_text(encoding="ascii").strip()) for p in (ROOT / "secrets").iterdir() if p.is_file()]
for f in evi.rglob("*"):
    if f.is_file():
        b = f.read_bytes()
        for n, v in valores:
            if len(v) >= 8 and v.encode() in b:
                print(f"FUGA: {n} en {f.relative_to(ROOT)}")
                fugas += 1
print(f"Archivos depurados: {cambiados}. Valores secretos encontrados tras depurar: {fugas}")
sys.exit(1 if fugas else 0)
