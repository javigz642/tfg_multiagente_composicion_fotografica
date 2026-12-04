"""Tests de los sujetos: colocación, espacio negativo y separación del fondo."""

import math
from functools import cache

import cv2
import numpy as np
import pytest
from ayudas import assert_fichero_valido, parametros_calibracion
from pydantic import ValidationError

from tfg_multiagente_composicion_fotografica.metricas import FICHAS, escalas_vigentes
from tfg_multiagente_composicion_fotografica.tools import sujetos as modulo
from tfg_multiagente_composicion_fotografica.tools.deteccion import numerar, predecir
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    MARGEN_FRONTERA,
    PUNTOS_FUERTES,
    RELLENO_MIN,
    SCORE_MIN,
    VAR_LAPLACIANO_MIN,
    CajaFraccion,
    SujetoAMedir,
    a_pixeles,
    analizar_sujetos,
    cargar_segmentador,
    centroide,
    indice_separacion,
    mascara_fiable,
    medir_separacion,
    medir_tercios,
    porcentaje_espacio_negativo,
    punto_fuerte_mas_cercano,
    relleno_caja,
    segmentar,
    union_mascaras,
    varianzas_detalle,
)

ANCHO, ALTO = 600, 400  # menor que el lado de trabajo: los lienzos no se reescalan
GRIS_FONDO = 128


def caja(x1, y1, x2, y2) -> CajaFraccion:
    """Caja a partir de sus esquinas en píxeles del lienzo."""
    return CajaFraccion(x1=x1 / ANCHO, y1=y1 / ALTO, x2=x2 / ANCHO, y2=y2 / ALTO)


def caja_centrada(cx, cy, lado=80) -> CajaFraccion:
    return caja(cx - lado / 2, cy - lado / 2, cx + lado / 2, cy + lado / 2)


def sujeto(*cajas, descripcion="el perro") -> SujetoAMedir:
    return SujetoAMedir(cajas=list(cajas), descripcion=descripcion)


def elipse(forma, caja_px) -> np.ndarray:
    """Máscara de la elipse inscrita en la caja (relleno ≈ π/4 ≈ 0,785: fiable)."""
    x1, y1, x2, y2 = caja_px
    mascara = np.zeros(forma, np.uint8)
    centro = (round((x1 + x2) / 2), round((y1 + y2) / 2))
    ejes = (round((x2 - x1) / 2), round((y2 - y1) / 2))
    cv2.ellipse(mascara, centro, ejes, 0, 0, 360, 1, cv2.FILLED)
    return mascara.astype(bool)


def sam_falso(scores=None, rellena_caja=False):
    """Sustituye a `segmentar`: la máscara de cada caja es su elipse inscrita (o la caja entera).

    `scores`: el score de cada caja, en el orden en que llegan; 0,95 si no se dan.
    """

    def _segmentar(img, cajas_px):
        resultados = []
        for i, caja_px in enumerate(cajas_px):
            if rellena_caja:
                mascara = np.zeros(img.shape[:2], bool)
                x1, y1, x2, y2 = (round(v) for v in caja_px)
                mascara[y1:y2, x1:x2] = True
            else:
                mascara = elipse(img.shape[:2], caja_px)
            resultados.append((mascara, scores[i] if scores else 0.95))
        return resultados

    return _segmentar


def lienzo(*texturas) -> np.ndarray:
    """Gris uniforme con ruido fuerte dentro de la elipse de cada caja de `texturas`."""
    img = np.full((ALTO, ANCHO, 3), GRIS_FONDO, np.uint8)
    rng = np.random.default_rng(0)
    for caja_fraccion in texturas:
        dentro = elipse((ALTO, ANCHO), a_pixeles(caja_fraccion, ANCHO, ALTO))
        ruido = rng.integers(40, 216, size=(ALTO, ANCHO), dtype=np.uint8)
        img[dentro] = ruido[dentro][:, None]
    return img


