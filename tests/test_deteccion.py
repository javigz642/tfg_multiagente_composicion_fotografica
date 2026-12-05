"""Tests de la detección de objetos: las cajas numeradas del triaje."""

from itertools import combinations

import cv2
import numpy as np
import pytest
from ayudas import assert_fichero_valido, parametros_calibracion

from tfg_multiagente_composicion_fotografica.tools.deteccion import (
    CONFIANZA_MIN,
    IOU_NMS,
    CajaYolo,
    cargar_detector,
    detectar_cajas,
    detector,
    dibujar_cajas_numeradas,
    numerar,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    MAGENTA,
    CapaVerificacion,
)

ANCHO, ALTO = 600, 400


def caja_yolo(x1, y1, x2, y2, clase="dog", confianza=0.5):
    return CajaYolo(x1, y1, x2, y2, clase, confianza)


def iou(a, b) -> float:
    """Intersección entre unión de dos cajas con esquinas x1, y1, x2, y2."""
    ancho = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
    alto = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    interseccion = ancho * alto
    area_a = (a.x2 - a.x1) * (a.y2 - a.y1)
    area_b = (b.x2 - b.x1) * (b.y2 - b.y1)
    return interseccion / (area_a + area_b - interseccion)


# --- Numeración ---


def test_numerar_va_de_izquierda_a_derecha_y_no_por_confianza():
    detecciones = [
        caja_yolo(300, 10, 400, 100, confianza=0.9),
        caja_yolo(10, 10, 100, 100, confianza=0.3),
        caja_yolo(150, 10, 250, 100, confianza=0.6),
    ]
    cajas = numerar(detecciones, ANCHO, ALTO)
    assert [c.numero for c in cajas] == [1, 2, 3]
    assert [c.confianza for c in cajas] == [0.3, 0.6, 0.9]


def test_numerar_con_el_mismo_borde_izquierdo_desempata_por_el_superior():
    detecciones = [caja_yolo(50, 200, 150, 300, "cat"), caja_yolo(50, 20, 150, 120, "dog")]
    cajas = numerar(detecciones, ANCHO, ALTO)
    assert [c.clase for c in cajas] == ["dog", "cat"]


def test_numerar_pasa_las_esquinas_a_fraccion_del_ancho_y_del_alto():
    (caja,) = numerar([caja_yolo(60, 100, 300, 400)], ANCHO, ALTO)
    assert (caja.x1, caja.y1, caja.x2, caja.y2) == (0.1, 0.25, 0.5, 1.0)


def test_numerar_conserva_la_clase_y_la_confianza_de_cada_caja():
    detecciones = [caja_yolo(200, 0, 300, 50, "horse", 0.42), caja_yolo(0, 0, 100, 50, "cow", 0.81)]
    cajas = numerar(detecciones, ANCHO, ALTO)
    resumen = [(c.numero, c.clase, c.confianza) for c in cajas]
    assert resumen == [(1, "cow", 0.81), (2, "horse", 0.42)]


def test_numerar_sin_detecciones():
    assert numerar([], ANCHO, ALTO) == []


# --- Carga del modelo ---


def test_sin_pesos_de_yolo_falla_en_vez_de_descargarlos(tmp_path):
    with pytest.raises(FileNotFoundError, match="pesos de YOLO"):
        cargar_detector(tmp_path / "yolo11m.pt")


# --- Dibujo ---


def test_etiqueta_pegada_a_la_esquina_se_desplaza_hacia_dentro():
    img = np.zeros((ALTO, ANCHO, 3), np.uint8)
    capa = CapaVerificacion("foto.jpg", "pruebas", img)
    capa.etiqueta((ANCHO - 1, ALTO - 1), "20", MAGENTA)
    # El recuadro acaba justo en la esquina inferior derecha, entero dentro de la imagen
    assert tuple(capa.img[ALTO - 1, ANCHO - 1]) == MAGENTA
    assert img.max() == 0, "la etiqueta no debe tocar la imagen original"


