"""Anotación de un conjunto de fotos: hojas de cálculo con las imágenes, máscaras e importación.

Sirve para los dos conjuntos, calibración y test, con los mismos pasos (desde la raíz del
proyecto; `test` puede cambiarse por `calibracion`):
    uv run python experimentos/anotar.py preparar test    # cajas de YOLO y hoja de sujetos
    # primera pasada en data/anotacion_test.xlsx: organización, perspectiva y sujetos
    uv run python experimentos/anotar.py segmentar test   # valida y crea la hoja de máscaras
    # segunda pasada en data/anotacion_mascaras_test.xlsx: máscara correcta de cada sujeto
    uv run python experimentos/anotar.py importar test    # valida todo y escribe el JSON

Cada hoja lleva las imágenes dentro de sus filas: solo hay que mirar y anotar. Ningún script
escribe en una hoja después de crearla (son la anotación en bruto), y ninguno sobrescribe una
hoja que ya existe.

La guía de anotación (qué significa cada valor) está en memory-bank/conjuntoDatos.md. Las hojas
no muestran la fila ni el contexto del manifiesto, para que la anotación sea ciega.
"""

import io
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Literal, NamedTuple

import cv2
import numpy as np
from openpyxl import Workbook, load_workbook
from openpyxl.drawing.image import Image as ImagenExcel
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.metricas import MAX_SUJETOS
from tfg_multiagente_composicion_fotografica.tools.deteccion import (
    CONFIANZA_MIN,
    Caja,
    detectar_cajas,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    COLORES_SUJETOS,
    a_pixeles,
    segmentar,
    union_mascaras,
)
from tfg_multiagente_composicion_fotografica.tools.verificacion import CapaVerificacion

RAIZ = Path(__file__).resolve().parents[1]
DIR_DATOS = RAIZ / "data"


class Conjunto(NamedTuple):
    """Las fotos de un conjunto y los ficheros de su anotación."""

    fotos: Path  # carpeta con las fotos fNNN.jpg
    cajas: Path  # detección de YOLO congelada al preparar la hoja
    hoja: Path  # hoja de sujetos (primera pasada)
    mascaras: Path  # hoja de máscaras (segunda pasada)
    anotacion: Path  # anotación validada, la que leen los experimentos


CALIBRACION = Conjunto(
    fotos=DIR_DATOS / "calibracion",
    cajas=DIR_DATOS / "cajas_calibracion.json",
    hoja=DIR_DATOS / "anotacion_calibracion.xlsx",
    mascaras=DIR_DATOS / "anotacion_mascaras.xlsx",
    anotacion=DIR_DATOS / "anotacion_calibracion.json",
)
TEST = Conjunto(
    fotos=DIR_DATOS / "test",
    cajas=DIR_DATOS / "cajas_test.json",
    hoja=DIR_DATOS / "anotacion_test.xlsx",
    mascaras=DIR_DATOS / "anotacion_mascaras_test.xlsx",
    anotacion=DIR_DATOS / "anotacion_test.json",
)
CONJUNTOS = {"calibracion": CALIBRACION, "test": TEST}

FECHA_GUIA = "2026-12-04"  # versión de la guía de anotación con la que se anota

ORGANIZACIONES = ("ninguno", "unico", "grupo", "varios", "patron")
SI_NO = ("si", "no")
PAPELES = ("principal", "secundario")
SIN_CAJA = "sin caja"

# Hoja de sujetos (primera pasada), en el orden en que se anota: la foto limpia antes que las cajas
CAMPOS_SUJETO = ("cajas", "descripcion", "papel")
COLUMNAS_SUJETOS = [f"s{n}_{campo}" for n in range(1, MAX_SUJETOS + 1) for campo in CAMPOS_SUJETO]
COLUMNAS = (
    ["foto", "foto_limpia", "organizacion", "perspectiva", "foto_cajas", "n_cajas"]
    + COLUMNAS_SUJETOS
    + ["notas"]
)
# Hoja de máscaras (segunda pasada): una fila por sujeto con caja
COLUMNAS_MASCARAS = ["foto", "sujeto", "descripcion", "cajas", "mascara", "mascara_correcta"]

