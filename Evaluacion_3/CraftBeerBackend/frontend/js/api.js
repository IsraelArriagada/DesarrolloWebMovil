/* Craft & Beer — cliente de la API real (Evaluación 3).
 * Todas las llamadas van al API Gateway en el MISMO origen (/api/v1, proxy de nginx).
 * Reglas que respeta el frontend:
 *   - Nunca envía precios, totales ni estado de pago: el servidor los calcula/decide.
 *   - Nunca guarda secretos de integración; solo el JWT del usuario (sessionStorage, 30 min).
 *   - Ocultar un botón NO es seguridad: el backend vuelve a validar rol y propiedad.
 *   - Todo texto del servidor se inserta escapado (esc) para evitar XSS.
 */
const API = '/api/v1';

const Sesion = {
  KEY: 'cb_sesion',
  get() {
    try {
      const s = JSON.parse(sessionStorage.getItem(this.KEY) || 'null');
      if (s && s.exp > Date.now()) return s;
    } catch { /* sesión corrupta */ }
    sessionStorage.removeItem(this.KEY);
    return null;
  },
  set(token, rol, minutos) {
    sessionStorage.setItem(this.KEY, JSON.stringify({ token, rol, exp: Date.now() + minutos * 60000 }));
  },
  clear() { sessionStorage.removeItem(this.KEY); },
  rol() { return this.get()?.rol || null; },
  esStaff() { return ['ADMIN', 'CAJERO', 'DESPACHO', 'DUENO'].includes(this.rol()); },
};

/** Identificador de correlación de cada acción (Evaluación 3). Viaja en X-Correlation-Id: se ve en la pestaña
 *  Red del navegador y el Gateway, el Auth Service, los servicios y los logs de BD lo repiten en cada línea. */
function nuevoCid() {
  const r = (globalThis.crypto && crypto.randomUUID) ? crypto.randomUUID().replace(/-/g, '') : Math.random().toString(16).slice(2) + Date.now().toString(16);
  return 'web-' + r.slice(0, 12);
}

/** Llama a la API. Devuelve {ok, status, data, cid}. Un 401 con sesión cierra la sesión. */
async function api(path, { method = 'GET', body, auth = true, headers: extra = {} } = {}) {
  const cid = nuevoCid();
  const headers = { 'Accept': 'application/json', 'X-Correlation-Id': cid, ...extra };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const s = Sesion.get();
  if (auth && s) headers['Authorization'] = 'Bearer ' + s.token;
  let res;
  try {
    res = await fetch(API + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch {
    console.warn(`[api] ${method} ${API}${path} -> sin conexión cid=${cid}`);
    return { ok: false, status: 0, data: { error: 'No hay conexión con el servidor' }, cid };
  }
  let data = null;
  const txt = await res.text();
  if (txt) { try { data = JSON.parse(txt); } catch { data = { error: txt }; } }
  if (res.status === 401 && s) { Sesion.clear(); }
  if (res.status === 429) data = { error: 'Demasiadas solicitudes, espera un momento' };
  const rcid = res.headers.get('X-Correlation-Id') || cid;
  console.info(`[api] ${method} ${API}${path} -> ${res.status} cid=${rcid}`);
  return { ok: res.ok, status: res.status, data, cid: rcid };
}

/** GraphQL Gateway (privado, expuesto solo como POST /api/v1/graphql con JWT). */
async function gql(query, variables = {}) {
  const r = await api('/graphql', { method: 'POST', body: { query, variables } });
  if (!r.ok) return { ok: false, status: r.status, errors: [{ message: r.data?.error || 'Error ' + r.status }] };
  return { ok: !r.data?.errors, status: r.status, data: r.data?.data, errors: r.data?.errors };
}

function mensajeError(r, porDefecto = 'Ocurrió un error') {
  const e = r?.data?.error;
  if (typeof e === 'string') {
    if (e.startsWith('SIN_STOCK')) return 'No hay stock suficiente para uno de los productos';
    if (e.startsWith('PRODUCTO_INEXISTENTE')) return 'Un producto ya no existe';
    return e;
  }
  if (r?.status === 403) return 'No tienes permisos para esta acción';
  if (r?.status === 404) return 'No encontrado';
  if (r?.status === 0) return 'Sin conexión con el servidor';
  return porDefecto;
}

const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const money = (n) => '$' + Number(n || 0).toLocaleString('es-CL');
const fecha = (d) => (d ? new Date(d).toLocaleString('es-CL', { dateStyle: 'short', timeStyle: 'short' }) : '');
const estadoChip = (e) => `<span class="chip chip-${esc(e)}">${esc(String(e).replace(/_/g, ' '))}</span>`;

function toast(msg, tipo = '') {
  document.querySelectorAll('.toast').forEach((t) => t.remove());
  const t = document.createElement('div');
  t.className = 'toast ' + tipo;
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 4200);
}

/* ---- Carrito: solo guarda id y cantidad. El precio mostrado es referencial; el total lo calcula Orders. ---- */
const Carrito = {
  KEY: 'cb_carrito',
  items() { try { return JSON.parse(localStorage.getItem(this.KEY) || '[]'); } catch { return []; } },
  guardar(items) { localStorage.setItem(this.KEY, JSON.stringify(items)); document.dispatchEvent(new Event('carrito')); },
  agregar(p) {
    const it = this.items();
    const x = it.find((i) => i.idProducto === p.id);
    if (x) x.cantidad = Math.min(50, x.cantidad + 1);
    else it.push({ idProducto: p.id, nombre: p.nombre, precioRef: p.precio, cantidad: 1 });
    this.guardar(it);
  },
  cambiar(id, delta) {
    const it = this.items().map((i) => (i.idProducto === id ? { ...i, cantidad: i.cantidad + delta } : i))
      .filter((i) => i.cantidad > 0 && i.cantidad <= 50);
    this.guardar(it);
  },
  vaciar() { this.guardar([]); },
  cantidad() { return this.items().reduce((a, i) => a + i.cantidad, 0); },
};
