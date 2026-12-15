"""Análisis automático de un lote frente a la anotación (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/analizar_lote.py ensayo
    uv run python experimentos/analizar_lote.py test

Calcula E1–E4, las ejecuciones completas de E9 (el determinismo está en determinismo.py) y
los descriptivos D1–D5. Escribe data/analisis_<lote>.json, con el dato de cada foto, e imprime
un resumen con cada criterio. Lo que dicen los textos (E5–E8) se juzga en hoja_juicio.py.

No llama a Gemini; sí a SAM, para las máscaras de E3 y E4.
"""

import csv
import json
import sys
from collections import Counter
from math import sqrt
from pathlib import Path
from typing import NamedTuple

import numpy as np
from anotar import CONJUNTOS, DIR_DATOS, RAIZ, Anotacion, FotoAnotada, leer_anotacion
from ejecutar_lote import Lote, leer_lote
from sklearn.metrics import cohen_kappa_score

from tfg_multiagente_composicion_fotografica.critica import ResultadoCritica
from tfg_multiagente_composicion_fotografica.informe import REGISTRO, UsoLLM
from tfg_multiagente_composicion_fotografica.observaciones import ResultadoObservaciones
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja, Deteccion
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    CajaFraccion,
    a_pixeles,
    mascara_fiable,
    relleno_caja,
    segmentar,
    union_mascaras,
)
from tfg_multiagente_composicion_fotografica.triaje import ResultadoTriaje, Triaje, hay_sujeto

# Criterios de éxito (fijados el 2026-12-11, antes de ver ningún resultado)
KAPPA_PERSPECTIVA_MIN = 0.61  # E1, «sustancial»
KAPPA_SUJETO_MIN = 0.41  # E2, «moderado»
IOU_ACIERTO = 0.5  # E3, como en PASCAL VOC
ACIERTOS_SUJETO_MIN = 0.70  # E3
PRECISION_FIABLE_MIN = 0.85  # E4
COMPLETAS_MIN = 0.95  # E9

# Versiones congeladas antes de abrir el test (2026-12-15; código del sistema en el commit
# e766974): el análisis del lote «test» falla si sus ejecuciones usaron otras.
LOTE_CONGELADO = "test"
VERSIONES_CONGELADAS = {
    "modelo": "gemini/gemini-3.5-flash-lite",
    "escalas": "2026-12-04-recalibracion",
    "prompt_triaje": "2026-12-10",
    "prompt_observaciones": "2026-12-10",
    "prompt_critica": "2026-12-10",
}

Z_95 = 1.96
ORGANIZACIONES = ("ninguno", "unico", "grupo", "varios", "patron")
ORGANIZACIONES_CON_SUJETO = ("unico", "grupo", "varios")
TAREAS_LLM = ("triaje", "observaciones", "critica")


class Ejecucion(NamedTuple):
    """Lo que el análisis necesita del registro de una ejecución completa."""

    foto: str
    deteccion: Deteccion
    triaje: ResultadoTriaje
    observaciones: ResultadoObservaciones
    critica: ResultadoCritica
    uso_llm: dict[str, UsoLLM]
    segundos_total: float
    versiones: dict[str, str]  # modelo, escalas y prompt de cada tarea


def leer_ejecucion(foto: str, carpeta: Path) -> Ejecucion:
    registro = json.loads((carpeta / REGISTRO).read_text(encoding="utf-8"))
    estado = registro["estado"]
    triaje = ResultadoTriaje.model_validate(estado["triaje"])
    observaciones = ResultadoObservaciones.model_validate(estado["observaciones"])
    critica = ResultadoCritica.model_validate(estado["critica"])
    return Ejecucion(
        foto=foto,
        deteccion=Deteccion.model_validate(estado["deteccion"]),
        triaje=triaje,
        observaciones=observaciones,
        critica=critica,
        uso_llm={tarea: UsoLLM.model_validate(uso) for tarea, uso in registro["uso_llm"].items()},
        segundos_total=registro["segundos_total"],
        versiones={
            "modelo": registro["modelo"],
            "escalas": registro["version_escalas"],
            "prompt_triaje": triaje.version_prompt,
            "prompt_observaciones": observaciones.version_prompt,
            "prompt_critica": critica.version_prompt,
        },
    )