@pytest.fixture
def analizar(tmp_path, monkeypatch, borrar_verificaciones):
    """Guarda el lienzo, analiza con el SAM falso y borra después la imagen de verificación."""

    def _analizar(sujetos, img=None, **opciones_sam):
        ruta = tmp_path / "lienzo.png"
        cv2.imwrite(str(ruta), lienzo() if img is None else img)
        monkeypatch.setattr(modulo, "segmentar", sam_falso(**opciones_sam))
        informe = analizar_sujetos(ruta, sujetos)
        borrar_verificaciones.append(informe.verificacion_path)
        return informe

    return _analizar


def por_id(informe) -> dict:
    return {m.id: m for m in informe.metricas}


# --- Invariantes: se cumplen en cualquier imagen, sintética o real ---


def validar_informe(informe, sujetos):
    n = len(sujetos)
    ids_esperados = [
        f"{nombre}_s{i}"
        for i in range(1, n + 1)
        for nombre in ("d_tercios", "d_centro", "separacion_detalle")
    ] + ["espacio_negativo"]
    assert [m.id for m in informe.metricas] == ids_esperados

    ev = informe.evidencia
    assert [s.sujeto for s in ev.sujetos] == list(range(1, n + 1))
    assert 0.0 <= ev.cobertura_total <= 1.0
    metricas = por_id(informe)
    for s, sujeto_pedido in zip(ev.sujetos, sujetos, strict=True):
        assert len(s.cajas) == len(sujeto_pedido.cajas)
        assert s.fiable == (bool(s.cajas) and all(c.fiable for c in s.cajas))
        # Las métricas de colocación son válidas justo cuando la máscara es fiable
        assert metricas[f"d_tercios_s{s.sujeto}"].valida == s.fiable
        assert metricas[f"d_centro_s{s.sujeto}"].valida == s.fiable
        if not s.fiable:
            assert not metricas[f"separacion_detalle_s{s.sujeto}"].valida
        if s.ancla is not None:
            assert 0.0 <= s.ancla[0] <= 1.0 and 0.0 <= s.ancla[1] <= 1.0
            assert 0.0 < s.cobertura <= 1.0

    espacio = metricas["espacio_negativo"]
    assert espacio.valida == all(s.fiable for s in ev.sujetos)
    if espacio.valida:
        assert espacio.valor == pytest.approx(100 * (1 - ev.cobertura_total))
    for metrica in informe.metricas:
        assert (metrica.motivo is None) == metrica.valida
    assert_fichero_valido(informe.verificacion_path, "La imagen de verificación")


# --- Entrada ---


@pytest.mark.parametrize("esquinas", [
    (0.5, 0.1, 0.5, 0.9),  # sin ancho
    (0.6, 0.1, 0.4, 0.9),  # al revés
    (-0.1, 0.1, 0.4, 0.9),  # se sale por la izquierda
    (0.1, 0.1, 0.4, 1.1),  # se sale por abajo
])
def test_caja_fuera_de_la_foto_o_sin_area_falla(esquinas):
    x1, y1, x2, y2 = esquinas
    with pytest.raises(ValidationError):
        CajaFraccion(x1=x1, y1=y1, x2=x2, y2=y2)


def test_sujeto_sin_descripcion_falla():
    with pytest.raises(ValidationError):
        SujetoAMedir(cajas=[], descripcion="")


@pytest.mark.parametrize("n", [0, 4])
def test_hacen_falta_de_1_a_3_sujetos(tmp_path, n):
    with pytest.raises(ValueError, match="de 1 a 3"):
        analizar_sujetos(tmp_path / "no_hace_falta.png", [sujeto() for _ in range(n)])


def test_a_pixeles():
    assert a_pixeles(caja(60, 100, 300, 400), ANCHO, ALTO) == pytest.approx((60, 100, 300, 400))


# --- Segmentación (sin cargar SAM) ---


def test_cargar_segmentador_sin_pesos_falla(tmp_path):
    with pytest.raises(FileNotFoundError, match="pesos de SAM"):
        cargar_segmentador(tmp_path / "no_existe.pt")


def test_segmentar_sin_cajas_no_carga_sam(monkeypatch):
    def no_cargar():
        raise AssertionError("No debería cargar SAM sin cajas")

    monkeypatch.setattr(modulo, "segmentador", no_cargar)
    assert segmentar(np.zeros((ALTO, ANCHO, 3), np.uint8), []) == []


