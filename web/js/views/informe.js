/*
 * Vista «informe»: una ejecución, con lo mismo que su informe.md.
 *
 *   visor (izquierda)   la foto o la imagen de verificación de cada herramienta
 *   panel (derecha)     crítica, medidas, agentes
 *
 * Pasar por una cita, un sujeto o una medida resalta sobre la foto las cajas de su sujeto. Las
 * discrepancias no se muestran: como en informe.md, son un dato experimental del registro.
 */

// Imágenes de verificación, en el orden de los botones del visor y con su nombre corto
const IMAGENES_VERIFICACION = {
  deteccion: "detección",
  lineas: "líneas",
  saliencia: "saliencia",
  luz_tono: "luz y tono",
  sujetos: "sujetos (sam)",
};

// Nombre corto de cada paso cronometrado del Flow (estado.segundos)
const NOMBRES_PASOS = {
  detectar: "yolo",
  contexto: "cnn",
  luz_tono: "luz y tono",
  lineas: "líneas",
  saliencia: "saliencia",
  triaje: "triaje",
  observaciones: "observaciones",
  medir_sujetos: "sam",
  consolidar: "consolidar",
  critica: "crítica",
};

Vistas.informe = {
  async render(contenedor, [carpeta]) {
    const [indice, registro] = await Promise.all([datos.indice(), datos.registro(carpeta)]);

    if (!indice || !registro) {
      const motivo = registro
        ? "Falta el índice (outputs/ejecuciones/indice.json). Rehazlo con: uv run python -m tfg_multiagente_composicion_fotografica.indice"
        : `No existe la ejecución «${carpeta}».`;
      contenedor.innerHTML = `
        <section class="cabecera-vista">${ui.rotulo("informe")}<h1 class="display medio">no encontrado</h1></section>
        ${ui.vacio(motivo)}
        <a class="boton" href="#/informes">← volver a los informes</a>`;
      return;
    }

    const ej = prepararEjecucion(carpeta, indice, registro);
    const { a, nombres } = ej;
    const triaje = a.triaje.triaje;

    contenedor.innerHTML = `
      <section class="informe-cabecera">
        <a class="enlace" href="#/informes">← informes</a>
        <div class="informe-titulo">
          ${ui.rotulo(ej.nombreFoto)}
          <h1 class="display medio">${ui.esc(nombres.contextos[a.contexto.etiqueta])}, ${ui.organizacion(triaje.sujetos.organizacion)}</h1>
        </div>
        <dl class="resumen">
          <div><dt>hechos</dt><dd>${a.consolidacion.hechos.length}</dd></div>
          <div><dt>no medidos</dt><dd>${a.consolidacion.no_medidas.length}</dd></div>
          <div><dt>sujetos</dt><dd>${triaje.sujetos.sujetos.length}</dd></div>
          <div><dt>duración</dt><dd>${ui.decimal(registro.segundos_total, 1)} s</dd></div>
        </dl>
        ${otrasEjecuciones(indice, registro.md5_foto, carpeta)}
      </section>

      <section class="informe">
        ${visor(ej)}
        <div class="panel">
          <div class="pestanas" role="tablist">
            <button type="button" role="tab" class="pestana activa" data-tab="critica">crítica</button>
            <button type="button" role="tab" class="pestana" data-tab="medidas">medidas</button>
            <button type="button" role="tab" class="pestana" data-tab="agentes">agentes</button>
          </div>
          <div class="pestana-cuerpo" data-cuerpo="critica">${pestanaCritica(ej)}</div>
          <div class="pestana-cuerpo" data-cuerpo="medidas" hidden>${pestanaMedidas(ej)}</div>
          <div class="pestana-cuerpo" data-cuerpo="agentes" hidden>${pestanaAgentes(ej)}</div>
        </div>
      </section>

      <div class="ficha-flotante" id="ficha-flotante" hidden></div>
    `;

    conectarVisor(contenedor, ej);
    conectarPestanas(contenedor);
    conectarCitas(contenedor, ej);
  },
};