# Imágenes dentro de la hoja: se guardan a 1024 px (al ampliar la hoja se siguen viendo los
# números de las cajas) y se muestran con su lado mayor en LADO_IMAGEN_HOJA píxeles.
LADO_IMAGEN_HOJA = 420
CALIDAD_JPEG = 80
ALTO_FILA = LADO_IMAGEN_HOJA * 0.75 + 6  # en puntos (1 px = 0,75 pt) y un pequeño margen
ANCHO_IMAGEN = LADO_IMAGEN_HOJA / 7 + 2  # en caracteres (unos 7 px por carácter)
ANCHOS = {"foto": 8, "sujeto": 8, "n_cajas": 8, "notas": 40}
ANCHO_DESCRIPCION = 22
ANCHO_POR_DEFECTO = 13


class ImagenHoja(NamedTuple):
    """Una imagen ya comprimida para meterla en una celda."""

    datos: bytes  # JPEG
    ancho: int  # píxeles de la imagen guardada
    alto: int


# --- Modelos de los ficheros JSON ---


class CajasDetectadas(BaseModel):
    """La detección de YOLO de cada foto, congelada al preparar la hoja.

    Los números de caja que se anotan se refieren a esta detección, no a la que daría YOLO más
    adelante con otra versión u otro umbral.
    """

    confianza_min: float
    fotos: dict[str, list[Caja]]  # "f001" → cajas numeradas


class SujetoAnotado(BaseModel):
    cajas: list[Caja]  # vacía si el sujeto no tiene caja
    descripcion: str
    papel: Literal["principal", "secundario"]
    mascara_correcta: bool | None  # None si no tiene caja (o hasta la segunda pasada)


class FotoAnotada(BaseModel):
    foto: str
    organizacion: Literal["ninguno", "unico", "grupo", "varios", "patron"]
    hay_perspectiva: bool
    sujetos: list[SujetoAnotado]
    notas: str


class Anotacion(BaseModel):
    guia: str  # fecha de la guía de anotación (memory-bank/conjuntoDatos.md)
    anotador: str
    confianza_min: float  # umbral de YOLO de las cajas entre las que se eligió
    fotos: list[FotoAnotada]


# --- Lectura de las celdas ---


def texto_celda(valor) -> str:
    """El contenido de una celda como texto, sin espacios a los lados ("" si está vacía).

    Una celda numérica entera (2) se lee como "2". Una con decimales (2,5 convertido en número
    por la hoja) se deja como "2.5", que después no se acepta como lista de cajas.
    """
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def normalizar(valor) -> str:
    """Texto de una opción, en minúsculas y sin tildes: «Único» y «unico» valen lo mismo."""
    texto = texto_celda(valor).lower()
    sin_tildes = unicodedata.normalize("NFD", texto)
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def leer_numeros_cajas(texto: str) -> list[int]:
    """«2», «2,5» o «2, 5» → [2, 5]; «sin caja» → []. Lanza ValueError si no se entiende."""
    if normalizar(texto) == SIN_CAJA:
        return []
    partes = [p for p in re.split(r"[,;\s]+", texto) if p]
    if not partes or not all(p.isdigit() for p in partes):
        raise ValueError(
            f"«{texto}» no es una lista de cajas: escribe números separados por comas "
            f"(«2,5») o «{SIN_CAJA}»"
        )
    return [int(p) for p in partes]


def leer_sujetos(fila: dict) -> list[dict]:
    """Los campos de s1, s2 y s3 tal como están en la fila (texto sin interpretar)."""
    return [
        {
            "cajas": texto_celda(fila.get(f"s{n}_cajas")),
            "descripcion": texto_celda(fila.get(f"s{n}_descripcion")),
            "papel": normalizar(fila.get(f"s{n}_papel")),
        }
        for n in range(1, MAX_SUJETOS + 1)
    ]


