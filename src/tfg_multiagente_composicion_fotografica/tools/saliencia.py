"""Saliencia y equilibrio visual: dónde está el peso visual de la foto respecto al centro.

Publica una métrica global (ver memory-bank/metricas.md):
- `d_equilibrio`: distancia entre el centro de masa del mapa de saliencia y el centro del
  encuadre, como fracción de la diagonal. Siempre aplica y siempre es válida. Si no sale
  «equilibrado», el detalle dice hacia dónde está desplazado el peso visual.

Proceso:
    imagen de trabajo → mapa de saliencia por residuo espectral (Hou y Zhang, 2007)
    → centro de masa del mapa (momentos de la imagen)
    → distancia al centro del encuadre / diagonal

El mapa de saliencia marca las zonas que destacan del resto de la imagen: las que el ojo
mira primero. Su centro de masa es el «centro del peso visual» de la foto.
"""

import math

import cv2
import numpy as np
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.metricas import (
    InformeHerramienta,
    Metrica,
    medida,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    BLANCO,
    MAGENTA,
    CapaVerificacion,
)

# Direcciones del detalle: 8 sectores de 45° centrados en 0°, 45°, 90°… Los ángulos se miden
# como en matemáticas (0° a la derecha, 90° arriba, en sentido antihorario).
DIRECCIONES = (
    "hacia la derecha",
    "hacia arriba a la derecha",
    "hacia arriba",
    "hacia arriba a la izquierda",
    "hacia la izquierda",
    "hacia abajo a la izquierda",
    "hacia abajo",
    "hacia abajo a la derecha",
)
GRADOS_SECTOR_DIRECCION = 360 / len(DIRECCIONES)

# Verificación: cuánto pesa el mapa de calor frente a la foto al mezclarlos
OPACIDAD_MAPA = 0.5


class EvidenciaSaliencia(BaseModel):
    """Datos con los que un tercero puede rehacer la cuenta del equilibrio."""

    ancho: int  # dimensiones de la foto original, en píxeles
    alto: int
    # Centro de masa como fracción del ancho y del alto (0,5; 0,5 es el centro del encuadre):
    # así vale igual para la foto original que para la de trabajo.
    centro_masa: tuple[float, float]


# --- Cálculo ---


def comprobar_variacion(img_bgr: np.ndarray) -> None:
    """Falla si la imagen es uniforme.

    El residuo espectral normaliza el mapa al rango [0, 1]: en una imagen sin ninguna variación
    no hay nada que destaque y el mapa resultante es ruido numérico (un gris uniforme da un
    centro de masa en el centro, uno negro lo lleva casi a una esquina). Ninguna foto real es
    uniforme, así que es un error de entrada y no una medida.
    """
    gris = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    if gris.min() == gris.max():
        raise ValueError("La imagen es uniforme: no hay ninguna zona que destaque")


def mapa_saliencia(img_bgr: np.ndarray) -> np.ndarray:
    """Mapa de saliencia por residuo espectral, en coma flotante y con valores en [0, 1].

    Tiene el mismo alto y ancho que la imagen: cada píxel dice cuánto destaca esa zona.
    Se devuelve en float32, sin pasarlo a 8 bits.
    """
    detector = cv2.saliency.StaticSaliencySpectralResidual_create()
    exito, mapa_sal = detector.computeSaliency(img_bgr)
    if not exito:
        raise ValueError("OpenCV no pudo calcular el mapa de saliencia")
    return mapa_sal


def centro_de_masa(mapa: np.ndarray) -> tuple[float, float]:
    """Centro de masa del mapa, (x, y) en píxeles: la media de las posiciones ponderada por
    la saliencia de cada píxel.

    Con los momentos de la imagen: m00 es la masa total (la suma del mapa), y m10 y m01 son las
    sumas de x y de y ponderadas por la saliencia.
    """
    momentos = cv2.moments(mapa)
    # Sin masa no hay centro: se falla en vez de inventar un equilibrio perfecto.
    if momentos["m00"] == 0:
        raise ValueError("El mapa de saliencia no tiene masa: no hay centro de masa")
    x = momentos["m10"] / momentos["m00"]
    y = momentos["m01"] / momentos["m00"]
    return (x, y)


