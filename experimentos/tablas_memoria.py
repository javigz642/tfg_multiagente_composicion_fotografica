"""Tablas de resultados de la fase 3 para la memoria (tarea 7, memory-bank/evaluacion.md).

    uv run python experimentos/tablas_memoria.py

Solo lee los resultados ya guardados en data/: no recalcula nada, no pasa ninguna foto por
las herramientas y no llama a Gemini. Así cada cifra de la memoria sale del mismo dato que el
análisis, sin copiarla a mano. El desglose del juicio por aspecto y por dimensión sale de la
hoja juzgada (data/juicio_test.xlsx), que es la que guarda el aspecto y la dimensión de cada
fila.

Escribe data/tablas_memoria/:
- un CSV por tabla, separado por «;» y con coma decimal, para abrirlo en Excel;
- tablas.md, con todas las tablas, para revisarlas y copiarlas a Word.

Se puede volver a ejecutar cuando se quiera: sobrescribe las tablas, que no se editan a mano.
"""

import csv
import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import NamedTuple

from analizar_lote import (
    ACIERTOS_SUJETO_MIN,
    COMPLETAS_MIN,
    KAPPA_PERSPECTIVA_MIN,
    KAPPA_SUJETO_MIN,
    PRECISION_FIABLE_MIN,
)
from anotar import DIR_DATOS
from contexto_fila import CLASE_DE_FILA
from hoja_juicio import (
    OBSERVACIONES,
    PARRAFOS,
    RESPETA_LECTURA_MIN,
    SE_VE_MIN,
    SOLO_MEDIDO_MIN,
    TOCA_REGLA_MAX,
    leer_pestana,
    respuestas,
)
from modelo_superior import (
    DIFERENCIA_FOTOS,
    DIFERENCIA_PROPORCION,
    MEDIDAS_EN_FOTOS,
    MEDIDAS_EN_PROPORCION,
    MODELO_SUPERIOR,
)
from openpyxl import load_workbook

from tfg_multiagente_composicion_fotografica.informe import NOMBRES_ASPECTOS, NOMBRES_CONTEXTOS
from tfg_multiagente_composicion_fotografica.metricas import NOMBRES_DIMENSIONES

DIR_TABLAS = DIR_DATOS / "tablas_memoria"
MARKDOWN = "tablas.md"

# Nombres cortos para las tablas (los de informe.py son frases para el informe)
ORGANIZACIONES = {
    "ninguno": "Ninguno",
    "unico": "Único",
    "grupo": "Grupo",
    "varios": "Varios",
    "patron": "Patrón",
}
AGENTES = {
    "triaje": "Triaje (agente visual)",
    "observaciones": "Observaciones (agente visual)",
    "critica": "Crítica medida (agente técnico)",
}
TAREAS_COSTE = {
    "triaje": "Triaje",
    "observaciones": "Observaciones",
    "critica": "Crítica medida",
    "total": "Foto completa",
}
RESPUESTAS_SIN_CAJA = {
    "sin_caja": "También sin caja",
    "otra_caja": "Otra caja (mide otro objeto)",
    "sin_sujeto": "Sin sujeto",
}
ESTABILIDAD = {
    "organizacion": "Organización",
    "cajas": "Cajas elegidas",
    "perspectiva": "Perspectiva",
}
MEDIDAS_D9 = {
    "acuerdo_perspectiva": "Acuerdo en perspectiva",
    "acuerdo_hay_sujeto": "Acuerdo en hay sujeto",
    "aciertos_sujeto": "Aciertos de sujeto (IoU ≥ 0,5)",
    "parrafos_c1_y_c2": "Párrafos que pasan C1 y C2",
    "observaciones_sin_solape": "Observaciones sin solape (C3)",
}
SENTIDOS = {"igual": "No", "mejora": "Mejora", "empeora": "Empeora"}


class Tabla(NamedTuple):
    """Una tabla de la memoria: se escribe como CSV y como sección de tablas.md."""

    nombre: str  # nombre del CSV, sin extensión
    titulo: str
    cabecera: list[str]
    filas: list[list[str]]
    fuente: str  # ficheros de data/ de los que sale
    nota: str = ""


# --- Formato de las cifras ---