/**
 * Reúne lo que necesitan las pestañas: el estado del Flow (`a`), el catálogo, cada métrica
 * con la herramienta que la produjo y las imágenes de verificación copiadas en la ejecución.
 */
/**
 * Enlaces a todas las ejecuciones de la misma foto, de la más reciente a la más antigua, con la
 * abierta marcada. Nada si la foto solo tiene una.
 */
function otrasEjecuciones(indice, md5, carpeta) {
  const mismas = datos.ejecucionesDeLaFoto(indice, md5);
  if (mismas.length < 2) return "";
  const enlaces = mismas.map((e, i) => {
    const texto = ui.fecha(e.fecha) + (i === 0 ? " (la más reciente)" : "");
    return e.carpeta === carpeta
      ? `<span class="chip chip-actual" aria-current="page">${ui.esc(texto)}</span>`
      : `<a class="chip" href="#/informe/${encodeURIComponent(e.carpeta)}">${ui.esc(texto)}</a>`;
  });
  return `
    <nav class="otras-ejecuciones" aria-label="ejecuciones de esta foto">
      ${ui.rotulo(mismas.length + " ejecuciones de esta foto")}
      ${enlaces.join("")}
    </nav>`;
}

function prepararEjecucion(carpeta, indice, registro) {
  const a = registro.estado;
  const informes = a.informe_sujetos ? [...a.informes_globales, a.informe_sujetos] : a.informes_globales;

  const metricas = {}; // id → métrica, con la herramienta que la produjo
  informes.forEach((inf) =>
    inf.metricas.forEach((m) => (metricas[m.id] = { ...m, herramienta: ui.herramientaDe(inf.verificacion_path) }))
  );

  const verificaciones = {}; // herramienta → su imagen en la carpeta de la ejecución
  [a.deteccion.verificacion_path, ...informes.map((inf) => inf.verificacion_path)].forEach((ruta) => {
    const extension = ruta.slice(ruta.lastIndexOf("."));
    verificaciones[ui.herramientaDe(ruta)] = datos.ruta(carpeta, `verificacion/${ui.herramientaDe(ruta)}${extension}`);
  });

  return {
    a,
    registro,
    nombres: indice.nombres,
    catalogo: indice.catalogo,
    fichas: Object.fromEntries(indice.catalogo.fichas.map((f) => [f.nombre, f])),
    hechos: Object.fromEntries(a.consolidacion.hechos.map((h) => [h.id, h])),
    metricas,
    verificaciones,
    foto: datos.ruta(carpeta, "foto.png"),
    nombreFoto: registro.foto.split(/[\\/]/).pop(),
    unsplash: indice.ejecuciones.find((e) => e.carpeta === carpeta)?.unsplash,
  };
}

// --- Visor ---

