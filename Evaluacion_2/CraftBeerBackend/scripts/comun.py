"""Utilidades compartidas por los scripts de prueba (solo biblioteca estándar de Python 3.8+)."""
import datetime, hashlib, hmac, json, os, subprocess, sys, time, urllib.error, urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# En Windows la consola puede no ser UTF-8: evita que un acento haga caer el script
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass


def cargar_env():
    """Lee .env (configuración no secreta) sin pisar variables ya definidas."""
    ruta = os.path.join(RAIZ, ".env")
    if os.path.exists(ruta):
        with open(ruta, encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if linea and not linea.startswith("#") and "=" in linea:
                    k, v = linea.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip())


def secreto(nombre):
    """Lee un secreto de ./secrets/<NOMBRE> (Docker secrets, ver gen_secrets.py) o de la variable de entorno."""
    ruta = os.path.join(RAIZ, "secrets", nombre)
    if os.path.exists(ruta):
        with open(ruta, encoding="ascii") as f:
            return f.read().strip()
    if os.environ.get(nombre):
        return os.environ[nombre]
    sys.exit(f"Falta el secreto {nombre}: ejecuta `python scripts/gen_secrets.py`.")


cargar_env()
GW = os.environ.get("WEB", "http://localhost:8080") + "/api/v1"   # única entrada pública (nginx -> Gateway)


def call(method, path, body=None, token=None, headers=None, raw=None, base=None, con_headers=False):
    """Hace una petición y devuelve (status, json). Si el Gateway responde 429 (límite de tasa), espera y reintenta."""
    h = {"Content-Type": "application/json"}
    if token: h["Authorization"] = "Bearer " + token
    h.update(headers or {})
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    for intento in range(15):
        req = urllib.request.Request((base or GW) + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                res = (r.status, _json(r.read()), dict(r.headers))
        except urllib.error.HTTPError as e:
            res = (e.code, _json(e.read()), dict(e.headers))
        except Exception as e:  # servicio reiniciando, conexión cortada, timeout...
            res = (0, {"error": str(e)}, {})
        if res[0] != 429:
            break
        time.sleep(5)
    return res if con_headers else res[:2]


def _json(b):
    try: return json.loads(b or b"null")
    except Exception: return None


def webhook(order_id, tx, amount, status="APPROVED"):
    """Simula a la pasarela de pago: firma el cuerpo con HMAC-SHA256 (WEBHOOK_SECRET)."""
    body = json.dumps({"orderId": order_id, "txId": tx, "amount": amount, "status": status}).encode()
    sig = hmac.new(secreto("WEBHOOK_SECRET").encode(), body, hashlib.sha256).hexdigest()
    return call("POST", "/payments/webhook", raw=body, headers={"X-Signature": sig})


def nuevo_cliente(prefijo):
    """Registra un cliente nuevo y devuelve su token."""
    correo = f"{prefijo}{datetime.datetime.now().strftime('%H%M%S%f')}@test.cl"
    s, _ = call("POST", "/clients", {"nombre": "Cliente Prueba", "correo": correo, "password": "Clave1234",
                                      "fechaNacimiento": "1990-01-01", "aceptaTerminos": True})
    assert s == 201, f"registro falló: {s}"
    return login(correo, "Clave1234")


def login(correo, password):
    s, r = call("POST", "/auth/login", {"correo": correo, "password": password})
    return r["token"] if s == 200 and r else None


def login_staff(usuario):
    return login(f"{usuario}@craftbeer.cl", secreto("SEED_ADMIN_PWD"))


def compose(*args, check=True):
    """Ejecuta 'docker compose ...' en la carpeta del proyecto."""
    print("  $ docker compose " + " ".join(args))
    return subprocess.run(["docker", "compose", *args], cwd=RAIZ, check=check,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


class Reporte:
    """Acumula resultados PASS/FAIL y los guarda como evidencia."""
    def __init__(self, archivo):
        self.archivo, self.lineas, self.ok, self.total = archivo, [], 0, 0

    def check(self, nombre, cond, detalle=""):
        self.total += 1; self.ok += bool(cond)
        linea = f"[{'PASS' if cond else 'FAIL'}] {nombre} {detalle}".rstrip()
        print(linea); self.lineas.append(linea)
        return cond

    def nota(self, texto):
        print(texto); self.lineas.append(texto)

    def cerrar(self):
        fin = f"RESULTADO: {self.ok}/{self.total} pruebas OK  ({datetime.datetime.now().isoformat(timespec='seconds')})"
        print(fin); self.lineas.append(fin)
        if self.archivo:
            os.makedirs(os.path.join(RAIZ, "evidencia"), exist_ok=True)
            ruta = os.path.join("evidencia", self.archivo)
            with open(os.path.join(RAIZ, ruta), "w", encoding="utf-8") as f:
                f.write("\n".join(self.lineas) + "\n")
            print(f"Evidencia guardada en {ruta}")
        sys.exit(0 if self.ok == self.total else 1)
