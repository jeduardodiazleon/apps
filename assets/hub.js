/* Portada de apps: lee apps.json y dibuja la app destacada y el catálogo.
 * Para añadir o cambiar apps edita solo apps.json. */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const ESTADOS = { activa: "", beta: "Beta", en_desarrollo: "En desarrollo" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

  let datos, filtro = null, texto = "";

  const categoria = (app) => datos.categorias[app.categoria] || { nombre: "", color: "#46E07F" };

  // ID de un enlace de YouTube (watch?v=, youtu.be/, shorts/)
  const idYoutube = (url) => (String(url || "").match(/(?:v=|youtu\.be\/|shorts\/|embed\/)([\w-]{11})/) || [])[1];
  // Un enlace "blob" de GitHub abre la página del archivo; "raw" lo descarga directamente
  const enlaceDescarga = (url) => String(url || "").replace(/^(https:\/\/github\.com\/[^/]+\/[^/]+)\/blob\//, "$1/raw/");
  const imagenDe = (app) => app.imagen || (idYoutube(app.video) ? `https://i.ytimg.com/vi/${idYoutube(app.video)}/hqdefault.jpg` : "");

  function botones(app) {
    const b = [];
    if (app.ruta) b.push(`<a class="boton" href="${esc(app.ruta)}">Abrir ${esc(app.nombre)}</a>`);
    if (app.descarga) b.push(`<a class="${app.ruta ? "boton-fantasma" : "boton"}" href="${esc(enlaceDescarga(app.descarga))}" download>Descargar APK</a>`);
    if (idYoutube(app.video)) b.push(`<button type="button" class="boton-fantasma" data-video="${esc(idYoutube(app.video))}" data-titulo="${esc(app.nombre)}">Ver video</button>`);
    if (app.codigo) b.push(`<a class="boton-fantasma" href="${esc(app.codigo)}" target="_blank" rel="noopener">Código</a>`);
    const nota = app.descarga ? `<p class="nota">Para Android. Al instalar, permite apps de origen desconocido si el teléfono lo pide.</p>` : "";
    return `<div class="acciones">${b.join("")}</div>${nota}`;
  }

  function abrirVideo(id, titulo) {
    const d = $("#reproductor");
    d.querySelector("iframe").src = `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?autoplay=1&rel=0`;
    d.querySelector("iframe").title = `Video de ${titulo}`;
    $("#reproductor-titulo").textContent = titulo;
    d.showModal();
  }

  function pintarResumen() {
    const n = datos.apps.length;
    const cats = new Set(datos.apps.map((a) => categoria(a).nombre)).size;
    $("#resumen").innerHTML = `<strong>${n} ${n === 1 ? "app" : "apps"}</strong> en ${cats} ${cats === 1 ? "categoría" : "categorías"}`;
  }

  function pintarDestacada() {
    // Solo se destaca la app marcada con "destacada": true. Si ninguna lo está, no se muestra ninguna.
    const app = datos.apps.find((a) => a.destacada === true);
    document.querySelector(".hero").classList.toggle("sin-destacada", !app);
    if (!app) return;
    const el = $("#destacada");
    el.innerHTML = `
      ${imagenDe(app) ? `<img class="imagen" onerror="this.remove()" src="${esc(imagenDe(app))}" alt="${esc(app.nombre)}" width="900" height="720">` : ""}
      <div class="velo"></div>
      <div class="info">
        <span class="sello">Destacada</span>
        <h3>${esc(app.nombre)}</h3>
        <p>${esc(app.resumen)}</p>
        ${botones(app)}
      </div>`;
    el.hidden = false;
  }

  function pintarFiltros() {
    const caja = $("#filtros");
    const usadas = Object.entries(datos.categorias).filter(([k]) => datos.apps.some((a) => a.categoria === k));
    const boton = (clave, nombre, color) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "filtro"; b.dataset.cat = clave ?? "";
      if (color) b.style.setProperty("--c", color);
      b.innerHTML = (color ? '<span class="punto" aria-hidden="true"></span>' : "") + esc(nombre);
      b.addEventListener("click", () => { filtro = clave; aplicar(); });
      return b;
    };
    caja.replaceChildren(boton(null, "Todas"), ...usadas.map(([k, c]) => boton(k, c.nombre, c.color)));
  }

  function pintarRejilla() {
    const rejilla = $("#rejilla");
    const frag = document.createDocumentFragment();
    for (const app of datos.apps) {
      const cat = categoria(app);
      const t = document.createElement("article");
      t.className = "tarjeta";
      t.style.setProperty("--c", cat.color);
      t.dataset.cat = app.categoria;
      t.dataset.texto = norm([app.nombre, app.resumen, cat.nombre, ...(app.etiquetas || [])].join(" "));
      const estado = ESTADOS[app.estado] ? `<span class="estado">${ESTADOS[app.estado]}</span>` : "";
      t.innerHTML = `
        <div class="portada">
          ${imagenDe(app) ? `<img onerror="this.remove()" src="${esc(imagenDe(app))}" alt="" loading="lazy" width="900" height="560">`
                          : `<span class="inicial" aria-hidden="true">${esc(app.nombre.slice(0, 1))}</span>`}
          ${idYoutube(app.video) ? `<button type="button" class="play" data-video="${esc(idYoutube(app.video))}" data-titulo="${esc(app.nombre)}" aria-label="Ver video de ${esc(app.nombre)}"></button>` : ""}
          ${estado}
        </div>
        <div class="cuerpo">
          <span class="categoria">${esc(cat.nombre)}</span>
          <h3>${esc(app.nombre)}</h3>
          <p>${esc(app.resumen)}</p>
          <ul class="etiquetas">${(app.etiquetas || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
          ${botones(app)}
        </div>`;
      frag.appendChild(t);
    }
    if (datos.mostrar_proxima) {
      const p = document.createElement("div");
      p.className = "proxima";
      p.innerHTML = `<span class="mas" aria-hidden="true">+</span><strong>Próxima app</strong><span>En desarrollo</span>`;
      frag.appendChild(p);
    }
    rejilla.replaceChildren(frag);
  }

  function aplicar() {
    document.querySelectorAll(".filtro").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.cat || null) === filtro)));
    const q = norm(texto).trim();
    let visibles = 0;
    document.querySelectorAll(".tarjeta").forEach((t) => {
      const ok = (!filtro || t.dataset.cat === filtro) && (!q || t.dataset.texto.includes(q));
      t.hidden = !ok;
      if (ok) visibles++;
    });
    const proxima = $(".proxima");
    if (proxima) proxima.hidden = !!(filtro || q);
    $("#vacio").hidden = visibles > 0;
  }

  $("#buscar").addEventListener("input", (e) => {
    texto = e.target.value;
    aplicar();
    if (texto && window.scrollY < 200) $("#apps").scrollIntoView({ behavior: "smooth" });
  });
  $("#anio").textContent = new Date().getFullYear();
  const apoyo = $("#apoyo");
  $("#abrir-apoyo").addEventListener("click", () => apoyo.showModal());
  apoyo.querySelector(".cerrar").addEventListener("click", () => apoyo.close());
  apoyo.addEventListener("click", (e) => { if (e.target === apoyo) apoyo.close(); });
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-video]");
    if (b) abrirVideo(b.dataset.video, b.dataset.titulo);
  });
  const rep = $("#reproductor");
  rep.addEventListener("close", () => { rep.querySelector("iframe").src = "about:blank"; });
  rep.addEventListener("click", (e) => { if (e.target === rep) rep.close(); });
  rep.querySelector(".cerrar").addEventListener("click", () => rep.close());

  fetch("apps.json", { cache: "no-cache" })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then((j) => {
      datos = j;
      datos.apps.sort((a, b) => (a.orden ?? 0) - (b.orden ?? 0));
      pintarResumen(); pintarDestacada(); pintarFiltros(); pintarRejilla(); aplicar();
    })
    .catch(() => {
      $("#rejilla").innerHTML = '<p class="vacio">No se pudo cargar la lista de apps. Revisa que apps.json exista y sea JSON válido.</p>';
    });
})();
