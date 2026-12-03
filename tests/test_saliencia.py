"""Tests de saliencia y equilibrio visual."""

from math import cos, hypot, radians, sin

import cv2
import numpy as np
import pytest
from ayudas import assert_fichero_valido, parametros_calibracion

from tfg_multiagente_composicion_fotografica.tools.saliencia import (
    DIRECCIONES,
    analizar_saliencia,
    centro_de_masa,
    comprobar_variacion,
    direccion,
    distancia_al_centro,
    mapa_saliencia,
    medir_equilibrio,
)

# Lienzo menor que el lado de trabajo: no se reescala y se mide exactamente lo que se pinta.
ANCHO, ALTO = 600, 400
RADIO = 30


# --- Lienzos sintéticos ---


def lienzo_circulos(*centros):
    """Círculos blancos sobre fondo negro: cada uno es una zona que destaca."""
    img = np.zeros((ALTO, ANCHO, 3), dtype=np.uint8)
    for centro in centros:
        cv2.circle(img, centro, RADIO, (255, 255, 255), cv2.FILLED)
    return img


@pytest.fixture
def analizar(tmp_path, borrar_verificaciones):
    """Guarda un lienzo en disco, lo analiza y borra después su imagen de verificación."""

    def _analizar(nombre, img):
        ruta = tmp_path / f"{nombre}.png"
        cv2.imwrite(str(ruta), img)
        informe = analizar_saliencia(ruta)
        borrar_verificaciones.append(informe.verificacion_path)
        return informe

    return _analizar


# --- Invariantes: se cumplen en cualquier imagen, sintética o real ---


def validar_informe(informe):
    assert len(informe.metricas) == 1
    metrica = informe.metricas[0]
    ev = informe.evidencia

    # Siempre aplica y siempre es válida
    assert metrica.id == "d_equilibrio"
    assert metrica.valida
    # La mayor distancia posible al centro es la de una esquina: media diagonal
    assert 0.0 <= metrica.valor <= 0.5

    # La dirección solo se da si el peso visual no está en el centro
    if metrica.etiqueta == "equilibrado":
        assert metrica.detalle is None
    else:
        assert metrica.detalle in DIRECCIONES

    # La cuenta se rehace desde la evidencia, con las dimensiones de la original. La foto de
    # trabajo redondea su tamaño al reescalar: de ahí la tolerancia.
    x, y = ev.centro_masa
    assert 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0
    dx, dy = (x - 0.5) * ev.ancho, (y - 0.5) * ev.alto
    assert metrica.valor == pytest.approx(hypot(dx, dy) / hypot(ev.ancho, ev.alto), abs=1e-3)
    if metrica.detalle is not None:
        assert metrica.detalle == direccion(dx, dy)

    assert ev.ancho > 0 and ev.alto > 0
    assert_fichero_valido(informe.verificacion_path, "La imagen de verificación")


# --- Dirección ---


def desplazamiento(grados):
    """(dx, dy) en coordenadas de la imagen para un ángulo matemático (90° = arriba)."""
    return cos(radians(grados)), -sin(radians(grados))


@pytest.mark.parametrize("dx, dy, esperada", [
    (1, 0, "hacia la derecha"),
    (1, -1, "hacia arriba a la derecha"),
    (0, -1, "hacia arriba"),  # en la imagen, la y crece hacia abajo
    (-1, -1, "hacia arriba a la izquierda"),
    (-1, 0, "hacia la izquierda"),
    (-1, 1, "hacia abajo a la izquierda"),
    (0, 1, "hacia abajo"),
    (1, 1, "hacia abajo a la derecha"),
])
def test_direccion_de_los_8_sectores(dx, dy, esperada):
    assert direccion(dx, dy) == esperada


@pytest.mark.parametrize("grados, esperada", [
    (22.4, "hacia la derecha"),
    (22.6, "hacia arriba a la derecha"),
    (337.4, "hacia abajo a la derecha"),
    (337.6, "hacia la derecha"),  # el sector de la derecha cruza los 0°
    (-10.0, "hacia la derecha"),
])
def test_direccion_cerca_de_los_limites(grados, esperada):
    assert direccion(*desplazamiento(grados)) == esperada


def test_direccion_no_depende_de_la_longitud():
    assert direccion(0.001, -0.001) == direccion(500, -500) == "hacia arriba a la derecha"


# --- Centro de masa y distancia ---


def test_centro_de_masa_de_un_bloque():
    mapa = np.zeros((ALTO, ANCHO), dtype=np.float32)
    mapa[100:121, 400:451] = 1.0  # filas 100–120 y columnas 400–450: centro en (425, 110)
    assert centro_de_masa(mapa) == pytest.approx((425.0, 110.0))


