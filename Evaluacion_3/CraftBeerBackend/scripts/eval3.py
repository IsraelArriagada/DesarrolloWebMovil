#!/usr/bin/env python3
"""Orquestador de la Evaluación 3 (Windows, macOS o Linux; solo biblioteca estándar).

    python scripts/eval3.py up        # secretos + build + arranque + espera "healthy" + bitácora del arranque
    python scripts/eval3.py logs      # copia los logs de todos los contenedores a evidencia/
    python scripts/eval3.py reset     # baja todo y borra la base (estado inicial controlado)

Todo lo que hace queda en evidencia/_eval3_<comando>.log para poder revisarlo después.
"""
import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "e2e"))
from infra import limpiar  # noqa: E402  (depura JWT, credenciales de Vault y valores de ./secrets)

ROOT = pathlib.Path(__file__).resolve().parent.parent
EVI = ROOT / "evidencia"
EVI.mkdir(exist_ok=True)
SERVICIOS = ["vault", "auth", "clients", "inventory", "orders", "payments", "delivery", "notifications",
             "graphql", "gateway", "web", "pasarela", "oracle"]


class Bitacora:
    def __init__(self, nombre):
        self.f = open(EVI / f"_eval3_{nombre}.log", "w", encoding="utf-8")

    def __call__(self, *a):
        line = " ".join(str(x) for x in a)
        print(line, flush=True)
        self.f.write(line + "\n")
        self.f.flush()


def sh(cmd, log, check=False, timeout=None, quiet=False):
    log(f"$ {' '.join(cmd)}")
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    out = (p.stdout or "") + (p.stderr or "")
    if not quiet:
        for line in out.splitlines():
            log("   " + line)
    log(f"   (código de salida {p.returncode})")
    if check and p.returncode != 0:
        raise SystemExit(f"Falló: {' '.join(cmd)}")
    return p.returncode, out


def estado(log):
    _, out = sh(["docker", "compose", "ps", "-a", "--format", "json"], log, quiet=True)
    filas = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("{"):
            filas.append(json.loads(line))
        elif line.startswith("["):
            filas.extend(json.loads(line))
    return {r["Service"]: (r.get("State"), r.get("Health") or "", r.get("ExitCode")) for r in filas}


def up():
    log = Bitacora("up")
    log("Inicio:", dt.datetime.now().astimezone().isoformat(timespec="seconds"))
    code, _ = sh(["git", "rev-parse", "HEAD"], log)
    if code != 0 and (ROOT / "VERSION").exists():
        log("Versión (archivo VERSION):", (ROOT / "VERSION").read_text(encoding="utf-8").strip())
    sh(["docker", "version", "--format", "Docker {{.Server.Version}}"], log)
    sh(["docker", "compose", "version"], log)
    sh([sys.executable, "scripts/gen_secrets.py"], log, check=True)
    code, _ = sh(["docker", "compose", "build"], log, timeout=3600)
    if code != 0:
        log("ERROR: falló la compilación (ver arriba).")
        return 1
    sh(["docker", "compose", "up", "-d"], log, timeout=900)
    log("Esperando que todos los servicios queden healthy (Oracle tarda 2-3 min la primera vez)...")
    t0 = time.time()
    while time.time() - t0 < 900:
        e = estado(log)
        listos = [s for s in SERVICIOS if s in e and e[s][0] == "running" and e[s][1] in ("healthy", "")]
        caidos = [s for s, v in e.items() if v[0] == "exited" and s not in ("vault-init",) and v[2] not in (0, None)]
        vi = e.get("vault-init")
        if vi and vi[0] == "exited" and vi[2] not in (0, None):
            caidos.append("vault-init")
        log(f"  {int(time.time()-t0):4d}s listos {len(listos)}/{len(SERVICIOS)}" + (f" | detenidos con error: {caidos}" if caidos else ""))
        if len(listos) == len(SERVICIOS) and all(e[s][1] in ("healthy", "") for s in listos):
            # los que tienen healthcheck deben estar healthy (web, gateway, servicios .NET, auth, pasarela, oracle)
            if all(e[s][1] == "healthy" for s in SERVICIOS if s not in ("vault",)):
                break
        if caidos and time.time() - t0 > 60:
            # un contenedor que terminó con error no se va a recuperar solo
            pass
        time.sleep(15)
    sh(["docker", "compose", "ps", "-a"], log)
    logs(log)
    ok = all(estado(log).get(s, ("", ""))[1] == "healthy" for s in SERVICIOS if s != "vault")
    log("RESULTADO:", "TODO HEALTHY - abre http://localhost:8080" if ok else "HAY SERVICIOS CON PROBLEMAS (ver evidencia/_logs_*)")
    return 0 if ok else 1


def logs(log=None):
    log = log or Bitacora("logs")
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    d = EVI / f"_logs_{stamp}"
    d.mkdir(exist_ok=True)
    for s in SERVICIOS + ["vault-init"]:
        _, out = sh(["docker", "compose", "logs", "--no-color", "--timestamps", s], log, quiet=True)
        (d / f"{s}.log").write_text(limpiar(out), encoding="utf-8")
    log(f"Logs guardados en {d.relative_to(ROOT)}")
    return 0


def reset():
    log = Bitacora("reset")
    sh(["docker", "compose", "down", "-v", "--remove-orphans"], log)
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "up"
    sys.exit({"up": up, "logs": logs, "reset": reset}[cmd]())