def cifra(valor: float, decimales: int = 2) -> str:
    """Con coma decimal y redondeando la mitad hacia arriba, como se hace a mano: 7,55 → 7,6.

    Se redondea el valor tal como se escribe (`str`), no el de coma flotante: 7,55 se guarda
    como 7,5499…, y el formato de Python lo dejaría en 7,5.
    """
    paso = Decimal(1).scaleb(-decimales)
    redondeado = Decimal(str(valor)).quantize(paso, rounding=ROUND_HALF_UP)
    return f"{redondeado:.{decimales}f}".replace(".", ",").replace("-", "−")


def intervalo(dato: dict) -> str:
    """El intervalo del 95 % como «[0,85; 0,98]»; «—» si no tiene."""
    if not dato.get("intervalo"):
        return "—"
    bajo, alto = dato["intervalo"]
    return f"[{cifra(bajo)}; {cifra(alto)}]"


def proporcion_texto(dato: dict) -> str:
    """Una proporción como «0,95 (53 de 56)»."""
    return f"{cifra(dato['valor'])} ({dato['aciertos']} de {dato['n']})"


def kappa_texto(dato: dict) -> str:
    return f"κ = {cifra(dato['kappa'])} (n = {dato['n']})"


def si_no(valor: bool | None) -> str:
    return {True: "Sí", False: "No", None: "—"}[valor]


def cuenta(aciertos: int, n: int) -> str:
    """«22 de 40 (0,55)»; con n = 0, «—»."""
    if n == 0:
        return "—"
    return f"{aciertos} de {n} ({cifra(aciertos / n)})"


def usd(valor: float, decimales: int = 4) -> str:
    return cifra(valor, decimales)


def con_mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def nombre_contexto(clase: str) -> str:
    """Nombre de una clase de la CNN (o «otro») para una tabla: «Producto o bodegón»."""
    return con_mayuscula(NOMBRES_CONTEXTOS[clase])


# --- Tablas ---


def tabla_criterios(test: dict, ensayo: dict, juicio: dict, determinismo: dict,
                    determinismo_ensayo: dict) -> Tabla:
    """E1–E9 en el test, con el ensayo en calibración al lado."""
    filas = [
        ["E1", "¿Hay perspectiva? (κ frente a la anotación)",
         kappa_texto(test["E1_perspectiva"]), intervalo(test["E1_perspectiva"]),
         f"κ ≥ {cifra(KAPPA_PERSPECTIVA_MIN)}", si_no(test["E1_perspectiva"]["cumple"]),
         kappa_texto(ensayo["E1_perspectiva"])],
        ["E2", "¿Hay protagonista? (κ frente a la anotación)",
         kappa_texto(test["E2_hay_sujeto"]), intervalo(test["E2_hay_sujeto"]),
         f"κ ≥ {cifra(KAPPA_SUJETO_MIN)}", si_no(test["E2_hay_sujeto"]["cumple"]),
         kappa_texto(ensayo["E2_hay_sujeto"])],
    ]
    proporciones = [
        ("E3", "Sujeto correcto (IoU ≥ 0,5)", "E3_sujeto_correcto", ACIERTOS_SUJETO_MIN),
        ("E4", "Precisión de «máscara fiable»", "E4_precision_fiable", PRECISION_FIABLE_MIN),
    ]
    for codigo, medida, clave, minimo in proporciones:
        dato = test[clave]
        filas.append([codigo, medida, proporcion_texto(dato), intervalo(dato),
                      f"≥ {cifra(minimo)}", si_no(dato["cumple"]),
                      proporcion_texto(ensayo[clave])])
    textos = [
        ("E5", "La crítica respeta la lectura (C1, párrafos)", "E5_respeta_lectura",
         f"≥ {cifra(RESPETA_LECTURA_MIN)}"),
        ("E6", "La crítica se limita a lo medido (C2, párrafos)", "E6_solo_medido",
         f"≥ {cifra(SOLO_MEDIDO_MIN)}"),
        ("E7", "Observaciones que tocan una regla medida (C3)", "E7_toca_regla_medida",
         f"≤ {cifra(TOCA_REGLA_MAX)}"),
        ("E8", "Observaciones que se ven en la foto", "E8_se_ve", f"≥ {cifra(SE_VE_MIN)}"),
    ]
    for codigo, medida, clave, criterio in textos:
        dato = juicio[clave]
        filas.append([codigo, medida, proporcion_texto(dato), intervalo(dato), criterio,
                      si_no(dato["cumple"]), "—"])
    completas = test["E9_completas"]
    filas.append(["E9", "Ejecuciones completas", proporcion_texto(completas),
                  intervalo(completas), f"≥ {cifra(COMPLETAS_MIN)}", si_no(completas["cumple"]),
                  proporcion_texto(ensayo["E9_completas"])])
    filas.append(["E9", "Fotos con informes de herramientas idénticos (dos pasadas)",
                  f"{cifra(determinismo['valor'])} ({determinismo['identicas']} de "
                  f"{determinismo['fotos']})", "—", "100 %", si_no(determinismo["cumple"]),
                  f"{cifra(determinismo_ensayo['valor'])} ({determinismo_ensayo['identicas']} "
                  f"de {determinismo_ensayo['fotos']})"])
    return Tabla(
        nombre="01_criterios",
        titulo="Criterios de éxito E1–E9 en el conjunto de test",
        cabecera=["Exp.", "Medida", "Test", "IC 95 %", "Criterio", "¿Cumple?",
                  "Ensayo (calibración)"],
        filas=filas,
        fuente="analisis_test.json, analisis_ensayo.json, juicio_test.json, "
               "determinismo_test.json, determinismo_calibracion.json",
        nota="Intervalos: Wilson para las proporciones y el error típico de Cohen para κ. El "
             "criterio se aplica al valor medido. E5–E8 no tienen ensayo: en calibración solo "
             "se juzgaron 5 fotos, para probar la hoja. E1–E4 y E5–E8 se calculan sobre las "
             "ejecuciones completas.",
    )