# --- relleno_caja ---


def test_relleno_de_media_caja():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[100:200, 100:150] = True  # 100 × 50 dentro de una caja de 100 × 100
    assert relleno_caja(mascara, (100, 100, 200, 200)) == pytest.approx(0.5)


def test_relleno_cuenta_lo_que_se_sale_de_la_caja():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[100:200, 100:300] = True  # el doble del área de la caja
    assert relleno_caja(mascara, (100, 100, 200, 200)) == pytest.approx(2.0)


def test_relleno_con_esquinas_no_enteras():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[0, 0:5] = True  # 5 píxeles en una caja de 2,5 × 4 = 10
    assert relleno_caja(mascara, (0.0, 0.0, 2.5, 4.0)) == pytest.approx(0.5)


def test_relleno_de_una_mascara_vacia():
    relleno = relleno_caja(np.zeros((ALTO, ANCHO), bool), (10, 10, 50, 50))
    assert relleno == 0.0
    assert isinstance(relleno, float)


# --- union_mascaras ---


def test_union_de_dos_mascaras_que_se_solapan():
    a = np.zeros((ALTO, ANCHO), bool)
    b = np.zeros((ALTO, ANCHO), bool)
    a[0:10, 0:10] = True  # 100 píxeles
    b[5:15, 5:15] = True  # 100 píxeles, 25 en común con a
    union = union_mascaras([a, b], (ALTO, ANCHO))
    assert union.dtype == bool
    assert np.count_nonzero(union) == 175
    assert union[0, 0] and union[14, 14] and not union[0, 14]


def test_union_de_ninguna_mascara_esta_vacia():
    union = union_mascaras([], (ALTO, ANCHO))
    assert union.shape == (ALTO, ANCHO)
    assert union.dtype == bool
    assert not union.any()


def test_union_no_modifica_las_mascaras():
    a = np.zeros((ALTO, ANCHO), bool)
    b = np.zeros((ALTO, ANCHO), bool)
    a[0:10, 0:10] = True
    b[50:60, 50:60] = True
    copia_a, copia_b = a.copy(), b.copy()
    union_mascaras([a, b], (ALTO, ANCHO))
    assert np.array_equal(a, copia_a) and np.array_equal(b, copia_b)


# --- centroide ---


def test_centroide_de_un_rectangulo():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[40:60, 10:30] = True  # columnas 10…29 y filas 40…59
    assert centroide(mascara) == pytest.approx((19.5, 49.5))


def test_centroide_de_un_pixel():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[3, 7] = True
    assert centroide(mascara) == pytest.approx((7.0, 3.0))


def test_centroide_de_dos_bloques_iguales_queda_entre_los_dos():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[100:120, 100:120] = True
    mascara[100:120, 300:320] = True
    assert centroide(mascara) == pytest.approx((209.5, 109.5))


def test_centroide_pondera_por_el_area():
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[0:10, 0:30] = True  # 300 píxeles, centro en x = 14,5
    mascara[0:10, 100:110] = True  # 100 píxeles, centro en x = 104,5
    x, _ = centroide(mascara)
    assert x == pytest.approx((300 * 14.5 + 100 * 104.5) / 400)


def test_centroide_de_una_mascara_vacia_falla():
    with pytest.raises(ValueError):
        centroide(np.zeros((ALTO, ANCHO), bool))


# --- punto_fuerte_mas_cercano ---


@pytest.mark.parametrize("indice", range(4))
def test_sobre_cada_punto_fuerte(indice):
    _, fx, fy = PUNTOS_FUERTES[indice]
    assert punto_fuerte_mas_cercano((fx * ANCHO, fy * ALTO), ANCHO, ALTO) == (
        indice, pytest.approx(0.0, abs=1e-12)
    )


