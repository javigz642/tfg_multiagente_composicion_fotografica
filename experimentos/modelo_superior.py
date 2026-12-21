"""D9: comparación con un modelo superior (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/modelo_superior.py ejecutar      # cuesta dinero
    uv run python experimentos/hoja_juicio.py crear superior    # el usuario juzga la hoja
    uv run python experimentos/hoja_juicio.py leer superior
    uv run python experimentos/modelo_superior.py comparar

`ejecutar` lanza el Flow completo con `gemini-3.8-flash` en las 20 fotos de D6, con los mismos
prompts congelados, en el lote «superior» (data/lote_superior.json; se retoma si se corta, como
ejecutar_lote.py). El sistema congelado no se toca: el script cambia el modelo y la tarifa solo
en la memoria de su propio proceso (`usar_modelo`), y cada registro.json guarda el modelo con
el que se hizo.

`comparar` lo compara con flash-lite en las mismas 20 fotos (ejecuciones y juicio del test):
- acuerdo con la anotación en perspectiva y en hay sujeto, y aciertos de sujeto (IoU ≥ 0,5),
  en fotos (de 20; una ejecución que falla no acierta);
- párrafos que pasan C1 y C2, y observaciones sin solape (C3), en proporción de los juzgados.
«Mejor», fijado antes (2026-12-11): mejora en al menos 2 de las 5 y no empeora en ninguna. Una
diferencia cuenta si es de al menos 2 fotos o de 0,10 en la proporción. Además da E8,
reintentos, coste y tiempo, sin entrar en la decisión. Escribe data/comparacion_superior.json.
"""

import json
import sys
from datetime import date
from pathlib import Path

from analizar_lote import IOU_ACIERTO, VERSIONES_CONGELADAS, analizar, cifra, leer_contextos
from anotar import DIR_DATOS, TEST, Anotacion, leer_anotacion
from ejecutar_lote import Lote, ejecutar_lote, leer_lote, resumen
from estabilidad_triaje import muestra_test

from tfg_multiagente_composicion_fotografica import agentes, informe

MODELO_SUPERIOR = "gemini/gemini-3.8-flash"
TARIFA_SUPERIOR = DIR_DATOS / "tarifa_gemini_3_8_flash.json"
TARIFA_VALE_HASTA = date(2026, 12, 31)  # desde el 2027-01-01 cuesta el doble
LOTE_SUPERIOR = "superior"
LOTE_REFERENCIA = "test"  # flash-lite, la ejecución del test

# Cuándo cuenta una diferencia (fijado el 2026-12-11)
DIFERENCIA_FOTOS = 2
DIFERENCIA_PROPORCION = 0.10
MEJORAS_MIN = 2
MEDIDAS_EN_FOTOS = ("acuerdo_perspectiva", "acuerdo_hay_sujeto", "aciertos_sujeto")
MEDIDAS_EN_PROPORCION = ("parrafos_c1_y_c2", "observaciones_sin_solape")


def usar_modelo(modelo: str, ruta_tarifa: Path, hoy: date | None = None) -> None:
    """Cambia el modelo del sistema y su tarifa, solo en este proceso.

    Los agentes leen `agentes.MODELO_LLM` al crearse, y el registro guarda `informe.MODELO_LLM`
    y calcula el coste con `informe.tarifa_vigente()`. `cargar_tarifa` comprueba que la tarifa
    es la del modelo nuevo. Fallo ruidoso si la tarifa ya no vale.
    """
    if (hoy or date.today()) > TARIFA_VALE_HASTA:
        raise ValueError(
            f"La tarifa de {ruta_tarifa.name} vale hasta el {TARIFA_VALE_HASTA}: actualízala"
        )
    agentes.MODELO_LLM = modelo
    informe.MODELO_LLM = modelo
    tarifa = informe.cargar_tarifa(ruta_tarifa)
    informe.tarifa_vigente = lambda: tarifa


def ejecutar() -> Lote:
    usar_modelo(MODELO_SUPERIOR, TARIFA_SUPERIOR)
    return ejecutar_lote("test", LOTE_SUPERIOR, solo=muestra_test())


# --- Comparar ---


def de_la_muestra(lote: Lote, fotos: list[str]) -> Lote:
    """Las ejecuciones del lote de esas fotos. Falla si falta alguna."""
    elegidas = [r for r in lote.fotos if r.foto in fotos]
    if len(elegidas) != len(fotos):
        raise ValueError(f"Al lote «{lote.nombre}» le faltan fotos de la muestra")
    return lote.model_copy(update={"fotos": elegidas})


def medidas_automaticas(analisis: dict) -> dict:
    """Acuerdos y aciertos, en fotos de la muestra. Una ejecución que falló no acierta."""
    fotos = analisis["fotos"]

    def hay_sujeto(organizacion: str) -> bool:
        return organizacion in ("unico", "grupo", "varios")

    def acuerdo_sujeto(f: dict) -> bool:
        return hay_sujeto(f["organizacion"]["sistema"]) == hay_sujeto(
            f["organizacion"]["anotacion"]
        )

    return {
        "fotos": len(fotos),
        "acuerdo_perspectiva": sum(
            f["completa"] and f["perspectiva"]["sistema"] == f["perspectiva"]["anotacion"]
            for f in fotos
        ),
        "acuerdo_hay_sujeto": sum(f["completa"] and acuerdo_sujeto(f) for f in fotos),
        "aciertos_sujeto": sum(f["iou"] is not None and f["iou"] >= IOU_ACIERTO for f in fotos),
    }


