"""Determinismo de las herramientas, la segunda parte de E9 (memory-bank/evaluacion.md).

    uv run python experimentos/determinismo.py calibracion
    uv run python experimentos/determinismo.py test

Pasa dos veces cada herramienta de visión por cada foto del conjunto, con los sujetos de la
anotación (así no depende del triaje), y compara los dos informes campo a campo: R4 exige que
sean idénticos. Escribe data/determinismo_<conjunto>.json. No llama a Gemini.
"""

import json
import sys
from collections.abc import Callable

from anotar import CONJUNTOS, DIR_DATOS, FotoAnotada, leer_anotacion
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.tools.contexto import clasificar_contexto
from tfg_multiagente_composicion_fotografica.tools.deteccion import detectar_cajas
from tfg_multiagente_composicion_fotografica.tools.lineas import analizar_lineas
from tfg_multiagente_composicion_fotografica.tools.luz_tono import analizar_luz_tono
from tfg_multiagente_composicion_fotografica.tools.saliencia import analizar_saliencia
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    CajaFraccion,
    SujetoAMedir,
    analizar_sujetos,
)

CRITERIO = 1.0  # E9: el 100 % de las fotos con informes idénticos


def sujetos_anotados(anotada: FotoAnotada) -> list[SujetoAMedir]:
    """Los sujetos de la anotación como los mide `analizar_sujetos` (vacía si no hay)."""
    return [
        SujetoAMedir(
            cajas=[CajaFraccion(x1=c.x1, y1=c.y1, x2=c.x2, y2=c.y2) for c in sujeto.cajas],
            descripcion=sujeto.descripcion,
        )
        for sujeto in anotada.sujetos
    ]


def herramientas(anotada: FotoAnotada) -> dict[str, Callable[[str], BaseModel]]:
    """Cada herramienta del Flow como una función de la ruta; SAM, solo si hay sujetos."""
    lista = {
        "contexto": clasificar_contexto,
        "deteccion": detectar_cajas,
        "luz_tono": analizar_luz_tono,
        "lineas": analizar_lineas,
        "saliencia": analizar_saliencia,
    }
    sujetos = sujetos_anotados(anotada)
    if sujetos:
        lista["sujetos"] = lambda ruta: analizar_sujetos(ruta, sujetos)
    return lista


def distintas(anotada: FotoAnotada, ruta: str) -> list[str]:
    """Las herramientas que dan un informe distinto la segunda vez (vacía si ninguna)."""
    resultado = []
    for nombre, herramienta in herramientas(anotada).items():
        if herramienta(ruta).model_dump() != herramienta(ruta).model_dump():
            resultado.append(nombre)
    return resultado


def comprobar(conjunto: str) -> dict:
    datos = CONJUNTOS[conjunto]
    fotos = {}
    for anotada in leer_anotacion(datos).fotos:
        fotos[anotada.foto] = distintas(anotada, str(datos.fotos / f"{anotada.foto}.jpg"))
        print(f"{anotada.foto}: {', '.join(fotos[anotada.foto]) or 'idénticos'}")
    identicas = sum(not lista for lista in fotos.values())
    return {
        "conjunto": conjunto,
        "fotos": len(fotos),
        "identicas": identicas,
        "valor": identicas / len(fotos),
        "cumple": identicas / len(fotos) >= CRITERIO,
        "distintas": {foto: lista for foto, lista in fotos.items() if lista},
    }


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CONJUNTOS:
        sys.exit(f"Uso: determinismo.py {{{', '.join(CONJUNTOS)}}}")
    resultado = comprobar(sys.argv[1])
    salida = DIR_DATOS / f"determinismo_{sys.argv[1]}.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{resultado['identicas']} de {resultado['fotos']} fotos con informes idénticos. "
          f"Escrito: {salida}")
