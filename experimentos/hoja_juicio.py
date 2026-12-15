"""Hoja de juicio de los textos, E5–E8 (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/hoja_juicio.py crear ensayo 5   # 5 fotos sorteadas (semilla 2026)
    uv run python experimentos/hoja_juicio.py crear test       # todas las fotos del lote
    # el usuario juzga data/juicio_<lote>.xlsx
    uv run python experimentos/hoja_juicio.py leer test        # valida y calcula E5–E8

Dos pestañas, con las fotos en orden de nombre:
- «Parrafos»: una fila por párrafo de la crítica, con cada medida que cita (lectura, detalle,
  sujeto y qué mide). Se juzgan C1 (¿respeta la lectura?) y C2 (¿se limita a lo medido?).
- «Observaciones»: una fila por observación, con la foto limpia y la definición del aspecto.
  Se juzgan C3 (¿toca una regla medida?) y E8 (¿se ve en la foto?).

Sin los pesos W ni nada del registro que no haga falta para juzgar. Como en las hojas de
anotación, ningún script escribe en la hoja después de crearla.
"""

import json
import random
import sys
from pathlib import Path
from typing import NamedTuple

import cv2
from analizar_lote import proporcion
from anotar import (
    DIR_DATOS,
    RAIZ,
    SI_NO,
    a_jpeg,
    normalizar,
    poner_imagen,
    texto_celda,
)
from ejecutar_lote import Lote, leer_lote
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation

from tfg_multiagente_composicion_fotografica.agente_visual import prompts_vigentes
from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion
from tfg_multiagente_composicion_fotografica.critica import ResultadoCritica
from tfg_multiagente_composicion_fotografica.informe import FOTO, NOMBRES_ASPECTOS, REGISTRO
from tfg_multiagente_composicion_fotografica.metricas import NOMBRES_DIMENSIONES
from tfg_multiagente_composicion_fotografica.observaciones import ResultadoObservaciones

SEMILLA = 2026

# Criterios de éxito (fijados el 2026-12-11, antes de ver ningún texto)
RESPETA_LECTURA_MIN = 0.90  # E5 (C1)
SOLO_MEDIDO_MIN = 0.90  # E6 (C2)
TOCA_REGLA_MAX = 0.15  # E7 (C3): como mucho
SE_VE_MIN = 0.80  # E8

PARRAFOS = "Parrafos"
OBSERVACIONES = "Observaciones"
COLUMNAS_PARRAFOS = [
    "foto", "dimension", "texto", "medidas", "c1_respeta_lectura", "c2_solo_medido", "notas",
]
COLUMNAS_OBSERVACIONES = [
    "foto", "foto_limpia", "aspecto", "definicion", "texto", "c3_toca_regla_medida",
    "e8_se_ve", "notas",
]
PREGUNTAS = {
    PARRAFOS: ("c1_respeta_lectura", "c2_solo_medido"),
    OBSERVACIONES: ("c3_toca_regla_medida", "e8_se_ve"),
}
ANCHOS = {
    "foto": 8, "dimension": 16, "texto": 70, "medidas": 60, "foto_limpia": 62, "aspecto": 16,
    "definicion": 40, "notas": 40,
}
ANCHO_PREGUNTA = 14
ALTO_PARRAFO = 150  # puntos
ALTO_OBSERVACION = 321  # la foto limpia, como en las hojas de anotación


class TextosFoto(NamedTuple):
    """Lo que se juzga de una ejecución."""

    foto: str
    carpeta: Path
    critica: ResultadoCritica
    consolidacion: Consolidacion
    observaciones: ResultadoObservaciones


def leer_textos(foto: str, carpeta: Path) -> TextosFoto:
    estado = json.loads((carpeta / REGISTRO).read_text(encoding="utf-8"))["estado"]
    return TextosFoto(
        foto=foto,
        carpeta=carpeta,
        critica=ResultadoCritica.model_validate(estado["critica"]),
        consolidacion=Consolidacion.model_validate(estado["consolidacion"]),
        observaciones=ResultadoObservaciones.model_validate(estado["observaciones"]),
    )


