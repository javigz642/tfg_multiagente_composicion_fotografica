"""Contexto de la escena y pesos W: qué tipo de foto es y qué dimensiones pesan más en ella.

Una CNN (ResNet18 ajustada con fine-tuning sobre el dataset EVA) clasifica la foto en uno de
cinco contextos: animal, arquitectura, paisaje, producto-still_life o retrato-humano. Si la
clase más probable no llega al umbral de confianza, la etiqueta es «otro».

La etiqueta selecciona una fila de los pesos W (`parametros/pesos_contextuales.json`): un peso
por dimensión del contrato, que ordena las dimensiones de la crítica. La fila de «otro» tiene
los cuatro pesos iguales.

Proceso:
    foto, leída con `cargar_imagen` como en el resto de herramientas (así la CNN la ve igual
    que ellas, también girada según su orientación EXIF)
    → preprocesado del entrenamiento: lado corto a 256 px, recorte central de 224 × 224 y
      normalización con la media y la desviación típica de ImageNet
    → ResNet18 → softmax → probabilidad de cada clase
    → la clase más probable, u «otro» si su confianza queda por debajo del umbral
    → fila de W de esa etiqueta

No publica métricas: el contexto no se cita en la crítica, la ordena. Su evidencia son las
probabilidades de las cinco clases y el umbral, con las que cualquiera puede rehacer la
etiqueta, así que no guarda imagen de verificación.
"""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from pydantic import BaseModel
from torch import nn
from torchvision import models, transforms

from tfg_multiagente_composicion_fotografica.metricas import DIMENSIONES, Dimension
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen

# La red y sus dos ficheros de configuración viven juntos: los pesos, el orden de las clases
# con el que se entrenó la última capa y el umbral de rechazo.
CARPETA_MODELO = Path(__file__).resolve().parents[3] / "models" / "clasificador_contexto"
PESOS_RED_PATH = CARPETA_MODELO / "pesos_fine_tuning_ligero.pt"
CLASES_PATH = CARPETA_MODELO / "class_to_idx.json"
UMBRAL_PATH = CARPETA_MODELO / "umbral.json"

PESOS_W_PATH = Path(__file__).resolve().parents[1] / "parametros" / "pesos_contextuales.json"

ETIQUETA_OTRO = "otro"  # etiqueta de rechazo: la red no está lo bastante segura

# Preprocesado con el que se entrenó la red (el estándar de ImageNet)
LADO_CORTO_RED = 256  # px del lado corto antes del recorte
LADO_ENTRADA_RED = 224  # px del lado del recorte cuadrado que recibe la red
MEDIA_IMAGENET = (0.485, 0.456, 0.406)  # por canal, en orden RGB
DESVIACION_IMAGENET = (0.229, 0.224, 0.225)

TOLERANCIA_SUMA_W = 1e-6  # una fila de W debe sumar 1 salvo el error de coma flotante


@dataclass(frozen=True)
class ClasificadorContexto:
    """La red cargada, con todo lo que hace falta para usarla."""

    red: nn.Module
    clases: tuple[str, ...]  # en el orden de las salidas de la red
    umbral: float  # por debajo de esta confianza, la etiqueta es «otro»
    dispositivo: torch.device


class Contexto(BaseModel):
    """Contexto de la escena y la fila de W que le corresponde."""

    etiqueta: str  # una de las clases de la red, u «otro»
    confianza: float  # probabilidad de la clase más probable, aunque la etiqueta sea «otro»
    pesos: dict[Dimension, float]  # fila de W de la etiqueta
    # Evidencia: con las probabilidades y el umbral cualquiera puede rehacer la etiqueta
    probabilidades: dict[str, float]
    umbral: float


# --- Carga de la red ---


