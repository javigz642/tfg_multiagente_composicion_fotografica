"""Carga de la imagen y espacio de trabajo común a las herramientas de visión.

Todas las herramientas miden sobre la imagen reducida de forma uniforme (el mismo factor en
x y en y) a un lado mayor fijo. Así, los umbrales en píxeles y la varianza del Laplaciano,
que depende de la resolución, significan lo mismo en todas las fotos; y al ser uniforme, los
ángulos de las líneas se conservan exactos.
"""

import cv2
import numpy as np

LADO_MAYOR_TRABAJO = 1024


def cargar_imagen(ruta) -> np.ndarray:
    """Lee la imagen en BGR (el orden de canales de OpenCV). Falla si no se puede leer."""
    img = cv2.imread(str(ruta))
    if img is None:
        raise ValueError(f"No se pudo leer la imagen: {ruta}")
    return img


def reescalar(img: np.ndarray) -> np.ndarray:
    """Reduce la imagen al lado mayor de trabajo. Las pequeñas no se amplían.

    INTER_AREA promedia al reducir: no inventa colores que no estaban, así que la media, la
    dispersión y los matices dominantes se conservan.
    """
    alto, ancho = img.shape[:2]
    escala = LADO_MAYOR_TRABAJO / max(alto, ancho)
    if escala >= 1.0:
        return img
    nuevo = (round(ancho * escala), round(alto * escala))
    return cv2.resize(img, nuevo, interpolation=cv2.INTER_AREA)
