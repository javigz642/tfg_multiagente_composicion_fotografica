"""Tests de líneas y dirección: convergencia hacia un punto de fuga.

Van en el orden de las funciones del módulo: cada bloque comprueba una pieza, y los últimos
(lienzos sintéticos y fotos de calibración) la herramienta entera.
"""

import json
from math import hypot

import cv2
import numpy as np
import pytest
from ayudas import assert_fichero_valido, parametros_calibracion

from tfg_multiagente_composicion_fotografica.tools import lineas
from tfg_multiagente_composicion_fotografica.tools.imagen import LADO_MAYOR_TRABAJO
from tfg_multiagente_composicion_fotografica.tools.lineas import (
    DECIMALES_NULO,
    MIN_LINEAS_FUGA,
    MODELO_NULO_PATH,
    analizar_lineas,
    angulos_grados,
    cargar_modelo_nulo,
    detectar_segmentos,
    dif_angular,
    elegir_ganadora,
    estimar_punto_fuga,
    filtrar_fuga,
    hipotesis_fuga,
    medir_convergencia,
    preparar_segmentos,
    score_nulo,
    tabla_nulo,
    votar,
)

# Lienzo con el lado mayor igual al de trabajo: no se reescala, así que las coordenadas que se
# dibujan son las mismas que ve Hough.
ANCHO, ALTO = LADO_MAYOR_TRABAJO, 683
DIAGONAL = hypot(ANCHO, ALTO)

# Hough cuantiza theta a 1°: un error de 1° en un rayo de ~400 px mueve el cruce unos 7 px, el
# 0,7 % del ancho. 3 % deja holgura para el desenfoque y los dos bordes de cada trazo.
TOL_PUNTO_RELATIVO = 0.03


# --- Ayudas ---


def segmento_con_angulo(grados, x=0.0, y=0.0, largo=100.0):
    """Segmento [x1, y1, x2, y2] que sale de (x, y) con esa orientación (y crece hacia abajo)."""
    rad = np.radians(grados)
    return [x, y, x + largo * np.cos(rad), y + largo * np.sin(rad)]


def rayo(punto, grados, r_min, r_max):
    """Segmento sobre la recta que pasa por `punto`, entre las distancias r_min y r_max.

    Empieza a r_min del punto y no en él: si los rayos se tocaran, Canny vería una mancha en
    el cruce y el consenso se apoyaría en un artefacto del dibujo, no en la geometría.
    """
    rad = np.radians(grados)
    dx, dy = np.cos(rad), np.sin(rad)
    return [
        punto[0] + dx * r_min, punto[1] + dy * r_min,
        punto[0] + dx * r_max, punto[1] + dy * r_max,
    ]


def lienzo():
    """Fondo negro uniforme: sin bordes, así que sin segmentos espurios."""
    return np.zeros((ALTO, ANCHO, 3), dtype=np.uint8)


def trazar(img, segmento, grosor=3):
    """Línea blanca. Con grosor 3, Canny detecta sus dos bordes: dos segmentos paralelos."""
    x1, y1, x2, y2 = (round(v) for v in segmento)
    cv2.line(img, (x1, y1), (x2, y2), (255, 255, 255), grosor)


@pytest.fixture
def analizar(tmp_path, borrar_verificaciones):
    """Guarda un lienzo en disco, lo analiza y borra después su imagen de verificación."""

    def _analizar(nombre, img):
        ruta = tmp_path / f"{nombre}.png"
        cv2.imwrite(str(ruta), img)
        informe = analizar_lineas(ruta)
        borrar_verificaciones.append(informe.verificacion_path)
        return informe

    return _analizar


# --- Invariantes: se cumplen en cualquier imagen, sintética o real ---


def validar_informe(informe):
    """Todo lo publicado se puede recomputar desde la evidencia."""
    assert len(informe.metricas) == 1
    metrica = informe.metricas[0]
    ev = informe.evidencia
    assert metrica.id == "fuerza_convergencia"

    assert 0 <= ev.n_inliers <= ev.n_lineas_fuga <= ev.n_lineas
    esperado = ev.n_inliers / ev.n_lineas_fuga if ev.n_lineas_fuga else 0.0
    assert ev.score == pytest.approx(esperado, abs=1e-12), "score = n_inliers / n_lineas_fuga"
    assert ev.score_nulo == score_nulo(tabla_nulo(), ev.n_lineas_fuga)

    # La validez se rehace con dos números de la evidencia
    valida = (
        ev.n_lineas_fuga >= MIN_LINEAS_FUGA
        and round(ev.score, DECIMALES_NULO) > ev.score_nulo
    )
    assert metrica.valida == valida
    if valida:
        assert metrica.valor == pytest.approx(ev.score / ev.score_nulo)
        assert ev.punto_fuga is not None
    else:
        assert metrica.motivo
    if ev.n_lineas_fuga < MIN_LINEAS_FUGA:
        assert ev.punto_fuga is None

    assert ev.ancho > 0 and ev.alto > 0
    assert_fichero_valido(informe.verificacion_path, "La imagen de verificación")


