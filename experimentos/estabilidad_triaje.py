"""D6: estabilidad del triaje (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/estabilidad_triaje.py

20 fotos de test sorteadas (`random.Random(2026).sample` sobre los nombres ordenados), con 3
triajes más cada una: 4 respuestas con la del lote «test». Cuenta las fotos con las 4 respuestas
idénticas en organización, en cajas elegidas y en perspectiva, por separado.

Cuesta dinero: 60 llamadas al triaje como mínimo (≈ 0,09 USD). Se guarda después de cada foto:
si se corta, al lanzarlo otra vez sigue por la primera que falta, sin repetir (ni pagar) las
que ya están.

La detección se repite con YOLO (es determinista) y se comprueba que da las mismas cajas que la
ejecución del test: los números de caja de las 4 respuestas se refieren a la misma imagen.

Errores, como en ejecutar_lote.py: uno de la API se relanza una vez y, si se repite, se detiene
y la foto queda pendiente; un triaje sin respuesta válida tras los reintentos es un resultado
(se anota y la foto no tiene 4 respuestas).

Escribe data/estabilidad_triaje.json, con las respuestas de cada foto.
"""

import json
import random
import sys
from collections.abc import Callable
from pathlib import Path

from analizar_lote import cifra, leer_ejecucion, proporcion
from anotar import DIR_DATOS, RAIZ, TEST
from ejecutar_lote import describir, es_error_api, leer_lote

from tfg_multiagente_composicion_fotografica.agente_visual import crear_agente_visual
from tfg_multiagente_composicion_fotografica.informe import tarifa_vigente, uso_de_intentos
from tfg_multiagente_composicion_fotografica.tools.deteccion import Deteccion, detectar_cajas
from tfg_multiagente_composicion_fotografica.triaje import ResultadoTriaje, Triaje, decidir_triaje

SEMILLA = 2026
TAMANO_MUESTRA = 20
REPETICIONES = 3  # triajes nuevos por foto; con el del test, 4 respuestas
INTENTOS_API = 2  # el primero y un relanzamiento
LOTE_TEST = "test"
SALIDA = DIR_DATOS / "estabilidad_triaje.json"
ASPECTOS = ("organizacion", "cajas", "perspectiva")


def muestra_test() -> list[str]:
    """Las 20 fotos de D6 y D9, en orden de nombre."""
    nombres = sorted(ruta.stem for ruta in TEST.fotos.glob("f*.jpg"))
    return sorted(random.Random(SEMILLA).sample(nombres, TAMANO_MUESTRA))


# --- Comparar respuestas ---


def respuesta(triaje: Triaje) -> dict:
    """Lo que se compara de un triaje.

    Las cajas, como la lista ordenada de las cajas de cada sujeto: el orden en que el triaje
    escribe los sujetos no cambia lo que se mide. La descripción y el papel no se comparan.
    """
    return {
        "organizacion": triaje.sujetos.organizacion,
        "cajas": sorted(sorted(sujeto.cajas) for sujeto in triaje.sujetos.sujetos),
        "perspectiva": triaje.hay_perspectiva,
    }


def identicas(respuestas: list[dict], aspecto: str) -> bool:
    return all(r[aspecto] == respuestas[0][aspecto] for r in respuestas)


# --- Ejecutar ---


def triaje_con_relanzamiento(
    deteccion: Deteccion, decidir: Callable
) -> ResultadoTriaje | str | None:
    """Un triaje. Devuelve el resultado, el error si no hubo respuesta válida, o None si la API
    falló dos veces. `decidir` es `decidir_triaje`; los tests pasan uno falso."""
    for _ in range(INTENTOS_API):
        try:
            return decidir(deteccion, crear_agente_visual())
        except Exception as error:
            if es_error_api(error):
                print(f"Error de la API, se relanza: {describir(error)}")
                continue
            return describir(error)
    return None


def leer_salida() -> dict:
    if SALIDA.is_file():
        return json.loads(SALIDA.read_text(encoding="utf-8"))
    return {"semilla": SEMILLA, "repeticiones": REPETICIONES, "fotos": {}}


