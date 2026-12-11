"""Índice de las ejecuciones para la interfaz web (`web/`).

La interfaz solo visualiza ejecuciones ya hechas: lee `outputs/ejecuciones/indice.json` y, de
cada ejecución, su `registro.json`, su `foto.png` y sus imágenes de verificación. Un servidor
de ficheros estáticos (Live Server o `python -m http.server`, desde la raíz del proyecto) no
sabe listar carpetas, así que el índice lo escribe el sistema: `ensamblar` lo rehace al final
de cada ejecución. También se puede rehacer a mano, por ejemplo después de borrar una carpeta:

    uv run python -m tfg_multiagente_composicion_fotografica.indice

Además de una fila por ejecución, el índice lleva el catálogo (fichas y escalas de lectura) y
los nombres que usa el informe, para que la web no tenga que copiarlos.
Solo código: no llama al LLM.
"""

import csv
import json
from pathlib import Path

from tfg_multiagente_composicion_fotografica.informe import (
    DIR_EJECUCIONES,
    NOMBRES_ASPECTOS,
    NOMBRES_CONTEXTOS,
    NOMBRES_HERRAMIENTAS,
    REGISTRO,
)
from tfg_multiagente_composicion_fotografica.metricas import (
    FICHAS,
    NOMBRES_DIMENSIONES,
    escalas_vigentes,
)
from tfg_multiagente_composicion_fotografica.tools.verificacion import RAIZ_PROYECTO

INDICE = "indice.json"
MANIFIESTO_PATH = RAIZ_PROYECTO / "data" / "manifiesto.csv"

# Lo que la web necesita de cada ficha para dibujar la escala y explicar la medida
CAMPOS_FICHA = {"nombre", "dimension", "regla", "que_mide", "unidad", "decimales", "etiquetas"}


def catalogo() -> dict:
    """Las fichas con su escala de lectura vigente (las categóricas no tienen umbrales)."""
    escalas = escalas_vigentes()
    fichas = []
    for nombre, ficha in FICHAS.items():
        escala = escalas.escalas.get(nombre)
        fichas.append({
            **ficha.model_dump(include=CAMPOS_FICHA),
            "umbrales": escala.umbrales if escala else None,
            "origen": escala.origen if escala else None,
        })
    return {"version_escalas": escalas.version, "fichas": fichas}


def nombres() -> dict[str, dict[str, str]]:
    """Los mismos nombres que usa `informe.md`."""
    return {
        "dimensiones": NOMBRES_DIMENSIONES,
        "contextos": NOMBRES_CONTEXTOS,
        "aspectos": NOMBRES_ASPECTOS,
        "herramientas": NOMBRES_HERRAMIENTAS,
    }


def leer_autores(ruta: Path = MANIFIESTO_PATH) -> dict[str, dict[str, str]]:
    """Autor de cada foto del conjunto de datos, por su MD5: la licencia de Unsplash pide
    citarlo. Una foto que no es del conjunto no tiene autor."""
    with ruta.open(encoding="utf-8", newline="") as fichero:
        return {
            fila["md5"]: {
                "autor": fila["autor"],
                "autor_url": fila["autor_url"],
                "foto_url": fila["url"],
            }
            for fila in csv.DictReader(fichero)
        }


def resumen(carpeta: Path, autores: dict[str, dict[str, str]]) -> dict:
    """Lo que muestra la lista de ejecuciones de la web, leído del registro."""
    registro = json.loads((carpeta / REGISTRO).read_text(encoding="utf-8"))
    estado = registro["estado"]
    triaje = estado["triaje"]["triaje"]
    consolidacion = estado["consolidacion"]
    total = registro["uso_llm"]["total"]
    return {
        "carpeta": carpeta.name,
        "fecha": registro["fecha"],
        "foto": Path(registro["foto"]).name,
        "md5": registro["md5_foto"],
        "unsplash": autores.get(registro["md5_foto"]),
        "contexto": estado["contexto"]["etiqueta"],
        "organizacion": triaje["sujetos"]["organizacion"],
        "hay_perspectiva": triaje["hay_perspectiva"],
        "hechos": len(consolidacion["hechos"]),
        "no_medidas": len(consolidacion["no_medidas"]),
        "segundos": registro["segundos_total"],
        "tokens": total["tokens_entrada"] + total["tokens_salida"],
        "coste": total["coste"],
        "moneda": registro["tarifa"]["moneda"],
    }


def escribir_indice(directorio: Path, manifiesto: Path = MANIFIESTO_PATH) -> Path:
    """Rehace `directorio/indice.json` con todas las ejecuciones, de la más reciente a la más
    antigua (el nombre de cada carpeta empieza por su fecha). Una carpeta sin registro no es
    una ejecución terminada y no entra.

    Las ejecuciones repetidas de una foto se conservan todas (cada registro es la única forma
    de reproducir su informe); la web las agrupa por el MD5 de la foto y muestra la más
    reciente."""
    autores = leer_autores(manifiesto)
    carpetas = sorted(
        (carpeta for carpeta in directorio.iterdir() if (carpeta / REGISTRO).is_file()),
        reverse=True,
    )
    indice = {
        "catalogo": catalogo(),
        "nombres": nombres(),
        "ejecuciones": [resumen(carpeta, autores) for carpeta in carpetas],
    }
    ruta = directorio / INDICE
    ruta.write_text(json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8")
    return ruta


if __name__ == "__main__":
    print(f"Índice escrito en {escribir_indice(DIR_EJECUCIONES)}")