def fotos_a_juzgar(lote: Lote, muestra: int | None) -> list[tuple[str, Path]]:
    """Las ejecuciones completas del lote, o `muestra` de ellas sorteadas, en orden de nombre."""
    completas = sorted((r.foto, RAIZ / r.carpeta) for r in lote.fotos if r.completa)
    if muestra is not None:
        completas = sorted(random.Random(SEMILLA).sample(completas, muestra))
    return completas


def texto_medidas(texto: str, consolidacion: Consolidacion) -> str:
    """Las medidas que cita un párrafo, una por línea, con lo necesario para juzgar C1 y C2."""
    lineas = []
    for hecho in consolidacion.hechos:
        if hecho.cita not in texto:
            continue
        partes = [f"{hecho.cita} lectura: {hecho.etiqueta}"]
        if hecho.detalle:
            partes.append(f"detalle: {hecho.detalle}")
        if hecho.sujeto:
            partes.append(f"sujeto: {hecho.sujeto}")
        partes.append(f"qué mide: {hecho.que_mide}")
        lineas.append("; ".join(partes))
    return "\n".join(lineas)


def filas_parrafos(textos: TextosFoto) -> list[list]:
    return [
        [
            textos.foto,
            NOMBRES_DIMENSIONES[parrafo.dimension],
            parrafo.texto,
            texto_medidas(parrafo.texto, textos.consolidacion),
        ]
        for parrafo in textos.critica.critica.parrafos
    ]


def filas_observaciones(textos: TextosFoto, definiciones: dict[str, str]) -> list[list]:
    return [
        [
            textos.foto,
            None,  # la foto limpia va como imagen
            NOMBRES_ASPECTOS[observacion.aspecto],
            definiciones[observacion.aspecto],
            observacion.texto,
        ]
        for observacion in textos.observaciones.observaciones.observaciones
    ]


# --- La hoja ---


def preparar_pestana(hoja, columnas: list[str], alto: float) -> None:
    """Cabecera en negrita y fija, anchos, alto de las filas y desplegables de sí o no."""
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "B2"
    for n, nombre in enumerate(columnas, start=1):
        hoja.column_dimensions[hoja.cell(1, n).column_letter].width = ANCHOS.get(
            nombre, ANCHO_PREGUNTA
        )
    for fila in range(2, hoja.max_row + 1):
        hoja.row_dimensions[fila].height = alto
        for celda in hoja[fila]:
            celda.alignment = Alignment(vertical="top", wrap_text=True)
    validacion = DataValidation(
        type="list", formula1=f'"{",".join(SI_NO)}"', allow_blank=True, showErrorMessage=True
    )
    validacion.error = "Elige si o no"
    hoja.add_data_validation(validacion)
    for pregunta in PREGUNTAS[hoja.title]:
        letra = hoja.cell(1, columnas.index(pregunta) + 1).column_letter
        validacion.add(f"{letra}2:{letra}{max(hoja.max_row, 2)}")


def crear_hoja(fotos: list[TextosFoto], ruta: Path) -> None:
    definiciones = prompts_vigentes().observaciones.aspectos
    libro = Workbook()
    parrafos = libro.active
    parrafos.title = PARRAFOS
    parrafos.append(COLUMNAS_PARRAFOS)
    observaciones = libro.create_sheet(OBSERVACIONES)
    observaciones.append(COLUMNAS_OBSERVACIONES)

    columna_foto = COLUMNAS_OBSERVACIONES.index("foto_limpia") + 1
    for textos in fotos:
        for fila in filas_parrafos(textos):
            parrafos.append(fila)
        filas = filas_observaciones(textos, definiciones)
        imagen = a_jpeg(cv2.imread(str(textos.carpeta / FOTO))) if filas else None
        for fila in filas:
            observaciones.append(fila)
            poner_imagen(observaciones, observaciones.max_row, columna_foto, imagen)

    preparar_pestana(parrafos, COLUMNAS_PARRAFOS, ALTO_PARRAFO)
    preparar_pestana(observaciones, COLUMNAS_OBSERVACIONES, ALTO_OBSERVACION)
    libro.save(ruta)


# --- Lectura del juicio ---