function visor(ej) {
  const { a } = ej;
  const elegidas = cajasElegidas(a.triaje.triaje);
  const cajas = a.deteccion.cajas.map((c) => {
    const sujeto = elegidas[c.numero];
    return `
      <span class="caja ${sujeto ? "elegida" : ""}" data-caja="${c.numero}"
        style="left:${c.x1 * 100}%;top:${c.y1 * 100}%;width:${(c.x2 - c.x1) * 100}%;height:${(c.y2 - c.y1) * 100}%"
        title="${ui.esc(c.clase)}, ${Math.round(c.confianza * 100)} %">
        <b>${c.numero}</b>${sujeto ? `<i>${ui.esc(sujeto)}</i>` : ""}
      </span>`;
  }).join("");

  const opciones = Object.entries(IMAGENES_VERIFICACION)
    .filter(([clave]) => ej.verificaciones[clave])
    .map(([clave, nombre]) => `<button type="button" class="seg" data-imagen="${clave}" title="${ui.esc(ej.nombres.herramientas[clave])}">${nombre}</button>`)
    .join("");

  const autoria = ej.unsplash
    ? `, foto de <a href="${ui.esc(ej.unsplash.autor_url)}" target="_blank" rel="noopener">${ui.esc(ej.unsplash.autor)}</a> en
       <a href="${ui.esc(ej.unsplash.foto_url)}" target="_blank" rel="noopener">unsplash</a>`
    : "";

  return `
    <div class="visor">
      <div class="visor-marco" style="aspect-ratio:${a.deteccion.ancho} / ${a.deteccion.alto}">
        <img class="visor-img" src="${ej.foto}" alt="${ui.esc(ej.nombreFoto)}">
        <div class="capa capa-cajas" hidden>${cajas}</div>
      </div>

      <div class="visor-controles">
        <div class="segmentos" role="group" aria-label="Imagen">
          <button type="button" class="seg activa" data-imagen="original">original</button>${opciones}
        </div>
      </div>

      <p class="visor-pie">${ui.esc(ej.nombreFoto)}, ${a.deteccion.ancho}×${a.deteccion.alto}${autoria}</p>
    </div>`;
}

/** Número de caja → descripción del sujeto que la eligió en el triaje. */
function cajasElegidas(triaje) {
  const elegidas = {};
  triaje.sujetos.sujetos.forEach((s) => s.cajas.forEach((n) => (elegidas[n] = s.descripcion)));
  return elegidas;
}

