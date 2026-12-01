"""Tests de luz y tono: exposición y esquema cromático."""

import cv2
import numpy as np
import pytest
from ayudas import assert_fichero_valido, parametros_calibracion

from tfg_multiagente_composicion_fotografica.metricas import FICHAS
from tfg_multiagente_composicion_fotografica.tools.luz_tono import (
    DECIMALES_MATIZ,
    PESO_MIN_MATIZ,
    RATIO_CROMATICO_MIN,
    UMBRAL_FUSION_MATIZ,
    analizar_luz_tono,
    calcular_spread,
    clasificar_esquema,
    dif_matiz,
    fusionar_matices,
    nombre_color,
    nombres_colores,
)

# Lienzo menor que el lado de trabajo: no se reescala y se mide exactamente lo que se pinta.
ANCHO, ALTO = 600, 400

# OpenCV guarda el matiz como grados/2 en 8 bits (pasos de 2°), y el centro de cada grupo se
# desplaza otro poco: 3° cubre las dos cosas.
TOL_MATIZ = 3.0

EXPOSICION = ("luminosidad_media", "contraste", "recorte_sombras", "recorte_luces")

# En un lienzo de 1 o 2 matices puros, k-means pide 5 grupos y avisa de que hay menos puntos
# distintos. Es lo esperado (los grupos vacíos se fusionan o se filtran por masa), así que el
# aviso se silencia solo en esos tests; en las fotos reales sigue apareciendo si ocurre.
POCOS_MATICES = pytest.mark.filterwarnings("ignore::sklearn.exceptions.ConvergenceWarning")


# --- Lienzos sintéticos ---


def lienzo_hsv(matices, anchos=None):
    """Bandas verticales de matiz puro (saturación y valor máximos), de izquierda a derecha.

    `anchos` son fracciones del ancho; por defecto, todas iguales.
    """
    anchos = anchos or [1 / len(matices)] * len(matices)
    img = np.zeros((ALTO, ANCHO, 3), dtype=np.uint8)
    x0 = 0
    for i, (matiz, fraccion) in enumerate(zip(matices, anchos, strict=True)):
        x1 = ANCHO if i == len(matices) - 1 else x0 + round(fraccion * ANCHO)
        parche = np.full((ALTO, x1 - x0, 3), (round(matiz / 2), 255, 255), dtype=np.uint8)
        img[:, x0:x1] = cv2.cvtColor(parche, cv2.COLOR_HSV2BGR)
        x0 = x1
    return img


def lienzo_gris(nivel):
    """Lienzo uniforme sin color."""
    return np.full((ALTO, ANCHO, 3), nivel, dtype=np.uint8)