def distancia_al_centro(punto: tuple[float, float], ancho: int, alto: int) -> float:
    """Distancia del punto (en píxeles) al centro del encuadre, como fracción de la diagonal.

    Vale 0 en el centro y 0,5 en una esquina. Dividir por la diagonal hace que la cifra no
    dependa del tamaño de la foto.
    """
    distancia = math.hypot(punto[0] - ancho / 2, punto[1] - alto / 2)
    diagonal = math.hypot(ancho, alto)
    return distancia / diagonal


def direccion(dx: float, dy: float) -> str:
    """Hacia dónde apunta el desplazamiento (dx, dy), en coordenadas de la imagen.

    Uno de los textos de DIRECCIONES. En la imagen la y crece hacia ABAJO, así que un dy
    negativo es «hacia arriba». Un ángulo justo en el límite entre dos sectores va al sector
    siguiente en sentido antihorario (como `nombre_color` en luz_tono.py).
    """
    # Se invierte dy para medir el ángulo como en matemáticas (90° = arriba), en [0, 360).
    angulo = math.degrees(math.atan2(-dy, dx)) % 360
    # Cada sector está centrado en su ángulo: «derecha» va de -22,5° a 22,5°. Sumar medio
    # sector lo alinea con la división, y el % devuelve los ángulos cercanos a 360° a la derecha.
    sector = int((angulo + GRADOS_SECTOR_DIRECCION / 2) // GRADOS_SECTOR_DIRECCION)
    return DIRECCIONES[sector % len(DIRECCIONES)]


def medir_equilibrio(valor: float, dx: float, dy: float) -> Metrica:
    """`d_equilibrio` con su lectura; la dirección solo si no sale «equilibrado».

    Si el peso visual está en el centro, decir hacia dónde se desplaza no aporta nada (y con
    un desplazamiento casi nulo la dirección sería ruido).
    """
    metrica = medida("d_equilibrio", valor)
    if metrica.etiqueta == "equilibrado":
        return metrica
    return medida("d_equilibrio", valor, detalle=direccion(dx, dy))


# --- Herramienta ---


def analizar_saliencia(ruta_imagen) -> InformeHerramienta:
    """Mide el equilibrio visual de la foto y guarda su imagen de verificación."""
    original = cargar_imagen(ruta_imagen)
    alto, ancho = original.shape[:2]
    trabajo = reescalar(original)
    alto_t, ancho_t = trabajo.shape[:2]

    comprobar_variacion(trabajo)
    mapa = mapa_saliencia(trabajo)
    cx, cy = centro_de_masa(mapa)
    valor = distancia_al_centro((cx, cy), ancho_t, alto_t)
    metrica = medir_equilibrio(valor, cx - ancho_t / 2, cy - alto_t / 2)

    evidencia = EvidenciaSaliencia(ancho=ancho, alto=alto, centro_masa=(cx / ancho_t, cy / alto_t))
    verificacion_path = dibujar_verificacion(ruta_imagen, trabajo, mapa, (cx, cy), metrica)
    return InformeHerramienta(
        metricas=[metrica], evidencia=evidencia, verificacion_path=verificacion_path
    )


def dibujar_verificacion(ruta_imagen, trabajo, mapa, centro_masa, metrica: Metrica) -> str:
    """Mapa de saliencia como mapa de calor sobre la foto, y el desplazamiento del peso visual.

    - Mapa de calor: rojo donde la saliencia es alta, azul donde es baja.
    - Punto blanco: centro del encuadre. Punto magenta: centro de masa de la saliencia.
    - La línea entre los dos es lo que mide `d_equilibrio`.
    """
    calor = cv2.applyColorMap(np.round(mapa * 255).astype(np.uint8), cv2.COLORMAP_JET)
    mezcla = cv2.addWeighted(trabajo, 1 - OPACIDAD_MAPA, calor, OPACIDAD_MAPA, 0)
    capa = CapaVerificacion(ruta_imagen, "saliencia", mezcla)

    centro = (capa.ancho / 2, capa.alto / 2)
    capa.linea(centro, centro_masa, MAGENTA)
    capa.punto(centro, BLANCO, factor=1.5)
    capa.punto(centro_masa, MAGENTA, factor=2)

    lineas = [(f"{metrica.cita} -> {metrica.etiqueta}", BLANCO)]
    if metrica.detalle:
        lineas.append((f"peso visual {metrica.detalle}", BLANCO))
    x, y = centro_masa[0] / capa.ancho, centro_masa[1] / capa.alto
    lineas.append((f"centro de masa = ({x:.2f}, {y:.2f}) del encuadre", MAGENTA))
    capa.texto(lineas)
    return capa.guardar("saliencia")