def esta_pendiente(fila: dict) -> bool:
    """Una fila sin organización todavía no se ha anotado."""
    return normalizar(fila.get("organizacion")) == ""


# --- Validación de la primera pasada ---


def validar_fila(fila: dict, n_cajas: int) -> list[str]:
    """Errores de una fila de la hoja de sujetos; vacía si es coherente.

    Comprueba la tabla de coherencia de memory-bank/patronesSistema.md (cuántos sujetos y
    cuántas cajas por sujeto según la organización), que cada caja existe y no se repite, y el
    papel.
    """
    errores = []
    organizacion = normalizar(fila.get("organizacion"))
    if organizacion not in ORGANIZACIONES:
        opciones = ", ".join(ORGANIZACIONES)
        errores.append(f"organización «{organizacion}»: debe ser una de {opciones}")
    if normalizar(fila.get("perspectiva")) not in SI_NO:
        errores.append("perspectiva: debe ser si o no")

    # Sujetos rellenos: tienen que ser s1, s2… seguidos, sin huecos
    campos = leer_sujetos(fila)
    rellenos = [n for n, s in enumerate(campos, start=1) if any(s.values())]
    if rellenos != list(range(1, len(rellenos) + 1)):
        errores.append("los sujetos van seguidos, desde s1 (sin dejar huecos)")

    cajas_de = {}  # número de sujeto → sus cajas
    for n in rellenos:
        sujeto = campos[n - 1]
        if not sujeto["cajas"]:
            errores.append(f"s{n}: faltan las cajas (números o «{SIN_CAJA}»)")
            continue
        try:
            cajas_de[n] = leer_numeros_cajas(sujeto["cajas"])
        except ValueError as e:
            errores.append(f"s{n}: {e}")
            continue
        if not sujeto["descripcion"]:
            errores.append(f"s{n}: falta la descripción")
        if sujeto["papel"] not in ("", *PAPELES):
            errores.append(f"s{n}: papel «{sujeto['papel']}»: debe ser principal o secundario")
        fuera = [c for c in cajas_de[n] if not 1 <= c <= n_cajas]
        if fuera:
            errores.append(f"s{n}: la foto tiene {n_cajas} cajas; no existe la {fuera[0]}")

    todas = [c for cajas in cajas_de.values() for c in cajas]
    repetidas = sorted({c for c in todas if todas.count(c) > 1})
    if repetidas:
        errores.append(f"la caja {repetidas[0]} está repetida")

    if organizacion in ORGANIZACIONES:
        errores += errores_organizacion(organizacion, rellenos, cajas_de, campos)
    return errores


def errores_organizacion(
    organizacion: str, rellenos: list[int], cajas_de: dict[int, list[int]], campos: list[dict]
) -> list[str]:
    """Número de sujetos, cajas por sujeto y papel según la organización."""
    errores = []
    n_sujetos = len(rellenos)
    if organizacion in ("ninguno", "patron") and n_sujetos > 0:
        errores.append(f"en «{organizacion}» no hay sujetos: deja vacías las columnas s1–s3")
    if organizacion in ("unico", "grupo") and n_sujetos != 1:
        errores.append(f"en «{organizacion}» hay un solo sujeto (s1), no {n_sujetos}")
    if organizacion == "varios" and not 2 <= n_sujetos <= MAX_SUJETOS:
        errores.append(f"en «varios» hay de 2 a {MAX_SUJETOS} sujetos, no {n_sujetos}")

    for n, cajas in cajas_de.items():
        if organizacion in ("unico", "varios") and len(cajas) > 1:
            errores.append(f"s{n}: en «{organizacion}» cada sujeto es una caja o «{SIN_CAJA}»")
        if organizacion == "grupo" and len(cajas) == 1:
            errores.append(f"s{n}: un grupo son 2 cajas o más, o «{SIN_CAJA}»")

    papeles = [campos[n - 1]["papel"] for n in rellenos]
    if organizacion == "varios":
        if "" in papeles:
            errores.append("en «varios» cada sujeto lleva su papel")
        elif "principal" not in papeles:
            errores.append("en «varios» al menos un sujeto es principal")
    elif "secundario" in papeles:
        errores.append(f"en «{organizacion}» el sujeto es principal")
    return errores