def comprobar_versiones(
    ejecuciones: list[Ejecucion], congeladas: dict[str, str] | None = None
) -> dict[str, str]:
    """Las versiones comunes a todas las ejecuciones. Fallo ruidoso si alguna usó otras o,
    con `congeladas`, si las comunes no son esas."""
    distintas = {json.dumps(e.versiones, sort_keys=True) for e in ejecuciones}
    if len(distintas) != 1:
        raise ValueError(f"Las ejecuciones del lote no usan las mismas versiones: {distintas}")
    versiones = ejecuciones[0].versiones
    if congeladas is not None and versiones != congeladas:
        raise ValueError(
            f"Las ejecuciones usan {versiones}, no las versiones congeladas {congeladas}"
        )
    return versiones


# --- Estadística ---


def wilson(aciertos: int, n: int) -> tuple[float, float]:
    """Intervalo de Wilson del 95 % de una proporción."""
    if n == 0:
        raise ValueError("Una proporción sin casos no tiene intervalo")
    p = aciertos / n
    centro = (p + Z_95**2 / (2 * n)) / (1 + Z_95**2 / n)
    margen = Z_95 * sqrt(p * (1 - p) / n + Z_95**2 / (4 * n**2)) / (1 + Z_95**2 / n)
    return centro - margen, centro + margen


def proporcion(aciertos: int, n: int, minimo: float | None = None) -> dict:
    """Una proporción con su intervalo y, si tiene criterio, si lo cumple (con el valor medido)."""
    if n == 0:
        return {"n": 0, "aciertos": 0, "valor": None, "intervalo": None, "cumple": None}
    valor = aciertos / n
    return {
        "n": n,
        "aciertos": aciertos,
        "valor": valor,
        "intervalo": wilson(aciertos, n),
        "cumple": None if minimo is None else valor >= minimo,
    }


def kappa(referencia: list[bool], sistema: list[bool], minimo: float) -> dict:
    """κ de Cohen con el intervalo del 95 % por el error típico aproximado de Cohen (1960).

    ET ≈ √(pₒ(1 − pₒ) / (n(1 − pₑ)²)), con pₒ el acuerdo observado y pₑ el esperado por azar.
    El intervalo se recorta a [−1, 1], el rango de κ: con pocas fotos la aproximación se sale.
    Si las dos listas son constantes e iguales (pₑ = 1), κ no está definido.
    """
    n = len(referencia)
    po = sum(r == s for r, s in zip(referencia, sistema, strict=True)) / n
    p_ref, p_sis = sum(referencia) / n, sum(sistema) / n
    pe = p_ref * p_sis + (1 - p_ref) * (1 - p_sis)
    resultado = {"n": n, "acuerdo": po, "acuerdo_azar": pe}
    if pe == 1:
        return resultado | {"kappa": None, "intervalo": None, "cumple": None}
    valor = float(cohen_kappa_score(referencia, sistema))
    error_tipico = sqrt(po * (1 - po) / (n * (1 - pe) ** 2))
    intervalo = (max(-1.0, valor - Z_95 * error_tipico), min(1.0, valor + Z_95 * error_tipico))
    return resultado | {"kappa": valor, "intervalo": intervalo, "cumple": valor >= minimo}


def iou(a: np.ndarray, b: np.ndarray) -> float:
    union = np.count_nonzero(a | b)
    if union == 0:
        raise ValueError("IoU de dos máscaras vacías")
    return float(np.count_nonzero(a & b) / union)


def percentiles(valores: list[float]) -> dict:
    return {
        "mediana": float(np.percentile(valores, 50)),
        "p90": float(np.percentile(valores, 90)),
        "total": float(sum(valores)),
    }


# --- Sujetos: E3 y E4 ---