@pytest.mark.parametrize("punto, indice", [
    ((10, 10), 0),
    ((590, 10), 1),
    ((10, 390), 2),
    ((590, 390), 3),
    ((260, 190), 0),  # justo al lado del centro, hacia arriba a la izquierda
    ((340, 210), 3),
])
def test_elige_el_punto_fuerte_mas_cercano(punto, indice):
    assert punto_fuerte_mas_cercano(punto, ANCHO, ALTO)[0] == indice


def test_la_distancia_es_fraccion_de_la_diagonal():
    # De la esquina (0, 0) al punto fuerte superior izquierdo hay un tercio de la diagonal
    indice, distancia = punto_fuerte_mas_cercano((0, 0), ANCHO, ALTO)
    assert indice == 0
    assert distancia == pytest.approx(1 / 3)


def test_el_centro_esta_a_un_sexto_de_la_diagonal_de_cualquier_punto_fuerte():
    # Los cuatro empatan; en coma flotante el empate no es exacto, así que no se mira el índice
    # (un sujeto centrado sale «lejos» y no lleva el punto fuerte en el detalle)
    _, distancia = punto_fuerte_mas_cercano((ANCHO / 2, ALTO / 2), ANCHO, ALTO)
    assert distancia == pytest.approx(1 / 6)


# --- porcentaje_espacio_negativo ---


@pytest.mark.parametrize("filas, esperado", [(0, 100.0), (100, 75.0), (400, 0.0)])
def test_espacio_negativo(filas, esperado):
    union = np.zeros((ALTO, ANCHO), bool)
    union[:filas] = True
    valor = porcentaje_espacio_negativo(union)
    assert valor == pytest.approx(esperado)
    assert isinstance(valor, float)


# --- varianzas_detalle ---


def gris(valor=100) -> np.ndarray:
    return np.full((ALTO, ANCHO, 3), valor, np.uint8)


def rectangulo(x1, y1, x2, y2) -> np.ndarray:
    mascara = np.zeros((ALTO, ANCHO), bool)
    mascara[y1:y2, x1:x2] = True
    return mascara


def test_sin_detalle_las_dos_varianzas_son_cero():
    figura = rectangulo(100, 100, 300, 300)
    assert varianzas_detalle(gris(), figura, ~figura) == (0.0, 0.0)


def test_el_margen_descarta_el_borde_del_sujeto():
    # Sujeto con textura sobre fondo liso: en el fondo, el Laplaciano solo responde junto al
    # borde del sujeto, y esa franja se descuenta.
    img = gris()
    figura = rectangulo(100, 100, 300, 300)
    ruido = np.random.default_rng(1).integers(40, 216, size=(ALTO, ANCHO), dtype=np.uint8)
    img[figura] = ruido[figura][:, None]
    var_figura, var_fondo = varianzas_detalle(img, figura, ~figura)
    assert var_figura > VAR_LAPLACIANO_MIN
    assert var_fondo == 0.0


def test_fondo_con_textura_y_sujeto_liso():
    img = gris()
    figura = rectangulo(100, 100, 300, 300)
    ruido = np.random.default_rng(2).integers(40, 216, size=(ALTO, ANCHO), dtype=np.uint8)
    img[~figura] = ruido[~figura][:, None]
    var_figura, var_fondo = varianzas_detalle(img, figura, ~figura)
    assert var_figura == 0.0
    assert var_fondo > VAR_LAPLACIANO_MIN


def test_varianza_exacta_de_un_punto_brillante():
    # Un punto de altura a sobre un sujeto liso: el Laplaciano (núcleo de 3 × 3, en coma
    # flotante) vale −4a en el punto y a en sus 4 vecinos; su media es 0 y su varianza,
    # (16a² + 4a²) / N, con N los píxeles del sujeto después de descontar el margen.
    a = 50
    img = gris(100)
    img[200, 200] = 100 + a
    figura = rectangulo(100, 100, 300, 300)  # 200 × 200
    margen = int(min(ALTO, ANCHO) * MARGEN_FRONTERA)
    n = (200 - 2 * margen) ** 2
    var_figura, var_fondo = varianzas_detalle(img, figura, ~figura)
    assert var_figura == pytest.approx(20 * a**2 / n, rel=1e-9)
    assert var_fondo == 0.0