def cargar_clases(ruta: Path = CLASES_PATH) -> tuple[str, ...]:
    """Nombres de las clases, en el orden de las salidas de la red.

    `class_to_idx.json` dice qué salida de la red corresponde a cada clase. Fallo ruidoso si
    los índices no son 0, 1, …, n − 1 o si una clase se llama como la etiqueta de rechazo: las
    probabilidades quedarían asignadas a la clase equivocada sin dar ningún síntoma.
    """
    class_to_idx = json.loads(ruta.read_text(encoding="utf-8"))
    clases = tuple(sorted(class_to_idx, key=class_to_idx.get))
    if [class_to_idx[clase] for clase in clases] != list(range(len(clases))):
        raise ValueError(
            f"{ruta.name}: los índices de las clases deben ser 0, 1, …, n − 1, sin huecos ni "
            f"repeticiones; son {class_to_idx}"
        )
    if ETIQUETA_OTRO in clases:
        raise ValueError(
            f"{ruta.name}: «{ETIQUETA_OTRO}» es la etiqueta de rechazo y no puede ser una clase "
            "de la red"
        )
    return clases


def cargar_umbral(ruta: Path = UMBRAL_PATH) -> float:
    """Confianza mínima para aceptar la clase más probable. Falla si no está entre 0 y 1."""
    umbral = json.loads(ruta.read_text(encoding="utf-8"))["umbral_otro"]
    if not 0 < umbral < 1:
        raise ValueError(f"{ruta.name}: el umbral debe estar entre 0 y 1; es {umbral}")
    return umbral


