#!/usr/bin/env python
"""Punto de entrada del Flow de análisis compositivo (ver memory-bank/patronesSistema.md).

    validar_entrada
     ├─ medir_globales ───────────────────────────────────┐
     └─ detectar                                          │
         ├─ triaje ─┬─ con_sujeto → medir_sujetos ────────┤
         │          └─ sin_sujeto ────────────────────────┴─ consolidar ─ critica ─┐
         └─ observaciones ─────────────────────────────────────────────────────────┴─ ensamblar

`detectar` y `medir_globales` escuchan al mismo paso, así que el Flow los ejecuta a la vez; lo
mismo `observaciones` y `triaje`, que solo necesitan las imágenes de la detección. `consolidar`
espera a las dos ramas: a las medidas globales y a SAM (o al triaje, si no hay sujeto).
`ensamblar` espera a la crítica y a las observaciones, deja el informe y el registro de la
ejecución (ver `informe.py`) y rehace el índice de la interfaz web (ver `indice.py`).

Formas de lanzarlo:
    uv run kickoff /ruta/a/la/foto.jpg
    crewai run --inputs '{"ruta_imagen": "/ruta/a/la/foto.jpg"}'
"""

import sys
from datetime import datetime
from pathlib import Path

from crewai.flow import Flow, and_, listen, or_, router, start
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.agente_visual import crear_agente_visual
from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, consolidar_medidas
from tfg_multiagente_composicion_fotografica.critica import (
    ResultadoCritica,
    crear_agente_tecnico,
    redactar_critica,
)
from tfg_multiagente_composicion_fotografica.indice import escribir_indice
from tfg_multiagente_composicion_fotografica.informe import (
    INFORME,
    cronometrar,
    guardar_ejecucion,
)
from tfg_multiagente_composicion_fotografica.metricas import InformeHerramienta
from tfg_multiagente_composicion_fotografica.observaciones import (
    ResultadoObservaciones,
    observar,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto, clasificar_contexto
from tfg_multiagente_composicion_fotografica.tools.deteccion import Deteccion, detectar_cajas
from tfg_multiagente_composicion_fotografica.tools.lineas import analizar_lineas
from tfg_multiagente_composicion_fotografica.tools.luz_tono import analizar_luz_tono
from tfg_multiagente_composicion_fotografica.tools.saliencia import analizar_saliencia
from tfg_multiagente_composicion_fotografica.tools.sujetos import analizar_sujetos
from tfg_multiagente_composicion_fotografica.triaje import (
    CON_SUJETO,
    SIN_SUJETO,
    ResultadoTriaje,
    decidir_triaje,
    hay_sujeto,
    sujetos_a_medir,
)

FORMATOS_ADMITIDOS = {".jpg", ".jpeg", ".png", ".webp"}

# Tamaño máximo de la foto de entrada. Cubre las cámaras habituales (hasta 61 MP) y deja fuera
# panorámicas y formato medio, que se reducen antes de analizarlas: el sistema mide a 1024 px
# y la CNN a 224, así que más resolución no aporta nada. Queda por debajo de los 89 MP a partir
# de los cuales PIL avisa de una posible «bomba de descompresión».
LIMITE_MEGAPIXELES = 80


def comprobar_tamano(ruta: Path) -> None:
    """Falla si el fichero no es una imagen legible o supera LIMITE_MEGAPIXELES.

    `Image.open` solo lee la cabecera del fichero, no decodifica los píxeles: conocer el
    tamaño es inmediato aunque la imagen sea enorme.
    """
    try:
        with Image.open(ruta) as img:
            ancho, alto = img.size
    except Image.DecompressionBombError:
        # PIL se niega a abrir las imágenes de más del doble de su límite (unos 179 MP)
        raise ValueError(
            f"La imagen supera los {LIMITE_MEGAPIXELES} MP admitidos. Redúcela antes de analizarla."
        ) from None
    except UnidentifiedImageError:
        raise ValueError(f"No se pudo leer la imagen: '{ruta}'") from None

    megapixeles = ancho * alto / 1e6
    if megapixeles > LIMITE_MEGAPIXELES:
        raise ValueError(
            f"La imagen tiene {megapixeles:.0f} MP ({ancho}x{alto}) y el máximo son "
            f"{LIMITE_MEGAPIXELES} MP. Redúcela antes de analizarla."
        )


def validar_ruta_imagen(ruta_imagen: str) -> Path:
    """Comprueba que la imagen existe, tiene un formato admitido y no supera el tamaño máximo;
    devuelve su ruta absoluta."""
    ruta = Path(ruta_imagen).expanduser()
    if not ruta_imagen or not ruta.is_file():
        raise FileNotFoundError(f"No existe la imagen: '{ruta_imagen}'")
    if ruta.suffix.lower() not in FORMATOS_ADMITIDOS:
        raise ValueError(
            f"Formato no admitido ({ruta.suffix}). Usa: {', '.join(sorted(FORMATOS_ADMITIDOS))}"
        )
    comprobar_tamano(ruta)
    return ruta.resolve()


class EstadoAnalisis(BaseModel):
    """Estado del Flow. `ruta_imagen` es la entrada: llega por `kickoff(inputs=...)`.

    El resto lo van rellenando los pasos; None hasta que su paso termina.
    """

    ruta_imagen: str = ""
    ruta_validada: str = ""  # absoluta; la usan los pasos que no la reciben como argumento
    inicio: datetime | None = None  # cuándo empezó la ejecución
    # Duración de cada paso y de cada herramienta de `medir_globales`, en segundos. La primera
    # ejecución de cada modelo (CNN, YOLO, SAM) incluye cargar sus pesos.
    segundos: dict[str, float] = {}
    deteccion: Deteccion | None = None
    contexto: Contexto | None = None
    informes_globales: list[InformeHerramienta] = []  # luz y tono, líneas y saliencia
    triaje: ResultadoTriaje | None = None
    informe_sujetos: InformeHerramienta | None = None  # None si la escena no tiene sujeto
    consolidacion: Consolidacion | None = None
    critica: ResultadoCritica | None = None
    observaciones: ResultadoObservaciones | None = None


class AnalisisComposicionFlow(Flow[EstadoAnalisis]):
    """Analiza la composición de una fotografía (ver memory-bank/patronesSistema.md)."""

    @start()
    def validar_entrada(self) -> str:
        """Primer paso del Flow: valida la imagen de entrada y devuelve su ruta absoluta."""
        self.state.inicio = datetime.now()
        self.state.ruta_validada = str(validar_ruta_imagen(self.state.ruta_imagen))
        return self.state.ruta_validada

    @listen(validar_entrada)
    def detectar(self, ruta: str) -> None:
        """Cajas de YOLO numeradas, y las dos imágenes que verá el triaje."""
        with cronometrar(self.state.segundos, "detectar"):
            self.state.deteccion = detectar_cajas(ruta)

    @listen(validar_entrada)
    def medir_globales(self, ruta: str) -> None:
        """Lo que se mide sin saber cuál es el sujeto: contexto y W, luz y tono, líneas y
        saliencia. Si alguna regla no aplica (perspectiva), lo decide después consolidar."""
        segundos = self.state.segundos
        with cronometrar(segundos, "contexto"):
            self.state.contexto = clasificar_contexto(ruta)
        with cronometrar(segundos, "luz_tono"):
            luz_tono = analizar_luz_tono(ruta)
        with cronometrar(segundos, "lineas"):
            lineas = analizar_lineas(ruta)
        with cronometrar(segundos, "saliencia"):
            saliencia = analizar_saliencia(ruta)
        self.state.informes_globales = [luz_tono, lineas, saliencia]

    @router(detectar)
    def triaje(self) -> str:
        """El agente visual decide la organización, los sujetos y la perspectiva."""
        with cronometrar(self.state.segundos, "triaje"):
            self.state.triaje = decidir_triaje(self.state.deteccion, crear_agente_visual())
        return CON_SUJETO if hay_sujeto(self.state.triaje.triaje) else SIN_SUJETO

    @listen(detectar)
    def observaciones(self) -> None:
        """El agente visual comenta, sin cifras, lo que no miden las herramientas. Solo
        necesita la foto limpia, así que se ejecuta a la vez que el triaje."""
        with cronometrar(self.state.segundos, "observaciones"):
            self.state.observaciones = observar(self.state.deteccion, crear_agente_visual())

    @listen(CON_SUJETO)
    def medir_sujetos(self) -> None:
        """SAM con las cajas elegidas: colocación, espacio negativo y separación."""
        sujetos = sujetos_a_medir(self.state.triaje.triaje, self.state.deteccion.cajas)
        with cronometrar(self.state.segundos, "medir_sujetos"):
            self.state.informe_sujetos = analizar_sujetos(self.state.ruta_validada, sujetos)

    @listen(and_(medir_globales, or_(medir_sujetos, SIN_SUJETO)))
    def consolidar(self) -> None:
        """Aplicable × medible: hechos ordenados por W, lo no medido y las discrepancias."""
        with cronometrar(self.state.segundos, "consolidar"):
            self.state.consolidacion = consolidar_medidas(
                self.state.triaje.triaje,
                self.state.contexto,
                self.state.informes_globales,
                self.state.informe_sujetos,
            )

    @listen(consolidar)
    def critica(self) -> None:
        """El agente técnico redacta la crítica medida con los hechos, sin ver la foto."""
        with cronometrar(self.state.segundos, "critica"):
            self.state.critica = redactar_critica(self.state.consolidacion, crear_agente_tecnico())

    @listen(and_(critica, observaciones))
    def ensamblar(self) -> str:
        """Deja el informe y el registro de la ejecución en su carpeta, imprime el informe y lo
        devuelve: es el resultado del Flow, el que juzga `crewai eval`."""
        carpeta = guardar_ejecucion(self.state)
        escribir_indice(carpeta.parent)  # para la interfaz web
        texto = (carpeta / INFORME).read_text(encoding="utf-8")
        print(texto)
        print(f"Informe, registro e imágenes de verificación en {carpeta}")
        return texto


def kickoff():
    """Lanza el Flow con la ruta de la imagen como primer argumento.

    No devuelve el resultado: es un script de consola y un retorno distinto de None
    terminaría el proceso con código 1.
    """
    if len(sys.argv) < 2:
        sys.exit("Uso: uv run kickoff /ruta/a/la/foto.jpg")
    AnalisisComposicionFlow().kickoff(inputs={"ruta_imagen": sys.argv[1]})


def plot():
    """Dibuja el grafo del Flow en un HTML."""
    AnalisisComposicionFlow().plot()


if __name__ == "__main__":
    kickoff()