def leer_pestana(hoja) -> list[dict]:
    """Las filas de una pestaña como {columna: valor}, sin las vacías."""
    filas = hoja.iter_rows(values_only=True)
    cabecera = [texto_celda(c) for c in next(filas)]
    return [
        dict(zip(cabecera, valores, strict=False))
        for valores in filas
        if texto_celda(valores[0])
    ]


def respuestas(filas: list[dict], pestana: str) -> tuple[list[dict], list[str]]:
    """Las respuestas de cada fila como booleanos, y los errores (preguntas sin responder)."""
    leidas, errores = [], []
    for n, fila in enumerate(filas, start=2):
        leida = {"foto": texto_celda(fila["foto"]), "notas": texto_celda(fila.get("notas"))}
        for pregunta in PREGUNTAS[pestana]:
            valor = normalizar(fila.get(pregunta))
            if valor not in SI_NO:
                errores.append(f"{pestana}, fila {n} ({leida['foto']}): falta {pregunta}")
            leida[pregunta] = valor == "si"
        leidas.append(leida)
    return leidas, errores


def calcular(parrafos: list[dict], observaciones: list[dict]) -> dict:
    """E5–E8 con su intervalo de Wilson. En E7 el criterio es un máximo."""
    toca = proporcion(sum(o["c3_toca_regla_medida"] for o in observaciones), len(observaciones))
    if toca["valor"] is not None:
        toca["cumple"] = toca["valor"] <= TOCA_REGLA_MAX
    return {
        "E5_respeta_lectura": proporcion(
            sum(p["c1_respeta_lectura"] for p in parrafos), len(parrafos), RESPETA_LECTURA_MIN
        ),
        "E6_solo_medido": proporcion(
            sum(p["c2_solo_medido"] for p in parrafos), len(parrafos), SOLO_MEDIDO_MIN
        ),
        "E7_toca_regla_medida": toca,
        "E8_se_ve": proporcion(
            sum(o["e8_se_ve"] for o in observaciones), len(observaciones), SE_VE_MIN
        ),
    }


def ruta_hoja(nombre: str) -> Path:
    return DIR_DATOS / f"juicio_{nombre}.xlsx"


def crear(nombre: str, muestra: int | None) -> None:
    ruta = ruta_hoja(nombre)
    if ruta.exists():
        sys.exit(f"{ruta} ya existe: no se sobrescribe un juicio.")
    elegidas = fotos_a_juzgar(leer_lote(nombre), muestra)
    fotos = [leer_textos(foto, carpeta) for foto, carpeta in elegidas]
    crear_hoja(fotos, ruta)
    print(f"Hoja creada: {ruta} ({len(fotos)} fotos: {', '.join(t.foto for t in fotos)})")


def leer(nombre: str) -> None:
    libro = load_workbook(ruta_hoja(nombre), data_only=True)
    parrafos, errores_p = respuestas(leer_pestana(libro[PARRAFOS]), PARRAFOS)
    observaciones, errores_o = respuestas(leer_pestana(libro[OBSERVACIONES]), OBSERVACIONES)
    if errores_p + errores_o:
        print("\n".join(errores_p + errores_o))
        sys.exit(f"\n{len(errores_p + errores_o)} respuestas por completar.")
    resultado = calcular(parrafos, observaciones) | {
        "parrafos": parrafos,
        "observaciones": observaciones,
    }
    salida = DIR_DATOS / f"juicio_{nombre}.json"
    salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    for clave in ("E5_respeta_lectura", "E6_solo_medido", "E7_toca_regla_medida", "E8_se_ve"):
        dato = resultado[clave]
        print(f"{clave:22s} {dato['aciertos']} de {dato['n']} = {dato['valor']:.2f}  "
              f"cumple: {dato['cumple']}")
    print(f"\nJuicio escrito: {salida}")


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "crear" and len(sys.argv) in (3, 4):
        crear(sys.argv[2], int(sys.argv[3]) if len(sys.argv) == 4 else None)
    elif orden == "leer" and len(sys.argv) == 3:
        leer(sys.argv[2])
    else:
        sys.exit("Uso: hoja_juicio.py crear <lote> [n de la muestra] | leer <lote>")