# --- Detección de segmentos ---


def test_detectar_sin_bordes_da_array_vacio():
    segmentos = detectar_segmentos(lienzo())
    assert segmentos.shape == (0, 4)


def test_detectar_una_linea():
    img = lienzo()
    trazar(img, [100, 100, 900, 500])  # pendiente 0,5
    segmentos = detectar_segmentos(img)

    assert segmentos.ndim == 2 and segmentos.shape[1] == 4
    assert len(segmentos) >= 1
    assert np.issubdtype(segmentos.dtype, np.integer), "Hough devuelve píxeles enteros"
    dx = segmentos[:, 2] - segmentos[:, 0]
    dy = segmentos[:, 3] - segmentos[:, 1]
    assert np.allclose(dy / dx, 0.5, atol=0.03), "todos los segmentos siguen la línea dibujada"


# --- Ángulos y banda de fuga ---


def test_angulos_y_sus_convenciones():
    segmentos = np.array([
        [0, 0, 10, 0],    # horizontal
        [0, 0, 10, 10],   # baja hacia la derecha: positivo (y crece hacia abajo)
        [0, 10, 10, 0],   # sube hacia la derecha: negativo
        [10, 10, 0, 0],   # el mismo segmento recorrido al revés: mismo ángulo
        [0, 0, 0, 10],    # vertical: -90, dentro de [-90, 90)
    ], dtype=np.int32)
    np.testing.assert_allclose(angulos_grados(segmentos), [0.0, 45.0, -45.0, 45.0, -90.0])


def test_angulos_de_ningun_segmento():
    assert angulos_grados(np.empty((0, 4), dtype=np.int32)).shape == (0,)


def test_filtrar_fuga_se_queda_con_la_banda_en_orden():
    grados = [0.0, 10.0, 14.9, 15.1, 45.0, -45.0, 74.9, 75.1, 90.0, -30.0]
    segmentos = np.array([segmento_con_angulo(g) for g in grados])
    fuga = filtrar_fuga(segmentos)
    np.testing.assert_allclose(angulos_grados(fuga), [15.1, 45.0, -45.0, 74.9, -30.0])


def test_filtrar_fuga_sin_segmentos():
    assert filtrar_fuga(np.empty((0, 4), dtype=np.int32)).shape == (0, 4)


# --- Diferencia angular ---


@pytest.mark.parametrize("a, b, esperado", [
    (10.0, 40.0, 30.0),
    (179.0, 1.0, 2.0),  # el plegado: no son 178°
    (1.0, 179.0, 2.0),
    (-89.0, 89.0, 2.0),
    (0.0, 180.0, 0.0),  # la misma recta
    (0.0, 90.0, 90.0),  # el máximo posible
    (-45.0, 45.0, 90.0),
    (370.0, 10.0, 0.0),
])
def test_dif_angular(a, b, esperado):
    assert dif_angular(a, b) == pytest.approx(esperado)


def test_dif_angular_con_arrays():
    d = dif_angular(np.array([0.0, 45.0])[:, None], np.array([0.0, 90.0, 180.0])[None, :])
    np.testing.assert_allclose(d, [[0.0, 90.0, 0.0], [45.0, 45.0, 45.0]])


# --- Preparación de los segmentos ---