def anotado_con_sujeto(anotada: FotoAnotada) -> bool:
    return anotada.organizacion in ORGANIZACIONES_CON_SUJETO


def cajas_del_sistema(triaje: Triaje, deteccion: Deteccion) -> list[Caja]:
    """Las cajas que eligió el triaje, de todos sus sujetos."""
    por_numero = {caja.numero: caja for caja in deteccion.cajas}
    return [por_numero[n] for sujeto in triaje.sujetos.sujetos for n in sujeto.cajas]


def esquinas(caja: Caja) -> tuple[float, float, float, float]:
    return (caja.x1, caja.y1, caja.x2, caja.y2)


class MascaraCaja(NamedTuple):
    mascara: np.ndarray
    score: float  # de SAM
    caja_px: tuple[float, float, float, float]


def mascaras_de(ruta: Path, cajas: list[Caja]) -> tuple[dict, tuple[int, int]]:
    """La máscara de SAM de cada caja (por sus esquinas) y la forma de la imagen de trabajo.

    Cada caja distinta se segmenta una vez: las mismas esquinas dan la misma máscara, porque
    SAM se llama caja a caja.
    """
    trabajo = reescalar(cargar_imagen(ruta))
    alto, ancho = trabajo.shape[:2]
    unicas = list(dict.fromkeys(esquinas(caja) for caja in cajas))
    cajas_px = [
        a_pixeles(CajaFraccion(x1=x1, y1=y1, x2=x2, y2=y2), ancho, alto)
        for x1, y1, x2, y2 in unicas
    ]
    segmentos = segmentar(trabajo, cajas_px)
    mascaras = {
        clave: MascaraCaja(mascara, score, px)
        for clave, (mascara, score), px in zip(unicas, segmentos, cajas_px, strict=True)
    }
    return mascaras, (alto, ancho)


def union_de(cajas: list[Caja], mascaras: dict, forma: tuple[int, int]) -> np.ndarray:
    return union_mascaras([mascaras[esquinas(caja)].mascara for caja in cajas], forma)


def entra_en_e3(anotada: FotoAnotada, triaje: Triaje) -> bool:
    """Anotación y triaje ven sujeto, y la anotación tiene al menos un sujeto con caja."""
    return (
        anotado_con_sujeto(anotada)
        and hay_sujeto(triaje)
        and any(sujeto.cajas for sujeto in anotada.sujetos)
    )


def medir_sujetos(anotada: FotoAnotada, ejecucion: Ejecucion | None, dir_fotos: Path) -> dict:
    """IoU de E3 (si la foto entra) y la fiabilidad de cada sujeto anotado con caja (E4).

    E3 usa las máscaras en bruto, fiables o no: mide la elección, no SAM. E4 usa la máscara de
    la caja anotada, sin pasar por el triaje.
    """
    anotadas = [caja for sujeto in anotada.sujetos for caja in sujeto.cajas]
    sistema = []
    con_e3 = ejecucion is not None and entra_en_e3(anotada, ejecucion.triaje.triaje)
    if con_e3:
        sistema = cajas_del_sistema(ejecucion.triaje.triaje, ejecucion.deteccion)
    if not anotadas:
        return {"iou": None, "sujetos": []}

    mascaras, forma = mascaras_de(dir_fotos / f"{anotada.foto}.jpg", anotadas + sistema)
    resultado = {"iou": None, "sujetos": []}
    if con_e3:
        referencia = union_de(anotadas, mascaras, forma)
        elegida = union_de(sistema, mascaras, forma) if sistema else np.zeros(forma, bool)
        resultado["iou"] = iou(referencia, elegida)

    for n, sujeto in enumerate(anotada.sujetos, start=1):
        if not sujeto.cajas:
            continue
        segmentadas = [mascaras[esquinas(caja)] for caja in sujeto.cajas]
        fiables = [mascara_fiable(m.score, relleno_caja(m.mascara, m.caja_px)) for m in segmentadas]
        resultado["sujetos"].append(
            {
                "sujeto": f"s{n}",
                "n_cajas": len(sujeto.cajas),
                "fiable": all(fiables),
                "mascara_correcta": sujeto.mascara_correcta,
            }
        )
    return resultado