def test_imagen_del_triaje_sin_cajas_es_la_foto_tal_cual(borrar_verificaciones):
    """Ningún texto tapa la foto: el triaje solo ve las cajas y sus números."""
    trabajo = np.random.default_rng(0).integers(0, 256, (ALTO, ANCHO, 3), dtype=np.uint8)
    ruta = dibujar_cajas_numeradas("sintetica.jpg", trabajo, [])
    borrar_verificaciones.append(ruta)
    assert np.array_equal(cv2.imread(ruta), trabajo)


def test_imagen_del_triaje_dibuja_cada_caja_sin_tocar_la_foto(borrar_verificaciones):
    trabajo = np.zeros((ALTO, ANCHO, 3), np.uint8)
    cajas = numerar([caja_yolo(100, 100, 300, 300), caja_yolo(350, 50, 550, 250)], ANCHO, ALTO)
    ruta = dibujar_cajas_numeradas("sintetica.jpg", trabajo, cajas)
    borrar_verificaciones.append(ruta)

    dibujada = cv2.imread(ruta)
    assert dibujada.shape == trabajo.shape
    assert trabajo.max() == 0, "el dibujo no debe tocar la imagen de trabajo"
    # Borde inferior de cada caja, lejos de su número, y el centro de la primera sin tocar
    assert dibujada[300, 200].any() and dibujada[250, 450].any()
    assert not dibujada[200, 200].any()


# --- Herramienta ---


def test_imagen_sin_objetos_no_da_cajas(tmp_path, borrar_verificaciones):
    ruta = tmp_path / "gris.png"
    cv2.imwrite(str(ruta), np.full((ALTO, ANCHO, 3), 128, np.uint8))
    deteccion = detectar_cajas(ruta)
    borrar_verificaciones.extend(
        [deteccion.limpia_path, deteccion.cajas_path, deteccion.verificacion_path]
    )

    assert deteccion.cajas == []
    assert deteccion.confianza_min == CONFIANZA_MIN
    assert (deteccion.ancho, deteccion.alto) == (ANCHO, ALTO)
    assert_fichero_valido(deteccion.limpia_path, "La imagen limpia del triaje")
    assert_fichero_valido(deteccion.cajas_path, "La imagen del triaje")
    assert_fichero_valido(deteccion.verificacion_path, "La imagen de verificación")


# --- Fotos de calibración ---


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    deteccion = detectar_cajas(ruta)
    cajas = deteccion.cajas
    clases_coco = set(detector().names.values())

    assert [c.numero for c in cajas] == list(range(1, len(cajas) + 1))
    assert cajas == sorted(cajas, key=lambda c: (c.x1, c.y1, c.x2, c.y2))
    for caja in cajas:
        assert 0 <= caja.x1 < caja.x2 <= 1 and 0 <= caja.y1 < caja.y2 <= 1
        assert CONFIANZA_MIN <= caja.confianza <= 1
        assert caja.clase in clases_coco

    # Supresión de solapes sin mirar la clase: ningún objeto sale dos veces con otra clase
    for a, b in combinations(cajas, 2):
        assert iou(a, b) <= IOU_NMS, f"las cajas {a.numero} y {b.numero} se solapan demasiado"

    # Las tres imágenes tienen el tamaño de la imagen de trabajo, y la limpia es ella misma
    trabajo = reescalar(cargar_imagen(ruta))
    for imagen in (deteccion.limpia_path, deteccion.cajas_path, deteccion.verificacion_path):
        assert_fichero_valido(imagen, "La imagen")
        assert cv2.imread(imagen).shape[:2] == trabajo.shape[:2]
    assert np.array_equal(cv2.imread(deteccion.limpia_path), trabajo)

    # Determinismo (R4): la misma foto da exactamente las mismas cajas
    assert detectar_cajas(ruta).model_dump() == deteccion.model_dump()
