"""Utilidades compartidas por los tests: fotos de calibración y comprobaciones comunes."""

from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
DIR_CALIBRACION = RAIZ / "data" / "calibracion"


def fotos_calibracion() -> list[Path]:
    """Las fotos del conjunto de calibración, en orden.

    Nunca se usan las de `data/test/`: el conjunto de test está cerrado hasta la fase 3.
    """
    return sorted(DIR_CALIBRACION.glob("f*.jpg"))


def parametros_calibracion():
    """Lista para `pytest.mark.parametrize`: una entrada por foto, con su nombre como id.

    `data/` no está en git: si no hay fotos, devuelve un caso que se salta, para que pytest lo
    diga en el resumen en vez de no ejecutar nada sin avisar.
    """
    fotos = fotos_calibracion()
    if not fotos:
        sin_datos = pytest.mark.skip(reason=f"no hay fotos en {DIR_CALIBRACION}")
        return [pytest.param(None, marks=sin_datos)]
    return [pytest.param(ruta, id=ruta.name) for ruta in fotos]


def assert_fichero_valido(ruta, descripcion: str) -> None:
    """El fichero existe y no está vacío."""
    ruta = Path(ruta)
    assert ruta.is_file(), f"{descripcion} no se guardó en disco: {ruta}"
    assert ruta.stat().st_size > 0, f"{descripcion} está vacío: {ruta}"
