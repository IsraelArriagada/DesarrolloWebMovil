/* P04 Gestión (personal). Las secciones visibles dependen del rol, pero cada operación vuelve a
 * validarse en el Gateway (RouteClaimsRequirement) y en el microservicio (InRole/propiedad).
 * G02 GraphQL catalogo{stockInterno} · S13 POST /products · S14 PUT /products/{id}
 * S15 PATCH /products/{id}/availability · S07 GET /orders/{id} · S09 GET /receipts/{id}
 * S16 POST /receipts/{id}/resend · S17 GET /reports/sales · S18 GET /dispatch-orders
 * S19 PATCH /dispatch-orders/{id}/status
 */
(function () {
  const $ = (id) => document.getElementById(id);
  const s = Sesion.get();
  if (!s || !Sesion.esStaff()) { $('sinAcceso').classList.remove('oculto'); return; }
  const rol = s.rol;
  $('rolActual').textContent = rol;
  document.querySelectorAll('[data-roles]').forEach((el) => el.classList.toggle('oculto', !el.dataset.roles.split(',').includes(rol)));
  const esAdmin = rol === 'ADMIN';

  /* ---------- Productos (GraphQL con autorización por campo) ---------- */
  let productos = [];
  const Q_CATALOGO = `{ catalogo(first: 20) { totalCount nodes { id nombre categoria precio disponible stockInterno } } }`;

  async function cargarProductos() {
    if ($('secProductos').classList.contains('oculto')) return;
    const g = await gql(Q_CATALOGO);
    const tb = $('tablaProductos');
    if (!g.data?.catalogo) { tb.innerHTML = `<tr><td colspan="7">${esc(g.errors?.[0]?.message || 'Error')}</td></tr>`; return; }
    productos = g.data.catalogo.nodes;
    tb.innerHTML = productos.map((p) => `
      <tr><td>${p.id}</td><td class="font-bold">${esc(p.nombre)}</td><td>${esc(p.categoria)}</td><td>${money(p.precio)}</td>
      <td>${p.stockInterno}</td><td>${p.disponible ? '<span class="chip chip-PAGADO">Activo</span>' : '<span class="chip chip-ANULADO">Oculto</span>'}</td>
      <td class="text-right whitespace-nowrap">${esAdmin ? `
        <button class="btn btn-sec text-xs editar" data-id="${p.id}">Editar</button>
        <button class="btn btn-sec text-xs disp" data-id="${p.id}" data-v="${p.disponible ? 0 : 1}">${p.disponible ? 'Ocultar' : 'Activar'}</button>` : ''}</td></tr>`).join('');
    tb.querySelectorAll('.editar').forEach((b) => b.addEventListener('click', () => editar(Number(b.dataset.id))));
    tb.querySelectorAll('.disp').forEach((b) => b.addEventListener('click', async () => {
      const r = await api(`/products/${b.dataset.id}/availability`, { method: 'PATCH', body: { disponible: b.dataset.v === '1' } });
      toast(r.ok ? 'Disponibilidad actualizada' : mensajeError(r), r.ok ? 'ok' : 'error');
      cargarProductos();
    }));
  }

  let editandoId = null;
  function editar(id) {
    const p = productos.find((x) => x.id === id);
    editandoId = id;
    $('fId').value = p.id; $('fId').disabled = true;
    $('fNombre').value = p.nombre; $('fCat').value = p.categoria; $('fPrecio').value = p.precio; $('fStock').value = p.stockInterno;
    $('btnGuardarProd').textContent = 'Guardar cambios';
  }
  function limpiar() {
    editandoId = null; $('formProducto').reset(); $('fId').disabled = false; $('btnGuardarProd').textContent = 'Crear producto';
  }
  $('btnLimpiarProd').addEventListener('click', limpiar);
  $('formProducto').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = { id: Number($('fId').value), nombre: $('fNombre').value.trim(), categoria: $('fCat').value,
      precio: Number($('fPrecio').value), stock: Number($('fStock').value) };
    const r = editandoId
      ? await api(`/products/${editandoId}`, { method: 'PUT', body })
      : await api('/products', { method: 'POST', body });
    toast(r.ok ? 'Producto guardado' : mensajeError(r, 'No se pudo guardar (¿ID repetido?)'), r.ok ? 'ok' : 'error');
    if (r.ok) { limpiar(); cargarProductos(); }
  });

  /* ---------- Pedido y boleta ---------- */
  $('formBuscar').addEventListener('submit', async (e) => {
    e.preventDefault();
    const id = Number($('bId').value);
    const box = $('resultadoPedido');
    const [o, b] = await Promise.all([api(`/orders/${id}`), api(`/receipts/${id}`)]);
    if (!o.ok) { box.textContent = mensajeError(o, 'Pedido no encontrado'); return; }
    const p = o.data;
    box.innerHTML = `
      <div class="grid md:grid-cols-2 gap-6">
        <div><p class="font-bold mb-1">${esc(p.referencia)} ${estadoChip(p.estado)}</p>
          <p class="text-sm">Cliente #${p.idCliente} · ${fecha(p.creado)}</p>
          <p class="text-sm">Entrega: ${esc(p.direccion)}</p>
          <ul class="text-sm my-2">${p.items.map((i) => `<li>${esc(i.nombre)} × ${i.cantidad} — ${money(i.precioUnitario)}</li>`).join('')}</ul>
          <p class="text-sm">Subtotal ${money(p.subtotal)} · Despacho ${money(p.costoEnvio)} · <strong>Total ${money(p.total)}</strong></p></div>
        <div>${b.ok ? `<p class="font-bold">Boleta ${esc(b.data.numero)}</p><p class="text-sm">Emitida ${fecha(b.data.emitida)} · ${money(b.data.total)}</p>
          ${['ADMIN', 'CAJERO'].includes(rol) ? '<button id="btnReenviar" class="btn btn-sec text-sm mt-3">Reenviar boleta al cliente</button>' : ''}`
          : '<p class="text-sm text-[var(--tinta-suave)]">Sin boleta (pedido aún no pagado).</p>'}</div>
      </div>`;
    $('btnReenviar')?.addEventListener('click', async () => {
      const r = await api(`/receipts/${id}/resend`, { method: 'POST' });
      toast(r.ok ? 'Boleta encolada para reenvío' : mensajeError(r), r.ok ? 'ok' : 'error');
    });
  });

  /* ---------- Reporte de ventas ---------- */
  const hoy = new Date().toISOString().slice(0, 10);
  $('rHasta').value = hoy;
  $('rDesde').value = new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10);
  $('formReporte').addEventListener('submit', async (e) => {
    e.preventDefault();
    const r = await api(`/reports/sales?desde=${$('rDesde').value}&hasta=${$('rHasta').value}`);
    const box = $('resultadoReporte');
    if (!r.ok) { box.textContent = mensajeError(r); return; }
    const total = r.data.reduce((a, x) => a + x.total, 0);
    const n = r.data.reduce((a, x) => a + x.cantidad, 0);
    box.innerHTML = r.data.length ? `
      <table class="tabla"><thead><tr><th>Día</th><th>Ventas</th><th>Total</th></tr></thead><tbody>
      ${r.data.map((x) => `<tr><td>${new Date(x.dia).toLocaleDateString('es-CL')}</td><td>${x.cantidad}</td><td>${money(x.total)}</td></tr>`).join('')}
      </tbody><tfoot><tr><td class="font-bold">Total</td><td class="font-bold">${n}</td><td class="font-bold">${money(total)}</td></tr></tfoot></table>`
      : '<p>Sin ventas en el rango.</p>';
  });

  /* ---------- Despacho ---------- */
  const SIGUIENTE = { PENDIENTE: ['EN_PREPARACION'], EN_PREPARACION: ['EN_RUTA'], EN_RUTA: ['ENTREGADO', 'FALLIDO'] };
  async function cargarDespacho() {
    if ($('secDespacho').classList.contains('oculto')) return;
    const est = $('filtroDespacho').value;
    const r = await api('/dispatch-orders?size=50' + (est ? '&estado=' + encodeURIComponent(est) : ''));
    const tb = $('tablaDespacho');
    if (!r.ok) { tb.innerHTML = `<tr><td colspan="6">${esc(mensajeError(r))}</td></tr>`; return; }
    if (!r.data.length) { tb.innerHTML = '<tr><td colspan="6">No hay órdenes.</td></tr>'; return; }
    tb.innerHTML = r.data.map((d) => `
      <tr><td>${d.id}</td><td>#${d.idPedido}</td><td>${esc(d.direccion)}</td><td>${esc(d.telefono || '')}</td><td>${estadoChip(d.estado)}</td>
      <td class="whitespace-nowrap">${(SIGUIENTE[d.estado] || []).map((n) => `
        <button class="btn btn-sec text-xs mover" data-id="${d.id}" data-e="${n}">${n.replace('_', ' ')}</button>`).join(' ')}
        ${d.estado === 'EN_RUTA' ? `<label class="text-xs ml-2"><input type="checkbox" id="edad-${d.id}"> Cédula verificada (+18)</label>` : ''}</td></tr>`).join('');
    tb.querySelectorAll('.mover').forEach((b) => b.addEventListener('click', async () => {
      const body = { estado: b.dataset.e };
      if (b.dataset.e === 'ENTREGADO') body.edadVerificada = !!$(`edad-${b.dataset.id}`)?.checked;
      const r2 = await api(`/dispatch-orders/${b.dataset.id}/status`, { method: 'PATCH', body });
      toast(r2.ok ? 'Estado actualizado' : mensajeError(r2), r2.ok ? 'ok' : 'error');
      cargarDespacho();
    }));
  }
  $('filtroDespacho').addEventListener('change', cargarDespacho);

  cargarProductos();
  cargarDespacho();
})();
