/* P03 Cuenta: login, registro, perfil, mis pedidos, detalle (GraphQL), boleta, anulación y pago.
 * S02 POST /auth/login · S04 POST /clients · S03 GET /clients/me · S11 PUT /clients/{id}
 * S06 GET /orders/me · S12 PATCH /orders/{id}/cancel · S08 POST /payments · S09 GET /receipts/{id}
 * G01 GraphQL resumenPedido: agrega Orders (estado, montos) + Inventory (datos vivos del producto).
 */
(function () {
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  let perfil = null;

  function vista() {
    const s = Sesion.get();
    $('vistaAnonima').classList.toggle('oculto', !!s);
    $('vistaCliente').classList.toggle('oculto', !s || s.rol !== 'CLIENTE');
    $('vistaStaff').classList.toggle('oculto', !s || s.rol === 'CLIENTE');
    if (s && s.rol === 'CLIENTE') { cargarPerfil(); cargarPedidos(); bannerPago(); }
    if (s && s.rol !== 'CLIENTE') $('rolStaff').textContent = s.rol;
  }

  /* ---------- Login / registro ---------- */
  function tab(registro) {
    $('formLogin').classList.toggle('oculto', registro);
    $('formRegistro').classList.toggle('oculto', !registro);
    $('tabLogin').classList.toggle('bg-white', !registro); $('tabLogin').classList.toggle('shadow', !registro);
    $('tabRegistro').classList.toggle('bg-white', registro); $('tabRegistro').classList.toggle('shadow', registro);
    $('msgAuth').textContent = '';
  }
  $('tabLogin').addEventListener('click', () => tab(false));
  $('tabRegistro').addEventListener('click', () => tab(true));

  async function login(correo, password) {
    const r = await api('/auth/login', { method: 'POST', body: { correo, password }, auth: false });
    if (!r.ok) {
      $('msgAuth').className = 'mt-4 text-center font-bold text-sm text-red-700';
      $('msgAuth').textContent = r.status === 423 ? 'Cuenta bloqueada temporalmente por intentos fallidos (15 min).' : mensajeError(r, 'Credenciales inválidas');
      return false;
    }
    Sesion.set(r.data.token, r.data.rol, r.data.expiraEnMin || 30);
    document.dispatchEvent(new Event('sesion'));
    const volver = params.get('volver');
    if (r.data.rol !== 'CLIENTE') location.href = 'admin.html';
    else if (volver && /^[a-z]+\.html$/.test(volver)) location.href = volver; // solo rutas locales
    else vista();
    return true;
  }

  $('formLogin').addEventListener('submit', (e) => { e.preventDefault(); login($('lCorreo').value.trim(), $('lPass').value); });

  $('formRegistro').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {
      nombre: $('rNombre').value.trim(), correo: $('rCorreo').value.trim(), password: $('rPass').value,
      telefono: $('rTel').value.trim() || null, direccion: $('rDir').value.trim() || null,
      fechaNacimiento: $('rNac').value, aceptaTerminos: $('rTerminos').checked,
    };
    const r = await api('/clients', { method: 'POST', body, auth: false });
    if (!r.ok) {
      $('msgAuth').className = 'mt-4 text-center font-bold text-sm text-red-700';
      $('msgAuth').textContent = mensajeError(r, 'No se pudo registrar');
      return;
    }
    toast('Cuenta creada', 'ok');
    await login(body.correo, body.password);
  });

  /* ---------- Perfil ---------- */
  async function cargarPerfil() {
    const r = await api('/clients/me');
    if (!r.ok) return;
    perfil = r.data;
    $('pNombre').value = perfil.NOMBRE || ''; $('pTel').value = perfil.TELEFONO || ''; $('pDir').value = perfil.DIRECCION || '';
  }
  $('formPerfil').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!perfil) return;
    const r = await api(`/clients/${perfil.ID_CLIENTE}`, { method: 'PUT',
      body: { nombre: $('pNombre').value.trim(), telefono: $('pTel').value.trim() || null, direccion: $('pDir').value.trim() || null } });
    toast(r.ok ? 'Datos actualizados' : mensajeError(r), r.ok ? 'ok' : 'error');
  });

  /* ---------- Pedidos ---------- */
  async function cargarPedidos() {
    const r = await api('/orders/me?size=50');
    const tb = $('tablaPedidos');
    if (!r.ok) { tb.innerHTML = `<tr><td colspan="5">${esc(mensajeError(r))}</td></tr>`; return; }
    if (!r.data.length) { tb.innerHTML = '<tr><td colspan="5">Aún no tienes pedidos.</td></tr>'; return; }
    tb.innerHTML = r.data.map((o) => `
      <tr><td class="font-bold">${esc(o.referencia)}</td><td>${fecha(o.creado)}</td><td>${estadoChip(o.estado)}</td>
      <td>${money(o.total)}</td>
      <td class="text-right whitespace-nowrap"><button class="btn btn-sec text-xs ver" data-id="${o.id}">Ver</button></td></tr>`).join('');
    tb.querySelectorAll('.ver').forEach((b) => b.addEventListener('click', () => detalle(Number(b.dataset.id))));
  }

  const Q_RESUMEN = `query Resumen($id: Long!) {
    resumenPedido(id: $id) {
      id referencia estado subtotal costoEnvio total direccion
      items { nombre cantidad precioUnitario producto { categoria disponible precio } }
    } }`;

  async function detalle(id) {
    const box = $('detallePedido');
    box.classList.remove('oculto');
    box.innerHTML = 'Cargando…';
    const g = await gql(Q_RESUMEN, { id });
    const o = g.data?.resumenPedido;
    if (!o) {
      // Error parcial: si Inventory no responde, GraphQL devuelve el pedido sin datos de producto + errors.
      box.innerHTML = `<p>${esc(g.errors?.[0]?.message || 'Pedido no encontrado')}</p>`;
      return;
    }
    // INC-03: un ítem puede venir incompleto si falla una dependencia: nunca se presenta como información completa.
    const items = (o.items || []).filter(Boolean);
    const faltan = (o.items || []).length !== items.length || !o.items;
    const parcial = (g.errors?.length || faltan) ? '<p class="text-xs text-[var(--naranja)] mb-2">Algunos datos del catálogo no están disponibles en este momento.</p>' : '';
    // Un pedido ya pagado lo anula la tienda (no hay reembolso automático); el backend responde 409 si se intenta.
    const anulable = o.estado === 'PENDIENTE_PAGO';
    box.innerHTML = `
      <div class="flex items-center justify-between mb-3"><h3 class="font-display text-xl">Pedido ${esc(o.referencia)}</h3>${estadoChip(o.estado)}</div>
      ${parcial}
      <table class="tabla mb-3"><thead><tr><th>Producto</th><th>Cant.</th><th>Precio pagado</th><th>Hoy</th></tr></thead><tbody>
      ${items.map((i) => `<tr><td>${esc(i.nombre)}<br><span class="text-xs text-[var(--tinta-suave)]">${esc(i.producto?.categoria || '')}</span></td>
        <td>${i.cantidad}</td><td>${money(i.precioUnitario)}</td>
        <td class="text-xs">${i.producto ? (i.producto.disponible ? money(i.producto.precio) : 'No disponible') : '—'}</td></tr>`).join('')}
      </tbody></table>
      <p class="text-sm">Entrega: ${esc(o.direccion)}</p>
      <p class="text-sm">Subtotal ${money(o.subtotal)} · Despacho ${o.costoEnvio ? money(o.costoEnvio) : 'gratis'} · <strong>Total ${money(o.total)}</strong></p>
      <div class="flex flex-wrap gap-2 mt-4">
        ${o.estado === 'PENDIENTE_PAGO' ? '<button id="dPagar" class="btn btn-pri text-sm">Pagar</button>' : ''}
        ${o.estado !== 'PENDIENTE_PAGO' && o.estado !== 'ANULADO' ? '<button id="dBoleta" class="btn btn-sec text-sm">Ver boleta</button>' : ''}
        ${anulable ? '<button id="dAnular" class="btn btn-sec text-sm">Anular pedido</button>' : ''}
      </div>
      <div id="dBoletaBox" class="mt-4"></div>`;
    $('dPagar')?.addEventListener('click', () => pagar(o.id));
    $('dBoleta')?.addEventListener('click', () => boleta(o.id));
    $('dAnular')?.addEventListener('click', () => anular(o.id));
  }

  async function pagar(id) {
    const r = await api('/payments', { method: 'POST', body: { idPedido: id, metodo: 'SERVIPAG' } });
    if (!r.ok || !r.data?.checkoutUrl) return toast(mensajeError(r, 'No se pudo iniciar el pago'), 'error');
    location.href = r.data.checkoutUrl;
  }

  async function boleta(id) {
    const r = await api(`/receipts/${id}`);
    const box = $('dBoletaBox');
    if (!r.ok) { box.textContent = mensajeError(r, 'Boleta no disponible'); return; }
    const d = r.data.detalle || {};
    const items = d.Items || d.items || [];
    box.innerHTML = `<div class="rounded-xl border-2 border-dashed border-black/10 p-4 text-sm">
      <p class="font-bold">Boleta ${esc(r.data.numero)} — ${fecha(r.data.emitida)}</p>
      <ul class="my-2">${items.map((i) => `<li>${esc(i.Nombre || i.nombre)} × ${i.Cantidad || i.cantidad}: ${money((i.PrecioUnitario || i.precioUnitario) * (i.Cantidad || i.cantidad))}</li>`).join('')}</ul>
      <p class="font-bold">Total ${money(r.data.total)}</p></div>`;
  }

  async function anular(id) {
    const motivo = prompt('Motivo de la anulación:');
    if (!motivo) return;
    const r = await api(`/orders/${id}/cancel`, { method: 'PATCH', body: { motivo } });
    toast(r.ok ? 'Pedido anulado; el stock fue liberado' : mensajeError(r), r.ok ? 'ok' : 'error');
    cargarPedidos(); detalle(id);
  }

  function bannerPago() {
    const pago = params.get('pago');
    const pedido = Number(params.get('pedido'));
    if (!pago || !pedido) return;
    const txt = { ok: ['Pago confirmado por la pasarela. ¡Gracias!', 'bg-[#CFF1EA]'],
      rechazado: ['El pago fue rechazado. Puedes reintentarlo desde el detalle del pedido.', 'bg-[#FFE29A]'],
      error: ['No pudimos confirmar el pago. Revisa el estado del pedido.', 'bg-[#f3d1cc]'] }[pago];
    if (txt) $('bannerPago').innerHTML = `<div class="rounded-2xl ${txt[1]} p-4 font-bold mb-6">${txt[0]}</div>`;
    detalle(pedido);
    history.replaceState(null, '', 'cuenta.html');
  }

  vista();
})();