def tabla_organizacion(test: dict) -> Tabla:
    """D1: matriz de confusión de la organización (filas, anotación; columnas, sistema)."""
    matriz = test["D1_organizacion"]["matriz"]
    filas = []
    for anotada, nombre in ORGANIZACIONES.items():
        fila = [matriz[anotada][sistema] for sistema in ORGANIZACIONES]
        filas.append([nombre, *map(str, fila), str(sum(fila))])
    totales = [sum(matriz[a][s] for a in ORGANIZACIONES) for s in ORGANIZACIONES]
    filas.append(["Total", *map(str, totales), str(sum(totales))])
    acuerdo = test["D1_organizacion"]["acuerdo_exacto"]
    return Tabla(
        nombre="02_organizacion",
        titulo="D1. Organización de la escena: anotación (filas) frente al sistema (columnas)",
        cabecera=["Anotación \\ Sistema", *ORGANIZACIONES.values(), "Total"],
        filas=filas,
        fuente="analisis_test.json",
        nota=f"Acuerdo exacto: {proporcion_texto(acuerdo)}, IC 95 % {intervalo(acuerdo)}.",
    )


def tabla_sin_caja(test: dict, ensayo: dict) -> Tabla:
    """D2: qué responde el sistema en las fotos con algún sujeto anotado sin caja."""
    en_test = test["D2_sin_caja"]["respuestas"]
    en_ensayo = ensayo["D2_sin_caja"]["respuestas"]
    filas = [
        [nombre, str(en_test.get(clave, 0)), str(en_ensayo.get(clave, 0))]
        for clave, nombre in RESPUESTAS_SIN_CAJA.items()
    ]
    filas.append(["Total", str(sum(en_test.values())), str(sum(en_ensayo.values()))])
    return Tabla(
        nombre="03_sin_caja",
        titulo="D2. Respuesta del sistema en las fotos con algún sujeto anotado sin caja",
        cabecera=["Respuesta del sistema", "Test (fotos)", "Ensayo en calibración (fotos)"],
        filas=filas,
        fuente="analisis_test.json, analisis_ensayo.json",
        nota="Se clasifica por foto: «otra caja» si el sistema elige una caja para un sujeto "
             "que la anotación deja sin caja (mide otro objeto).",
    )