def medidas_juicio(juicio: dict, fotos: list[str]) -> dict:
    """Proporción de párrafos que pasan C1 y C2, de observaciones sin solape y de E8."""
    parrafos = [p for p in juicio["parrafos"] if p["foto"] in fotos]
    observaciones = [o for o in juicio["observaciones"] if o["foto"] in fotos]
    return {
        "parrafos": len(parrafos),
        "observaciones": len(observaciones),
        "parrafos_c1_y_c2": sum(
            p["c1_respeta_lectura"] and p["c2_solo_medido"] for p in parrafos
        ) / len(parrafos),
        "observaciones_sin_solape": sum(
            not o["c3_toca_regla_medida"] for o in observaciones
        ) / len(observaciones),
        "observaciones_se_ven": sum(o["e8_se_ve"] for o in observaciones) / len(observaciones),
    }


def decidir(referencia: dict, superior: dict) -> dict:
    """Mejoras y empeoramientos de las 5 medidas y si el modelo superior es «mejor»."""
    diferencias = {}
    for medida in (*MEDIDAS_EN_FOTOS, *MEDIDAS_EN_PROPORCION):
        umbral = DIFERENCIA_FOTOS if medida in MEDIDAS_EN_FOTOS else DIFERENCIA_PROPORCION
        # Redondeada: 0,9 − 0,8 da 0,0999… en coma flotante y no llegaría al umbral de 0,10
        diferencia = round(superior[medida] - referencia[medida], 9)
        sentido = "igual"
        if diferencia >= umbral:
            sentido = "mejora"
        elif diferencia <= -umbral:
            sentido = "empeora"
        diferencias[medida] = {"diferencia": diferencia, "sentido": sentido}
    mejoras = sum(d["sentido"] == "mejora" for d in diferencias.values())
    empeora = sum(d["sentido"] == "empeora" for d in diferencias.values())
    return {
        "diferencias": diferencias,
        "mejoras": mejoras,
        "empeoramientos": empeora,
        "mejor": mejoras >= MEJORAS_MIN and empeora == 0,
    }


def leer_juicio(lote: str) -> dict:
    ruta = DIR_DATOS / f"juicio_{lote}.json"
    if not ruta.is_file():
        sys.exit(f"No existe {ruta}: crea, juzga y lee antes la hoja (hoja_juicio.py).")
    return json.loads(ruta.read_text(encoding="utf-8"))


def comparar() -> dict:
    fotos = muestra_test()
    completa = leer_anotacion(TEST)
    anotacion = Anotacion(
        **completa.model_dump(exclude={"fotos"}),
        fotos=[a for a in completa.fotos if a.foto in fotos],
    )
    contextos = leer_contextos()
    lotes = {
        "flash_lite": de_la_muestra(leer_lote(LOTE_REFERENCIA), fotos),
        "superior": de_la_muestra(leer_lote(LOTE_SUPERIOR), fotos),
    }
    resultado = {"fotos": fotos, "modelos": {}}
    for nombre, lote in lotes.items():
        analisis = analizar(lote, anotacion, TEST.fotos, contextos)
        resultado["modelos"][nombre] = {
            "versiones": analisis["versiones"],
            "completas": analisis["E9_completas"]["aciertos"],
            **medidas_automaticas(analisis),
            **medidas_juicio(leer_juicio(lote.nombre), fotos),
            "reintentos": analisis["D3_reintentos"],
            "coste_tiempo": analisis["D5_coste_tiempo"],
        }
    esperadas = VERSIONES_CONGELADAS | {"modelo": MODELO_SUPERIOR}
    if resultado["modelos"]["superior"]["versiones"] != esperadas:
        raise ValueError("El lote superior no usa los prompts y escalas congelados")
    modelos = resultado["modelos"]
    resultado["decision"] = decidir(modelos["flash_lite"], modelos["superior"])
    return resultado


def texto_comparacion(resultado: dict) -> str:
    lite, sup = resultado["modelos"]["flash_lite"], resultado["modelos"]["superior"]
    lineas = [f"D9 en {len(resultado['fotos'])} fotos: flash-lite frente a {MODELO_SUPERIOR}", ""]
    for medida, dato in resultado["decision"]["diferencias"].items():
        decimales = 0 if medida in MEDIDAS_EN_FOTOS else 2
        lineas.append(
            f"{medida:26s} {cifra(lite[medida], decimales):>6s} {cifra(sup[medida], decimales):>6s}"
            f"  {dato['sentido']}"
        )
    lineas.append(
        f"{'observaciones_se_ven (E8)':26s} {cifra(lite['observaciones_se_ven']):>6s} "
        f"{cifra(sup['observaciones_se_ven']):>6s}"
    )
    for nombre, dato in (("flash-lite", lite), ("superior", sup)):
        total = dato["coste_tiempo"]["total"]
        lineas.append(
            f"{nombre}: {dato['completas']} completas; coste {cifra(total['coste']['total'], 4)} "
            f"USD; mediana {cifra(total['segundos']['mediana'], 1)} s por foto"
        )
    decision = resultado["decision"]
    lineas.append(
        f"\nMejoras: {decision['mejoras']}; empeoramientos: {decision['empeoramientos']}. "
        f"¿Mejor? {'sí' if decision['mejor'] else 'no'}"
    )
    return "\n".join(lineas)


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) == 2 else ""
    if orden == "ejecutar":
        print(resumen(ejecutar()))
    elif orden == "comparar":
        resultado = comparar()
        salida = DIR_DATOS / "comparacion_superior.json"
        salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
        print(texto_comparacion(resultado))
        print(f"\nEscrito: {salida}")
    else:
        sys.exit("Uso: modelo_superior.py ejecutar | comparar")