def test_si_el_margen_vacia_una_region_se_mide_sin_margen():
    # Un sujeto de 3 × 3 desaparece al erosionarlo: se miden las dos regiones sin margen, así
    # que el fondo incluye el borde del sujeto, donde el Laplaciano no es 0.
    img = gris(100)
    figura = rectangulo(200, 200, 203, 203)
    img[figura] = 200
    var_figura, var_fondo = varianzas_detalle(img, figura, ~figura)
    assert math.isfinite(var_figura)
    assert var_fondo > 0.0


def test_las_varianzas_son_float():
    figura = rectangulo(100, 100, 300, 300)
    var_figura, var_fondo = varianzas_detalle(gris(), figura, ~figura)
    assert isinstance(var_figura, float) and isinstance(var_fondo, float)


# --- indice_separacion ---


@pytest.mark.parametrize("var_figura, var_fondo, esperado", [
    (3.0, 1.0, 0.5),
    (1.0, 3.0, -0.5),
    (2.0, 2.0, 0.0),
    (5.0, 0.0, 1.0),
    (0.0, 5.0, -1.0),
])
def test_indice_separacion(var_figura, var_fondo, esperado):
    valor = indice_separacion(var_figura, var_fondo)
    assert valor == pytest.approx(esperado)
    assert isinstance(valor, float)


def test_indice_separacion_sin_detalle_falla():
    with pytest.raises(ValueError):
        indice_separacion(0.0, 0.0)


# --- Métricas sueltas ---


def test_tercios_cerca_lleva_el_punto_fuerte_en_el_detalle():
    cerca = escalas_vigentes().escalas["d_tercios"].umbrales[0]  # primer valor de «cerca»
    metrica = medir_tercios(1, 3, cerca)
    assert metrica.etiqueta == "cerca"
    assert metrica.detalle == "punto fuerte inferior derecho"


def test_tercios_lejos_no_lleva_detalle():
    lejos = escalas_vigentes().escalas["d_tercios"].umbrales[1]
    metrica = medir_tercios(1, 0, lejos)
    assert metrica.etiqueta == "lejos"
    assert metrica.detalle is None


def test_separacion_sin_fondo_no_se_mide():
    metrica = medir_separacion(2, sujeto(), None, None)
    assert not metrica.valida
    assert metrica.id == "separacion_detalle_s2"
    assert "toda la foto" in metrica.motivo


# --- La herramienta, con un SAM falso ---


def test_sujeto_sobre_un_punto_fuerte(analizar):
    _, fx, fy = PUNTOS_FUERTES[0]
    pedidos = [sujeto(caja_centrada(fx * ANCHO, fy * ALTO))]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)

    metricas = por_id(informe)
    assert metricas["d_tercios_s1"].etiqueta == "sobre un punto fuerte"
    assert metricas["d_tercios_s1"].detalle == "punto fuerte superior izquierdo"
    assert metricas["d_centro_s1"].etiqueta == "no centrado"
    assert metricas["d_centro_s1"].valor == pytest.approx(1 / 6, abs=0.005)
    assert informe.evidencia.sujetos[0].punto_fuerte == pytest.approx((1 / 3, 1 / 3))


def test_sujeto_centrado(analizar):
    pedidos = [sujeto(caja_centrada(ANCHO / 2, ALTO / 2))]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)

    metricas = por_id(informe)
    assert metricas["d_centro_s1"].etiqueta == "centrado"
    assert metricas["d_tercios_s1"].etiqueta == "lejos"
    assert metricas["d_tercios_s1"].detalle is None
    assert informe.evidencia.sujetos[0].ancla == pytest.approx((0.5, 0.5), abs=0.005)


def test_sujeto_con_textura_sobre_fondo_liso(analizar):
    caja_sujeto = caja_centrada(200, 200, lado=150)
    informe = analizar([sujeto(caja_sujeto)], img=lienzo(caja_sujeto))
    separacion = por_id(informe)["separacion_detalle_s1"]
    assert separacion.etiqueta == "sujeto con más detalle"
    assert separacion.valor == pytest.approx(1.0)