def tabla_sin_caja_contexto(test: dict) -> Tabla:
    """D2: frecuencia de los sujetos anotados sin caja, por contexto de la fila."""
    por_contexto = test["D2_sin_caja"]["por_contexto"]
    filas = [
        [nombre_contexto(CLASE_DE_FILA[fila]), str(dato["sujetos"]),
         cuenta(dato["sin_caja"], dato["sujetos"])]
        for fila, dato in por_contexto.items()
    ]
    sujetos = sum(d["sujetos"] for d in por_contexto.values())
    sin_caja = sum(d["sin_caja"] for d in por_contexto.values())
    filas.append(["Total", str(sujetos), cuenta(sin_caja, sujetos)])
    return Tabla(
        nombre="04_sin_caja_contexto",
        titulo="D2. Sujetos anotados sin caja por contexto (límite declarado)",
        cabecera=["Contexto de la fila", "Sujetos anotados", "Sin caja"],
        filas=filas,
        fuente="analisis_test.json",
        nota="El contexto es el de la fila con la que se buscó la foto, no el de la CNN.",
    )


def tabla_reintentos(test: dict) -> Tabla:
    """D3: respuestas válidas al primer intento y reintentos, por agente."""
    filas = []
    for clave, nombre in AGENTES.items():
        dato = test["D3_reintentos"][clave]
        primero = dato["primer_intento"]
        filas.append([nombre, proporcion_texto(primero), intervalo(primero),
                      str(dato["reintentos"]), str(dato["max_intentos"])])
    return Tabla(
        nombre="05_reintentos",
        titulo="D3. Verificadores: respuestas válidas al primer intento y reintentos",
        cabecera=["Llamada", "Válida al primer intento", "IC 95 %", "Reintentos",
                  "Máx. intentos en una foto"],
        filas=filas,
        fuente="analisis_test.json",
        nota="Sobre las ejecuciones completas. Cada llamada admite hasta 2 reintentos; la "
             "ejecución que falla (f087) no entra.",
    )


def leer_juicio_hoja(ruta: Path) -> tuple[list[dict], list[dict]]:
    """Párrafos y observaciones de la hoja juzgada, con su dimensión o aspecto."""
    libro = load_workbook(ruta, data_only=True)
    resultado = []
    for pestana, columna in ((PARRAFOS, "dimension"), (OBSERVACIONES, "aspecto")):
        filas = leer_pestana(libro[pestana])
        leidas, errores = respuestas(filas, pestana)
        if errores:
            raise ValueError(f"La hoja {ruta.name} tiene respuestas por completar: {errores}")
        for fila, leida in zip(filas, leidas, strict=True):
            leida[columna] = fila[columna]
        resultado.append(leidas)
    return resultado[0], resultado[1]


def comprobar_juicio(parrafos: list[dict], observaciones: list[dict], juicio: dict) -> None:
    """Fallo ruidoso si la hoja no da los mismos recuentos que juicio_test.json."""
    esperado = {
        "E5_respeta_lectura": sum(p["c1_respeta_lectura"] for p in parrafos),
        "E6_solo_medido": sum(p["c2_solo_medido"] for p in parrafos),
        "E7_toca_regla_medida": sum(o["c3_toca_regla_medida"] for o in observaciones),
        "E8_se_ve": sum(o["e8_se_ve"] for o in observaciones),
    }
    for clave, aciertos in esperado.items():
        if juicio[clave]["aciertos"] != aciertos:
            raise ValueError(f"La hoja y el JSON del juicio no coinciden en {clave}")


def tabla_parrafos(parrafos: list[dict], juicio: dict) -> Tabla:
    """E5 y E6 por dimensión de la crítica."""
    filas = []
    for nombre in NOMBRES_DIMENSIONES.values():
        suyos = [p for p in parrafos if p["dimension"] == nombre]
        if not suyos:
            continue
        filas.append([nombre, str(len(suyos)),
                      cuenta(sum(p["c1_respeta_lectura"] for p in suyos), len(suyos)),
                      cuenta(sum(p["c2_solo_medido"] for p in suyos), len(suyos))])
    if sum(int(f[1]) for f in filas) != len(parrafos):
        raise ValueError("Hay párrafos con una dimensión desconocida")
    e5, e6 = juicio["E5_respeta_lectura"], juicio["E6_solo_medido"]
    filas.append(["Total", str(len(parrafos)), cuenta(e5["aciertos"], e5["n"]),
                  cuenta(e6["aciertos"], e6["n"])])
    return Tabla(
        nombre="06_parrafos_dimension",
        titulo="E5 y E6. Juicio de los párrafos de la crítica, por dimensión",
        cabecera=["Dimensión", "Párrafos", "Respeta la lectura (C1)",
                  "Se limita a lo medido (C2)"],
        filas=filas,
        fuente="juicio_test.xlsx, juicio_test.json",
        nota="Juzgado por el usuario con la guía fijada antes de ver los textos.",
    )


