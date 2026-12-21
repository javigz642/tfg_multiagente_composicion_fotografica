"""D8: contexto de la CNN frente al de la fila (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/contexto_fila.py test

Compara la etiqueta de la CNN con el contexto de la fila de la matriz con la que se buscó cada
foto (`contexto` de data/manifiesto.csv). Pasa la CNN por todas las fotos del conjunto (es
determinista: da lo mismo que en las ejecuciones), también por las que fallaron en el lote. Sin
Gemini.

Además del acuerdo, da la clase más probable de la red sin el umbral de «otro»: separa lo que
pierde la red por equivocarse de clase de lo que pierde por no estar lo bastante segura.

Escribe data/contexto_fila_<conjunto>.json, con el dato de cada foto.
"""

import json
import sys
from collections import Counter

from analizar_lote import cifra, leer_contextos, proporcion
from anotar import CONJUNTOS, DIR_DATOS

from tfg_multiagente_composicion_fotografica.tools.contexto import (
    ETIQUETA_OTRO,
    cargar_clases,
    clasificar_contexto,
)

# Contexto de la fila (manifiesto) → clase de la red
CLASE_DE_FILA = {
    "animal": "animal",
    "arquitectura": "arquitectura",
    "paisaje": "paisaje",
    "producto": "producto-still_life",
    "retrato": "retrato-humano",
}


def comprobar_clases(clases: tuple[str, ...]) -> None:
    """Fallo ruidoso si la correspondencia no cubre exactamente las clases de la red."""
    if set(CLASE_DE_FILA.values()) != set(clases):
        raise ValueError(f"CLASE_DE_FILA no corresponde a las clases de la red: {clases}")


def mas_probable(probabilidades: dict[str, float]) -> str:
    return max(probabilidades, key=probabilidades.get)


def resumir(fotos: list[dict], clases: tuple[str, ...]) -> dict:
    """Matriz (filas = contexto de la fila, columnas = CNN), acuerdo y proporción de «otro»."""
    columnas = (*clases, ETIQUETA_OTRO)
    cuenta = Counter((f["fila"], f["cnn"]) for f in fotos)
    matriz = {fila: {c: cuenta[(fila, c)] for c in columnas} for fila in clases}
    n = len(fotos)
    decididas = [f for f in fotos if f["cnn"] != ETIQUETA_OTRO]
    return {
        "fotos": n,
        "matriz": matriz,
        "acuerdo": proporcion(sum(f["cnn"] == f["fila"] for f in fotos), n),
        "otro": proporcion(n - len(decididas), n),
        "acuerdo_sin_otro": proporcion(
            sum(f["cnn"] == f["fila"] for f in decididas), len(decididas)
        ),
        "acuerdo_mas_probable": proporcion(sum(f["mas_probable"] == f["fila"] for f in fotos), n),
    }


def analizar(conjunto: str) -> dict:
    clases = cargar_clases()
    comprobar_clases(clases)
    contextos = leer_contextos()
    fotos = []
    for ruta in sorted(CONJUNTOS[conjunto].fotos.glob("f*.jpg")):
        contexto = clasificar_contexto(ruta)
        fotos.append(
            {
                "foto": ruta.stem,
                "fila": CLASE_DE_FILA[contextos[ruta.stem]],
                "cnn": contexto.etiqueta,
                "confianza": contexto.confianza,
                "mas_probable": mas_probable(contexto.probabilidades),
            }
        )
    return {
        "conjunto": conjunto,
        "umbral": contexto.umbral,
        "resumen": resumir(fotos, clases),
        "fotos": fotos,
    }


def texto_resumen(resultado: dict) -> str:
    r = resultado["resumen"]

    def frase(nombre: str, dato: dict) -> str:
        return f"{nombre}: {dato['aciertos']} de {dato['n']} ({cifra(dato['valor'])})"

    columnas = list(next(iter(r["matriz"].values())))
    lineas = [
        f"D8, conjunto «{resultado['conjunto']}» (umbral {cifra(resultado['umbral'])})",
        frase("Acuerdo CNN = fila", r["acuerdo"]),
        frase("«Otro»", r["otro"]),
        frase("Acuerdo sin las «otro»", r["acuerdo_sin_otro"]),
        frase("Acuerdo de la clase más probable (sin umbral)", r["acuerdo_mas_probable"]),
        "",
        "Fila \\ CNN".ljust(22) + " ".join(c[:8].rjust(8) for c in columnas),
    ]
    for fila, valores in r["matriz"].items():
        lineas.append(fila.ljust(22) + " ".join(str(valores[c]).rjust(8) for c in columnas))
    return "\n".join(lineas)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CONJUNTOS:
        sys.exit(f"Uso: contexto_fila.py {{{', '.join(CONJUNTOS)}}}")
    resultado = analizar(sys.argv[1])
    salida = DIR_DATOS / f"contexto_fila_{resultado['conjunto']}.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(texto_resumen(resultado))
    print(f"\nEscrito: {salida}")
