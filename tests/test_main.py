"""Tests de la validación de la imagen de entrada del Flow."""

import pytest

from tfg_multiagente_composicion_fotografica.main import validar_ruta_imagen


def test_acepta_imagen_existente_y_devuelve_ruta_absoluta(tmp_path):
    foto = tmp_path / "foto.JPG"
    foto.write_bytes(b"")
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
