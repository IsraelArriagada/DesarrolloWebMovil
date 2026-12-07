#!/usr/bin/env python3
"""Prueba de persistencia (C3): los datos sobreviven a destruir y recrear TODOS los contenedores
(complementa T68/T69 de smoke_test.py --resiliencia, que reinician solo orders y payments).
  1) crea un cliente y un pedido pagado
  2) docker compose down   (sin -v: el volumen de Oracle se conserva)
  3) docker compose up -d  y espera a que el sistema responda
  4) verifica que el cliente puede entrar y que el pedido y su boleta siguen iguales
Uso:  python scripts/prueba_persistencia.py
      python scripts/prueba_persistencia.py --fase crear      (para hacer el down/up a mano en el video)
      python scripts/prueba_persistencia.py --fase verificar"""
import json, os, sys, time
from comun import RAIZ, Reporte, call, compose, login, webhook

ESTADO = os.path.join(RAIZ, ".persistencia.json")
fase = sys.argv[sys.argv.index("--fase") + 1] if "--fase" in sys.argv else "todo"
R = Reporte("persistencia.txt")

if fase in ("crear", "todo"):
    correo = f"persiste{time.strftime('%H%M%S')}@test.cl"
    s, _ = call("POST", "/clients", {"nombre": "Persistencia", "correo": correo, "password": "Clave1234",
                                      "fechaNacimiento": "1990-01-01", "aceptaTerminos": True})
    tok = login(correo, "Clave1234")
    s, o = call("POST", "/orders", {"items": [{"idProducto": 1, "cantidad": 1}], "direccion": "Calle Persistente 1", "confirmaMayorEdad": True}, tok)
    R.check("Pedido creado antes del reinicio", s == 201, f"(id={o and o.get('id')})")
    s, w = webhook(o["id"], f"TX-PERSIST-{o['id']}", o["total"])
    R.check("Pedido pagado antes del reinicio", s == 200 and w.get("confirmado"), f"(boleta={w and w.get('boleta')})")
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump({"correo": correo, "id": o["id"], "total": o["total"], "boleta": w["boleta"]}, f)

if fase == "todo":
    R.nota("-- Destruyendo y recreando los contenedores (el volumen oradata se conserva) --")
    compose("down")
    compose("up", "-d")

if fase in ("verificar", "todo"):
    with open(ESTADO, encoding="utf-8") as f:
        d = json.load(f)
    R.nota("Esperando que Oracle y los servicios respondan (puede tardar 1-2 minutos)...")
    tok, t0 = None, time.time()
    while time.time() - t0 < 300 and not tok:
        time.sleep(5)
        try: tok = login(d["correo"], "Clave1234")
        except Exception: tok = None
    R.check(f"El cliente creado antes sigue existiendo y puede entrar ({int(time.time() - t0)} s)", tok is not None)
    s, o = call("GET", f"/orders/{d['id']}", token=tok)
    R.check("El pedido sigue existiendo con el mismo total", s == 200 and o["total"] == d["total"], f"(total={o and o.get('total')})")
    R.check("El pedido conserva su estado PAGADO", s == 200 and o["estado"] == "PAGADO")
    s, b = call("GET", f"/receipts/{d['id']}", token=tok)
    R.check("La boleta sigue emitida con el mismo número", s == 200 and b["numero"] == d["boleta"], f"({b and b.get('numero')})")

R.cerrar()