def test_preparar_segmentos():
    segmentos = np.array([[0, 0, 10, 10], [0, 10, 10, 0]], dtype=np.int32)
    rectas, medios, angulos, longitudes = preparar_segmentos(segmentos)

    assert rectas.shape == (2, 3) and rectas.dtype.kind == "f"
    # Cada recta pasa por los dos extremos de su segmento: a·x + b·y + c = 0
    for recta, (x1, y1, x2, y2) in zip(rectas, segmentos, strict=True):
        assert recta @ [x1, y1, 1.0] == pytest.approx(0.0, abs=1e-9)
        assert recta @ [x2, y2, 1.0] == pytest.approx(0.0, abs=1e-9)
    # El producto vectorial de las dos rectas es su cruce, en homogéneas
    x, y, w = np.cross(rectas[0], rectas[1])
    assert (x / w, y / w) == pytest.approx((5.0, 5.0))

    np.testing.assert_allclose(medios, [[5.0, 5.0], [5.0, 5.0]])
    np.testing.assert_allclose(angulos, [45.0, -45.0])
    np.testing.assert_allclose(longitudes, [hypot(10, 10), hypot(10, 10)])


# --- Hipótesis ---


def hipotesis_de(segmentos):
    rectas, _, angulos, longitudes = preparar_segmentos(np.array(segmentos, dtype=float))
    return hipotesis_fuga(rectas, angulos, longitudes, ANCHO, ALTO)


def test_hipotesis_de_dos_lineas_que_se_cruzan():
    # Las dos rectas pasan por (500, 300)
    puntos = hipotesis_de([[400, 200, 450, 250], [400, 400, 450, 350]])
    np.testing.assert_allclose(puntos, [[500.0, 300.0]], atol=1e-6)


def test_hipotesis_en_el_orden_de_los_pares():
    # Dos paralelas a 45° (su par no cuenta) y una a -45° que corta a las dos
    puntos = hipotesis_de([[100, 100, 200, 200], [100, 300, 200, 400], [600, 100, 500, 200]])
    np.testing.assert_allclose(puntos, [[350.0, 350.0], [250.0, 450.0]], atol=1e-6)


def test_sin_hipotesis_de_lineas_casi_paralelas():
    # 45° y 47°: difieren menos que UMBRAL_PAR_MIN_GRADOS (3°)
    puntos = hipotesis_de([segmento_con_angulo(45, 100, 100), segmento_con_angulo(47, 100, 300)])
    assert puntos.shape == (0, 2)


def test_sin_hipotesis_de_cruces_demasiado_lejanos():
    # 20° y 25°: se cortan hacia (-2830, -970), a casi 3 diagonales del centro
    puntos = hipotesis_de([segmento_con_angulo(20, 100, 100), segmento_con_angulo(25, 100, 400)])
    assert puntos.shape == (0, 2)


def test_hipotesis_solo_de_las_lineas_mas_largas(monkeypatch):
    largas = [[300, 100, 450, 250], [300, 500, 450, 350]]  # se cortan en (500, 300)
    corta = [segmento_con_angulo(30, 100, 500, largo=58)]  # corta a las dos dentro del límite
    assert len(hipotesis_de(largas + corta)) == 3

    monkeypatch.setattr(lineas, "MAX_LINEAS_HIPOTESIS", 2)
    np.testing.assert_allclose(hipotesis_de(corta + largas), [[500.0, 300.0]], atol=1e-6)


# --- Votación y ganadora ---


def test_votar_por_el_error_angular():
    # Desde (0, 0), el punto (100, 0) está a 0°. El umbral de 2° incluye el propio 2°.
    puntos = np.array([[100.0, 0.0]])
    medios = np.zeros((5, 2))
    angulos = np.array([0.0, 1.5, 2.0, 2.5, -1.5])
    inliers, error = votar(puntos, medios, angulos, diagonal=1000.0)

    assert inliers.shape == error.shape == (1, 5)
    assert inliers.tolist() == [[True, True, True, False, True]]
    np.testing.assert_allclose(error, [[0.0, 1.5, 2.0, 2.5, 1.5]], atol=1e-9)


def test_votar_detras_y_demasiado_cerca():
    puntos = np.array([[100.0, 0.0]])
    # La primera línea tiene el punto detrás (a 180°: es la misma recta, vota). La segunda lo
    # tiene a 5 px de su medio, menos que el 1 % de la diagonal: no vota.
    medios = np.array([[200.0, 0.0], [105.0, 0.0]])
    inliers, error = votar(puntos, medios, np.array([0.0, 0.0]), diagonal=1000.0)
    assert inliers.tolist() == [[True, False]]
    np.testing.assert_allclose(error, [[0.0, 0.0]], atol=1e-9)


def test_votar_da_una_fila_por_hipotesis_y_una_columna_por_linea():
    puntos = np.array([[100.0, 0.0], [0.0, 100.0]])
    medios = np.zeros((3, 2))
    inliers, _ = votar(puntos, medios, np.array([0.0, -90.0, 45.0]), diagonal=1000.0)
    assert inliers.tolist() == [[True, False, False], [False, True, False]]