def tabla_aspectos(observaciones: list[dict], test: dict, juicio: dict) -> Tabla:
    """D4, E7 y E8 por aspecto de las observaciones, de más a menos frecuente."""
    aparece = test["D4_observaciones"]["aspectos"]
    filas = []
    for clave in sorted(aparece, key=lambda a: (-aparece[a], list(NOMBRES_ASPECTOS).index(a))):
        nombre = NOMBRES_ASPECTOS[clave]
        suyas = [o for o in observaciones if o["aspecto"] == nombre]
        if len(suyas) != aparece[clave]:
            raise ValueError(f"La hoja y el análisis no dan las mismas observaciones de {nombre}")
        filas.append([nombre, str(len(suyas)),
                      cuenta(sum(o["c3_toca_regla_medida"] for o in suyas), len(suyas)),
                      cuenta(sum(o["e8_se_ve"] for o in suyas), len(suyas))])
    e7, e8 = juicio["E7_toca_regla_medida"], juicio["E8_se_ve"]
    filas.append(["Total", str(len(observaciones)), cuenta(e7["aciertos"], e7["n"]),
                  cuenta(e8["aciertos"], e8["n"])])
    return Tabla(
        nombre="07_observaciones_aspecto",
        titulo="D4, E7 y E8. Observaciones visuales no medidas, por aspecto",
        cabecera=["Aspecto", "Observaciones", "Tocan una regla medida (C3)",
                  "Se ven en la foto (E8)"],
        filas=filas,
        fuente="analisis_test.json, juicio_test.xlsx, juicio_test.json",
        nota=f"En C3 lo deseable es una proporción baja (criterio de E7: ≤ "
             f"{cifra(TOCA_REGLA_MAX)} en el total).",
    )


def tabla_observaciones_por_foto(test: dict) -> Tabla:
    """D4: número de observaciones por foto."""
    por_foto = test["D4_observaciones"]["por_foto"]
    filas = [[numero, str(fotos)] for numero, fotos in por_foto.items()]
    filas.append(["Total", str(sum(por_foto.values()))])
    return Tabla(
        nombre="08_observaciones_por_foto",
        titulo="D4. Observaciones por foto",
        cabecera=["Observaciones", "Fotos"],
        filas=filas,
        fuente="analisis_test.json",
        nota="El agente puede dar de 0 a 3.",
    )


def filas_coste(coste_tiempo: dict) -> list[list[str]]:
    filas = []
    for clave, nombre in TAREAS_COSTE.items():
        dato = coste_tiempo[clave]
        segundos = dato["segundos"] if clave == "total" else dato["segundos_llm"]
        filas.append([nombre, usd(dato["coste"]["mediana"]), usd(dato["coste"]["p90"]),
                      usd(dato["coste"]["total"]), cifra(segundos["mediana"], 1),
                      cifra(segundos["p90"], 1), cifra(segundos["total"], 1)])
    return filas


def tabla_coste(test: dict) -> Tabla:
    """D5: coste y tiempo por foto, por tarea y en conjunto."""
    return Tabla(
        nombre="09_coste_tiempo",
        titulo="D5. Coste (USD) y tiempo (s) por foto en el test",
        cabecera=["Tarea", "Coste: mediana", "Coste: P90", "Coste: total",
                  "Tiempo: mediana", "Tiempo: P90", "Tiempo: total"],
        filas=filas_coste(test["D5_coste_tiempo"]),
        fuente="analisis_test.json",
        nota="El tiempo de cada tarea es el de su llamada al LLM, con los reintentos. El de la "
             "foto completa incluye las herramientas, y el triaje y las observaciones van en "
             "paralelo, así que no es la suma de las tareas. Tarifa de "
             "parametros/tarifa_llm.json.",
    )


