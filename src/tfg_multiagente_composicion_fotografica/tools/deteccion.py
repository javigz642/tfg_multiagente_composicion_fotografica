"""Detección de objetos: las cajas numeradas entre las que el triaje elige los sujetos.

YOLO11m (entrenado en COCO, 80 clases) propone cajas sobre la imagen de trabajo. Se publican
todas las que superan una confianza mínima baja, numeradas, para que el agente visual elija por
su número cuáles forman cada sujeto (Set-of-Mark prompting, Yang et al., 2023). El agente solo
toma una decisión discreta: nunca escribe coordenadas, así que la misma elección da siempre las
mismas cajas.

Para el sistema, YOLO es un proponedor de regiones: importa dónde pone la caja, no cómo la
llama. La clase no se usa para medir (SAM solo recibe las coordenadas) y no se dibuja en la
imagen del triaje, porque una clase equivocada («cow» sobre un caballo) podría confundir al
agente visual. Queda en la evidencia para poder rastrearla. Al sujeto lo nombra el agente.

Proceso:
    imagen de trabajo → YOLO11m en CPU, con supresión de solapes sin mirar la clase
    → cajas con confianza ≥ CONFIANZA_MIN, numeradas de izquierda a derecha
    → imagen con las cajas numeradas (la que ve el triaje) e imagen de verificación

No publica métricas: las cajas no se citan en la crítica, deciden qué se mide.
"""

from functools import cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
from pydantic import BaseModel
from ultralytics import YOLO

from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    AMARILLO,
    BLANCO,
    CIAN,
    MAGENTA,
    NARANJA,
    VERDE,
    CapaVerificacion,
)

YOLO_PATH = Path(__file__).resolve().parents[3] / "models" / "yolo" / "yolo11m.pt"

# Confianza mínima de una caja. Fijada con `experimentos/umbral_yolo.py`: el umbral más bajo
# de 0,10 / 0,15 / 0,20 / 0,25 con el que el percentil 90 de cajas por foto queda en 10 o menos
# en las fotos de calibración (criterio fijado antes de ver los resultados). Con 0,20, el P90
# es 9 y 24 de las 100 fotos no tienen ninguna caja (27 con 0,25, el valor por defecto).
CONFIANZA_MIN = 0.20

# Supresión de solapes (NMS): de dos cajas que se solapan más que IOU_NMS (intersección entre
# unión) se queda la de más confianza. Se fija aquí, con el valor de ultralytics 8.4.219, para
# que no cambie en silencio con otra versión.
IOU_NMS = 0.5
# Por defecto, ultralytics solo suprime solapes entre cajas de la misma clase. Con un umbral
# bajo, el mismo animal saldría dos veces («horse» y «cow») con dos números distintos.
NMS_SIN_CLASE = True

LADO_ENTRADA_YOLO = 640  # px: el tamaño con el que se entrenó YOLO11m
# CPU: en la GPU del Mac (MPS) da las mismas cajas y no es más rápido (medido en las fotos de
# calibración: con imágenes de 640 px, mover los datos a la GPU cuesta más de lo que ahorra).
DISPOSITIVO_YOLO = "cpu"

# Colores de las cajas, por turnos: dos cajas vecinas se distinguen aunque se solapen.
COLORES_CAJAS = (CIAN, MAGENTA, AMARILLO, VERDE, NARANJA)


class CajaYolo(NamedTuple):
    """Una detección tal como la da YOLO, en píxeles de la imagen de trabajo."""

    x1: float  # esquina superior izquierda
    y1: float
    x2: float  # esquina inferior derecha
    y2: float
    clase: str
    confianza: float


class Caja(BaseModel):
    """Una caja numerada, la unidad con la que el triaje forma los sujetos."""

    numero: int  # el que se dibuja y por el que la elige el triaje: 1, 2, … de izquierda a derecha
    # Esquinas como fracción del ancho y del alto: valen igual para la foto original que para la
    # de trabajo, y son lo que se guarda al anotar la calibración.
    x1: float
    y1: float
    x2: float
    y2: float
    # Evidencia: no se usan para medir ni las ve el triaje
    clase: str
    confianza: float


class Deteccion(BaseModel):
    """Las cajas de una foto y las dos imágenes que se dibujan con ellas."""

    cajas: list[Caja]  # vacía si YOLO no detecta nada por encima del umbral
    confianza_min: float
    ancho: int  # dimensiones de la foto original, en píxeles
    alto: int
    limpia_path: str  # imagen de trabajo sin marcas: la primera que ve el triaje
    cajas_path: str  # la misma, con las cajas numeradas: la segunda que ve el triaje
    verificacion_path: str  # la misma, con la clase y la confianza de cada caja


# --- Carga del modelo ---


def cargar_detector(ruta: Path = YOLO_PATH) -> YOLO:
    """YOLO11m con sus pesos. Fallo ruidoso si no están: ultralytics intentaría descargarlos.

    Los pesos no se versionan (ver memory-bank/contextoTecnico.md, con su MD5). Una descarga en
    silencio podría traer otra versión de los pesos y cambiar las cajas.
    """
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No existen los pesos de YOLO ({ruta}). Se copian aparte; no se descargan solos."
        )
    return YOLO(str(ruta))


@cache
def detector() -> YOLO:
    """El detector del sistema, cargado una sola vez por ejecución (la primera vez que se usa)."""
    return cargar_detector()


# --- Detección ---