def test_gana_la_mas_votada():
    inliers = np.array([[True, True, False], [True, True, True], [False, True, False]])
    ganadora = elegir_ganadora(inliers, np.zeros((3, 3)))
    assert ganadora == 1 and type(ganadora) is int


def test_empate_lo_decide_el_error_de_los_inliers():
    inliers = np.array([[True, True, False], [False, True, True]])
    # Fila 0: error de sus inliers 2,0 (el 90 no cuenta: esa línea no vota). Fila 1: 3,0.
    error = np.array([[1.0, 1.0, 90.0], [0.0, 1.5, 1.5]])
    assert elegir_ganadora(inliers, error) == 0


def test_empate_total_gana_la_primera():
    inliers = np.array([[True, False], [True, False], [True, False]])
    assert elegir_ganadora(inliers, np.ones((3, 2))) == 0


# --- La votación completa ---


def test_estimar_punto_fuga_con_rayos_exactos():
    punto = (600.0, 300.0)
    rayos = [rayo(punto, g, 100, 300) for g in (20, 35, 50, 65, -20, -40)]
    sueltas = [[100, 600, 200, 500], [900, 600, 950, 500]]  # no pasan por el punto
    resultado = estimar_punto_fuga(np.array(rayos + sueltas), ANCHO, ALTO)

    assert resultado["n_lineas"] == 8
    assert resultado["n_inliers"] == 6
    assert resultado["score"] == pytest.approx(6 / 8)
    assert resultado["punto_fuga"] == pytest.approx(punto, abs=1e-6)
    assert resultado["inliers"].tolist() == [True] * 6 + [False] * 2


def test_estimar_punto_fuga_sin_material():
    resultado = estimar_punto_fuga(np.array([rayo((600, 300), 30, 100, 300)]), ANCHO, ALTO)
    assert resultado["score"] == 0.0 and resultado["punto_fuga"] is None


# --- Modelo nulo y validez ---


def test_la_tabla_describe_a_este_estimador():
    tabla = cargar_modelo_nulo()
    assert tabla["rejilla_n"] == sorted(tabla["rejilla_n"])
    nulos = tabla["score_nulo"]
    assert all(a >= b for a, b in zip(nulos, nulos[1:], strict=False)), "envolvente monótona"


def test_sin_tabla_no_hay_validez(tmp_path):
    with pytest.raises(FileNotFoundError):
        cargar_modelo_nulo(tmp_path / "no_existe.json")


@pytest.mark.parametrize("clave, valor", [
    ("umbral_inlier_grados", 2.5),
    ("umbral_par_min_grados", 5.0),
    ("banda_angular_grados", [10.0, 75.0]),
])
def test_tabla_desincronizada(tmp_path, clave, valor):
    tabla = json.loads(MODELO_NULO_PATH.read_text(encoding="utf-8"))
    tabla["parametros"][clave] = valor
    ruta = tmp_path / "modelo_nulo.json"
    ruta.write_text(json.dumps(tabla), encoding="utf-8")
    with pytest.raises(ValueError, match=clave):
        cargar_modelo_nulo(ruta)


def test_tabla_con_mas_decimales_que_la_comparacion(tmp_path):
    tabla = json.loads(MODELO_NULO_PATH.read_text(encoding="utf-8"))
    tabla["score_nulo"][0] = 0.123456
    ruta = tmp_path / "modelo_nulo.json"
    ruta.write_text(json.dumps(tabla), encoding="utf-8")
    with pytest.raises(ValueError, match="decimales"):
        cargar_modelo_nulo(ruta)


def test_tabla_con_listas_de_distinta_longitud(tmp_path):
    tabla = json.loads(MODELO_NULO_PATH.read_text(encoding="utf-8"))
    tabla["score_nulo"].pop()
    ruta = tmp_path / "modelo_nulo.json"
    ruta.write_text(json.dumps(tabla), encoding="utf-8")
    with pytest.raises(ValueError, match="longitud"):
        cargar_modelo_nulo(ruta)


@pytest.mark.parametrize("n, esperado", [
    (0, 1.0),  # por debajo de la rejilla: el valor del extremo
    (2, 1.0),
    (20, 0.3),
    (22, 0.292),  # entre 20 (0,30) y 25 (0,28)
    (1000, 0.0958),  # por encima: el valor del extremo
])
def test_score_nulo(n, esperado):
    assert score_nulo(tabla_nulo(), n) == pytest.approx(esperado)