def tabla_estabilidad(estabilidad: dict) -> Tabla:
    """D6: fotos con las 4 respuestas del triaje idénticas."""
    resumen = estabilidad["resumen"]
    filas = [
        [nombre, proporcion_texto(resumen["identicas"][clave]),
         intervalo(resumen["identicas"][clave])]
        for clave, nombre in ESTABILIDAD.items()
    ]
    todo = resumen["identicas_en_todo"]
    filas.append(["Las tres a la vez", proporcion_texto(todo), intervalo(todo)])
    return Tabla(
        nombre="10_estabilidad_triaje",
        titulo="D6. Estabilidad del triaje: fotos con las 4 respuestas idénticas",
        cabecera=["Aspecto", "Fotos", "IC 95 %"],
        filas=filas,
        fuente="estabilidad_triaje.json",
        nota=f"{resumen['fotos']} fotos de test sorteadas (semilla {estabilidad['semilla']}), "
             f"con {estabilidad['repeticiones']} triajes más cada una además del del test. "
             f"Coste de las repeticiones: {usd(resumen['coste_repeticiones'], 3)} USD.",
    )


def tabla_sensibilidad_contexto(sensibilidad: dict) -> Tabla:
    """D7: fotos en las que cambia el orden de la crítica, por contexto de la CNN."""
    resumen = sensibilidad["resumen"]
    filas = []
    for clase in NOMBRES_CONTEXTOS:
        dato = resumen["por_contexto"].get(clase)
        if dato is None:
            continue
        iguales = "—" if clase == "otro" else cuenta(dato["cambia_con_pesos_iguales"],
                                                      dato["fotos"])
        filas.append([nombre_contexto(clase), str(dato["fotos"]),
                      cuenta(dato["cambia_alguna_variacion"], dato["fotos"]), iguales])
    a, b = resumen["a_cambia_alguna_variacion"], resumen["b_cambia_con_pesos_iguales"]
    filas.append(["Total", str(resumen["fotos"]), cuenta(a["aciertos"], a["n"]),
                  cuenta(b["aciertos"], b["n"])])
    variacion = cifra(sensibilidad["variacion"])
    return Tabla(
        nombre="11_sensibilidad_contexto",
        titulo="D7. Sensibilidad de los pesos W: fotos en las que cambia el orden de la crítica",
        cabecera=["Contexto (CNN)", "Fotos", f"Con algún peso ±{variacion}",
                  "Con pesos iguales"],
        filas=filas,
        fuente="sensibilidad_pesos_test.json",
        nota="Solo cuentan las dimensiones con hechos. Con pesos iguales no se cuentan las "
             "fotos «otro», cuya fila de W ya es uniforme; ahí el cambio sale por construcción "
             "(con pesos iguales manda el orden fijo de las dimensiones).",
    )


def nombre_variacion(clave: str) -> str:
    """«composicion_espacial -0,05» → «Composición espacial −0,05»."""
    dimension, cambio = clave.split(" ")
    return f"{NOMBRES_DIMENSIONES[dimension]} {cambio.replace('-', '−')}"


def tabla_sensibilidad_variacion(sensibilidad: dict) -> Tabla:
    """D7: fotos en las que cambia el orden con cada variación de un peso."""
    resumen = sensibilidad["resumen"]
    filas = [
        [nombre_variacion(clave), cuenta(fotos, resumen["fotos"])]
        for clave, fotos in resumen["a_por_variacion"].items()
    ]
    return Tabla(
        nombre="12_sensibilidad_variacion",
        titulo="D7. Fotos en las que cambia el orden de la crítica, por variación de un peso",
        cabecera=["Variación (después se renormaliza la fila)", "Fotos"],
        filas=filas,
        fuente="sensibilidad_pesos_test.json",
    )


def tabla_cnn_fila(contexto_fila: dict) -> Tabla:
    """D8: matriz del contexto de la fila (filas) frente a la etiqueta de la CNN (columnas)."""
    matriz = contexto_fila["resumen"]["matriz"]
    columnas = list(next(iter(matriz.values())))
    filas = []
    for fila, dato in matriz.items():
        valores = [dato[c] for c in columnas]
        filas.append([nombre_contexto(fila), *map(str, valores), str(sum(valores))])
    totales = [sum(matriz[f][c] for f in matriz) for c in columnas]
    filas.append(["Total", *map(str, totales), str(sum(totales))])
    return Tabla(
        nombre="13_cnn_fila",
        titulo="D8. Contexto de la fila (filas) frente a la etiqueta de la CNN (columnas)",
        cabecera=["Fila \\ CNN", *map(nombre_contexto, columnas), "Total"],
        filas=filas,
        fuente="contexto_fila_test.json",
        nota=f"«Otro»: confianza de la CNN menor que el umbral "
             f"({cifra(contexto_fila['umbral'])}).",
    )