def test_sin_textura_la_separacion_no_se_mide(analizar):
    informe = analizar([sujeto(caja_centrada(200, 200), descripcion="la taza")])
    metricas = por_id(informe)
    assert metricas["d_tercios_s1"].valida  # la colocación sí
    separacion = metricas["separacion_detalle_s1"]
    assert not separacion.valida
    assert "la taza" in separacion.motivo
    assert "detalle suficiente" in separacion.motivo


def test_espacio_negativo_de_un_sujeto(analizar):
    caja_sujeto = caja_centrada(300, 200, lado=200)
    informe = analizar([sujeto(caja_sujeto)])
    elipse_sujeto = elipse((ALTO, ANCHO), a_pixeles(caja_sujeto, ANCHO, ALTO))
    cobertura = np.count_nonzero(elipse_sujeto) / elipse_sujeto.size
    assert informe.evidencia.cobertura_total == pytest.approx(cobertura)
    assert por_id(informe)["espacio_negativo"].valor == pytest.approx(100 * (1 - cobertura))


def test_sujeto_sin_caja(analizar):
    pedidos = [sujeto(descripcion="el faro")]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)

    assert not any(m.valida for m in informe.metricas)
    for metrica in informe.metricas:
        assert "detector no reconoce" in metrica.motivo
        assert "el faro" in metrica.motivo
    ev = informe.evidencia.sujetos[0]
    assert ev.ancla is None and ev.cobertura is None and ev.var_figura is None
    assert informe.evidencia.cobertura_total == 0.0


def test_score_bajo_no_es_fiable_pero_deja_evidencia(analizar):
    pedidos = [sujeto(caja_centrada(200, 200))]
    informe = analizar(pedidos, scores=[0.5])
    validar_informe(informe, pedidos)

    assert not any(m.valida for m in informe.metricas)
    assert "silueta" in por_id(informe)["d_tercios_s1"].motivo
    ev = informe.evidencia.sujetos[0]
    assert ev.cajas[0].score == 0.5
    assert not ev.cajas[0].fiable
    assert ev.ancla is not None  # la evidencia se calcula igual


def test_mascara_que_llena_la_caja_es_fiable(analizar):
    # Sin tope de relleno: un primer plano llena su caja con una máscara correcta
    pedidos = [sujeto(caja_centrada(200, 200))]
    informe = analizar(pedidos, rellena_caja=True)
    validar_informe(informe, pedidos)
    assert informe.evidencia.sujetos[0].cajas[0].relleno == pytest.approx(1.0)
    assert informe.evidencia.sujetos[0].fiable


@pytest.mark.parametrize(
    "score, relleno, fiable",
    [
        (SCORE_MIN, 0.5, True),  # score igual al mínimo: vale
        (SCORE_MIN - 0.01, 0.5, False),
        (0.95, RELLENO_MIN, True),
        (0.95, RELLENO_MIN - 0.01, False),
        (0.95, 1.3, True),  # se sale de la caja: sin tope superior
    ],
)
def test_mascara_fiable(score, relleno, fiable):
    assert mascara_fiable(score, relleno) is fiable


def test_grupo_ancla_en_el_centroide_de_la_union(analizar):
    pedidos = [sujeto(caja_centrada(150, 200), caja_centrada(450, 200), descripcion="la pareja")]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)

    ev = informe.evidencia.sujetos[0]
    assert len(ev.cajas) == 2
    assert ev.ancla == pytest.approx((0.5, 0.5), abs=0.005)  # entre las dos, no sobre ninguna
    assert por_id(informe)["d_centro_s1"].etiqueta == "centrado"


def test_grupo_con_una_mascara_no_fiable_no_se_mide(analizar):
    pedidos = [sujeto(caja_centrada(150, 200), caja_centrada(450, 200), descripcion="la pareja")]
    informe = analizar(pedidos, scores=[0.95, 0.5])
    validar_informe(informe, pedidos)

    assert not any(m.valida for m in informe.metricas)
    assert [c.fiable for c in informe.evidencia.sujetos[0].cajas] == [True, False]
    assert "la pareja" in por_id(informe)["espacio_negativo"].motivo