def construir_foto(foto: str, fila: dict, cajas: list[Caja]) -> FotoAnotada:
    """La anotación de una fila ya validada, con las coordenadas de sus cajas.

    `mascara_correcta` queda en None: la pone `asignar_mascaras` con la segunda pasada.
    """
    por_numero = {caja.numero: caja for caja in cajas}
    sujetos = []
    for campos in leer_sujetos(fila):
        if not campos["cajas"]:
            continue
        sujetos.append(
            SujetoAnotado(
                cajas=[por_numero[n] for n in leer_numeros_cajas(campos["cajas"])],
                descripcion=campos["descripcion"],
                papel=campos["papel"] or "principal",
                mascara_correcta=None,
            )
        )
    return FotoAnotada(
        foto=foto,
        organizacion=normalizar(fila["organizacion"]),
        hay_perspectiva=normalizar(fila["perspectiva"]) == "si",
        sujetos=sujetos,
        notas=texto_celda(fila.get("notas")),
    )


def leer_primera_pasada(
    cajas: CajasDetectadas, filas: dict[str, dict]
) -> tuple[list[FotoAnotada], list[str]]:
    """Las fotos anotadas en la hoja de sujetos y los errores (incluidas las sin anotar)."""
    anotadas, errores = [], []
    for foto, cajas_foto in cajas.fotos.items():
        fila = filas.get(foto, {})
        if esta_pendiente(fila):
            errores.append(f"{foto}: sin anotar")
            continue
        errores_foto = validar_fila(fila, len(cajas_foto))
        if errores_foto:
            errores.append(f"{foto}: " + "; ".join(errores_foto))
            continue
        anotadas.append(construir_foto(foto, fila, cajas_foto))
    return anotadas, errores


# --- Segunda pasada ---


def asignar_mascaras(anotadas: list[FotoAnotada], filas: dict[tuple, dict]) -> list[str]:
    """Pone `mascara_correcta` a cada sujeto con caja, con la hoja de máscaras.

    `filas` va por (foto, "s1"). La fila tiene que existir y tener las mismas cajas: si no, la
    hoja de sujetos cambió después de crear la de máscaras. Tampoco puede sobrar ninguna fila.
    """
    errores, usadas = [], set()
    for anotada in anotadas:
        for n, sujeto in enumerate(anotada.sujetos, start=1):
            if not sujeto.cajas:
                continue
            clave = (anotada.foto, f"s{n}")
            usadas.add(clave)
            fila = filas.get(clave)
            numeros = [caja.numero for caja in sujeto.cajas]
            if fila is None or leer_numeros_cajas(texto_celda(fila.get("cajas"))) != numeros:
                errores.append(
                    f"{anotada.foto} s{n}: no coincide con la hoja de máscaras (¿cambió la "
                    "anotación de sujetos después de crearla?)"
                )
                continue
            valor = normalizar(fila.get("mascara_correcta"))
            if valor not in SI_NO:
                errores.append(f"{anotada.foto} s{n}: falta «máscara correcta» (si o no)")
                continue
            sujeto.mascara_correcta = valor == "si"
    for foto, sujeto in sorted(set(filas) - usadas):
        errores.append(f"{foto} {sujeto}: sobra en la hoja de máscaras")
    return errores


# --- Imágenes ---