def lienzo_mitades():
    """Mitad negra y mitad blanca: media 50, desviación 50 y la mitad recortada por cada lado."""
    img = np.zeros((ALTO, ANCHO, 3), dtype=np.uint8)
    img[:, ANCHO // 2:] = 255
    return img


def lienzo_poco_color(fraccion):
    """Gris con una banda de rojo puro que ocupa `fraccion` del ancho."""
    img = lienzo_gris(128)
    img[:, : round(fraccion * ANCHO)] = (0, 0, 255)
    return img


@pytest.fixture
def analizar(tmp_path, borrar_verificaciones):
    """Guarda un lienzo en disco, lo analiza y borra después su imagen de verificación."""

    def _analizar(nombre, img):
        ruta = tmp_path / f"{nombre}.png"
        cv2.imwrite(str(ruta), img)
        informe = analizar_luz_tono(ruta)
        borrar_verificaciones.append(informe.verificacion_path)
        return informe

    return _analizar


def por_id(informe):
    return {m.id: m for m in informe.metricas}


# --- Invariantes: se cumplen en cualquier imagen, sintética o real ---


def validar_informe(informe):
    metricas = por_id(informe)
    ev = informe.evidencia

    # Todas las métricas publicadas son válidas: la exposición siempre se puede medir, y el
    # esquema, cuando aplica, también.
    assert all(m.valida for m in informe.metricas)

    # Exposición: siempre está, y en su dominio
    assert set(EXPOSICION) <= metricas.keys()
    assert 0.0 <= metricas["luminosidad_media"].valor <= 100.0
    assert metricas["contraste"].valor >= 0.0
    sombras, luces = metricas["recorte_sombras"].valor, metricas["recorte_luces"].valor
    assert 0.0 <= sombras <= 100.0 and 0.0 <= luces <= 100.0
    assert sombras + luces <= 100.0 + 1e-9, "un píxel no puede estar recortado por los dos lados"

    # Aplicabilidad del color: se recomputa desde la evidencia
    assert 0.0 <= ev.ratio_cromatico <= 1.0
    assert ev.color_suficiente == (ev.ratio_cromatico >= RATIO_CROMATICO_MIN)
    assert ("esquema_cromatico" in metricas) == ev.color_suficiente

    if not ev.color_suficiente:
        assert ev.matices == [] and ev.pesos == [] and ev.spread == 0.0
        assert len(informe.metricas) == 4
    else:
        assert len(ev.matices) >= 1, "las masas suman 1: la mayor no puede bajar del mínimo"
        assert len(ev.pesos) == len(ev.matices)
        assert all(p >= PESO_MIN_MATIZ for p in ev.pesos)
        assert ev.pesos == sorted(ev.pesos, reverse=True)
        for matiz in ev.matices:
            assert 0.0 <= matiz < 360.0
            assert matiz == round(matiz, DECIMALES_MATIZ)
        if len(ev.matices) > 1:
            pares = dif_matiz(np.array(ev.matices)[:, None], np.array(ev.matices)[None, :])
            np.fill_diagonal(pares, np.inf)
            assert pares.min() >= UMBRAL_FUSION_MATIZ, "dos matices sin fusionar"
        # El spread, la etiqueta y el detalle se recomputan desde los matices publicados
        assert ev.spread == calcular_spread(ev.matices)
        esquema = metricas["esquema_cromatico"]
        assert esquema.valor == clasificar_esquema(ev.matices, ev.spread)
        assert esquema.detalle == nombres_colores(ev.matices)

    assert ev.ancho > 0 and ev.alto > 0
    assert_fichero_valido(informe.verificacion_path, "La imagen de verificación")


# --- Funciones del color ---


def test_dif_matiz_es_circular():
    assert dif_matiz(350.0, 10.0) == pytest.approx(20.0)
    assert dif_matiz(0.0, 180.0) == pytest.approx(180.0)


def test_fusionar_une_matices_cercanos_por_el_lado_corto():
    centros, masas = fusionar_matices([350.0, 4.0, 100.0], [0.4, 0.4, 0.2])
    assert len(centros) == 2
    assert dif_matiz(centros[0], 100.0) == pytest.approx(0.0)
    assert dif_matiz(centros[1], 357.0) == pytest.approx(0.0, abs=1e-9)
    assert masas[1] == pytest.approx(0.8)


@pytest.mark.parametrize("matiz, nombre", [
    (0.0, "rojo"),
    (14.9, "rojo"),
    (15.0, "naranja"),  # un límite va al sector siguiente
    (240.0, "azul"),
    (344.9, "rosa"),
    (345.0, "rojo"),
    (359.9, "rojo"),
])
def test_nombre_color(matiz, nombre):
    assert nombre_color(matiz) == nombre


def test_nombres_colores_une_en_orden_y_sin_repetir():
    assert nombres_colores([240.0]) == "azul"
    assert nombres_colores([0.0, 120.0, 240.0]) == "rojo, verde y azul"
    assert nombres_colores([20.0, 40.0, 240.0]) == "naranja y azul"


def test_las_etiquetas_del_esquema_estan_en_su_ficha():
    etiquetas = FICHAS["esquema_cromatico"].etiquetas
    casos = [([30.0], 0.0), ([20.0, 60.0], 40.0), ([30.0, 210.0], 180.0), ([0.0, 100.0], 100.0)]
    assert {clasificar_esquema(m, s) for m, s in casos} == set(etiquetas)


# --- Casos sintéticos: esquema cromático ---


@pytest.mark.parametrize("matices, esquema, spread", [
    pytest.param([30.0], "monocromático", 0.0, id="monocromatico"),
    pytest.param([20.0, 60.0], "análogo", 40.0, id="analogo"),
    pytest.param([30.0, 210.0], "complementario", 180.0, id="complementario"),
    pytest.param([0.0, 100.0], "otro", 100.0, id="otro"),
])
@POCOS_MATICES
def test_paleta(analizar, matices, esquema, spread):
    informe = analizar(f"paleta_{esquema}", lienzo_hsv(matices))
    validar_informe(informe)

    ev = informe.evidencia
    assert ev.ratio_cromatico > 0.99, "los matices puros no caen en el filtro de grises"
    assert por_id(informe)["esquema_cromatico"].valor == esquema
    assert len(ev.matices) == len(matices), f"se pintaron {matices} y salen {ev.matices}"
    for esperado in matices:
        assert any(dif_matiz(medido, esperado) <= TOL_MATIZ for medido in ev.matices)
    assert ev.spread == pytest.approx(spread, abs=2 * TOL_MATIZ)


@POCOS_MATICES
def test_detalle_nombra_los_colores_de_mas_a_menos_peso(analizar):
    informe = analizar("paleta_azul_naranja", lienzo_hsv([30.0, 240.0], anchos=[1 / 3, 2 / 3]))
    validar_informe(informe)
    assert por_id(informe)["esquema_cromatico"].detalle == "azul y naranja"


@pytest.mark.parametrize("fraccion, aplica", [
    pytest.param(0.10, False, id="poco_color"),
    pytest.param(0.25, True, id="color_suficiente"),
])
@POCOS_MATICES
def test_umbral_de_color(analizar, fraccion, aplica):
    """Por debajo del mínimo el esquema no se publica: no aplica (no es «no se pudo medir»)."""
    informe = analizar(f"color_{fraccion}", lienzo_poco_color(fraccion))
    validar_informe(informe)
    assert informe.evidencia.ratio_cromatico == pytest.approx(fraccion, abs=0.01)
    assert ("esquema_cromatico" in por_id(informe)) == aplica


def test_gris_sin_esquema_pero_con_exposicion(analizar):
    informe = analizar("gris", lienzo_gris(128))
    validar_informe(informe)
    assert informe.evidencia.ratio_cromatico == 0.0
    assert [m.id for m in informe.metricas] == list(EXPOSICION)
    assert por_id(informe)["contraste"].valor == pytest.approx(0.0, abs=1e-6)


# --- Casos sintéticos: exposición con valores conocidos ---


@pytest.mark.parametrize("img, media, contraste, sombras, luces", [
    pytest.param(lienzo_gris(0), 0.0, 0.0, 100.0, 0.0, id="negro"),
    pytest.param(lienzo_gris(255), 100.0, 0.0, 0.0, 100.0, id="blanco"),
    pytest.param(lienzo_mitades(), 50.0, 50.0, 50.0, 50.0, id="mitades"),
])
def test_exposicion(analizar, img, media, contraste, sombras, luces):
    informe = analizar("exposicion", img)
    validar_informe(informe)
    metricas = por_id(informe)
    assert metricas["luminosidad_media"].valor == pytest.approx(media, abs=0.01)
    assert metricas["contraste"].valor == pytest.approx(contraste, abs=0.01)
    assert metricas["recorte_sombras"].valor == pytest.approx(sombras, abs=0.01)
    assert metricas["recorte_luces"].valor == pytest.approx(luces, abs=0.01)


def test_citas_de_la_exposicion(analizar):
    """La cita lleva los decimales de la ficha y coma decimal."""
    informe = analizar("mitades", lienzo_mitades())
    assert [m.cita for m in informe.metricas] == [
        "[luminosidad_media = 50,0]",
        "[contraste = 50,0]",
        "[recorte_sombras = 50,00]",
        "[recorte_luces = 50,00]",
    ]


# --- Fotos reales del conjunto de calibración ---


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    informe = analizar_luz_tono(ruta)
    validar_informe(informe)

    # Determinismo (R4): la misma foto da exactamente el mismo informe
    repetido = analizar_luz_tono(ruta)
    assert repetido.model_dump() == informe.model_dump()
