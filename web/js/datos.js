/*
 * Capa de datos: el único sitio de la interfaz que sabe de dónde salen los datos.
 *
 * La interfaz solo visualiza ejecuciones ya hechas. Lee lo que deja el sistema en
 * outputs/ejecuciones/: indice.json (lo rehace cada ejecución; ver indice.py) y, de cada
 * ejecución, registro.json, foto.png y verificacion/<herramienta>.png.
 *
 * Hay que servirla desde la raíz del proyecto (Live Server o `python -m http.server`) y abrir
 * web/index.html: abierta con doble clic, el navegador no deja leer los ficheros.
 */

const RAIZ_EJECUCIONES = "../outputs/ejecuciones/";

/** Lee un JSON; devuelve null si el fichero no existe. */
async function leerJSON(ruta) {
  let respuesta;
  try {
    respuesta = await fetch(ruta, { cache: "no-store" });
  } catch {
    throw new Error(
      "No se pudieron leer las ejecuciones. Abre la interfaz con un servidor desde la raíz " +
      "del proyecto (por ejemplo, Live Server) en lugar de abrir el fichero con doble clic."
    );
  }
  return respuesta.ok ? respuesta.json() : null;
}

const datos = {
  /**
   * El índice: catálogo de métricas, nombres del informe y una fila por ejecución (de la más
   * reciente a la más antigua). null si todavía no hay ninguna ejecución.
   */
  indice() {
    return leerJSON(RAIZ_EJECUCIONES + "indice.json");
  },

  /** El registro completo de una ejecución, o null si no existe. */
  registro(carpeta) {
    return leerJSON(datos.ruta(carpeta, "registro.json"));
  },

  /**
   * La ejecución más reciente de cada foto, con cuántas tiene. Una foto se reconoce por su MD5,
   * no por su nombre. Las anteriores no se borran: se abren desde el informe.
   */
  ultimaDeCadaFoto(indice) {
    const ultimas = new Map();
    for (const e of indice.ejecuciones) { // ya vienen de la más reciente a la más antigua
      if (ultimas.has(e.md5)) ultimas.get(e.md5).repeticiones += 1;
      else ultimas.set(e.md5, { ...e, repeticiones: 1 });
    }
    return [...ultimas.values()];
  },

  /** Todas las ejecuciones de la misma foto, de la más reciente a la más antigua. */
  ejecucionesDeLaFoto(indice, md5) {
    return indice.ejecuciones.filter((e) => e.md5 === md5);
  },

  /** Ruta de un fichero de una ejecución: «foto.png», «verificacion/lineas.png»… */
  ruta(carpeta, fichero) {
    return `${RAIZ_EJECUCIONES}${encodeURIComponent(carpeta)}/${fichero}`;
  },
};
