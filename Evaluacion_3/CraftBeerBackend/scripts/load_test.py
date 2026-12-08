#!/usr/bin/env python3
"""Prueba de carga reproducible para el ADR-001 (analítica y gRPC). Solo biblioteca estándar.

    python scripts/load_test.py                    # 60 s, 6 req/s por escenario (mezcla concurrente)
    python scripts/load_test.py --duracion 120 --rps 8

Escenarios (se ejecutan EN PARALELO, tasa fija "open loop"):
  E1 catálogo      GET  /products                  anónimo     (lectura más frecuente)
  E2 crear pedido  POST /orders                    cliente     (transacción: clients + inventory + orders)
  E3 resumen GQL   POST /graphql resumenPedido     cliente     (agregación orders + inventory, 2 saltos internos)
  E4 pedido REST   GET  /orders/{id}               cliente     (1 salto: línea base para aislar el costo del salto extra)
  E5 reporte       GET  /reports/sales (365 días)  admin       (consulta "analítica")
Mide: p50/p95/p99, throughput logrado, % error, 429, y CPU/memoria por contenedor (docker stats).
Compara contra los umbrales del ADR y escribe evidencia/carga_<fecha>.md y .json.

Nota: el Gateway limita a 10 req/s por ruta y cliente. Con --rps > 9 verás 429 (protección, no fallo);
se reportan aparte y no cuentan como error de capacidad.
"""
import argparse
import concurrent.futures as cf
import datetime
import json
import os
import pathlib
import platform
import statistics
import subprocess
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
GW = os.environ.get("WEB", "http://localhost:8080") + "/api/v1"

# Umbrales del ADR-001 (docs/adr/ADR-001-analitica-grpc.md, sección "Objetivos")
UMBRALES = {"E1": 300, "E2": 800, "E3": 500, "E4": 300, "E5": 1500}
NOMBRES = {"E1": "Catálogo (GET /products)", "E2": "Crear pedido (POST /orders)", "E3": "Resumen pedido (GraphQL)",
           "E4": "Pedido (GET /orders/{id})", "E5": "Reporte ventas 365 d"}
ERROR_MAX = 1.0  # %


def secret(n):
    f = ROOT / "secrets" / n
    return f.read_text().strip() if f.exists() else os.environ[n]