/** Botones del visor y de las medidas: cambian la imagen. */
function conectarVisor(contenedor, ej) {
  const img = contenedor.querySelector(".visor-img");
  const marco = contenedor.querySelector(".visor-marco");

  function mostrar(clave) {
    img.src = clave === "original" ? ej.foto : ej.verificaciones[clave];
    marco.classList.toggle("verificacion", clave !== "original"); // sin resaltar cajas encima
    contenedor.querySelectorAll(".seg").forEach((b) => b.classList.toggle("activa", b.dataset.imagen === clave));
  }

  contenedor.querySelectorAll("[data-imagen]").forEach((boton) =>
    boton.addEventListener("click", () => {
      mostrar(boton.dataset.imagen);
      if (boton.classList.contains("ver-imagen")) {
        contenedor.querySelector(".visor").scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    })
  );
}

/** Resalta en el visor las cajas de un sujeto (número 1–3) o las quita (null). */
function resaltarSujeto(contenedor, a, numeroSujeto) {
  const capa = contenedor.querySelector(".capa-cajas");
  const sujeto = numeroSujeto ? a.triaje.triaje.sujetos.sujetos[numeroSujeto - 1] : null;
  capa.classList.toggle("enfocada", Boolean(sujeto?.cajas.length));
  capa.querySelectorAll(".caja").forEach((caja) =>
    caja.classList.toggle("foco", Boolean(sujeto?.cajas.includes(Number(caja.dataset.caja))))
  );
}

function conectarPestanas(contenedor) {
  contenedor.querySelectorAll(".pestana").forEach((pestana) =>
    pestana.addEventListener("click", () => {
      contenedor.querySelectorAll(".pestana").forEach((p) => p.classList.toggle("activa", p === pestana));
      contenedor.querySelectorAll(".pestana-cuerpo").forEach((c) => (c.hidden = c.dataset.cuerpo !== pestana.dataset.tab));
    })
  );
}

// --- Pestaña «crítica» ---

function pestanaCritica(ej) {
  const { a, nombres } = ej;
  const c = a.consolidacion;
  const pesos = a.contexto.pesos;
  const conHechos = new Set(c.hechos.map((h) => h.dimension));
  const porCita = Object.fromEntries(c.hechos.map((h) => [h.cita, h]));

  const barraW = c.orden_dimensiones.map((d) => `
    <span class="w-tramo ${conHechos.has(d) ? "" : "sin-hechos"}" data-dim="${d}" style="flex:${pesos[d]}">
      <em>${ui.esc(nombres.dimensiones[d])}</em><b>${ui.decimal(pesos[d], 2)}</b>
    </span>`).join("");

  const parrafos = a.critica.critica.parrafos.map((p, i) => {
    const texto = ui.esc(p.texto).replace(/\[[^\[\]]*\]/g, (cita) => {
      const hecho = porCita[cita];
      return hecho ? ui.cita(hecho) : cita;
    });
    return `
      <article class="parrafo" data-dim="${p.dimension}">
        <header>${ui.rotulo(nombres.dimensiones[p.dimension], ui.numero(i + 1))}<span class="tenue">w ${ui.decimal(pesos[p.dimension], 2)}</span></header>
        <p>${texto}</p>
      </article>`;
  }).join("");

  const noMedidas = c.no_medidas.length
    ? c.no_medidas.map((n) => `
        <li>
          <span class="nm-regla">${ui.esc(n.regla)}${n.sujeto ? `, ${ui.esc(n.sujeto)}` : ""}</span>
          <span class="nm-motivo">${ui.esc(n.motivo)}</span>
          <span class="nm-ids">${n.ids.map((id) => `<code>${ui.esc(id)}</code>`).join(" ")}</span>
        </li>`).join("")
    : `<li class="tenue">Todas las reglas aplicables se pudieron medir.</li>`;

  const lista = a.observaciones.observaciones.observaciones;
  const observaciones = lista.length
    ? lista.map((o) => `
        <li>
          <span class="obs-aspecto">${ui.esc(nombres.aspectos[o.aspecto])}</span>
          <span class="obs-texto">${ui.esc(o.texto)}</span>
        </li>`).join("")
    : `<li class="tenue">El agente visual no hizo ninguna observación.</li>`;

  return `
    <div class="w">
      <div class="w-cabecera">${ui.rotulo(`orden de la crítica: pesos w de «${nombres.contextos[c.contexto]}»`)}</div>
      <div class="w-barra">${barraW}</div>
    </div>

    <div class="critica">${parrafos}</div>

    <section class="no-medidas">
      ${ui.rotulo("aplicable, pero no se pudo medir")}
      <ul>${noMedidas}</ul>
    </section>

    <section class="observaciones">
      ${ui.rotulo("observaciones visuales no medidas")}
      <p class="nota">Comentarios del agente visual sobre aspectos que ninguna herramienta mide.
        No hay ninguna medida detrás: son su lectura de la foto.</p>
      <ul>${observaciones}</ul>
    </section>`;
}

// --- Pestaña «medidas» ---

function pestanaMedidas(ej) {
  const { a, fichas, metricas, nombres } = ej;
  const c = a.consolidacion;
  const bloques = c.orden_dimensiones.map((dim) => {
    const deDim = c.hechos.filter((h) => h.dimension === dim);
    const noDeDim = c.no_medidas.filter((n) => n.dimension === dim);
    if (!deDim.length && !noDeDim.length) return "";

    const filas = deDim.map((h) => {
      const ficha = fichas[ui.fichaDe(h.id)];
      const herramienta = metricas[h.id].herramienta;
      const valor = h.cita.split(" = ")[1].replace("]", "");
      return `
        <div class="medida" data-cita="${ui.esc(h.id)}">
          <div class="medida-cab">
            <code>${ui.esc(h.id)}</code>
            <span class="medida-regla">${ui.esc(h.regla)}${h.sujeto ? `, ${ui.esc(h.sujeto)}` : ""}</span>
            <span class="medida-valor">${ui.esc(valor)} <small>${ui.esc(ficha.unidad)}</small></span>
          </div>
          ${ui.escala(ficha, metricas[h.id].valor, h.etiqueta)}
          <div class="medida-pie">
            <span class="medida-lectura"><b>${ui.esc(h.etiqueta)}</b>${h.detalle ? `: ${ui.esc(h.detalle)}` : ""}</span>
            <button type="button" class="ver-imagen" data-imagen="${herramienta}" title="${ui.esc(nombres.herramientas[herramienta])}">imagen: ${IMAGENES_VERIFICACION[herramienta]}</button>
          </div>
        </div>`;
    }).join("");

    const sinMedir = noDeDim.map((n) => `
      <div class="medida no-medida">
        <div class="medida-cab">
          <code>${n.ids.map(ui.esc).join(", ")}</code>
          <span class="medida-regla">${ui.esc(n.regla)}${n.sujeto ? `, ${ui.esc(n.sujeto)}` : ""}</span>
          <span class="medida-valor">—</span>
        </div>
        <div class="medida-lectura">${ui.esc(n.motivo)}</div>
      </div>`).join("");

    return `
      <section class="grupo-medidas" data-dim="${dim}">
        <header>${ui.rotulo(nombres.dimensiones[dim])}<span class="tenue">w ${ui.decimal(a.contexto.pesos[dim], 2)}</span></header>
        ${filas}${sinMedir}
      </section>`;
  }).join("");

  const version = ej.registro.version_escalas;
  const vigente = ej.catalogo.version_escalas;
  const aviso = version === vigente ? "" : `
    <p class="aviso">Esta ejecución se hizo con las escalas ${ui.esc(version)}; las barras se dibujan
      con las vigentes (${ui.esc(vigente)}). La lectura de cada medida es la de su ejecución.</p>`;

  return `
    <p class="nota">Cada cifra la calcula una herramienta de visión; la lectura sale de las escalas
      calibradas con 100 fotos, nunca del llm. Las métricas que no aplican no aparecen. Cada medida
      enlaza la imagen de verificación de su herramienta.</p>
    ${aviso}
    ${bloques}`;
}

// --- Pestaña «agentes» ---

function pestanaAgentes(ej) {
  const { a, nombres, registro } = ej;
  const t = a.triaje.triaje;
  const ctx = a.contexto;

  const probabilidades = Object.entries(ctx.probabilidades)
    .sort((x, y) => y[1] - x[1])
    .map(([clase, p]) => `
      <div class="prob ${clase === ctx.etiqueta ? "activa" : ""}">
        <span>${ui.esc(nombres.contextos[clase])}</span>
        <span class="prob-barra"><i style="width:${p * 100}%"></i></span>
        <span>${Math.round(p * 100)} %</span>
      </div>`).join("");
  const umbral = ui.decimal(ctx.umbral, 2);
  const lecturaCnn = ctx.etiqueta === "otro"
    ? `Ninguna clase llega a la confianza mínima (${umbral}): el contexto es «otro» y los pesos w son iguales.`
    : `Confianza mínima para aceptar una clase: ${umbral}.`;

  const sujetos = t.sujetos.sujetos.length
    ? t.sujetos.sujetos.map((s, i) => `
        <li class="sujeto" data-sujeto="${i + 1}">
          <span class="num">s${i + 1}</span>
          <span>${ui.esc(s.descripcion)}</span>
          ${ui.chip(s.papel)}
          <span class="tenue">${s.cajas.length ? "caja " + s.cajas.map((n) => "#" + n).join(" ") : "sin caja"}</span>
        </li>`).join("")
    : `<li class="tenue">Sin sujetos: la escena es «${ui.organizacion(t.sujetos.organizacion)}» y no se llama a SAM.</li>`;

  const observaciones = a.observaciones.observaciones.observaciones;
  const nCitas = a.consolidacion.hechos.length;

  return `
    <article class="agente codigo">
      <header>
        ${ui.rotulo("clasificador de contexto")}
        <span class="actor">código: cnn resnet18</span>
      </header>
      <div class="probs">${probabilidades}</div>
      <p class="nota">${lecturaCnn} Decide el orden de la crítica (pesos w). No llega al triaje, para no anclar su respuesta.</p>
    </article>

    <article class="agente">
      <header>
        ${ui.rotulo("agente visual: triaje")}
        <span class="acceso"><span class="si">ve la imagen</span><span class="no">no ve las cifras</span></span>
      </header>
      <dl class="decision">
        <dt>organización</dt><dd>${ui.organizacion(t.sujetos.organizacion)}</dd>
        <dt>perspectiva</dt><dd>${t.hay_perspectiva ? "sí" : "no"}</dd>
      </dl>
      <ul class="sujetos">${sujetos}</ul>
      <blockquote>${ui.esc(t.sujetos.motivo)}</blockquote>
      <blockquote>${ui.esc(t.motivo_perspectiva)}</blockquote>
      ${pieIntentos(a.triaje)}
    </article>

    <article class="agente">
      <header>
        ${ui.rotulo("agente visual: observaciones")}
        <span class="acceso"><span class="si">ve la imagen</span><span class="no">no ve las cifras</span></span>
      </header>
      <dl class="decision">
        <dt>observaciones</dt><dd>${observaciones.length}, de 0 a 3</dd>
        <dt>aspectos</dt><dd>${observaciones.length ? observaciones.map((o) => ui.esc(nombres.aspectos[o.aspecto])).join(", ") : "—"}</dd>
      </dl>
      <p class="nota">Solo ve la foto limpia: ni cifras, ni el contexto de la cnn, ni los sujetos del
        triaje. Elige aspectos de una lista cerrada que las herramientas no cubren; el código rechaza
        cualquier cifra o corchete y, si falla, repite la llamada con los errores.</p>
      ${pieIntentos(a.observaciones)}
    </article>

    <article class="agente">
      <header>
        ${ui.rotulo("agente técnico: crítica")}
        <span class="acceso"><span class="no">no ve la imagen</span><span class="si">ve las cifras</span></span>
      </header>
      <dl class="decision">
        <dt>verificador</dt><dd>${nCitas}/${nCitas} citas correctas ✓</dd>
        <dt>párrafos</dt><dd>${a.critica.critica.parrafos.length}, en el orden de w</dd>
      </dl>
      <p class="nota">Recibe solo los hechos (regla, lectura y cita). El código comprueba cada cita carácter a
        carácter y que no haya cifras fuera de ellas; si falla, repite la llamada con los errores.</p>
      ${pieIntentos(a.critica)}
    </article>

    ${tarjetaEjecucion(a, registro)}`;
}

function pieIntentos(resultado) {
  const n = resultado.intentos.length;
  // Los mismos campos con los que informe.py calcula el coste (su guarda exige que estén)
  const tokens = resultado.intentos.reduce((s, i) => s + i.uso.prompt_tokens + i.uso.completion_tokens, 0);
  const segundos = resultado.intentos.reduce((s, i) => s + i.segundos, 0);
  return `
    <footer class="intentos">
      <span>${n} intento${n === 1 ? "" : "s"}</span>
      <span>${ui.entero(tokens)} tokens</span>
      <span>${ui.decimal(segundos, 2)} s</span>
      <span>prompt ${ui.esc(resultado.version_prompt)}</span>
    </footer>`;
}

/** Lo que costó la ejecución: tiempo de cada paso, llamadas al LLM, tokens y coste. */
function tarjetaEjecucion(a, registro) {
  const total = registro.uso_llm.total;
  const reintentos = Object.entries(registro.uso_llm)
    .filter(([tarea]) => tarea !== "total")
    .reduce((s, [, uso]) => s + uso.llamadas - 1, 0);
  const tarifa = registro.tarifa;

  const maximo = Math.max(...Object.values(a.segundos));
  const pasos = Object.entries(a.segundos).map(([paso, s]) => `
    <div class="prob">
      <span>${ui.esc(NOMBRES_PASOS[paso] || paso)}</span>
      <span class="prob-barra"><i style="width:${(s / maximo) * 100}%"></i></span>
      <span>${ui.decimal(s, 2)} s</span>
    </div>`).join("");

  return `
    <article class="agente codigo">
      <header>
        ${ui.rotulo("ejecución")}
        <span class="actor">${ui.fecha(registro.fecha)}</span>
      </header>
      <dl class="decision">
        <dt>duración</dt><dd>${ui.decimal(registro.segundos_total, 1)} s</dd>
        <dt>llamadas llm</dt><dd>${total.llamadas} (${reintentos} reintentos)</dd>
        <dt>tokens</dt><dd>${ui.entero(total.tokens_entrada)} de entrada, ${ui.entero(total.tokens_salida)} de salida</dd>
        <dt>coste</dt><dd>${ui.decimal(total.coste, 4)} ${ui.esc(tarifa.moneda)}</dd>
      </dl>
      <div class="probs">${pasos}</div>
      <p class="nota">Segundos de cada paso; los de la detección y las medidas globales van a la vez, y los
        del triaje y las observaciones también. La primera ejecución de cada modelo incluye cargar sus
        pesos. Coste con la tarifa del ${ui.esc(tarifa.fecha)}; modelo ${ui.esc(registro.modelo)}.</p>
    </article>`;
}

// --- Interacción: citas, medidas y sujetos ---

function conectarCitas(contenedor, ej) {
  const { a, hechos, fichas, metricas } = ej;
  const flotante = contenedor.querySelector("#ficha-flotante");
  const numeroSujeto = (id) => Number((id.match(/_s(\d)$/) || [])[1]) || null;

  function mostrarFicha(elemento) {
    const h = hechos[elemento.dataset.cita];
    const ficha = fichas[ui.fichaDe(h.id)];
    flotante.innerHTML = `
      <div class="ff-cab"><code>${ui.esc(h.cita)}</code></div>
      <div class="ff-regla">${ui.esc(h.regla)}${h.sujeto ? `, ${ui.esc(h.sujeto)}` : ""}</div>
      ${ui.escala(ficha, metricas[h.id].valor, h.etiqueta)}
      <div class="ff-lectura"><b>${ui.esc(h.etiqueta)}</b>${h.detalle ? `: ${ui.esc(h.detalle)}` : ""}</div>
      <p>${ui.esc(h.que_mide)}</p>
      ${ficha.origen ? `<p class="tenue">Escala: ${ui.esc(ficha.origen)}.</p>` : ""}`;
    flotante.hidden = false;

    const r = elemento.getBoundingClientRect();
    const ancho = flotante.offsetWidth;
    flotante.style.left = Math.min(window.innerWidth - ancho - 16, Math.max(16, r.left)) + "px";
    flotante.style.top = r.bottom + window.scrollY + 8 + "px";
  }

  contenedor.querySelectorAll(".cita").forEach((cita) => {
    const entrar = () => { mostrarFicha(cita); resaltarSujeto(contenedor, a, numeroSujeto(cita.dataset.cita)); };
    const salir = () => { flotante.hidden = true; resaltarSujeto(contenedor, a, null); };
    cita.addEventListener("mouseenter", entrar);
    cita.addEventListener("focus", entrar);
    cita.addEventListener("mouseleave", salir);
    cita.addEventListener("blur", salir);
  });

  contenedor.querySelectorAll(".medida[data-cita]").forEach((fila) => {
    fila.addEventListener("mouseenter", () => resaltarSujeto(contenedor, a, numeroSujeto(fila.dataset.cita)));
    fila.addEventListener("mouseleave", () => resaltarSujeto(contenedor, a, null));
  });

  contenedor.querySelectorAll(".sujeto[data-sujeto]").forEach((fila) => {
    fila.addEventListener("mouseenter", () => resaltarSujeto(contenedor, a, Number(fila.dataset.sujeto)));
    fila.addEventListener("mouseleave", () => resaltarSujeto(contenedor, a, null));
  });
}