def test_centro_de_masa_pondera_por_la_saliencia():
    mapa = np.zeros((ALTO, ANCHO), dtype=np.float32)
    mapa[200, 100] = 3.0
    mapa[200, 500] = 1.0  # tres veces menos peso: el centro queda a 1/4 del camino
    assert centro_de_masa(mapa) == pytest.approx((200.0, 200.0))


def test_centro_de_masa_de_un_mapa_uniforme_es_el_centro():
    # Los píxeles van de 0 a ANCHO - 1: el centro de sus posiciones es (ANCHO - 1) / 2
    mapa = np.ones((ALTO, ANCHO), dtype=np.float32)
    assert centro_de_masa(mapa) == pytest.approx(((ANCHO - 1) / 2, (ALTO - 1) / 2))


def test_centro_de_masa_falla_sin_masa():
    with pytest.raises(ValueError):
        centro_de_masa(np.zeros((ALTO, ANCHO), dtype=np.float32))


@pytest.mark.parametrize("punto, esperada", [
    ((ANCHO / 2, ALTO / 2), 0.0),
    ((0, 0), 0.5),
    ((ANCHO, ALTO), 0.5),
    ((ANCHO, ALTO / 2), (ANCHO / 2) / hypot(ANCHO, ALTO)),
])
def test_distancia_al_centro(punto, esperada):
    assert distancia_al_centro(punto, ANCHO, ALTO) == pytest.approx(esperada)


# --- Mapa de saliencia ---


def test_mapa_de_saliencia():
    img = lienzo_circulos((450, 200))
    mapa = mapa_saliencia(img)
    assert mapa.shape == (ALTO, ANCHO)
    assert mapa.dtype == np.float32
    assert 0.0 <= mapa.min() and mapa.max() <= 1.0
    # Determinismo (R4): el mismo mapa bit a bit
    assert np.array_equal(mapa, mapa_saliencia(img))


@pytest.mark.parametrize("nivel", [0, 128, 255])
def test_imagen_uniforme_falla(nivel):
    """Sin variación el residuo espectral da ruido: se rechaza la imagen."""
    with pytest.raises(ValueError, match="uniforme"):
        comprobar_variacion(np.full((ALTO, ANCHO, 3), nivel, dtype=np.uint8))


# --- Lectura ---


def test_equilibrado_no_lleva_direccion():
    metrica = medir_equilibrio(0.01, 1.0, 0.0)
    assert metrica.etiqueta == "equilibrado"
    assert metrica.detalle is None


def test_desplazado_lleva_direccion_y_cita():
    metrica = medir_equilibrio(0.2, -3.0, 0.0)
    assert metrica.etiqueta == "desplazado"
    assert metrica.detalle == "hacia la izquierda"
    assert metrica.cita == "[d_equilibrio = 0,200]"


# --- Casos sintéticos: la herramienta entera ---


@pytest.mark.parametrize("centros, etiqueta, detalle", [
    pytest.param([(300, 200)], "equilibrado", None, id="centro"),
    pytest.param([(150, 200), (450, 200)], "equilibrado", None, id="simetricos"),
    pytest.param([(500, 200)], "desplazado", "hacia la derecha", id="derecha"),
    pytest.param([(100, 70)], "desplazado", "hacia arriba a la izquierda", id="arriba_izq"),
    pytest.param([(300, 340)], "desplazado", "hacia abajo", id="abajo"),
])
def test_circulos(analizar, centros, etiqueta, detalle):
    informe = analizar("circulos", lienzo_circulos(*centros))
    validar_informe(informe)
    metrica = informe.metricas[0]
    assert metrica.etiqueta == etiqueta
    assert metrica.detalle == detalle


def test_un_circulo_desplazado_lleva_su_centro_de_masa(analizar):
    """El peso visual de un único círculo cae sobre el propio círculo."""
    informe = analizar("derecha", lienzo_circulos((500, 200)))
    x, y = informe.evidencia.centro_masa
    assert x == pytest.approx(500 / ANCHO, abs=0.05)
    assert y == pytest.approx(200 / ALTO, abs=0.05)


def test_imagen_uniforme_no_se_analiza(analizar):
    with pytest.raises(ValueError, match="uniforme"):
        analizar("gris", np.full((ALTO, ANCHO, 3), 128, dtype=np.uint8))


# --- Fotos reales del conjunto de calibración ---


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    informe = analizar_saliencia(ruta)
    validar_informe(informe)

    # Determinismo (R4): la misma foto da exactamente el mismo informe
    repetido = analizar_saliencia(ruta)
    assert repetido.model_dump() == informe.model_dump()