def repetir_foto(
    foto: str, carpeta: Path, decidir: Callable = decidir_triaje
) -> dict | None:
    """Los triajes nuevos de una foto. None si la API falló dos veces seguidas."""
    del_test = leer_ejecucion(foto, carpeta)
    deteccion = detectar_cajas(TEST.fotos / f"{foto}.jpg")
    if deteccion.cajas != del_test.deteccion.cajas:
        raise ValueError(f"{foto}: YOLO no da las mismas cajas que en la ejecución del test")

    nuevos, errores = [], []
    for _ in range(REPETICIONES):
        resultado = triaje_con_relanzamiento(deteccion, decidir)
        if resultado is None:
            return None
        if isinstance(resultado, str):
            errores.append(resultado)
        else:
            nuevos.append(resultado.model_dump(mode="json"))
    return {
        "test": del_test.triaje.model_dump(mode="json"),
        "repeticiones": nuevos,
        "errores": errores,
    }


def ejecutar(decidir: Callable = decidir_triaje) -> dict:
    lote = {r.foto: r for r in leer_lote(LOTE_TEST).fotos}
    salida = leer_salida()
    pendientes = [f for f in muestra_test() if f not in salida["fotos"]]
    for n, foto in enumerate(pendientes, start=1):
        print(f"\n=== {foto} ({n} de {len(pendientes)}) ===")
        if not lote[foto].completa:
            raise ValueError(f"{foto} falló en el test: no tiene triaje con el que comparar")
        dato = repetir_foto(foto, RAIZ / lote[foto].carpeta, decidir)
        if dato is None:
            sys.exit(f"La API falló dos veces en {foto}: detenido. Relánzalo después.")
        salida["fotos"][foto] = dato
        SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8")
    return salida


# --- Resumen ---


def resumir(salida: dict) -> dict:
    """Por aspecto, fotos con las 4 respuestas idénticas, sobre las fotos con las 4 válidas."""
    completas, por_foto = [], {}
    for foto, dato in sorted(salida["fotos"].items()):
        triajes = [dato["test"], *dato["repeticiones"]]
        respuestas = [respuesta(ResultadoTriaje.model_validate(t).triaje) for t in triajes]
        por_foto[foto] = respuestas
        if not dato["errores"]:
            completas.append(respuestas)
    tarifa = tarifa_vigente()
    nuevos = [
        ResultadoTriaje.model_validate(t)
        for dato in salida["fotos"].values()
        for t in dato["repeticiones"]
    ]
    return {
        "fotos": len(salida["fotos"]),
        "fotos_con_4_respuestas": len(completas),
        "sin_respuesta_valida": {
            foto: dato["errores"] for foto, dato in salida["fotos"].items() if dato["errores"]
        },
        "identicas": {
            aspecto: proporcion(sum(identicas(r, aspecto) for r in completas), len(completas))
            for aspecto in ASPECTOS
        },
        "identicas_en_todo": proporcion(
            sum(all(identicas(r, a) for a in ASPECTOS) for r in completas), len(completas)
        ),
        "coste_repeticiones": sum(uso_de_intentos(t.intentos, tarifa).coste for t in nuevos),
        "respuestas": por_foto,
    }


def texto_resumen(resumen: dict) -> str:
    lineas = [
        f"D6: {resumen['fotos']} fotos, {resumen['fotos_con_4_respuestas']} con 4 respuestas "
        f"válidas. Sin respuesta válida: {resumen['sin_respuesta_valida'] or 'ninguna'}",
    ]
    for nombre, dato in [*resumen["identicas"].items(), ("todo", resumen["identicas_en_todo"])]:
        lineas.append(
            f"Idénticas en {nombre:13s} {dato['aciertos']} de {dato['n']} ({cifra(dato['valor'])})"
        )
    lineas.append(f"Coste de las repeticiones: {cifra(resumen['coste_repeticiones'], 4)} USD")
    return "\n".join(lineas)


if __name__ == "__main__":
    salida = ejecutar()
    salida["resumen"] = resumir(salida)
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding="utf-8")
    print(texto_resumen(salida["resumen"]))
    print(f"\nEscrito: {SALIDA}")
