/*
 * Vista de inicio: arriba, el título del sistema y cómo se lanza un análisis; debajo, el
 * índice de las ejecuciones, con una vista previa de la foto al pasar por encima.
 */

Vistas.inicio = {
  async render(contenedor) {
    contenedor.innerHTML = `
      <section class="hero">
        <h1 class="display hero-titulo">Análisis de composición fotográfica</h1>
        <p class="lead">
          Sistema multiagente que mide la composición de una fotografía y redacta una crítica en la
          que cada afirmación se apoya en una métrica verificable.
        </p>
        <p class="uso">
          Visor de las ejecuciones ya hechas. Para analizar una foto:
          <code>uv run kickoff ruta/a/la/foto.jpg</code>
        </p>
      </section>

      <section class="seccion-informes" id="informes"></section>
    `;
    await pintarIndice(contenedor.querySelector("#informes"));
  },
};

async function pintarIndice(seccion) {
  const indice = await datos.indice();
  const ejecuciones = indice ? indice.ejecuciones : [];

  const suma = (campo) => ejecuciones.reduce((s, e) => s + e[campo], 0);
  const coste = suma("coste");
  const moneda = ejecuciones[0]?.moneda || "";

  seccion.innerHTML = `
    <section class="cabecera-vista">
      <div>
        <h2 class="display medio">Informes analizados</h2>
      </div>
      <dl class="resumen">
        <div><dt>ejecuciones</dt><dd>${ejecuciones.length}</dd></div>
        <div><dt>hechos citados</dt><dd>${suma("hechos")}</dd></div>
        <div><dt>no medidos</dt><dd>${suma("no_medidas")}</dd></div>
        <div><dt>coste llm (${ui.esc(moneda.toLowerCase())})</dt><dd>${ui.decimal(coste, 3)}</dd></div>
      </dl>
    </section>

    <section class="indice">
      <div class="indice-lista" id="lista"></div>
      <aside class="indice-previa" aria-hidden="true"><img id="previa" alt=""></aside>
    </section>
  `;

  const lista = seccion.querySelector("#lista");
  const previa = seccion.querySelector("#previa");

  lista.innerHTML = ejecuciones.length
    ? ejecuciones.map((e, i) => fila(e, i, indice.nombres)).join("")
    : ui.vacio("Todavía no hay ejecuciones: lanza una con uv run kickoff.");

  lista.querySelectorAll(".fila[data-foto]").forEach((f) => {
    f.addEventListener("mouseenter", () => { previa.src = f.dataset.foto; previa.parentElement.classList.add("visible"); });
    f.addEventListener("mouseleave", () => previa.parentElement.classList.remove("visible"));
  });
}

/** Una fila del índice, con enlace al informe. */
function fila(e, i, nombres) {
  return `
    <a class="fila" href="#/informe/${encodeURIComponent(e.carpeta)}" data-foto="${datos.ruta(e.carpeta, "foto.png")}">
      <span class="num">${ui.numero(i + 1)}</span>
      <span class="fila-titulo">${ui.esc(e.foto)}</span>
      <span class="fila-meta">${ui.esc(nombres.contextos[e.contexto])}, ${ui.organizacion(e.organizacion)}</span>
      <span class="fila-desc">
        ${ui.chip(e.hechos + " hechos")}
        ${e.no_medidas ? ui.chip(e.no_medidas + " no medidos", "aviso") : ""}
        ${e.hay_perspectiva ? ui.chip("perspectiva") : ""}
      </span>
      <span class="fila-coste">
        <span><b>${ui.decimal(e.segundos, 1)}</b> segundos</span>
        <span><b>${ui.entero(e.tokens)}</b> tokens</span>
      </span>
    </a>`;
}