def precision_fiable(sujetos: list[dict]) -> dict:
    """E4: de las máscaras fiables, cuántas están marcadas correctas (sujetos de una caja)."""
    una_caja = [s for s in sujetos if s["n_cajas"] == 1 and s["mascara_correcta"] is not None]
    fiables = [s for s in una_caja if s["fiable"]]
    correctas = sum(s["mascara_correcta"] for s in fiables)
    resultado = proporcion(correctas, len(fiables), PRECISION_FIABLE_MIN)
    resultado["sujetos_una_caja"] = len(una_caja)
    resultado["correctas"] = sum(s["mascara_correcta"] for s in una_caja)
    return resultado


# --- Descriptivos ---


def matriz_organizacion(pares: list[tuple[str, str]]) -> dict:
    """D1: filas = anotación, columnas = sistema, y el acuerdo exacto."""
    cuenta = Counter(pares)
    matriz = {a: {s: cuenta[(a, s)] for s in ORGANIZACIONES} for a in ORGANIZACIONES}
    iguales = sum(a == s for a, s in pares)
    return {"matriz": matriz, "acuerdo_exacto": proporcion(iguales, len(pares))}


def respuesta_sin_caja(triaje: Triaje) -> str:
    """D2: qué hace el sistema en una foto con algún sujeto anotado sin caja.

    «sin_sujeto» si responde ninguno o patrón; «sin_caja» si alguno de sus sujetos va sin
    caja; «otra_caja» si todos sus sujetos llevan caja (mide algo que, según la anotación, no
    tiene caja propia). Es por foto: en «varios» no se emparejan los sujetos uno a uno.
    """
    if not hay_sujeto(triaje):
        return "sin_sujeto"
    if any(not sujeto.cajas for sujeto in triaje.sujetos.sujetos):
        return "sin_caja"
    return "otra_caja"


def sin_caja_por_contexto(anotacion: Anotacion, contextos: dict[str, str]) -> dict:
    """D2: sujetos anotados y sujetos sin caja por contexto (el de la fila del manifiesto)."""
    resultado = {}
    for anotada in anotacion.fotos:
        fila = resultado.setdefault(contextos[anotada.foto], {"sujetos": 0, "sin_caja": 0})
        fila["sujetos"] += len(anotada.sujetos)
        fila["sin_caja"] += sum(not s.cajas for s in anotada.sujetos)
    return dict(sorted(resultado.items()))


def reintentos(ejecuciones: list[Ejecucion]) -> dict:
    """D3: por agente, respuestas válidas al primer intento y reintentos usados."""
    resultado = {}
    for tarea in TAREAS_LLM:
        intentos = [len(getattr(e, tarea).intentos) for e in ejecuciones]
        resultado[tarea] = {
            "primer_intento": proporcion(sum(n == 1 for n in intentos), len(intentos)),
            "reintentos": sum(n - 1 for n in intentos),
            "max_intentos": max(intentos),
        }
    return resultado


def observaciones(ejecuciones: list[Ejecucion]) -> dict:
    """D4: observaciones por foto (0 a 3) y reparto de aspectos."""
    listas = [e.observaciones.observaciones.observaciones for e in ejecuciones]
    por_foto = Counter(len(lista) for lista in listas)
    aspectos = Counter(o.aspecto for lista in listas for o in lista)
    return {
        "por_foto": {n: por_foto[n] for n in range(4)},
        "aspectos": dict(aspectos.most_common()),
    }


