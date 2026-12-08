/*
 * Utilidades de presentación compartidas por las vistas: formato, nombres cortos y componentes
 * pequeños que se repiten (chips de cita, barra de escala, rótulos). Nada de aquí sabe de
 * dónde salen los datos. Los nombres largos (dimensiones, contextos, aspectos, herramientas)
 * llegan en el índice: son los mismos que usa informe.md.
 */

const Vistas = {}; // cada fichero de js/views/ registra aquí su vista

const ui = {
  /** Escapa texto para insertarlo en HTML. */
  esc(texto) {
    return String(texto ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  },

  /** Número con dos cifras, para los índices: 1 → «01». */
  numero(n) {
    return String(n).padStart(2, "0");
  },

  /** Valor con coma decimal, como lo escribe el sistema en las citas. */
  decimal(valor, decimales) {
    return typeof valor === "number" ? valor.toFixed(decimales).replace(".", ",") : valor;
  },

  /** Entero con punto de millares: 6181 → «6.181». */
  entero(n) {
    return n.toLocaleString("es-ES");
  },

  /** Fecha de una ejecución: «2026-12-08T10:29:03» → «08/12/2026 10:29». */
  fecha(iso) {
    const [dia, hora] = iso.split("T");
    return `${dia.split("-").reverse().join("/")} ${hora.slice(0, 5)}`;
  },

  /** Organización de la escena, en corto (el informe la explica en una frase). */
  organizacion(org) {
    return { unico: "único", patron: "patrón" }[org] || org;
  },

  /** Nombre de la ficha a partir del id de una métrica: «d_tercios_s2» → «d_tercios». */
  fichaDe(id) {
    return id.replace(/_s\d$/, "");
  },

  /** Cada herramienta guarda su imagen en outputs/verificacion/<herramienta>/. */
  herramientaDe(ruta) {
    return ruta.split(/[\\/]/).slice(-2)[0];
  },

  // --- Componentes ---

  /** Etiqueta pequeña en mayúsculas con número opcional: «01 — luz y tono». */
  rotulo(texto, numero) {
    return `<span class="rotulo">${numero ? `<span class="num">${ui.esc(numero)}</span>` : ""}${ui.esc(texto)}</span>`;
  },

  chip(texto, variante = "") {
    return `<span class="chip ${variante ? "chip-" + variante : ""}">${ui.esc(texto)}</span>`;
  },

  /** Una cita del sistema como botón: muestra el valor y apunta a su hecho. */
  cita(hecho) {
    const valor = hecho.cita.split(" = ")[1].replace("]", "");
    return `<button type="button" class="cita" data-cita="${ui.esc(hecho.id)}" data-dim="${hecho.dimension}" title="${ui.esc(hecho.cita)}"><span class="cita-id">${ui.esc(hecho.id)}</span>${ui.esc(valor)}</button>`;
  },

  /**
   * Barra con los tramos de la escala de lectura de una ficha y la posición del valor.
   * En las categóricas, los valores admitidos con el elegido resaltado.
   */
  escala(ficha, valor, etiqueta) {
    if (!ficha.umbrales) {
      return `<div class="escala escala-cat">${ficha.etiquetas
        .map((e) => `<span class="${e === etiqueta ? "activa" : ""}">${ui.esc(e)}</span>`)
        .join("")}</div>`;
    }
    const [min, max] = DOMINIOS[ficha.nombre];
    const pos = (v) => Math.min(100, Math.max(0, ((v - min) / (max - min)) * 100));
    const cortes = [min, ...ficha.umbrales, max];
    const tramos = ficha.etiquetas
      .map((e, i) => {
        const ancho = pos(cortes[i + 1]) - pos(cortes[i]);
        return `<span class="tramo ${e === etiqueta ? "activa" : ""}" style="width:${ancho}%"><em>${ui.esc(e)}</em></span>`;
      })
      .join("");
    const marca = typeof valor === "number" ? `<span class="marca" style="left:${pos(valor)}%"></span>` : "";
    return `<div class="escala"><div class="tramos">${tramos}</div>${marca}</div>`;
  },

  vacio(texto) {
    return `<div class="vacio">${ui.esc(texto)}</div>`;
  },
};

// Rango que se dibuja en la barra de escala de cada métrica continua (solo para dibujarla: la
// lectura la calcula el sistema con los umbrales del catálogo)
const DOMINIOS = {
  d_tercios: [0, 0.2],
  d_centro: [0, 0.25],
  d_equilibrio: [0, 0.15],
  fuerza_convergencia: [1, 5],
  espacio_negativo: [40, 100],
  separacion_detalle: [-1, 1],
  luminosidad_media: [0, 100],
  contraste: [5, 40],
  recorte_sombras: [0, 5],
  recorte_luces: [0, 5],
};
