#!/usr/bin/env python3
"""Ejecuta las corridas de la Evaluación 3 y guarda la evidencia trazable.

    python scripts/e2e/run_all.py                      # RUN01 escritorio, RUN02 escritorio, RUN03 móvil (con reinicio entre corridas)
    python scripts/e2e/run_all.py --runs RUN04:escritorio --sin-reset

Cada corrida parte de un estado inicial controlado (docker compose down -v + up: base recreada desde los scripts
SQL con los mismos datos ficticios) salvo --sin-reset. Resultado en evidencia/eval3/<RUN>/:
  registro.json / registro.md   ficha de la ejecución (fecha con zona horaria, ejecutor, entorno, navegador, viewport,
                                versión) y el resultado de cada prueba (esperado / observado / estado / motivo)
  <RUN>_<vista>_<Pxx>.json      red (depurada), logs por cid de cada contenedor, datos de la BD y consola del navegador
  <RUN>_<vista>_<Pxx>_*.png     capturas
  arranque_secretos.log         lecturas de Vault de cada servicio al arrancar + auditoría de Vault
"""
import argparse
import getpass
import json
import pathlib
import platform
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from infra import ROOT, ahora_iso, commit, limpiar, run  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

VISTAS = {
    "escritorio": {"viewport": {"width": 1366, "height": 768}, "movil": False},
    "movil": {"device": "Pixel 7", "movil": True},
}


def reiniciar():
    print("Reiniciando a estado inicial controlado (down -v + up)...", flush=True)
    run(["docker", "compose", "down", "-v", "--remove-orphans"], timeout=600)
    c, out = run([sys.executable, "scripts/eval3.py", "up"], timeout=3600)
    if "TODO HEALTHY" not in out:
        print(out[-3000:])
        raise SystemExit("El sistema no quedó healthy; revisa evidencia/_eval3_up.log")


def arranque_secretos(destino):
    lineas = []
    for s in ["gateway", "auth", "clients", "inventory", "orders", "payments", "delivery", "notifications", "graphql"]:
        _, out = run(["docker", "compose", "logs", "--no-color", "--timestamps", s], timeout=60)
        lineas += [f"[{s}] {ln}" for ln in out.splitlines() if "SecretManager" in ln]
    _, out = run(["docker", "compose", "logs", "--no-color", "vault-init"], timeout=60)
    lineas += ["", "[vault-init]"] + out.splitlines()
    _, out = run(["docker", "compose", "logs", "--no-color", "vault"], timeout=60)
    audit = []
    for ln in out.splitlines():
        i = ln.find("{")
        if i < 0 or 'craftbeer/' not in ln:
            continue
        try:
            e = json.loads(ln[i:])
        except ValueError:
            continue
        if e.get("type") != "response":
            continue
        req = e.get("request", {})
        audit.append(f"{e.get('time')} {req.get('operation')} {req.get('path')} política={e.get('auth', {}).get('policies')} "
                     f"token={e.get('auth', {}).get('display_name')} error={e.get('error', '') or '-'}")
    lineas += ["", "[vault — auditoría (respuestas a lecturas de secret/craftbeer/*); valores HMAC, nunca en claro]"] + audit
    destino.write_text(limpiar("\n".join(lineas)), encoding="utf-8")


def md(reg):
    f = [f"# Registro de ejecución {reg['run']} ({reg['vista']})", "",
         "| Campo | Valor |", "|---|---|"]
    for k in ["run", "vista", "version", "inicio", "fin", "ejecutor", "entorno", "docker", "navegador", "viewport", "emulacion", "estado_inicial"]:
        f.append(f"| {k} | {reg.get(k, '')} |")
    f += ["", "| Prueba | Flujo | Crít. | Estado | Observado / motivo | Evidencias |", "|---|---|---|---|---|---|"]
    for r in reg["pruebas"]:
        obs = (r.get("observado") or "") + (f" **Motivo:** {r['motivo']}" if r.get("motivo") else "")
        f.append(f"| {r['id']} | {r['flujo']} | {'sí' if r.get('critica') else ''} | {r['estado']} | {obs.replace('|', '/')} | {', '.join(r.get('evidencias', []))} |")
    c = {}
    for r in reg["pruebas"]:
        c[r["estado"]] = c.get(r["estado"], 0) + 1
    f += ["", "Conteo: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()))]
    return "\n".join(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="RUN01:escritorio,RUN02:escritorio,RUN03:movil")
    ap.add_argument("--sin-reset", action="store_true")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    from suite import Suite

    base = ROOT / "evidencia" / "eval3"
    base.mkdir(parents=True, exist_ok=True)
    _, dv = run(["docker", "version", "--format", "{{.Server.Version}}"])
    resumen = []
    for spec in a.runs.split(","):
        run_id, vista = spec.split(":")
        if run_id == "ENSAYO":  # numeración automática de los ensayos: ENSAYO01, ENSAYO02, ...
            n = 1
            while (base / f"ENSAYO{n:02d}").exists():
                n += 1
            run_id = f"ENSAYO{n:02d}"
        if not a.sin_reset:
            reiniciar()
        evid = base / run_id
        evid.mkdir(parents=True, exist_ok=True)
        cfg = VISTAS[vista]
        with sync_playwright() as p:
            browser = p.chromium.launch()
            device = dict(p.devices[cfg["device"]]) if cfg.get("device") else None
            if device:
                device.pop("default_browser_type", None)
            reg = {"run": run_id, "vista": vista, "version": commit(), "inicio": ahora_iso(),
                   "ejecutor": getpass.getuser() + " (suite automatizada Playwright)",
                   "entorno": f"local Docker Compose en {platform.system()} {platform.release()}",
                   "docker": dv.strip(), "navegador": f"Chromium {browser.version} (Playwright)",
                   "viewport": f"{device['viewport']['width']}x{device['viewport']['height']}" if device else "1366x768",
                   "emulacion": f"Sí: emulación de {cfg['device']} (no es un dispositivo físico)" if device else "No",
                   "estado_inicial": "Reiniciado: docker compose down -v + up (base recreada con los datos ficticios de db/schemas)"
                   if not a.sin_reset else "Sin reinicio (continúa sobre los datos existentes)"}
            print(f"== {run_id} {vista} ({reg['viewport']}) ==", flush=True)
            suite = Suite(browser, run_id, vista, cfg.get("viewport"), evid, movil=cfg["movil"], device=device)
            reg["pruebas"] = suite.todas()
            reg["fin"] = ahora_iso()
            browser.close()
        arranque_secretos(evid / "arranque_secretos.log")
        # logs completos de la corrida (además de los extractos por cid de cada prueba)
        dl = evid / "logs_completos"
        dl.mkdir(exist_ok=True)
        for sv in ["gateway", "auth", "clients", "inventory", "orders", "payments", "delivery", "notifications", "graphql", "pasarela", "vault-init"]:
            _, out = run(["docker", "compose", "logs", "--no-color", "--timestamps", sv], timeout=120)
            (dl / f"{sv}.log").write_text(limpiar(out), encoding="utf-8")
        (evid / "registro.json").write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        (evid / "registro.md").write_text(md(reg), encoding="utf-8")
        resumen.append((run_id, vista, {e: sum(1 for r in reg["pruebas"] if r["estado"] == e) for e in ("APROBADA", "FALLIDA", "BLOQUEADA", "NO_EJECUTADA")}))
    print("\nRESUMEN")
    for r in resumen:
        print(" ", r[0], r[1], r[2])


if __name__ == "__main__":
    main()
