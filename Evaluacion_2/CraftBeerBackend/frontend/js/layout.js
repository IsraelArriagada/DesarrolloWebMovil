/* Encabezado y pie comunes. El menú cambia según la sesión (solo UX: el backend valida permisos). */
(function () {
  const ICONOS = `
  <svg aria-hidden="true" style="position:absolute;width:0;height:0;overflow:hidden" focusable="false"><defs>
    <symbol id="icon-mug" viewBox="0 0 24 24"><path d="M5 7h10v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7Z"/><path d="M15 9h2.5a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H15"/><path d="M7 7V5.5A1.5 1.5 0 0 1 8.5 4H12"/><line x1="6.5" y1="10" x2="13.5" y2="10"/></symbol>
    <symbol id="icon-truck" viewBox="0 0 24 24"><path d="M2 7h11v9H2z"/><path d="M13 10h4l3 3v3h-7z"/><circle cx="6" cy="18" r="1.6"/><circle cx="17" cy="18" r="1.6"/></symbol>
    <symbol id="icon-recycle" viewBox="0 0 24 24"><path d="M7 3 3.5 9l3 1.7"/><path d="M3.5 9h8"/><path d="M17 21l3.5-6-3-1.7"/><path d="M20.5 15h-8"/><path d="M12 3h5l-1.5 3"/><path d="M12 21H7l1.5-3"/></symbol>
    <symbol id="icon-jar" viewBox="0 0 24 24"><path d="M9 3h6v3l2 2v11a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2V8l2-2V3Z"/><path d="M9 3h6"/><path d="M7 12h10"/></symbol>
    <symbol id="icon-gift" viewBox="0 0 24 24"><rect x="3" y="8" width="18" height="12" rx="1"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="12" y1="8" x2="12" y2="20"/><path d="M12 8c-1.2-3.2-5-3.2-5-1S9 8 12 8Z"/><path d="M12 8c1.2-3.2 5-3.2 5-1S15 8 12 8Z"/></symbol>
    <symbol id="icon-package" viewBox="0 0 24 24"><path d="M12 3 3 7.5V16.5L12 21l9-4.5V7.5L12 3Z"/><path d="M3 7.5 12 12l9-4.5"/><path d="M12 12v9"/></symbol>
    <symbol id="icon-bottle" viewBox="0 0 24 24"><path d="M10 2h4v4l1.5 2.5V20a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2V8.5L10 6V2Z"/><path d="M8.5 12h7"/></symbol>
  </defs></svg>`;

  const pagina = location.pathname.split('/').pop() || 'index.html';
  const link = (href, txt) =>
    `<a href="${href}" class="${pagina === href ? 'text-[var(--naranja)]' : 'hover:text-[var(--naranja)]'} transition-colors">${txt}</a>`;

  function render() {
    const s = Sesion.get();
    const h = document.getElementById('site-header');
    if (!h) return;
    const enCatalogo = pagina === 'productos.html';
    h.innerHTML = `
    <div class="w-full bg-[var(--tinta)] text-center px-4 py-2">
      <p class="text-[13px] font-bold text-white flex items-center justify-center gap-1.5 flex-wrap">
        <svg class="icon icon-sm text-[var(--ambar)]"><use href="#icon-truck"></use></svg>
        Despacho gratis sobre $25.000 o a menos de 3 km <span class="hidden sm:inline">&nbsp;•&nbsp;</span> <span class="hidden sm:inline">Venta solo a mayores de 18 años</span>
      </p>
    </div>
    <header class="w-full bg-white/90 backdrop-blur shadow-sm sticky top-0 z-50">
      <div class="mx-auto max-w-[1280px] px-4 md:px-6 h-[70px] flex items-center justify-between gap-3">
        <a href="index.html" class="flex items-center gap-2 font-display text-xl md:text-2xl tracking-tight text-[var(--tinta)]">
          <svg class="icon icon-lg text-[var(--naranja)]"><use href="#icon-mug"></use></svg>
          <span class="hidden sm:inline">Craft <span class="text-[var(--naranja)]">&amp;</span> Beer</span>
        </a>
        <nav class="flex items-center gap-4 md:gap-7 text-sm font-bold">
          <span class="hidden md:inline">${link('index.html', 'Inicio')}</span>
          ${link('productos.html', 'Productos')}
          ${s ? link('cuenta.html', s.rol === 'CLIENTE' ? 'Mis pedidos' : 'Mi cuenta') : link('cuenta.html', 'Ingresar')}
          ${s && Sesion.esStaff() ? link('admin.html', 'Gestión') : ''}
          ${s ? '<button id="btnSalir" class="text-[var(--tinta-suave)] hover:text-[var(--naranja)] cursor-pointer">Salir</button>' : ''}
          ${enCatalogo ? `<button id="btnCarrito" aria-label="Carrito" class="relative w-9 h-9 flex items-center justify-center rounded-full bg-[var(--crema)] hover:scale-105 transition-transform cursor-pointer">
            <svg fill="none" height="18" stroke="var(--tinta)" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" viewBox="0 0 24 24" width="18"><path d="M6 2 4 6v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6l-2-4z"></path><path d="M4 6h16"></path><path d="M16 10a4 4 0 0 1-8 0"></path></svg>
            <span id="contadorCarrito" class="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] px-1 rounded-full bg-[var(--naranja)] text-white text-[10px] font-bold flex items-center justify-center">${Carrito.cantidad()}</span>
          </button>` : ''}
        </nav>
      </div>
    </header>`;
    document.getElementById('btnSalir')?.addEventListener('click', () => {
      Sesion.clear();
      location.href = 'index.html';
    });
  }

  document.body.insertAdjacentHTML('afterbegin', ICONOS);
  const f = document.getElementById('site-footer');
  if (f) f.innerHTML = '<p class="text-white/50 text-xs">Craft &amp; Beer® — Venta de alcohol solo a mayores de 18 años (Ley 19.925). Bebe con responsabilidad.</p>';
  render();
  document.addEventListener('sesion', render);
  document.addEventListener('carrito', () => {
    const c = document.getElementById('contadorCarrito');
    if (c) c.textContent = Carrito.cantidad();
  });
})();