def coste_y_tiempo(ejecuciones: list[Ejecucion]) -> dict:
    """D5: coste y segundos de LLM por tarea, y coste y duración de la ejecución entera."""
    resultado = {
        tarea: {
            "coste": percentiles([e.uso_llm[tarea].coste for e in ejecuciones]),
            "segundos_llm": percentiles([e.uso_llm[tarea].segundos for e in ejecuciones]),
        }
        for tarea in TAREAS_LLM
    }
    resultado["total"] = {
        "coste": percentiles([e.uso_llm["total"].coste for e in ejecuciones]),
        "segundos": percentiles([e.segundos_total for e in ejecuciones]),
    }
    resultado["moneda"] = "USD"
    return resultado


# --- Análisis ---


def leer_contextos() -> dict[str, str]:
    """Contexto de la fila con la que se buscó cada foto (data/manifiesto.csv)."""
    with (DIR_DATOS / "manifiesto.csv").open(encoding="utf-8") as f:
        return {Path(fila["nombre"]).stem: fila["contexto"] for fila in csv.DictReader(f)}


def analizar(lote: Lote, anotacion: Anotacion, dir_fotos: Path, contextos: dict) -> dict:
    """Todo el análisis de un lote. Falla si al lote le falta alguna foto de la anotación."""
    resultados = {r.foto: r for r in lote.fotos}
    faltan = [a.foto for a in anotacion.fotos if a.foto not in resultados]
    if faltan:
        raise ValueError(f"Al lote le faltan {len(faltan)} fotos: {', '.join(faltan)}")

    ejecuciones = {
        r.foto: leer_ejecucion(r.foto, RAIZ / r.carpeta) for r in lote.fotos if r.completa
    }
    congeladas = VERSIONES_CONGELADAS if lote.nombre == LOTE_CONGELADO else None
    versiones = comprobar_versiones(list(ejecuciones.values()), congeladas)
    completas = [a for a in anotacion.fotos if a.foto in ejecuciones]

    fotos, sujetos_e4 = [], []
    for anotada in anotacion.fotos:
        ejecucion = ejecuciones.get(anotada.foto)
        medidas = medir_sujetos(anotada, ejecucion, dir_fotos)
        sujetos_e4 += medidas["sujetos"]
        fila = {
            "foto": anotada.foto,
            "completa": ejecucion is not None,
            "organizacion": {"anotacion": anotada.organizacion},
            "perspectiva": {"anotacion": anotada.hay_perspectiva},
            "iou": medidas["iou"],
            "sujetos_anotados": medidas["sujetos"],
        }
        if ejecucion is not None:
            triaje = ejecucion.triaje.triaje
            fila["organizacion"]["sistema"] = triaje.sujetos.organizacion
            fila["perspectiva"]["sistema"] = triaje.hay_perspectiva
            if any(not s.cajas for s in anotada.sujetos) and anotado_con_sujeto(anotada):
                fila["respuesta_sin_caja"] = respuesta_sin_caja(triaje)
        fotos.append(fila)

    con_ejecucion = [f for f in fotos if f["completa"]]
    ious = [f["iou"] for f in con_ejecucion if f["iou"] is not None]
    fallos = [r for r in lote.fotos if not r.completa]
    return {
        "lote": lote.nombre,
        "conjunto": lote.conjunto,
        "versiones": versiones,
        "E1_perspectiva": kappa(
            [f["perspectiva"]["anotacion"] for f in con_ejecucion],
            [f["perspectiva"]["sistema"] for f in con_ejecucion],
            KAPPA_PERSPECTIVA_MIN,
        ),
        "E2_hay_sujeto": kappa(
            [f["organizacion"]["anotacion"] in ORGANIZACIONES_CON_SUJETO for f in con_ejecucion],
            [f["organizacion"]["sistema"] in ORGANIZACIONES_CON_SUJETO for f in con_ejecucion],
            KAPPA_SUJETO_MIN,
        ),
        "E3_sujeto_correcto": proporcion(
            sum(v >= IOU_ACIERTO for v in ious), len(ious), ACIERTOS_SUJETO_MIN
        ),
        "E4_precision_fiable": precision_fiable(sujetos_e4),
        "E4_grupos": [s for s in sujetos_e4 if s["n_cajas"] > 1],
        "E9_completas": proporcion(len(completas), len(lote.fotos), COMPLETAS_MIN)
        | {
            "fallos": [{"foto": r.foto, "error": r.error} for r in fallos],
            "relanzadas_api": [r.foto for r in lote.fotos if r.errores_api],
        },
        "D1_organizacion": matriz_organizacion(
            [(f["organizacion"]["anotacion"], f["organizacion"]["sistema"]) for f in con_ejecucion]
        ),
        "D2_sin_caja": {
            "respuestas": dict(
                Counter(f["respuesta_sin_caja"] for f in con_ejecucion if "respuesta_sin_caja" in f)
            ),
            "por_contexto": sin_caja_por_contexto(anotacion, contextos),
        },
        "D3_reintentos": reintentos(list(ejecuciones.values())),
        "D4_observaciones": observaciones(list(ejecuciones.values())),
        "D5_coste_tiempo": coste_y_tiempo(list(ejecuciones.values())),
        "fotos": fotos,
    }