def call(method, path, body=None, token=None, timeout=15):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(GW + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        data, code = e.read(), e.code
    except OSError:
        data, code = b"", 0
    ms = (time.perf_counter() - t0) * 1000
    try:
        js = json.loads(data or b"null")
    except ValueError:
        js = None
    return code, js, ms


def pct(v, p):
    if not v:
        return 0.0
    v = sorted(v)
    k = (len(v) - 1) * p / 100
    f, c = int(k), min(int(k) + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)


class Stats(threading.Thread):
    """Muestrea `docker stats` cada 5 s mientras dura la prueba."""

    def __init__(self):
        super().__init__(daemon=True)
        self.samples, self.stop = {}, threading.Event()

    def run(self):
        while not self.stop.is_set():
            try:
                r = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{json .}}"], capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.SubprocessError):
                r = None
            for line in (r.stdout.splitlines() if r else []):
                try:
                    d = json.loads(line)
                    cpu = float(d["CPUPerc"].rstrip("%") or 0)
                    mem = d["MemUsage"].split("/")[0].strip()
                    mib = float(mem[:-3]) * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024}[mem[-3:]]
                    self.samples.setdefault(d["Name"], []).append((cpu, mib))
                except (ValueError, KeyError):
                    continue  # contenedor detenido u otro formato: se omite esa muestra
            self.stop.wait(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--duracion", type=int, default=60)
    ap.add_argument("--rps", type=float, default=6.0, help="solicitudes por segundo por escenario")
    a = ap.parse_args()

    # --- preparación: sesión admin, producto con stock amplio, un cliente y un pedido base
    pwd = secret("SEED_ADMIN_PWD")
    _, r, _ = call("POST", "/auth/login", {"correo": "admin@craftbeer.cl", "password": pwd})
    tadm = r["token"]
    pid = int(time.time()) % 100000 + 200000
    call("POST", "/products", {"id": pid, "nombre": f"Producto carga {pid}", "categoria": "Botellas", "precio": 1000, "stock": 1000000}, tadm)
    mail = f"carga{int(time.time())}@t.cl"
    call("POST", "/clients", {"nombre": "Carga", "correo": mail, "password": "Clave1234", "fechaNacimiento": "1990-01-01", "aceptaTerminos": True})
    _, r, _ = call("POST", "/auth/login", {"correo": mail, "password": "Clave1234"})
    tcli = r["token"]
    _, o, _ = call("POST", "/orders", {"items": [{"idProducto": pid, "cantidad": 1}], "direccion": "x", "distanciaKm": 1, "confirmaMayorEdad": True}, tcli)
    oid = o["id"]
    q = "query($id: Long!){ resumenPedido(id:$id){ referencia total items{ cantidad producto{ nombre precio } } } }"
    desde = (datetime.date.today() - datetime.timedelta(days=365)).isoformat()

    escenarios = {
        "E1": lambda: call("GET", "/products?size=20"),
        "E2": lambda: call("POST", "/orders", {"items": [{"idProducto": pid, "cantidad": 1}], "direccion": "x", "distanciaKm": 1, "confirmaMayorEdad": True}, tcli),
        "E3": lambda: call("POST", "/graphql", {"query": q, "variables": {"id": oid}}, tcli),
        "E4": lambda: call("GET", f"/orders/{oid}", token=tcli),
        "E5": lambda: call("GET", f"/reports/sales?desde={desde}", token=tadm),
    }
    res = {k: {"ms": [], "codes": []} for k in escenarios}
    lock = threading.Lock()

    def ejecutar(k):
        code, js, ms = escenarios[k]()
        if k == "E3" and code == 200 and isinstance(js, dict) and js.get("errors"):
            code = 520  # errores GraphQL cuentan como fallo
        with lock:
            res[k]["ms"].append(ms)
            res[k]["codes"].append(code)

    print(f"Calentamiento (1 solicitud por escenario)… luego {a.duracion} s a {a.rps} req/s por escenario ({a.rps * len(escenarios):.0f} req/s en total)")
    for k in escenarios:
        escenarios[k]()
    time.sleep(1.5)
    stats = Stats()
    stats.start()
    pool = cf.ThreadPoolExecutor(64)
    t0 = time.perf_counter()
    n = 0
    intervalo = 1.0 / a.rps
    while time.perf_counter() - t0 < a.duracion:
        objetivo = t0 + n * intervalo
        espera = objetivo - time.perf_counter()
        if espera > 0:
            time.sleep(espera)
        for k in escenarios:
            pool.submit(ejecutar, k)
        n += 1
    pool.shutdown(wait=True)
    total_s = time.perf_counter() - t0
    stats.stop.set()

    # --- resultados
    filas, cumple_todo = [], True
    for k, d in res.items():
        ok_ms = [m for m, c in zip(d["ms"], d["codes"]) if 200 <= c < 300]
        n429 = d["codes"].count(429)
        valid = len(d["codes"]) - n429
        errores = sum(1 for c in d["codes"] if not (200 <= c < 300) and c != 429)
        err_pct = 100 * errores / valid if valid else 100
        p95 = pct(ok_ms, 95)
        cumple = p95 <= UMBRALES[k] and err_pct <= ERROR_MAX
        cumple_todo &= cumple
        filas.append(dict(id=k, escenario=NOMBRES[k], n=len(d["codes"]), ok=len(ok_ms), r429=n429, error_pct=round(err_pct, 2),
                          rps=round(len(ok_ms) / total_s, 2), p50=round(pct(ok_ms, 50), 1), p95=round(p95, 1),
                          p99=round(pct(ok_ms, 99), 1), max=round(max(ok_ms), 1) if ok_ms else 0,
                          umbral_p95=UMBRALES[k], cumple=cumple))
    rec = []
    for name, sm in sorted(stats.samples.items()):
        rec.append(dict(contenedor=name, cpu_prom=round(statistics.mean(s[0] for s in sm), 1), cpu_max=round(max(s[0] for s in sm), 1),
                        mem_max_mib=round(max(s[1] for s in sm), 1)))
    e3 = next(f for f in filas if f["id"] == "E3")
    e4 = next(f for f in filas if f["id"] == "E4")
    salto = round(e3["p50"] - e4["p50"], 1)

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip() or "sin-git"
    meta = dict(fecha=datetime.datetime.now().isoformat(timespec="seconds"), commit=commit, duracion_s=round(total_s, 1),
                rps_por_escenario=a.rps, host=f"{platform.system()} {platform.release()} · {os.cpu_count()} CPU lógicas",
                datos=f"producto {pid} con stock 1.000.000; pedido base {oid}; reporte sobre 365 días")
    (ROOT / "evidencia").mkdir(exist_ok=True)
    base = ROOT / "evidencia" / f"carga_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    base.with_suffix(".json").write_text(json.dumps(dict(meta=meta, escenarios=filas, recursos=rec, costo_salto_interno_p50_ms=salto), indent=2, ensure_ascii=False), encoding="utf-8")

    md = [f"# Resultado de carga — {meta['fecha']}", "",
          f"- Commit: `{commit}` · Duración: {meta['duracion_s']} s · Tasa: {a.rps} req/s por escenario, 5 escenarios en paralelo",
          f"- Host: {meta['host']} · Datos: {meta['datos']}", "",
          "| Escenario | Solicitudes | OK | 429 | Error % | Throughput (req/s) | p50 ms | p95 ms | p99 ms | Umbral p95 | Cumple |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for f in filas:
        md.append(f"| {f['id']} {f['escenario']} | {f['n']} | {f['ok']} | {f['r429']} | {f['error_pct']} | {f['rps']} | {f['p50']} | {f['p95']} | {f['p99']} | {f['umbral_p95']} | {'Sí' if f['cumple'] else '**No**'} |")
    md += ["", f"**Costo medido de un salto REST interno adicional (p50 E3 − p50 E4): {salto} ms.**", "",
           "| Contenedor | CPU prom. % | CPU máx. % | Memoria máx. MiB |", "|---|---|---|---|"]
    md += [f"| {r['contenedor']} | {r['cpu_prom']} | {r['cpu_max']} | {r['mem_max_mib']} |" for r in rec] or ["| (docker stats no disponible) | | | |"]
    md += ["", f"**Conclusión automática:** {'todos los escenarios cumplen' if cumple_todo else 'hay escenarios que NO cumplen'} los objetivos del ADR-001.",
           "Si alguno no cumple, el ADR exige investigar el cuello de botella antes de cambiar de protocolo (ver «Criterios de revisión»)."]
    base.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nEvidencia: {base.with_suffix('.md').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
