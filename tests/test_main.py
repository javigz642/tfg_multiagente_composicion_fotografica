"""Tests de la validación de la imagen de entrada del Flow."""

import pytest
from PIL import Image

from tfg_multiagente_composicion_fotografica import main
from tfg_multiagente_composicion_fotografica.main import validar_ruta_imagen


def guardar_imagen(ruta, ancho=20, alto=10):
    """Imagen gris pequeña en disco: la validación lee su cabecera."""
    Image.new("RGB", (ancho, alto), (128, 128, 128)).save(ruta)
    return ruta


def test_acepta_imagen_existente_y_devuelve_ruta_absoluta(tmp_path):
    foto = guardar_imagen(tmp_path / "foto.JPG")
    ruta = validar_ruta_imagen(str(foto))
    assert ruta.is_absolute()
    assert ruta == foto.resolve()


def test_rechaza_ruta_inexistente(tmp_path):
    with pytest.raises(FileNotFoundError):
        validar_ruta_imagen(str(tmp_path / "no_existe.jpg"))


def test_rechaza_ruta_vacia():
    with pytest.raises(FileNotFoundError):
        validar_ruta_imagen("")


def test_rechaza_formato_no_admitido(tmp_path):
    documento = tmp_path / "foto.pdf"
    documento.write_bytes(b"")
    with pytest.raises(ValueError, match="Formato no admitido"):
        validar_ruta_imagen(str(documento))


def test_rechaza_fichero_que_no_es_una_imagen(tmp_path):
    falsa = tmp_path / "foto.jpg"
    falsa.write_bytes(b"esto no es una imagen")
    with pytest.raises(ValueError, match="No se pudo leer"):
        validar_ruta_imagen(str(falsa))


# --- Tamaño máximo ---
# El límite se baja de forma artificial para no crear imágenes de 80 MP en un test.


def test_rechaza_imagen_mayor_que_el_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LIMITE_MEGAPIXELES", 0.01)  # 10 000 píxeles
    foto = guardar_imagen(tmp_path / "foto.png", ancho=200, alto=100)  # 20 000
    with pytest.raises(ValueError, match="200x100"):
        validar_ruta_imagen(str(foto))


def test_acepta_imagen_justo_en_el_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LIMITE_MEGAPIXELES", 0.01)
    foto = guardar_imagen(tmp_path / "foto.png", ancho=100, alto=100)  # 10 000
    assert validar_ruta_imagen(str(foto)) == foto.resolve()


def test_rechaza_imagen_que_pil_no_quiere_abrir(tmp_path, monkeypatch):
    # PIL lanza DecompressionBombError con más del doble de MAX_IMAGE_PIXELS (unos 179 MP)
    foto = guardar_imagen(tmp_path / "foto.png", ancho=200, alto=100)  # 20 000
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 5000)
    with pytest.raises(ValueError, match="Redúcela"):
        validar_ruta_imagen(str(foto))
