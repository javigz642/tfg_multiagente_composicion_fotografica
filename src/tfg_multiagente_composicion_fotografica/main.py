#!/usr/bin/env python
"""Punto de entrada del Flow de análisis compositivo.

Esqueleto de la fase 0: de momento el Flow solo valida la imagen de entrada. Los pasos
del análisis (preparar, triaje, medir_sujeto, consolidar, crítica y ensamblar) se añaden
en las fases 1 y 2; ver memory-bank/patronesSistema.md.

Formas de lanzarlo:
    uv run kickoff /ruta/a/la/foto.jpg
    crewai run --inputs '{"ruta_imagen": "/ruta/a/la/foto.jpg"}'
"""

import sys
from pathlib import Path

from crewai.flow import Flow, start
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel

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
    """Estado del Flow. `ruta_imagen` es la entrada: llega por `kickoff(inputs=...)`."""

    ruta_imagen: str = ""


class AnalisisComposicionFlow(Flow[EstadoAnalisis]):
    """Analiza la composición de una fotografía (ver memory-bank/patronesSistema.md)."""

    @start()
    def validar_entrada(self) -> str:
        """Primer paso del Flow: valida la imagen de entrada."""
        return str(validar_ruta_imagen(self.state.ruta_imagen))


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
