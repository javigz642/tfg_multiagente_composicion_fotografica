/*
 * Arranque de la aplicación: enrutado por hash.
 *
 * Rutas:  #/inicio · #/informes (misma vista, desplazada a la lista) · #/informe/<carpeta>
 */

const RUTAS = {
  inicio: Vistas.inicio,
  informes: Vistas.inicio,
  informe: Vistas.informe,
};

const contenedor = document.getElementById("vista");

async function navegar() {
  const [nombre, ...params] = location.hash.replace(/^#\/?/, "").split("/");
  const vista = RUTAS[nombre] ? nombre : "inicio";

  contenedor.classList.remove("entrada");
  void contenedor.offsetWidth; // reinicia la animación de entrada
  contenedor.classList.add("entrada");

  try {
    await RUTAS[vista].render(contenedor, params.map(decodeURIComponent));
  } catch (error) {
    contenedor.innerHTML = ui.vacio(error.message);
  }
  const destino = vista === "informes" && document.getElementById("informes");
  if (destino) destino.scrollIntoView();
  else window.scrollTo(0, 0);
}

window.addEventListener("hashchange", navegar);
navegar();
