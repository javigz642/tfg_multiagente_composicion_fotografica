"""Tests de la carga de la imagen y del espacio de trabajo."""

import numpy as np
import pytest
from PIL import Image

from tfg_multiagente_composicion_fotografica.tools.imagen import (
    LADO_MAYOR_TRABAJO,
    cargar_imagen,
    reescalar,
)

ORIENTACION_EXIF = 0x0112  # etiqueta EXIF de la orientación


def test_cargar_imagen_falla_si_no_se_puede_leer(tmp_path):
    falsa = tmp_path / "no_es_imagen.jpg"
    falsa.write_text("esto no es una imagen")
    with pytest.raises(ValueError, match="No se pudo leer"):
        cargar_imagen(falsa)


def test_cargar_imagen_aplica_la_orientacion_exif(tmp_path):
    # Los móviles guardan las fotos verticales en horizontal con la orientación 6 («girar 90°
    # al mostrarla»). Todas las herramientas, también la CNN, deben verla ya girada.
    exif = Image.Exif()
    exif[ORIENTACION_EXIF] = 6
    ruta = tmp_path / "vertical.jpg"
    Image.new("RGB", (300, 100), (128, 128, 128)).save(ruta, exif=exif)
    alto, ancho = cargar_imagen(ruta).shape[:2]
    assert (ancho, alto) == (100, 300)


def test_reescalar_reduce_al_lado_mayor_y_conserva_la_proporcion():
    img = np.zeros((1500, 3000, 3), dtype=np.uint8)
    alto, ancho = reescalar(img).shape[:2]
    assert ancho == LADO_MAYOR_TRABAJO
    assert alto == LADO_MAYOR_TRABAJO // 2


def test_reescalar_no_amplia_las_imagenes_pequenas():
    img = np.zeros((300, 400, 3), dtype=np.uint8)
    assert reescalar(img) is img