def predecir(img_bgr: np.ndarray, confianza_min: float = CONFIANZA_MIN) -> list[CajaYolo]:
    """Cajas que YOLO detecta en la imagen con confianza ≥ confianza_min, en píxeles.

    ultralytics reduce la imagen a LADO_ENTRADA_YOLO, detecta, suprime los solapes y devuelve
    las cajas en píxeles de la imagen que recibe. La imagen se pasa en BGR, el orden de OpenCV,
    que es el que ultralytics espera de un array de numpy.
    """
    modelo = detector()
    resultado = modelo.predict(
        img_bgr,
        conf=confianza_min,
        iou=IOU_NMS,
        agnostic_nms=NMS_SIN_CLASE,
        imgsz=LADO_ENTRADA_YOLO,
        device=DISPOSITIVO_YOLO,
        verbose=False,
    )[0]
    esquinas = resultado.boxes.xyxy.tolist()
    confianzas = resultado.boxes.conf.tolist()
    clases = resultado.boxes.cls.tolist()
    return [
        CajaYolo(x1, y1, x2, y2, modelo.names[int(clase)], confianza)
        for (x1, y1, x2, y2), confianza, clase in zip(esquinas, confianzas, clases, strict=True)
    ]


def numerar(detecciones: list[CajaYolo], ancho: int, alto: int) -> list[Caja]:
    """Numera las cajas de izquierda a derecha, desde 1, y pasa sus esquinas a fracción.

    Se ordenan por el borde izquierdo (y, si coincide, por el superior), no por la confianza:
    así el número no le dice al triaje cuál es la caja más segura, y los números, que se dibujan
    en la esquina superior izquierda de cada caja, crecen de izquierda a derecha en la imagen.
    Dos cajas con las mismas esquinas no pueden sobrevivir a la supresión de solapes, así que
    el orden no depende de nada más.
    """
    ordenadas = sorted(detecciones, key=lambda d: (d.x1, d.y1, d.x2, d.y2))
    return [
        Caja(
            numero=numero,
            x1=d.x1 / ancho,
            y1=d.y1 / alto,
            x2=d.x2 / ancho,
            y2=d.y2 / alto,
            clase=d.clase,
            confianza=d.confianza,
        )
        for numero, d in enumerate(ordenadas, start=1)
    ]


# --- Herramienta ---


def detectar_cajas(ruta_imagen) -> Deteccion:
    """Detecta y numera las cajas de la foto, y guarda las dos imágenes que se dibujan con ellas."""
    original = cargar_imagen(ruta_imagen)
    alto, ancho = original.shape[:2]
    trabajo = reescalar(original)
    alto_t, ancho_t = trabajo.shape[:2]

    cajas = numerar(predecir(trabajo), ancho_t, alto_t)

    return Deteccion(
        cajas=cajas,
        confianza_min=CONFIANZA_MIN,
        ancho=ancho,
        alto=alto,
        limpia_path=guardar_limpia(ruta_imagen, trabajo),
        cajas_path=dibujar_cajas_numeradas(ruta_imagen, trabajo, cajas),
        verificacion_path=dibujar_verificacion(ruta_imagen, trabajo, cajas),
    )


def a_pixeles(caja: Caja, capa: CapaVerificacion) -> tuple[tuple, tuple]:
    """Esquinas de la caja en píxeles de la imagen de la capa."""
    esquina1 = (caja.x1 * capa.ancho, caja.y1 * capa.alto)
    esquina2 = (caja.x2 * capa.ancho, caja.y2 * capa.alto)
    return esquina1, esquina2


def color_caja(caja: Caja) -> tuple:
    """Color de la caja: los de COLORES_CAJAS, por turnos según su número."""
    return COLORES_CAJAS[(caja.numero - 1) % len(COLORES_CAJAS)]


def guardar_limpia(ruta_imagen, trabajo) -> str:
    """La imagen de trabajo tal cual: la foto que el triaje mira para decidir la organización y
    la perspectiva.

    Tiene el mismo tamaño que la de las cajas, así que cada caja señala el mismo contenido en
    las dos. Las cajas tapan parte de la foto y sus bordes rectos meterían ruido al juzgar la
    perspectiva; por eso el triaje recibe también la foto sin marcas.
    """
    return CapaVerificacion(ruta_imagen, "deteccion", trabajo).guardar("limpia")


def dibujar_cajas_numeradas(ruta_imagen, trabajo, cajas: list[Caja]) -> str:
    """La imagen que ve el triaje: cada caja con un trazo fino y su número, nada más.

    Sin clase ni confianza (ver el docstring del módulo) y sin ningún texto que tape la foto.
    Tiene el tamaño de la imagen de trabajo, para que cada caja señale el mismo contenido que
    la foto limpia.
    """
    capa = CapaVerificacion(ruta_imagen, "deteccion", trabajo)
    for caja in cajas:
        esquina1, esquina2 = a_pixeles(caja, capa)
        capa.rectangulo(esquina1, esquina2, color_caja(caja))
        capa.etiqueta(esquina1, str(caja.numero), color_caja(caja))
    return capa.guardar("cajas")


def dibujar_verificacion(ruta_imagen, trabajo, cajas: list[Caja]) -> str:
    """Las mismas cajas, con la clase de COCO y la confianza junto a cada número.

    El panel de texto se dibuja antes que las cajas, para que no tape ninguna etiqueta.
    """
    capa = CapaVerificacion(ruta_imagen, "deteccion", trabajo)
    capa.texto([(f"YOLO11m: {len(cajas)} cajas con confianza >= {CONFIANZA_MIN}", BLANCO)])
    for caja in cajas:
        esquina1, esquina2 = a_pixeles(caja, capa)
        capa.rectangulo(esquina1, esquina2, color_caja(caja))
        texto = f"{caja.numero} {caja.clase} {caja.confianza:.2f}"
        capa.etiqueta(esquina1, texto, color_caja(caja))
    return capa.guardar("deteccion")
