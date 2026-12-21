"""D7: sensibilidad de los pesos W (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/sensibilidad_pesos.py test

Solo código, sin Gemini ni modelos de visión: lee los hechos de cada ejecución completa del lote
y vuelve a ordenar sus dimensiones con otros pesos. El orden de la crítica es el de las
dimensiones **con hechos** (las demás no aparecen en el informe), así que solo esas cuentan.

(a) Cada peso de la fila del contexto de la foto, ±0,05, y la fila renormalizada para que sume
    1: fotos en las que alguna de las 8 variaciones cambia el orden.
(b) Pesos iguales (la fila «otro», como si no hubiera CNN) frente a la fila de la CNN: fotos en
    las que cambia el orden. Las fotos que la CNN ya da como «otro» no pueden cambiar.

Escribe data/sensibilidad_pesos_<lote>.json, con el dato de cada foto.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from analizar_lote import cifra, proporcion
from anotar import DIR_DATOS, RAIZ
from ejecutar_lote import Lote, leer_lote

from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, orden_dimensiones
from tfg_multiagente_composicion_fotografica.informe import REGISTRO
from tfg_multiagente_composicion_fotografica.metricas import DIMENSIONES
from tfg_multiagente_composicion_fotografica.tools.contexto import ETIQUETA_OTRO, pesos_vigentes

VARIACION = 0.05  # fijada en el protocolo (2026-12-11)
DECIMALES_W = 2  # los pesos de W se escriben con 2 decimales


def leer_consolidacion(carpeta: Path) -> Consolidacion:
    registro = json.loads((carpeta / REGISTRO).read_text(encoding="utf-8"))
    return Consolidacion.model_validate(registro["estado"]["consolidacion"])


def orden_critica(pesos: dict[str, float], con_hechos: set[str]) -> list[str]:
    """Las dimensiones con hechos, en el orden en que las pone consolidar con esos pesos."""
    return [d for d in orden_dimensiones(pesos) if d in con_hechos]


def variar(pesos: dict[str, float], dimension: str, signo: int) -> dict[str, float]:
    """La fila con un peso movido ±VARIACION y renormalizada para que sume 1.

    El peso movido se redondea a los decimales de W antes de renormalizar: sin ello,
    0,17 + 0,05 daría 0,22000000000000003 y rompería por una cifra de coma flotante un empate
    con otro 0,22 (los empates se resuelven por el orden de `Dimension`, como en consolidar).
    """
    movidos = dict(pesos)
    movidos[dimension] = round(pesos[dimension] + signo * VARIACION, DECIMALES_W)
    if movidos[dimension] < 0:
        raise ValueError(f"El peso de {dimension} quedaría negativo: {movidos[dimension]}")
    total = sum(movidos.values())
    return {d: peso / total for d, peso in movidos.items()}


def variaciones(pesos: dict[str, float]) -> dict[str, dict[str, float]]:
    """Las 8 filas variadas, con un nombre como «luz_tono +0,05»."""
    return {
        f"{d} {'+' if signo > 0 else '-'}{cifra(VARIACION)}": variar(pesos, d, signo)
        for d in DIMENSIONES
        for signo in (1, -1)
    }


def analizar_foto(foto: str, consolidacion: Consolidacion, w: dict[str, dict]) -> dict:
    """El orden de la crítica de una foto con su fila, con cada variación y con pesos iguales."""
    contexto = consolidacion.contexto
    con_hechos = {hecho.dimension for hecho in consolidacion.hechos}
    original = orden_critica(w[contexto], con_hechos)
    # Guarda: el orden recalculado debe ser el que usó la ejecución
    usado = [d for d in consolidacion.orden_dimensiones if d in con_hechos]
    if original != usado:
        raise ValueError(
            f"{foto}: el orden recalculado {original} no es el de la ejecución {usado}"
        )

    cambian = [
        nombre
        for nombre, pesos in variaciones(w[contexto]).items()
        if orden_critica(pesos, con_hechos) != original
    ]
    iguales = orden_critica(w[ETIQUETA_OTRO], con_hechos)
    return {
        "foto": foto,
        "contexto": contexto,
        "dimensiones_con_hechos": len(con_hechos),
        "orden": original,
        "variaciones_que_cambian": cambian,
        "orden_pesos_iguales": iguales,
        "cambia_con_pesos_iguales": iguales != original,
    }


def resumir(fotos: list[dict]) -> dict:
    n = len(fotos)
    sin_otro = [f for f in fotos if f["contexto"] != ETIQUETA_OTRO]
    por_contexto = {}
    for contexto in sorted({f["contexto"] for f in fotos}):
        del_contexto = [f for f in fotos if f["contexto"] == contexto]
        por_contexto[contexto] = {
            "fotos": len(del_contexto),
            "cambia_alguna_variacion": sum(
                bool(f["variaciones_que_cambian"]) for f in del_contexto
            ),
            "cambia_con_pesos_iguales": sum(f["cambia_con_pesos_iguales"] for f in del_contexto),
        }
    return {
        "fotos": n,
        "dimensiones_con_hechos": dict(
            sorted(Counter(f["dimensiones_con_hechos"] for f in fotos).items())
        ),
        "a_cambia_alguna_variacion": proporcion(
            sum(bool(f["variaciones_que_cambian"]) for f in fotos), n
        ),
        "a_por_variacion": dict(
            Counter(v for f in fotos for v in f["variaciones_que_cambian"]).most_common()
        ),
        "b_cambia_con_pesos_iguales": proporcion(
            sum(f["cambia_con_pesos_iguales"] for f in sin_otro), len(sin_otro)
        ),
        "por_contexto": por_contexto,
    }


def analizar(lote: Lote) -> dict:
    w = pesos_vigentes()
    fotos = [
        analizar_foto(r.foto, leer_consolidacion(RAIZ / r.carpeta), w)
        for r in lote.fotos
        if r.completa
    ]
    return {"lote": lote.nombre, "variacion": VARIACION, "resumen": resumir(fotos), "fotos": fotos}


def texto_resumen(resultado: dict) -> str:
    r = resultado["resumen"]
    a, b = r["a_cambia_alguna_variacion"], r["b_cambia_con_pesos_iguales"]
    lineas = [
        f"D7, lote «{resultado['lote']}»: {r['fotos']} fotos. "
        f"Dimensiones con hechos por foto: {r['dimensiones_con_hechos']}",
        f"(a) Cambia el orden con alguna variación de ±{cifra(VARIACION)}: "
        f"{a['aciertos']} de {a['n']} ({cifra(a['valor'])})",
        f"    Por variación: {r['a_por_variacion']}",
        f"(b) Cambia el orden con pesos iguales (sin «otro»): "
        f"{b['aciertos']} de {b['n']} ({cifra(b['valor'])})",
        "Por contexto (fotos; cambia con alguna variación; cambia con pesos iguales):",
    ]
    for contexto, dato in r["por_contexto"].items():
        lineas.append(
            f"    {contexto:20s} {dato['fotos']:3d} {dato['cambia_alguna_variacion']:3d} "
            f"{dato['cambia_con_pesos_iguales']:3d}"
        )
    return "\n".join(lineas)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: sensibilidad_pesos.py <nombre del lote>")
    resultado = analizar(leer_lote(sys.argv[1]))
    salida = DIR_DATOS / f"sensibilidad_pesos_{resultado['lote']}.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(texto_resumen(resultado))
    print(f"\nEscrito: {salida}")
