#!/usr/bin/env python3
"""Consolida las corridas oficiales (RUN01-RUN03) de una misma versión: conteos por prueba y por corrida,
consistencia entre repeticiones e indicadores de la Etapa 6. Genera docs/eval3/05_resultados_generados.md.
Los ensayos (ENSAYOxx) NO se suman: corresponden a versiones anteriores y se informan aparte."""
import json
import pathlib
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / "evidencia" / "eval3"
OFICIALES = ["RUN01", "RUN02", "RUN03"]

regs = {r: json.loads((BASE / r / "registro.json").read_text(encoding="utf-8")) for r in OFICIALES}
versiones = {r["version"] for r in regs.values()}
assert len(versiones) == 1, f"Las corridas oficiales no son de la misma versión: {versiones}"

por_prueba = defaultdict(dict)
meta = {}
for run, reg in regs.items():
    for p in reg["pruebas"]:
        por_prueba[p["id"]][run] = p["estado"]
        meta[p["id"]] = p

PLANIFICADAS_EXTRA = {"P23": "F14 Expiración de pedidos impagos (manual, espera de 16 min)"}

L = [f"# Resultados consolidados (generado por `scripts/e2e/consolidar.py`)", "",
     f"Versión evaluada: **{versiones.pop()}**. Corridas oficiales: {', '.join(OFICIALES)}.", ""]
L += ["## Ejecuciones", "", "| Corrida | Vista | Viewport | Emulación | Inicio | Fin | Aprobadas | Fallidas | Bloqueadas | No ejecutadas |",
      "|---|---|---|---|---|---|---|---|---|---|"]
for run, reg in regs.items():
    c = Counter(p["estado"] for p in reg["pruebas"])
    L.append(f"| {run} | {reg['vista']} | {reg['viewport']} | {reg['emulacion']} | {reg['inicio']} | {reg['fin']} | "
             f"{c['APROBADA']} | {c['FALLIDA']} | {c['BLOQUEADA']} | {c['NO_EJECUTADA']} |")
tot = Counter(p["estado"] for reg in regs.values() for p in reg["pruebas"])
L += ["", f"Total de **ejecuciones** (repeticiones incluidas): {sum(tot.values())} — "
      + ", ".join(f"{k} {v}" for k, v in sorted(tot.items())), ""]

L += ["## Resultado por prueba distinta (consolidación de repeticiones)", "",
      "Regla definida antes de resumir (protocolo §1): una prueba es *aprobada consistente* si está APROBADA en todas las corridas en que se ejecutó; si falla en alguna, es *intermitente* y cuenta como no aprobada.", "",
      "| Prueba | Flujo | Crítica | " + " | ".join(OFICIALES) + " | Consolidado |", "|---|---|---|" + "---|" * len(OFICIALES) + "---|"]
consol = {}
for pid in sorted(por_prueba):
    est = por_prueba[pid]
    ejec = [e for e in est.values() if e in ("APROBADA", "FALLIDA")]
    if not ejec:
        c = "NO EJECUTADA"
    elif all(e == "APROBADA" for e in ejec):
        c = "APROBADA (consistente)"
    elif all(e == "FALLIDA" for e in ejec):
        c = "FALLIDA"
    else:
        c = "INTERMITENTE"
    consol[pid] = c
    L.append(f"| {pid} | {meta[pid]['flujo']} | {'sí' if meta[pid].get('critica') else ''} | "
             + " | ".join(est.get(r, "—") for r in OFICIALES) + f" | {c} |")
for pid, desc in PLANIFICADAS_EXTRA.items():
    consol[pid] = "NO EJECUTADA"
    L.append(f"| {pid} | {desc} |  | " + " | ".join("—" for _ in OFICIALES) + " | NO EJECUTADA |")

planificadas = len(consol)
ejecutadas = sum(1 for c in consol.values() if c != "NO EJECUTADA")
aprobadas = sum(1 for c in consol.values() if c.startswith("APROBADA"))
moviles = {p["id"] for p in regs["RUN03"]["pruebas"] if p["estado"] == "APROBADA"}
L += ["", "## Indicadores de ejecución", "",
      f"- Pruebas distintas planificadas (E2E): **{planificadas}** (P01–P22 automatizadas + P23 manual).",
      f"- **Ejecución del plan** = distintas con resultado aprobado o fallido / planificadas = {ejecutadas}/{planificadas} = **{100*ejecutadas/planificadas:.1f} %**. "
      f"No ejecutadas: {planificadas-ejecutadas} (P23). Bloqueadas: 0.",
      f"- **Aprobación observada** = distintas aprobadas de forma consistente / distintas ejecutadas = {aprobadas}/{ejecutadas} = **{100*aprobadas/ejecutadas:.1f} %**. Intermitentes: {sum(1 for c in consol.values() if c=='INTERMITENTE')}.",
      f"- Recorridos críticos repetidos en ≥ 2 corridas independientes: "
      f"{sum(1 for pid in por_prueba if meta[pid].get('critica') and sum(1 for e in por_prueba[pid].values() if e=='APROBADA')>=2)} de "
      f"{sum(1 for pid in por_prueba if meta[pid].get('critica'))} pruebas críticas.",
      f"- Pruebas aprobadas en la vista móvil (RUN03): {len(moviles)}.", ""]
(ROOT / "docs" / "eval3" / "05_resultados_generados.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