def test_varios_sujetos(analizar):
    pedidos = [
        sujeto(caja_centrada(100, 100), descripcion="el perro"),
        sujeto(caja_centrada(300, 200), descripcion="el gato"),
        sujeto(caja_centrada(500, 300), descripcion="el pájaro"),
    ]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)
    # En un lienzo liso, la separación no se mide (sin textura); el resto, sí
    assert all(m.valida for m in informe.metricas if m.ficha != "separacion_detalle")
    descripciones = [s.descripcion for s in informe.evidencia.sujetos]
    assert descripciones == ["el perro", "el gato", "el pájaro"]


def test_varios_con_un_sujeto_sin_caja(analizar):
    pedidos = [sujeto(caja_centrada(150, 200)), sujeto(descripcion="el faro")]
    informe = analizar(pedidos)
    validar_informe(informe, pedidos)

    metricas = por_id(informe)
    assert metricas["d_tercios_s1"].valida
    assert not metricas["d_tercios_s2"].valida
    assert "el faro" in metricas["espacio_negativo"].motivo


def test_la_separacion_se_mide_frente_al_fondo_comun(analizar):
    # El sujeto 2 tiene textura; el 1 y el fondo son lisos. Si el sujeto 2 contara como fondo
    # del sujeto 1, el fondo del 1 tendría detalle.
    caja1, caja2 = caja_centrada(150, 200, lado=120), caja_centrada(450, 200, lado=120)
    pedidos = [sujeto(caja1), sujeto(caja2)]
    informe = analizar(pedidos, img=lienzo(caja2))
    validar_informe(informe, pedidos)

    s1, s2 = informe.evidencia.sujetos
    assert s1.var_figura == 0.0
    assert s1.var_fondo == 0.0
    assert s2.var_figura > VAR_LAPLACIANO_MIN
    assert por_id(informe)["separacion_detalle_s2"].etiqueta == "sujeto con más detalle"


def test_la_evidencia_se_serializa(analizar):
    informe = analizar([sujeto(caja_centrada(200, 200))])
    volcado = informe.model_dump()
    assert volcado["evidencia"]["sujetos"][0]["cajas"][0]["score"] == 0.95
    assert volcado["evidencia"]["ancho"] == ANCHO


def test_todas_las_fichas_de_la_herramienta_existen():
    for nombre in ("d_tercios", "d_centro", "separacion_detalle", "espacio_negativo"):
        assert nombre in FICHAS


# --- Fotos de calibración, con SAM y las cajas de YOLO ---


@cache
def cajas_yolo(ruta) -> tuple[CajaFraccion, ...]:
    """Las cajas de YOLO de la foto, como las verá el triaje (una vez por foto)."""
    trabajo = reescalar(cargar_imagen(ruta))
    alto, ancho = trabajo.shape[:2]
    return tuple(
        CajaFraccion(x1=c.x1, y1=c.y1, x2=c.x2, y2=c.y2)
        for c in numerar(predecir(trabajo), ancho, alto)
    )


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    # Cada una de las 3 primeras cajas como un sujeto («varios»); sin cajas, un sujeto sin caja
    cajas = cajas_yolo(ruta)
    pedidos = [sujeto(c, descripcion=f"caja {i}") for i, c in enumerate(cajas[:3], start=1)]
    pedidos = pedidos or [sujeto(descripcion="sin caja")]
    informe = analizar_sujetos(ruta, pedidos)
    validar_informe(informe, pedidos)

    # Determinismo (R4): la misma foto con los mismos sujetos da exactamente el mismo informe
    repetido = analizar_sujetos(ruta, pedidos)
    assert repetido.model_dump() == informe.model_dump()


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_grupo_en_fotos_de_calibracion(ruta):
    # Todas las cajas como un solo sujeto («grupo»)
    cajas = cajas_yolo(ruta)
    if len(cajas) < 2:
        pytest.skip("hacen falta 2 cajas o más")
    pedidos = [sujeto(*cajas, descripcion="el grupo")]
    validar_informe(analizar_sujetos(ruta, pedidos), pedidos)
