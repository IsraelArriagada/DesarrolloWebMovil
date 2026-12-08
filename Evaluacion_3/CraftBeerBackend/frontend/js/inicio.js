/* P00 Inicio — S01 Consultar catálogo (GET /products, anónimo) para mostrar destacados. */
(async function () {
  const cont = document.getElementById('destacados');
  const r = await api('/products?size=3', { auth: false });
  if (!r.ok) { cont.innerHTML = `<p class="col-span-full text-center">${esc(mensajeError(r, 'Catálogo no disponible'))}</p>`; return; }
  cont.innerHTML = r.data.map((p) => `
    <a href="productos.html" class="block bg-white rounded-2xl shadow-md hover:shadow-xl hover:-translate-y-1 transition-all p-6">
      <p class="text-xs font-bold uppercase text-[var(--tinta-suave)]">${esc(p.categoria)}</p>
      <h3 class="font-black text-lg mb-2">${esc(p.nombre)}</h3>
      <strong class="font-display text-lg text-[var(--naranja)]">${money(p.precio)}</strong>
    </a>`).join('');
})();