def test_pocas_lineas_no_es_medida():
    metrica = medir_convergencia(n_lineas=1, score=0.0, nulo=1.0)
    assert not metrica.valida and "pocas líneas" in metrica.motivo


def test_igual_que_el_azar_no_es_medida():
    """La comparación es estricta: igualar al azar no es converger."""
    metrica = medir_convergencia(n_lineas=10, score=0.5, nulo=0.5)
    assert not metrica.valida and "azar" in metrica.motivo


@pytest.mark.parametrize("n", [7, 11, 13, 14, 17, 18, 30, 160, 240])
def test_igualar_al_azar_no_pasa_por_el_redondeo_de_la_tabla(n):
    """En estos nodos, k/n exacto supera al nulo de la tabla solo porque la tabla redondea.

    Por ejemplo, 4/7 = 0,571429 frente a 0,5714: es el mismo score que el azar.
    """
    nulo = score_nulo(tabla_nulo(), n)
    score = round(nulo * n) / n
    assert score > nulo, "el caso de prueba tiene que ser el del redondeo"
    assert not medir_convergencia(n_lineas=n, score=score, nulo=nulo).valida


def test_un_voto_mas_que_el_azar_si_es_medida():
    nulo = score_nulo(tabla_nulo(), 7)
    assert medir_convergencia(n_lineas=7, score=5 / 7, nulo=nulo).valida


def test_fuerza_es_score_entre_nulo():
    metrica = medir_convergencia(n_lineas=24, score=10 / 24, nulo=0.18)
    assert metrica.valida
    assert metrica.valor == pytest.approx(10 / 24 / 0.18)
    assert metrica.cita == "[fuerza_convergencia = 2,3]"


# --- Lienzos sintéticos: la herramienta entera ---


def test_rayos_hacia_un_punto_conocido(analizar):
    """Cuatro rayos que salen del mismo punto: la medida es válida y recupera ese punto.

    El punto está descentrado a propósito: el centro podría coincidir por accidente con un fallo.
    """
    punto = (700.0, 250.0)
    img = lienzo()
    for grados in (25.0, 45.0, -25.0, -45.0):
        trazar(img, rayo(punto, grados, 70, 430))
    informe = analizar("rayos", img)
    validar_informe(informe)

    assert informe.metricas[0].valida, informe.metricas[0].motivo
    x, y = informe.evidencia.punto_fuga
    assert x == pytest.approx(punto[0] / ANCHO, abs=TOL_PUNTO_RELATIVO)
    assert y == pytest.approx(punto[1] / ALTO, abs=TOL_PUNTO_RELATIVO)


def test_lineas_paralelas_no_convergen(analizar):
    img = lienzo()
    for k in range(5):
        trazar(img, segmento_con_angulo(40, 100 + 150 * k, 100, largo=400))
    informe = analizar("paralelas", img)
    validar_informe(informe)

    assert informe.evidencia.n_lineas_fuga >= MIN_LINEAS_FUGA, "hay material, pero no converge"
    assert not informe.metricas[0].valida


def test_sin_lineas(analizar):
    informe = analizar("vacio", lienzo())
    validar_informe(informe)

    assert informe.evidencia.n_lineas == 0
    assert informe.evidencia.punto_fuga is None
    assert "pocas líneas" in informe.metricas[0].motivo


def test_horizontales_y_verticales_quedan_fuera_de_la_banda(analizar):
    img = lienzo()
    trazar(img, [100, 300, 900, 300])
    trazar(img, [500, 100, 500, 600])
    informe = analizar("cruz", img)
    validar_informe(informe)

    assert informe.evidencia.n_lineas > 0
    assert informe.evidencia.n_lineas_fuga == 0
    assert not informe.metricas[0].valida


def test_determinista_en_un_lienzo(analizar):
    img = lienzo()
    for grados in (25.0, 45.0, -25.0, -45.0):
        trazar(img, rayo((700.0, 250.0), grados, 70, 430))
    assert analizar("rayos", img).model_dump() == analizar("rayos", img).model_dump()


# --- Fotos reales del conjunto de calibración ---


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    informe = analizar_lineas(ruta)
    validar_informe(informe)

    # Determinismo (R4): la misma foto da exactamente el mismo informe
    repetido = analizar_lineas(ruta)
    assert repetido.model_dump() == informe.model_dump()