def a_jpeg(img_bgr: np.ndarray) -> ImagenHoja:
    """Comprime la imagen para meterla en la hoja."""
    ok, datos = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, CALIDAD_JPEG])
    if not ok:
        raise RuntimeError("No se pudo comprimir la imagen para la hoja")
    alto, ancho = img_bgr.shape[:2]
    return ImagenHoja(datos.tobytes(), ancho, alto)


def imagenes_mascaras(ruta: Path, sujetos: list[list[Caja]]) -> list[ImagenHoja | None]:
    """Una imagen por sujeto con caja (None si no tiene): sus cajas y el contorno de su máscara.

    Es la imagen con la que se marca «máscara correcta». No lleva el score ni la fiabilidad que
    calcula el sistema: son justo lo que se calibra (y en el test, se comprueba) con esa marca.
    En un grupo se dibuja el contorno de la unión, que es lo que se juzga. Se guarda también en
    outputs/verificacion/anotacion/, para verla a tamaño completo.
    """
    trabajo = reescalar(cargar_imagen(ruta))
    alto, ancho = trabajo.shape[:2]
    cajas_px = [[a_pixeles(caja, ancho, alto) for caja in cajas] for cajas in sujetos]
    segmentos = iter(segmentar(trabajo, [caja for cajas in cajas_px for caja in cajas]))

    imagenes = []
    for n, cajas in enumerate(cajas_px, start=1):
        if not cajas:
            imagenes.append(None)
            continue
        color = COLORES_SUJETOS[n - 1]
        mascaras = [next(segmentos)[0] for _ in cajas]
        capa = CapaVerificacion(ruta, "anotacion", trabajo)
        for x1, y1, x2, y2 in cajas:
            capa.rectangulo((x1, y1), (x2, y2), color)
        capa.contorno(union_mascaras(mascaras, (alto, ancho)), color)
        capa.etiqueta((cajas[0][0], cajas[0][1]), f"s{n}", color)
        capa.guardar(f"mascara_s{n}")
        imagenes.append(a_jpeg(capa.img))
    return imagenes


# --- Hojas ---


