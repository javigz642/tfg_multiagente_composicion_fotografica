"""Fixtures compartidas por los tests."""

from pathlib import Path

import pytest


@pytest.fixture
def borrar_verificaciones():
    """Lista en la que el test apunta las imágenes de verificación que genera.

    Las herramientas guardan siempre su verificación en `outputs/`. Las de las imágenes
    sintéticas no sirven para revisar nada, así que se borran al terminar el test.
    """
    generadas: list[str] = []
    yield generadas
    for ruta in generadas:
        Path(ruta).unlink(missing_ok=True)