# --- Resumen en la terminal ---


def cifra(valor: float | None, decimales: int = 2) -> str:
    return "—" if valor is None else f"{valor:.{decimales}f}".replace(".", ",")


def linea_criterio(nombre: str, dato: dict, clave: str, minimo: float) -> str:
    valor, intervalo = dato[clave], dato["intervalo"]
    rango = f"[{cifra(intervalo[0])}; {cifra(intervalo[1])}]" if intervalo else ""
    veredicto = {True: "CUMPLE", False: "NO CUMPLE", None: "sin dato"}[dato["cumple"]]
    return (
        f"{nombre:28s} {cifra(valor):>6s} {rango:16s} n = {dato['n']:<4d} "
        f"(≥ {cifra(minimo)}) {veredicto}"
    )


def resumen(analisis: dict) -> str:
    total = analisis["D5_coste_tiempo"]["total"]
    lineas = [
        f"Lote «{analisis['lote']}» ({analisis['conjunto']}). Versiones: {analisis['versiones']}",
        "",
        linea_criterio("E1 perspectiva (κ)", analisis["E1_perspectiva"], "kappa",
                       KAPPA_PERSPECTIVA_MIN),
        linea_criterio("E2 hay sujeto (κ)", analisis["E2_hay_sujeto"], "kappa", KAPPA_SUJETO_MIN),
        linea_criterio("E3 sujeto correcto", analisis["E3_sujeto_correcto"], "valor",
                       ACIERTOS_SUJETO_MIN),
        linea_criterio("E4 precisión de fiable", analisis["E4_precision_fiable"], "valor",
                       PRECISION_FIABLE_MIN),
        linea_criterio("E9 ejecuciones completas", analisis["E9_completas"], "valor",
                       COMPLETAS_MIN),
        "",
        f"D1 acuerdo exacto en organización: "
        f"{cifra(analisis['D1_organizacion']['acuerdo_exacto']['valor'])}",
        f"D2 sujeto anotado sin caja: {analisis['D2_sin_caja']['respuestas']}",
        "D3 válidas al primer intento: "
        + ", ".join(
            f"{tarea} {cifra(dato['primer_intento']['valor'])}"
            for tarea, dato in analisis["D3_reintentos"].items()
        ),
        f"D4 observaciones por foto: {analisis['D4_observaciones']['por_foto']}",
        f"D5 coste total: {cifra(total['coste']['total'], 4)} USD; "
        f"mediana por foto {cifra(total['segundos']['mediana'], 1)} s",
    ]
    return "\n".join(lineas)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Uso: analizar_lote.py <nombre del lote>")
    lote = leer_lote(sys.argv[1])
    conjunto = CONJUNTOS[lote.conjunto]
    analisis = analizar(lote, leer_anotacion(conjunto), conjunto.fotos, leer_contextos())
    salida = DIR_DATOS / f"analisis_{lote.nombre}.json"
    salida.write_text(json.dumps(analisis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(resumen(analisis))
    print(f"\nAnálisis escrito: {salida}")