def tabla_cnn_resumen(contexto_fila: dict) -> Tabla:
    """D8: acuerdo de la CNN con la fila, con y sin «otro»."""
    resumen = contexto_fila["resumen"]
    medidas = [
        ("CNN igual a la fila", "acuerdo"),
        ("CNN en «otro»", "otro"),
        ("CNN igual a la fila, sin las «otro»", "acuerdo_sin_otro"),
        ("Clase más probable (sin el umbral) igual a la fila", "acuerdo_mas_probable"),
    ]
    filas = [[nombre, proporcion_texto(resumen[clave]), intervalo(resumen[clave])]
             for nombre, clave in medidas]
    return Tabla(
        nombre="14_cnn_resumen",
        titulo="D8. Acuerdo de la CNN con el contexto de la fila",
        cabecera=["Medida", "Fotos", "IC 95 %"],
        filas=filas,
        fuente="contexto_fila_test.json",
    )


def valor_d9(modelo: dict, medida: str) -> str:
    """Una medida de D9: en fotos («19 de 20») o en proporción («0,95 (53 de 56)»)."""
    if medida == "aciertos_sujeto":  # sobre las fotos con sujeto anotado con caja, no las 20
        return str(modelo[medida])
    if medida in MEDIDAS_EN_FOTOS:
        return f"{modelo[medida]} de {modelo['fotos']}"
    n = modelo["parrafos"] if medida.startswith("parrafos") else modelo["observaciones"]
    return f"{cifra(modelo[medida])} ({round(modelo[medida] * n)} de {n})"


def diferencia_d9(dato: dict, medida: str) -> str:
    """Con signo: «+1», «−0,04»; sin signo si es cero."""
    diferencia = dato["diferencia"]
    texto = str(diferencia) if medida in MEDIDAS_EN_FOTOS else cifra(diferencia)
    return f"+{texto}" if diferencia > 0 else texto


def tabla_modelo_superior(comparacion: dict) -> Tabla:
    """D9: flash-lite frente al modelo superior en las mismas 20 fotos."""
    lite, superior = comparacion["modelos"]["flash_lite"], comparacion["modelos"]["superior"]
    decision = comparacion["decision"]
    filas = []
    for medida in (*MEDIDAS_EN_FOTOS, *MEDIDAS_EN_PROPORCION):
        dato = decision["diferencias"][medida]
        filas.append([MEDIDAS_D9[medida], valor_d9(lite, medida), valor_d9(superior, medida),
                      diferencia_d9(dato, medida), SENTIDOS[dato["sentido"]]])
    fuera = "fuera de la decisión"
    filas.append([f"Observaciones que se ven (E8, {fuera})",
                  valor_d9(lite, "observaciones_se_ven"),
                  valor_d9(superior, "observaciones_se_ven"), "—", "—"])
    filas.append([f"Coste total (USD), {fuera}",
                  usd(lite["coste_tiempo"]["total"]["coste"]["total"]),
                  usd(superior["coste_tiempo"]["total"]["coste"]["total"]), "—", "—"])
    filas.append([f"Tiempo por foto, mediana (s), {fuera}",
                  cifra(lite["coste_tiempo"]["total"]["segundos"]["mediana"], 1),
                  cifra(superior["coste_tiempo"]["total"]["segundos"]["mediana"], 1), "—", "—"])
    reintentos = [sum(m["reintentos"][a]["reintentos"] for a in AGENTES) for m in (lite, superior)]
    filas.append([f"Reintentos, {fuera}", *map(str, reintentos), "—", "—"])
    mejor = "Sí" if decision["mejor"] else "No"
    return Tabla(
        nombre="15_modelo_superior",
        titulo=f"D9. gemini-3.5-flash-lite frente a {MODELO_SUPERIOR.split('/')[-1]} "
               f"en {len(comparacion['fotos'])} fotos de test",
        cabecera=["Medida", "flash-lite", MODELO_SUPERIOR.split("/")[-1], "Diferencia",
                  "¿Cuenta?"],
        filas=filas,
        fuente="comparacion_superior.json",
        nota=f"Una diferencia cuenta si es de al menos {DIFERENCIA_FOTOS} fotos o de "
             f"{cifra(DIFERENCIA_PROPORCION)} en proporción. «Mejor» = mejora en al menos 2 de "
             f"las 5 medidas y no empeora en ninguna. Resultado: {decision['mejoras']} mejoras, "
             f"{decision['empeoramientos']} empeoramientos; ¿mejor? {mejor}. Juicio de los "
             f"textos por el usuario, que sabía qué modelo los produjo.",
    )