def nueva_hoja(titulo: str, columnas: list[str]):
    """Libro con una hoja, su cabecera en negrita y la cabecera fija al desplazarse."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = titulo
    hoja.append(columnas)
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "B2"
    return libro, hoja


def poner_imagen(hoja, fila: int, columna: int, imagen: ImagenHoja) -> None:
    """Mete la imagen en la celda, con su lado mayor en LADO_IMAGEN_HOJA píxeles."""
    escala = LADO_IMAGEN_HOJA / max(imagen.ancho, imagen.alto)
    dibujo = ImagenExcel(io.BytesIO(imagen.datos))
    dibujo.width = round(imagen.ancho * escala)
    dibujo.height = round(imagen.alto * escala)
    hoja.add_image(dibujo, hoja.cell(fila, columna).coordinate)


def dar_formato(hoja, columnas: list[str], imagenes: list[str]) -> None:
    """Anchos de columna, alto de las filas (caben las imágenes) y texto centrado en vertical."""
    for n, nombre in enumerate(columnas, start=1):
        if nombre in imagenes:
            ancho = ANCHO_IMAGEN
        elif nombre.endswith("descripcion"):
            ancho = ANCHO_DESCRIPCION
        else:
            ancho = ANCHOS.get(nombre, ANCHO_POR_DEFECTO)
        hoja.column_dimensions[hoja.cell(1, n).column_letter].width = ancho
    for fila in range(2, hoja.max_row + 1):
        hoja.row_dimensions[fila].height = ALTO_FILA
        for celda in hoja[fila]:
            celda.alignment = Alignment(vertical="center", wrap_text=True)


def desplegable(hoja, columnas: list[str], nombres: list[str], opciones: tuple[str, ...]) -> None:
    """Lista desplegable en esas columnas: la hoja rechaza cualquier otro valor."""
    validacion = DataValidation(
        type="list", formula1=f'"{",".join(opciones)}"', allow_blank=True, showErrorMessage=True
    )
    validacion.error = f"Elige uno de: {', '.join(opciones)}"
    hoja.add_data_validation(validacion)
    for nombre in nombres:
        letra = hoja.cell(1, columnas.index(nombre) + 1).column_letter
        validacion.add(f"{letra}2:{letra}{max(hoja.max_row, 2)}")


def desplegable_cajas(hoja, filas_por_n_cajas: dict[int, list[int]]) -> None:
    """Lista desplegable en las columnas de cajas: «sin caja» y los números de cada foto.

    `filas_por_n_cajas` da, por número de cajas de la foto, las filas de la hoja con ese
    número: así cada foto solo ofrece sus cajas. Otro valor no se rechaza, solo da un aviso,
    porque un grupo lleva varios números separados por comas («2,5»). La comprobación de
    verdad la hace `segmentar`.
    """
    columnas = [COLUMNAS.index(f"s{n}_cajas") + 1 for n in range(1, MAX_SUJETOS + 1)]
    for n_cajas, filas in filas_por_n_cajas.items():
        opciones = [SIN_CAJA] + [str(numero) for numero in range(1, n_cajas + 1)]
        validacion = DataValidation(
            type="list",
            formula1=f'"{",".join(opciones)}"',
            allow_blank=True,
            showErrorMessage=True,
            errorStyle="warning",
        )
        validacion.errorTitle = "Varias cajas"
        validacion.error = (
            "Solo un grupo lleva varias cajas, separadas por comas («2,5»). "
            "Si es un grupo, acepta; si no, elige una opción de la lista."
        )
        hoja.add_data_validation(validacion)
        for fila in filas:
            for columna in columnas:
                validacion.add(hoja.cell(fila, columna).coordinate)


def crear_hoja(
    cajas: CajasDetectadas, imagenes: dict[str, tuple[ImagenHoja, ImagenHoja]], ruta: Path
) -> None:
    """La hoja de sujetos vacía: una fila por foto, con la foto limpia y la de las cajas.

    `imagenes` va por foto: (limpia, con las cajas numeradas). Las columnas de cajas tienen
    formato de texto, para que la hoja no convierta «2,5» en el número 2,5.
    """
    libro, hoja = nueva_hoja("Sujetos", COLUMNAS)
    filas_por_n_cajas = {}
    for foto, cajas_foto in cajas.fotos.items():
        hoja.append([foto] + [None] * (len(COLUMNAS) - 1))
        fila = hoja.max_row
        limpia, con_cajas = imagenes[foto]
        poner_imagen(hoja, fila, COLUMNAS.index("foto_limpia") + 1, limpia)
        poner_imagen(hoja, fila, COLUMNAS.index("foto_cajas") + 1, con_cajas)
        hoja.cell(fila, COLUMNAS.index("n_cajas") + 1, len(cajas_foto))
        for n in range(1, MAX_SUJETOS + 1):
            hoja.cell(fila, COLUMNAS.index(f"s{n}_cajas") + 1).number_format = "@"
        filas_por_n_cajas.setdefault(len(cajas_foto), []).append(fila)

    desplegable_cajas(hoja, filas_por_n_cajas)
    desplegable(hoja, COLUMNAS, ["organizacion"], ORGANIZACIONES)
    desplegable(hoja, COLUMNAS, ["perspectiva"], SI_NO)
    desplegable(hoja, COLUMNAS, [f"s{n}_papel" for n in range(1, MAX_SUJETOS + 1)], PAPELES)
    dar_formato(hoja, COLUMNAS, ["foto_limpia", "foto_cajas"])
    libro.save(ruta)


def crear_hoja_mascaras(
    filas: list[tuple[str, int, SujetoAnotado, ImagenHoja]], ruta: Path
) -> None:
    """La hoja de máscaras vacía: una fila por sujeto con caja, con la imagen de su máscara.

    `filas` lleva, por sujeto: foto, número de sujeto (1 → «s1»), sujeto anotado e imagen.
    """
    libro, hoja = nueva_hoja("Mascaras", COLUMNAS_MASCARAS)
    for foto, n, sujeto, imagen in filas:
        numeros = ",".join(str(caja.numero) for caja in sujeto.cajas)
        hoja.append([foto, f"s{n}", sujeto.descripcion, numeros, None, None])
        poner_imagen(hoja, hoja.max_row, COLUMNAS_MASCARAS.index("mascara") + 1, imagen)
    desplegable(hoja, COLUMNAS_MASCARAS, ["mascara_correcta"], SI_NO)
    dar_formato(hoja, COLUMNAS_MASCARAS, ["mascara"])
    libro.save(ruta)


def leer_filas(ruta: Path, columnas: list[str]) -> list[dict]:
    """Las filas de una hoja, cada una como {columna: valor}.

    Las columnas se buscan por su nombre en la cabecera, así que da igual si se mueven.
    """
    if not ruta.is_file():
        sys.exit(f"No existe {ruta}.")
    hoja = load_workbook(ruta, data_only=True).active
    filas = hoja.iter_rows(values_only=True)
    cabecera = [texto_celda(c) for c in next(filas)]
    faltan = [c for c in columnas if c not in cabecera]
    if faltan:
        sys.exit(f"A {ruta.name} le faltan columnas: {', '.join(faltan)}")
    resultado = []
    for valores in filas:
        fila = dict(zip(cabecera, valores, strict=False))
        if texto_celda(fila.get("foto")):
            resultado.append(fila)
    return resultado


def leer_hoja(ruta: Path) -> dict[str, dict]:
    """Las filas de la hoja de sujetos, por foto."""
    return {texto_celda(f["foto"]): f for f in leer_filas(ruta, COLUMNAS)}


def leer_hoja_mascaras(ruta: Path) -> dict[tuple, dict]:
    """Las filas de la hoja de máscaras, por (foto, sujeto)."""
    return {
        (texto_celda(f["foto"]), texto_celda(f["sujeto"])): f
        for f in leer_filas(ruta, COLUMNAS_MASCARAS)
    }


def leer_cajas(ruta: Path) -> CajasDetectadas:
    if not ruta.is_file():
        sys.exit(f"No existe {ruta}: lanza antes `preparar`.")
    return CajasDetectadas.model_validate_json(ruta.read_text(encoding="utf-8"))


def leer_anotacion(conjunto: Conjunto) -> Anotacion:
    """La anotación validada de un conjunto (la que escribe `importar`)."""
    if not conjunto.anotacion.is_file():
        sys.exit(f"No existe {conjunto.anotacion}: falta importar la anotación.")
    return Anotacion.model_validate_json(conjunto.anotacion.read_text(encoding="utf-8"))


# --- Órdenes ---


def preparar(conjunto: Conjunto) -> None:
    """Detecta las cajas de las fotos del conjunto y crea la hoja de sujetos vacía."""
    if conjunto.hoja.exists():
        sys.exit(f"{conjunto.hoja} ya existe: no se sobrescribe una anotación.")
    fotos = sorted(conjunto.fotos.glob("f*.jpg"))
    if not fotos:
        sys.exit(f"No hay fotos en {conjunto.fotos}.")

    detecciones, imagenes = {}, {}
    for ruta in fotos:
        deteccion = detectar_cajas(ruta)
        detecciones[ruta.stem] = deteccion.cajas
        limpia = a_jpeg(reescalar(cargar_imagen(ruta)))
        imagenes[ruta.stem] = (limpia, a_jpeg(cv2.imread(deteccion.cajas_path)))
        print(f"{ruta.stem}: {len(deteccion.cajas)} cajas")

    cajas = CajasDetectadas(confianza_min=CONFIANZA_MIN, fotos=detecciones)
    conjunto.cajas.write_text(cajas.model_dump_json(indent=2), encoding="utf-8")
    crear_hoja(cajas, imagenes, conjunto.hoja)
    print(f"\nHoja creada: {conjunto.hoja}\nCajas guardadas: {conjunto.cajas}")


def segmentar_sujetos(conjunto: Conjunto) -> None:
    """Valida la hoja de sujetos y crea la de máscaras, con SAM sobre los sujetos anotados."""
    if conjunto.mascaras.exists():
        sys.exit(f"{conjunto.mascaras} ya existe: no se sobrescribe una anotación.")
    cajas = leer_cajas(conjunto.cajas)
    anotadas, errores = leer_primera_pasada(cajas, leer_hoja(conjunto.hoja))
    if errores:
        print("\n".join(errores))
        sys.exit(f"\n{len(errores)} fotos por corregir en la hoja de sujetos.")

    filas = []
    for anotada in anotadas:
        if not any(s.cajas for s in anotada.sujetos):
            continue
        ruta = conjunto.fotos / f"{anotada.foto}.jpg"
        imagenes = imagenes_mascaras(ruta, [s.cajas for s in anotada.sujetos])
        for n, (sujeto, imagen) in enumerate(zip(anotada.sujetos, imagenes, strict=True), 1):
            if imagen is not None:
                filas.append((anotada.foto, n, sujeto, imagen))
        print(f"{anotada.foto}: {sum(i is not None for i in imagenes)} máscaras")
    crear_hoja_mascaras(filas, conjunto.mascaras)
    print(f"\nHoja de máscaras creada: {conjunto.mascaras} ({len(filas)} sujetos con caja)")


def importar(conjunto: Conjunto) -> None:
    """Valida las dos hojas y escribe la anotación en JSON."""
    cajas = leer_cajas(conjunto.cajas)
    anotadas, errores = leer_primera_pasada(cajas, leer_hoja(conjunto.hoja))
    if not errores:
        errores = asignar_mascaras(anotadas, leer_hoja_mascaras(conjunto.mascaras))
    if errores:
        print("\n".join(errores))
        sys.exit(f"\n{len(errores)} errores: no se escribe {conjunto.anotacion}.")

    anotacion = Anotacion(
        guia=FECHA_GUIA, anotador="autor del TFG", confianza_min=cajas.confianza_min, fotos=anotadas
    )
    conjunto.anotacion.write_text(anotacion.model_dump_json(indent=2), encoding="utf-8")
    print(f"Anotación escrita: {conjunto.anotacion}\n")
    print(json.dumps(resumen(anotadas), ensure_ascii=False, indent=2))


def resumen(fotos: list[FotoAnotada]) -> dict:
    """Recuentos de la anotación: organizaciones, sujetos sin caja, perspectiva y máscaras."""
    sujetos = [s for f in fotos for s in f.sujetos]
    con_caja = [s for s in sujetos if s.cajas]
    correctas = sum(bool(s.mascara_correcta) for s in con_caja)
    return {
        "fotos": len(fotos),
        "organizacion": {o: sum(f.organizacion == o for f in fotos) for o in ORGANIZACIONES},
        "sujetos": len(sujetos),
        "sujetos_sin_caja": len(sujetos) - len(con_caja),
        "hay_perspectiva": sum(f.hay_perspectiva for f in fotos),
        "mascaras_correctas": f"{correctas} de {len(con_caja)}",
    }


if __name__ == "__main__":
    ordenes = {"preparar": preparar, "segmentar": segmentar_sujetos, "importar": importar}
    if len(sys.argv) != 3 or sys.argv[1] not in ordenes or sys.argv[2] not in CONJUNTOS:
        sys.exit(f"Uso: anotar.py {{{', '.join(ordenes)}}} {{{', '.join(CONJUNTOS)}}}")
    ordenes[sys.argv[1]](CONJUNTOS[sys.argv[2]])