def elegir_dispositivo() -> torch.device:
    """La GPU si hay una (CUDA o, en el Mac, MPS); si no, la CPU."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def construir_red(n_clases: int) -> nn.Module:
    """ResNet18 con la última capa sustituida por una de n_clases salidas."""
    red = models.resnet18(weights=None)
    red.fc = nn.Linear(red.fc.in_features, n_clases)
    return red


@cache
def clasificador() -> ClasificadorContexto:
    """La red con sus pesos, sus clases y su umbral, cargada una sola vez por ejecución.

    Se carga la primera vez que se usa y no al importar el módulo.
    """
    clases = cargar_clases()
    dispositivo = elegir_dispositivo()
    red = construir_red(len(clases)).to(dispositivo)
    red.load_state_dict(torch.load(PESOS_RED_PATH, map_location=dispositivo))
    # Modo inferencia: la normalización por lotes usa las estadísticas aprendidas en el
    # entrenamiento, no las de la imagen que se clasifica.
    red.eval()
    return ClasificadorContexto(
        red=red, clases=clases, umbral=cargar_umbral(), dispositivo=dispositivo
    )


# --- Pesos W ---


def cargar_pesos(clases: tuple[str, ...], ruta: Path = PESOS_W_PATH) -> dict[str, dict[str, float]]:
    """Carga los pesos W y comprueba que cuadran con el contrato y con la red.

    Devuelve {etiqueta: {dimensión: peso}}. Fallo ruidoso si algo no cuadra: unas columnas
    desordenadas cambiarían el orden de la crítica sin dar ningún síntoma, y una etiqueta sin
    fila no puede caer en silencio a los pesos de «otro».
    """
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No existe el fichero de pesos W ({ruta}). Sin él no se puede ordenar la crítica, "
            "y no se sustituye por pesos uniformes."
        )
    datos = json.loads(ruta.read_text(encoding="utf-8"))

    if tuple(datos["columnas"]) != DIMENSIONES:
        raise ValueError(
            f"{ruta.name}: las columnas deben ser las dimensiones del contrato, en este orden: "
            f"{list(DIMENSIONES)}; son {datos['columnas']}"
        )

    esperadas = set(clases) | {ETIQUETA_OTRO}
    filas = set(datos["pesos"])
    if filas != esperadas:
        raise ValueError(
            f"{ruta.name}: las filas deben ser las clases de la red más «{ETIQUETA_OTRO}». "
            f"Faltan {sorted(esperadas - filas)}; sobran {sorted(filas - esperadas)}"
        )

    pesos = {}
    for etiqueta, fila in datos["pesos"].items():
        if len(fila) != len(DIMENSIONES):
            raise ValueError(
                f"{ruta.name}: la fila '{etiqueta}' tiene {len(fila)} pesos y hay "
                f"{len(DIMENSIONES)} dimensiones"
            )
        if any(not 0 <= peso <= 1 for peso in fila):
            raise ValueError(f"{ruta.name}: la fila '{etiqueta}' tiene pesos fuera de [0, 1]")
        if abs(sum(fila) - 1) > TOLERANCIA_SUMA_W:
            raise ValueError(f"{ruta.name}: la fila '{etiqueta}' suma {sum(fila)}, no 1")
        pesos[etiqueta] = dict(zip(DIMENSIONES, fila, strict=True))
    return pesos


@cache
def pesos_vigentes() -> dict[str, dict[str, float]]:
    """Los pesos W del sistema, cargados y comprobados una sola vez por ejecución."""
    return cargar_pesos(cargar_clases())


# --- Clasificación ---


def preparar_imagen(img_bgr: np.ndarray) -> torch.Tensor:
    """Convierte la foto en la entrada de la red: un tensor de forma (1, 3, 224, 224).

    Aplica el preprocesado con el que se entrenó la red, con las mismas transformaciones de
    torchvision. No se reimplementa a mano: cualquier detalle distinto (el redondeo del tamaño,
    la interpolación o el recorte) cambia los píxeles, y las probabilidades dejan de ser las que
    se evaluaron en EVA.

    1. De BGR (el orden de OpenCV) a RGB, como imagen de PIL, que es lo que reciben las
       transformaciones de torchvision.
    2. Lado corto a LADO_CORTO_RED px, conservando la proporción (Resize con un solo número).
    3. Cuadrado central de LADO_ENTRADA_RED px.
    4. Tensor con valores en [0, 1] y los canales primero, normalizado canal a canal con la
       media y la desviación típica de ImageNet.
    5. Dimensión del lote delante: la red recibe lotes de imágenes, aquí de una sola.
    """
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    img_pil = Image.fromarray(img_rgb)
    img_reducida = transforms.Resize(LADO_CORTO_RED)(img_pil)
    img_recortada = transforms.CenterCrop(LADO_ENTRADA_RED)(img_reducida)
    tensor = transforms.ToTensor()(img_recortada)
    tensor = transforms.Normalize(MEDIA_IMAGENET, DESVIACION_IMAGENET)(tensor)
    return tensor.unsqueeze(0)


def calcular_probabilidades(cnn: ClasificadorContexto, entrada: torch.Tensor) -> dict[str, float]:
    """Probabilidad de cada clase, {clase: probabilidad} en el orden de la red. Suman 1.

    1. La entrada se lleva al dispositivo de la red: los dos tienen que estar en el mismo.
    2. Se pasa por la red sin calcular gradientes: solo se clasifica, no se entrena.
    3. La red da un logit por clase, con forma (1, n_clases). Softmax sobre la dimensión de
       las clases (dim=1) los convierte en probabilidades, y [0] toma la única imagen del lote.
    4. Se devuelven floats de Python, no tensores, para guardarlos en `Contexto`.
    """
    entrada = entrada.to(cnn.dispositivo)
    with torch.no_grad():
        logits = cnn.red(entrada)
    probabilidades = torch.softmax(logits, dim=1)[0]
    return {clase: float(p) for clase, p in zip(cnn.clases, probabilidades, strict=True)}


def decidir_etiqueta(probabilidades: dict[str, float], umbral: float) -> tuple[str, float]:
    """Etiqueta del contexto y confianza (la probabilidad de la clase más probable).

    La confianza se devuelve también cuando la etiqueta es «otro»: dice cuánto le faltó a la
    red para decidirse. Una confianza igual al umbral se acepta, como en las escalas de lectura:
    el umbral pertenece a la etiqueta superior.

    `max` recorre el diccionario en el orden de la red y, si hay un empate, se queda con la
    primera clase: el resultado no depende del azar.
    """
    clase = max(probabilidades, key=probabilidades.get)
    confianza = probabilidades[clase]
    if confianza < umbral:
        return ETIQUETA_OTRO, confianza
    return clase, confianza


# --- Herramienta ---


def clasificar_contexto(ruta_imagen) -> Contexto:
    """Clasifica el contexto de la foto y le asigna su fila de pesos W."""
    cnn = clasificador()
    entrada = preparar_imagen(cargar_imagen(ruta_imagen))
    probabilidades = calcular_probabilidades(cnn, entrada)
    etiqueta, confianza = decidir_etiqueta(probabilidades, cnn.umbral)
    return Contexto(
        etiqueta=etiqueta,
        confianza=confianza,
        pesos=pesos_vigentes()[etiqueta],
        probabilidades=probabilidades,
        umbral=cnn.umbral,
    )