# --- Escritura ---


def tabla_markdown(tabla: Tabla, numero: int) -> str:
    lineas = [f"## Tabla {numero}. {tabla.titulo}", "", f"Fuente: `data/` ({tabla.fuente}).",
              "", "| " + " | ".join(tabla.cabecera) + " |",
              "|" + "---|" * len(tabla.cabecera)]
    lineas += ["| " + " | ".join(fila) + " |" for fila in tabla.filas]
    if tabla.nota:
        lineas += ["", tabla.nota]
    return "\n".join(lineas)


def escribir(tablas: list[Tabla], carpeta: Path) -> None:
    """Un CSV por tabla (para Excel: «;», coma decimal y BOM) y tablas.md con todas."""
    carpeta.mkdir(parents=True, exist_ok=True)
    for tabla in tablas:
        if any(len(fila) != len(tabla.cabecera) for fila in tabla.filas):
            raise ValueError(f"La tabla {tabla.nombre} tiene filas de otro ancho que la cabecera")
        with open(carpeta / f"{tabla.nombre}.csv", "w", encoding="utf-8-sig", newline="") as f:
            escritor = csv.writer(f, delimiter=";")
            escritor.writerow(tabla.cabecera)
            escritor.writerows(tabla.filas)
    partes = [
        "# Tablas de resultados de la evaluación (fase 3)",
        "",
        "Generado por `experimentos/tablas_memoria.py` a partir de los resultados de `data/`. "
        "No se edita a mano: se vuelve a generar.",
    ]
    partes += ["\n" + tabla_markdown(tabla, n) for n, tabla in enumerate(tablas, start=1)]
    (carpeta / MARKDOWN).write_text("\n".join(partes) + "\n", encoding="utf-8")


def leer_json(nombre: str) -> dict:
    return json.loads((DIR_DATOS / f"{nombre}.json").read_text(encoding="utf-8"))


def construir_tablas() -> list[Tabla]:
    test, ensayo = leer_json("analisis_test"), leer_json("analisis_ensayo")
    juicio = leer_json("juicio_test")
    parrafos, observaciones = leer_juicio_hoja(DIR_DATOS / "juicio_test.xlsx")
    comprobar_juicio(parrafos, observaciones, juicio)
    sensibilidad = leer_json("sensibilidad_pesos_test")
    contexto_fila = leer_json("contexto_fila_test")
    return [
        tabla_criterios(test, ensayo, juicio, leer_json("determinismo_test"),
                        leer_json("determinismo_calibracion")),
        tabla_organizacion(test),
        tabla_sin_caja(test, ensayo),
        tabla_sin_caja_contexto(test),
        tabla_reintentos(test),
        tabla_parrafos(parrafos, juicio),
        tabla_aspectos(observaciones, test, juicio),
        tabla_observaciones_por_foto(test),
        tabla_coste(test),
        tabla_estabilidad(leer_json("estabilidad_triaje")),
        tabla_sensibilidad_contexto(sensibilidad),
        tabla_sensibilidad_variacion(sensibilidad),
        tabla_cnn_fila(contexto_fila),
        tabla_cnn_resumen(contexto_fila),
        tabla_modelo_superior(leer_json("comparacion_superior")),
    ]


if __name__ == "__main__":
    tablas = construir_tablas()
    escribir(tablas, DIR_TABLAS)
    print(f"{len(tablas)} tablas escritas en {DIR_TABLAS} (CSV y {MARKDOWN})")
