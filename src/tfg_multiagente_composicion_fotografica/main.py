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
from pydantic import BaseModel

FORMATOS_ADMITIDOS = {".jpg", ".jpeg", ".png", ".webp"}


def validar_ruta_imagen(ruta_imagen: str) -> Path:
    """Comprueba que la imagen existe y tiene un formato admitido; devuelve su ruta absoluta."""
    ruta = Path(ruta_imagen).expanduser()
    if not ruta_imagen or not ruta.is_file():
        raise FileNotFoundError(f"No existe la imagen: '{ruta_imagen}'")
    if ruta.suffix.lower() not in FORMATOS_ADMITIDOS:
        raise ValueError(
            f"Formato no admitido ({ruta.suffix}). Usa: {', '.join(sorted(FORMATOS_ADMITIDOS))}"
        )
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
