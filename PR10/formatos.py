"""
Contrato de mensajes de pedidos — Craft & Beer (PR 10)

Lo usan el productor (para armar el mensaje) y el consumidor (para leerlo),
así los dos siempre hablan el mismo "idioma".

Formatos soportados:
  - texto : texto libre (avisos, pruebas)
  - fijo  : registro de ancho fijo de 59 caracteres ASCII
  - json  : application/json
  - xml   : application/xml con raíz <pedido>

Registro de ancho fijo (59 caracteres):
  posición  largo  campo     relleno
  0-5        6     ID        ceros a la izquierda
  6-25      20     CLIENTE   espacios a la derecha
  26-45     20     CERVEZA   espacios a la derecha
  46-48      3     CANTIDAD  ceros a la izquierda
  49-58     10     TOTAL     ceros a la izquierda (pesos, sin decimales)
"""
import json
import xml.etree.ElementTree as ET

FORMATOS = ("texto", "fijo", "json", "xml")
CAMPOS = ("id", "cliente", "cerveza", "cantidad", "total")

# (campo, largo, alineación) — "0" = ceros a la izquierda, "<" = espacios a la derecha
CONTRATO_FIJO = (
    ("id", 6, "0"),
    ("cliente", 20, "<"),
    ("cerveza", 20, "<"),
    ("cantidad", 3, "0"),
    ("total", 10, "0"),
)
LARGO_FIJO = sum(largo for _, largo, _ in CONTRATO_FIJO)  # 59

MIME = {
    "texto": "text/plain; charset=utf-8",
    "fijo": "text/plain; charset=utf-8",
    "json": "application/json; charset=utf-8",
    "xml": "application/xml; charset=utf-8",
}


def validar_pedido(pedido: dict) -> dict:
    """Revisa y normaliza un pedido. Lanza ValueError si algo no cuadra."""
    faltan = [c for c in CAMPOS if pedido.get(c) in (None, "")]
    if faltan:
        raise ValueError(f"Faltan campos del pedido: {', '.join(faltan)}")
    try:
        normal = {
            "id": int(pedido["id"]),
            "cliente": str(pedido["cliente"]).strip(),
            "cerveza": str(pedido["cerveza"]).strip(),
            "cantidad": int(pedido["cantidad"]),
            "total": int(pedido["total"]),
        }
    except (TypeError, ValueError):
        raise ValueError("id, cantidad y total deben ser números enteros") from None
    if normal["id"] <= 0:
        raise ValueError("El id debe ser positivo")
    if not 1 <= normal["cantidad"] <= 48:
        raise ValueError("La cantidad debe estar entre 1 y 48")
    if normal["total"] <= 0:
        raise ValueError("El total debe ser mayor que 0")
    if not normal["cliente"] or not normal["cerveza"]:
        raise ValueError("Cliente y cerveza no pueden ir vacíos")
    return normal


# ---------- Armar (productor) ----------

def a_fijo(pedido: dict) -> str:
    partes = []
    for campo, largo, alineacion in CONTRATO_FIJO:
        valor = str(pedido[campo])
        if not valor.isascii():
            raise ValueError(f"En formato fijo, '{campo}' solo admite ASCII (sin tildes ni ñ)")
        if len(valor) > largo:
            raise ValueError(f"En formato fijo, '{campo}' admite hasta {largo} caracteres")
        partes.append(valor.zfill(largo) if alineacion == "0" else valor.ljust(largo))
    return "".join(partes)


def construir(formato: str, pedido: dict | None = None, texto: str = "") -> tuple[str, str]:
    """Devuelve (cuerpo, content-type) listo para enviar."""
    if formato == "texto":
        return texto, MIME["texto"]
    if formato not in FORMATOS:
        raise ValueError(f"Formato desconocido: {formato}")
    pedido = validar_pedido(pedido or {})
    if formato == "fijo":
        return a_fijo(pedido), MIME["fijo"]
    if formato == "json":
        return json.dumps(pedido, ensure_ascii=False), MIME["json"]
    raiz = ET.Element("pedido")
    for campo in CAMPOS:
        ET.SubElement(raiz, campo).text = str(pedido[campo])
    return ET.tostring(raiz, encoding="unicode"), MIME["xml"]


# ---------- Leer (consumidor) ----------

def detectar_formato(headers: dict) -> str:
    """Usa la cabecera x-formato; si no viene, se guía por el content-type."""
    formato = headers.get("x-formato", "").lower()
    if formato:
        return formato
    mime = headers.get("content-type", "").lower()
    if "json" in mime:
        return "json"
    if "xml" in mime:
        return "xml"
    return "texto"


def de_fijo(cuerpo: str) -> dict:
    if len(cuerpo) != LARGO_FIJO:
        raise ValueError(f"Registro de ancho fijo inválido: largo {len(cuerpo)}, se esperaba {LARGO_FIJO}")
    pedido, inicio = {}, 0
    for campo, largo, alineacion in CONTRATO_FIJO:
        trozo = cuerpo[inicio:inicio + largo]
        inicio += largo
        if alineacion == "0":
            if not (trozo.isascii() and trozo.isdigit()):
                raise ValueError(f"Campo numérico '{campo}' inválido: {trozo!r}")
            pedido[campo] = trozo
        else:
            pedido[campo] = trozo.rstrip()
    return pedido


def interpretar(cuerpo: str, headers: dict):
    """Devuelve (formato, contenido). Para pedidos, contenido es un dict validado."""
    formato = detectar_formato(headers)
    if formato == "texto":
        return formato, cuerpo
    if formato == "fijo":
        crudo = de_fijo(cuerpo)
    elif formato == "json":
        crudo = json.loads(cuerpo)
        if not isinstance(crudo, dict):
            raise ValueError("El JSON debe ser un objeto con los datos del pedido")
    elif formato == "xml":
        raiz = ET.fromstring(cuerpo)
        if raiz.tag != "pedido":
            raise ValueError("El nodo raíz del XML debe ser <pedido>")
        crudo = {elemento.tag: (elemento.text or "") for elemento in raiz}
    else:
        raise ValueError(f"Formato no soportado: {formato}")
    return formato, validar_pedido(crudo)
