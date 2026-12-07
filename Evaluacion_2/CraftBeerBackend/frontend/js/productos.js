/* P01 Catálogo + P02 Carrito/Checkout.
 * S01 GET /products (anónimo) · S03 GET /clients/me · S05 POST /orders · S08 POST /payments
 * El carrito solo envía {idProducto, cantidad}. Precio, envío y total los calcula el backend
 * (Inventory + Orders); el pago lo confirma únicamente el webhook firmado de la pasarela.
 */
(function () {
  const ESTILO = {
    Botellas: { icon: 'icon-bottle', bg: 'bg-[#FFF0CF]', fg: 'text-[var(--naranja)]' },
    Growlers: { icon: 'icon-jar', bg: 'bg-[#CFF1EA]', fg: 'text-[var(--teal)]' },
    Packs: { icon: 'icon-gift', bg: 'bg-[#FFE29A]', fg: 'text-[var(--naranja)]' },
    Suscripciones: { icon: 'icon-package', bg: 'bg-[#E5D8FA]', fg: 'text-[var(--purpura)]' },
  };
  let productos = [];
  let filtro = new URLSearchParams(location.search).get('categoria') || 'todos';
  let pedidoCreado = null; // respuesta de POST /orders (montos del servidor)
  // Idempotency-Key: se genera una por intento de compra y se reutiliza si el usuario reintenta
  // (doble clic, red lenta). El backend devuelve el MISMO pedido y no reserva stock dos veces.
  let claveCompra = null;
  const nuevaClave = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);

  const grid = document.getElementById('gridProductos');
  const panel = document.getElementById('carritoPanel');
  const cont = document.getElementById('contenidoCarrito');

  async function cargar() {
    // El servicio pagina (máx. 50); se piden hasta 50 productos para el catálogo completo.
    const r = await api('/products?size=50', { auth: false });
    if (!r.ok) { grid.innerHTML = `<p class="col-span-full text-center">${esc(mensajeError(r, 'Catálogo no disponible'))}</p>`; return; }
    productos = r.data;
    pintarFiltros();
    pintar();
  }

  function pintarFiltros() {
    const cats = ['todos', ...new Set(productos.map((p) => p.categoria))];
    document.getElementById('filtros').innerHTML = cats.map((c) => `
      <button data-cat="${esc(c)}" class="filtro-btn ${c === filtro ? 'bg-[var(--tinta)] text-white border-[var(--tinta)]' : 'bg-white border-[var(--tinta)]/15 hover:border-[var(--tinta)]'} border-2 rounded-full px-4 py-2 text-sm font-bold transition-colors cursor-pointer">${c === 'todos' ? 'Todos' : esc(c)}</button>`).join('');
    document.querySelectorAll('.filtro-btn').forEach((b) => b.addEventListener('click', () => { filtro = b.dataset.cat; pintarFiltros(); pintar(); }));
  }

  function pintar() {
    const lista = productos.filter((p) => filtro === 'todos' || p.categoria === filtro);
    if (!lista.length) { grid.innerHTML = '<p class="col-span-full text-center">No hay productos en esta categoría.</p>'; return; }
    grid.innerHTML = lista.map((p) => {
      const e = ESTILO[p.categoria] || ESTILO.Botellas;
      const agotado = !p.disponible || p.stock <= 0;
      return `
      <article class="bg-white rounded-2xl shadow-md hover:shadow-xl hover:-translate-y-1 transition-all overflow-hidden">
        <div class="h-40 ${e.bg} flex items-center justify-center relative">
          <svg class="icon icon-xl ${e.fg}"><use href="#${e.icon}"></use></svg>
          ${agotado ? '<span class="absolute top-3 right-3 bg-[var(--tinta)] text-white text-[10px] font-black uppercase px-2 py-1 rounded-full">Agotado</span>'
                    : (p.stock <= 10 ? `<span class="absolute top-3 right-3 bg-[var(--naranja)] text-white text-[10px] font-black uppercase px-2 py-1 rounded-full">Quedan ${p.stock}</span>` : '')}
        </div>
        <div class="p-5">
          <p class="text-xs font-bold uppercase text-[var(--tinta-suave)]">${esc(p.categoria)}</p>
          <h2 class="font-black text-lg mb-4">${esc(p.nombre)}</h2>
          <div class="flex items-center justify-between">
            <strong class="font-display text-lg text-[var(--naranja)]">${money(p.precio)}</strong>
            <button data-id="${p.id}" class="btn-agregar btn btn-pri text-sm" ${agotado ? 'disabled' : ''}>+ Agregar</button>
          </div>
        </div>
      </article>`;
    }).join('');
    grid.querySelectorAll('.btn-agregar').forEach((b) => b.addEventListener('click', () => {
      const p = productos.find((x) => x.id === Number(b.dataset.id));
      Carrito.agregar(p);
      pedidoCreado = null;
      toast(`${p.nombre} agregado`, 'ok');
    }));
  }

  /* ---------- Carrito y checkout ---------- */
  function abrir() { panel.classList.add('abierto'); pintarCarrito(); }
  function cerrar() { panel.classList.remove('abierto'); }

  async function pintarCarrito() {
    if (pedidoCreado) return pintarPedidoCreado();
    const items = Carrito.items();
    if (!items.length) { cont.innerHTML = '<p class="text-center text-[var(--tinta-suave)] mt-10">Tu carrito está vacío.</p>'; return; }
    const ref = items.reduce((a, i) => a + i.precioRef * i.cantidad, 0);
    const s = Sesion.get();
    cont.innerHTML = `
      <ul class="divide-y divide-black/5 mb-4">${items.map((i) => `
        <li class="py-3 flex items-center justify-between gap-2">
          <div><p class="font-bold text-sm">${esc(i.nombre)}</p><p class="text-xs text-[var(--tinta-suave)]">${money(i.precioRef)} c/u</p></div>
          <div class="flex items-center gap-2">
            <button class="cant w-7 h-7 rounded-full bg-[var(--crema)] font-bold" data-id="${i.idProducto}" data-d="-1">−</button>
            <span class="w-6 text-center font-bold">${i.cantidad}</span>
            <button class="cant w-7 h-7 rounded-full bg-[var(--crema)] font-bold" data-id="${i.idProducto}" data-d="1">+</button>
          </div></li>`).join('')}
      </ul>
      <p class="flex justify-between font-bold mb-1"><span>Subtotal referencial</span><span>${money(ref)}</span></p>
      <p class="text-xs text-[var(--tinta-suave)] mb-5">El total final (precios vigentes + despacho) lo calcula el servidor al confirmar.</p>
      ${!s ? `<a href="cuenta.html?volver=productos.html" class="btn btn-pri block text-center">Inicia sesión para comprar</a>`
           : s.rol !== 'CLIENTE' ? '<p class="text-sm font-bold text-center">Las compras se hacen con una cuenta de cliente.</p>'
           : `<form id="formCheckout" class="space-y-3">
                <div><label class="text-sm font-bold" for="dir">Dirección de entrega</label>
                  <input id="dir" class="campo" required maxlength="200" placeholder="Calle, número, comuna"></div>
                <div><label class="text-sm font-bold" for="km">Distancia aproximada (km)</label>
                  <input id="km" class="campo" type="number" min="0" max="100" step="0.1" value="1"></div>
                <label class="flex gap-2 text-sm items-start"><input id="mayor" type="checkbox" required class="mt-1">
                  Confirmo que soy mayor de 18 años y que la entrega requiere presentar cédula.</label>
                <button class="btn btn-pri w-full" id="btnConfirmar">Confirmar pedido</button>
              </form>`}`;
    cont.querySelectorAll('.cant').forEach((b) => b.addEventListener('click', () => Carrito.cambiar(Number(b.dataset.id), Number(b.dataset.d)))); // el evento 'carrito' repinta
    const f = document.getElementById('formCheckout');
    if (f) {
      const me = await api('/clients/me');
      if (me.ok && me.data?.DIRECCION) document.getElementById('dir').value = me.data.DIRECCION;
      f.addEventListener('submit', confirmar);
    }
  }

  async function confirmar(ev) {
    ev.preventDefault();
    const btn = document.getElementById('btnConfirmar');
    btn.disabled = true; btn.textContent = 'Reservando stock…';
    const body = {
      items: Carrito.items().map((i) => ({ idProducto: i.idProducto, cantidad: i.cantidad })),
      direccion: document.getElementById('dir').value.trim(),
      distanciaKm: Number(document.getElementById('km').value || 0),
      confirmaMayorEdad: document.getElementById('mayor').checked,
    };
    claveCompra = claveCompra || nuevaClave();
    const r = await api('/orders', { method: 'POST', body, headers: { 'Idempotency-Key': claveCompra } });
    if (!r.ok) {
      if (r.status !== 0 && r.status < 500) claveCompra = null; // rechazo definitivo: el próximo intento es otra compra
      btn.disabled = false; btn.textContent = 'Confirmar pedido';
      toast(mensajeError(r, 'No se pudo crear el pedido'), 'error');
      if (r.status === 409) cargar(); // refresca stock
      return;
    }
    pedidoCreado = r.data;
    claveCompra = null;
    Carrito.vaciar();
    pintarPedidoCreado();
  }

  function pintarPedidoCreado() {
    const o = pedidoCreado;
    cont.innerHTML = `
      <div class="text-center mb-4">
        <p class="text-sm text-[var(--tinta-suave)]">Pedido ${esc(o.referencia)}</p>
        ${estadoChip(o.estado)}
      </div>
      <p class="flex justify-between"><span>Subtotal</span><span>${money(o.subtotal)}</span></p>
      <p class="flex justify-between"><span>Despacho</span><span>${o.costoEnvio ? money(o.costoEnvio) : 'Gratis'}</span></p>
      <p class="flex justify-between font-display text-xl mt-2 mb-1"><span>Total</span><span>${money(o.total)}</span></p>
      <p class="text-xs text-[var(--tinta-suave)] mb-5">Stock reservado por 15 minutos. Si no pagas a tiempo, el pedido se anula y el stock se libera.</p>
      <button id="btnPagar" class="btn btn-pri w-full">Pagar ${money(o.total)}</button>
      <a href="cuenta.html" class="block text-center text-sm font-bold mt-4 hover:text-[var(--naranja)]">Pagar después (Mis pedidos)</a>`;
    document.getElementById('btnPagar').addEventListener('click', () => pagar(o.id));
  }

  async function pagar(idPedido) {
    const btn = document.getElementById('btnPagar');
    btn.disabled = true; btn.textContent = 'Conectando con la pasarela…';
    const r = await api('/payments', { method: 'POST', body: { idPedido, metodo: 'SERVIPAG' } });
    if (!r.ok || !r.data?.checkoutUrl) {
      btn.disabled = false; btn.textContent = 'Reintentar pago';
      return toast(mensajeError(r, 'No se pudo iniciar el pago'), 'error');
    }
    location.href = r.data.checkoutUrl; // la pasarela notifica al backend y nos devuelve a cuenta.html
  }

  document.addEventListener('click', (e) => { if (e.target.closest('#btnCarrito')) abrir(); });
  document.getElementById('cerrarCarrito').addEventListener('click', cerrar);
  document.addEventListener('carrito', () => { if (panel.classList.contains('abierto')) pintarCarrito(); });
  cargar();
})();
