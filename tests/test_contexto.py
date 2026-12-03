"""Tests del clasificador de contexto y de los pesos W."""

import json
import math

import cv2
import numpy as np
import pytest
import torch
from ayudas import parametros_calibracion
from torch import nn

from tfg_multiagente_composicion_fotografica.metricas import DIMENSIONES
from tfg_multiagente_composicion_fotografica.tools.contexto import (
    DESVIACION_IMAGENET,
    ETIQUETA_OTRO,
    LADO_ENTRADA_RED,
    MEDIA_IMAGENET,
    PESOS_W_PATH,
    ClasificadorContexto,
    calcular_probabilidades,
    cargar_clases,
    cargar_pesos,
    cargar_umbral,
    clasificador,
    clasificar_contexto,
    decidir_etiqueta,
    pesos_vigentes,
    preparar_imagen,
)

CLASES = ("animal", "arquitectura", "paisaje", "producto-still_life", "retrato-humano")

# Colores en BGR, el orden de OpenCV
GRIS = (128, 128, 128)
ROJO = (0, 0, 255)
VERDE = (0, 255, 0)
AZUL = (255, 0, 0)


# --- Lienzos sintéticos ---


def lienzo(ancho, alto, color=GRIS):
    img = np.zeros((alto, ancho, 3), dtype=np.uint8)
    img[:] = color
    return img


def normalizado(nivel, canal):
    """Valor que debe tener en la entrada de la red un píxel de ese nivel (0–255) en ese canal
    RGB: primero se pasa a [0, 1] y después se normaliza con la media y la desviación."""
    return (nivel / 255 - MEDIA_IMAGENET[canal]) / DESVIACION_IMAGENET[canal]


def color_en(entrada, fila, columna):
    """Los tres canales de un píxel de la entrada de la red."""
    return entrada[0, :, fila, columna].tolist()


def color_esperado(bgr):
    """Cómo debe quedar un color BGR en la entrada de la red (canales en orden RGB)."""
    rgb = bgr[::-1]
    return [normalizado(rgb[canal], canal) for canal in range(3)]


# --- preparar_imagen ---


@pytest.mark.parametrize("ancho, alto", [(600, 400), (400, 600), (100, 100), (3000, 2000)])
def test_preparar_imagen_da_la_forma_de_la_entrada_de_la_red(ancho, alto):
    entrada = preparar_imagen(lienzo(ancho, alto))
    assert entrada.shape == (1, 3, LADO_ENTRADA_RED, LADO_ENTRADA_RED)
    assert entrada.dtype == torch.float32


def test_preparar_imagen_normaliza_con_la_media_y_la_desviacion_de_imagenet():
    entrada = preparar_imagen(lienzo(600, 400, GRIS))
    for canal in range(3):
        esperado = torch.full((LADO_ENTRADA_RED, LADO_ENTRADA_RED), normalizado(128, canal))
        assert torch.allclose(entrada[0, canal], esperado, atol=1e-5)


def test_preparar_imagen_pasa_de_bgr_a_rgb():
    # Azul en BGR es (255, 0, 0); en la entrada de la red debe estar en el tercer canal (B).
    entrada = preparar_imagen(lienzo(600, 400, AZUL))
    assert color_en(entrada, 112, 112) == pytest.approx(color_esperado(AZUL), abs=1e-5)


def test_preparar_imagen_recorta_el_centro_sin_deformar():
    # Foto horizontal de 600 x 300 con bandas de color en los extremos. Al reducir el lado
    # corto a 256 queda de 512 x 256, y el recorte central de 224 va de x = 144 a x = 368, que
    # en la original es de x = 169 a x = 431: las bandas quedan fuera. Si la foto se deformara
    # a un cuadrado, entrarían.
    img = lienzo(600, 300, GRIS)
    img[:, :150] = ROJO
    img[:, 450:] = VERDE
    entrada = preparar_imagen(img)
    for canal in range(3):
        esperado = torch.full((LADO_ENTRADA_RED, LADO_ENTRADA_RED), normalizado(128, canal))
        assert torch.allclose(entrada[0, canal], esperado, atol=1e-5)


def test_preparar_imagen_reduce_el_lado_corto_a_256_antes_de_recortar():
    # Foto de 1024 x 1024 con un cuadrado gris de 512 px en el centro, sobre fondo rojo. Al
    # reducirla a 256 px el cuadrado mide 128, y en el recorte central de 224 ocupa de la
    # columna 48 a la 175. Sin reducir, el recorte sería todo gris; reduciendo a 224, el
    # cuadrado empezaría en la columna 56.
    img = lienzo(1024, 1024, ROJO)
    img[256:768, 256:768] = GRIS
    entrada = preparar_imagen(img)
    fila = LADO_ENTRADA_RED // 2
    for columna in (52, 112, 171):
        assert color_en(entrada, fila, columna) == pytest.approx(color_esperado(GRIS), abs=1e-5)
    for columna in (44, 180):
        assert color_en(entrada, fila, columna) == pytest.approx(color_esperado(ROJO), abs=1e-5)


# --- calcular_probabilidades (con una red de prueba que no depende de la imagen) ---


class RedFija(nn.Module):
    """Red de prueba: devuelve siempre los mismos logits y apunta si calculaba gradientes."""

    def __init__(self, logits):
        super().__init__()
        self.logits = torch.tensor([logits], dtype=torch.float32)  # lote de una imagen
        self.con_gradientes = None

    def forward(self, x):
        self.con_gradientes = torch.is_grad_enabled()
        return self.logits


def cnn_de_prueba(logits, clases=CLASES):
    return ClasificadorContexto(
        red=RedFija(logits), clases=clases, umbral=0.85, dispositivo=torch.device("cpu")
    )


ENTRADA = torch.zeros(1, 3, LADO_ENTRADA_RED, LADO_ENTRADA_RED)


def test_calcular_probabilidades_aplica_softmax():
    # Logits 0 y ln 3: e^0 / (e^0 + 3) = 0,25 y 3 / 4 = 0,75
    cnn = cnn_de_prueba([0.0, math.log(3)], clases=("a", "b"))
    probabilidades = calcular_probabilidades(cnn, ENTRADA)
    assert probabilidades == pytest.approx({"a": 0.25, "b": 0.75}, abs=1e-6)


def test_calcular_probabilidades_suman_uno_y_siguen_el_orden_de_la_red():
    cnn = cnn_de_prueba([2.0, -1.0, 0.5, 3.0, 0.0])
    probabilidades = calcular_probabilidades(cnn, ENTRADA)
    assert list(probabilidades) == list(CLASES)
    assert sum(probabilidades.values()) == pytest.approx(1, abs=1e-6)
    assert max(probabilidades, key=probabilidades.get) == "producto-still_life"


def test_calcular_probabilidades_devuelve_floats_de_python():
    probabilidades = calcular_probabilidades(cnn_de_prueba([1.0, 2.0, 3.0, 4.0, 5.0]), ENTRADA)
    assert all(type(p) is float for p in probabilidades.values())


def test_calcular_probabilidades_no_calcula_gradientes():
    cnn = cnn_de_prueba([1.0, 2.0, 3.0, 4.0, 5.0])
    calcular_probabilidades(cnn, ENTRADA)
    assert cnn.red.con_gradientes is False


# --- decidir_etiqueta ---


def test_decidir_etiqueta_acepta_la_clase_mas_probable():
    probabilidades = {"animal": 0.05, "paisaje": 0.92, "retrato-humano": 0.03}
    assert decidir_etiqueta(probabilidades, 0.85) == ("paisaje", 0.92)


def test_decidir_etiqueta_por_debajo_del_umbral_es_otro_y_conserva_la_confianza():
    probabilidades = {"animal": 0.6, "paisaje": 0.4}
    assert decidir_etiqueta(probabilidades, 0.85) == (ETIQUETA_OTRO, 0.6)


def test_decidir_etiqueta_acepta_una_confianza_igual_al_umbral():
    probabilidades = {"animal": 0.85, "paisaje": 0.15}
    assert decidir_etiqueta(probabilidades, 0.85) == ("animal", 0.85)


def test_decidir_etiqueta_con_un_empate_gana_la_primera_clase():
    probabilidades = {"animal": 0.5, "paisaje": 0.5}
    assert decidir_etiqueta(probabilidades, 0.4) == ("animal", 0.5)


# --- Carga de la red y de su configuración ---


def test_clases_de_la_red_en_orden():
    assert cargar_clases() == CLASES


@pytest.mark.parametrize(
    "class_to_idx",
    [{"a": 0, "b": 2}, {"a": 0, "b": 0}, {"a": 1, "b": 2}, {"a": 0, ETIQUETA_OTRO: 1}],
    ids=["hueco", "repetido", "sin_cero", "clase_otro"],
)
def test_clases_desalineadas_con_la_red(tmp_path, class_to_idx):
    ruta = tmp_path / "class_to_idx.json"
    ruta.write_text(json.dumps(class_to_idx), encoding="utf-8")
    with pytest.raises(ValueError):
        cargar_clases(ruta)


def test_umbral_de_la_red():
    assert cargar_umbral() == 0.85


@pytest.mark.parametrize("umbral", [0, 1, 1.5])
def test_umbral_fuera_de_rango(tmp_path, umbral):
    ruta = tmp_path / "umbral.json"
    ruta.write_text(json.dumps({"umbral_otro": umbral}), encoding="utf-8")
    with pytest.raises(ValueError):
        cargar_umbral(ruta)


def test_la_red_carga_sus_pesos():
    cnn = clasificador()
    assert cnn.clases == CLASES
    assert cnn.red.fc.out_features == len(CLASES)
    assert not cnn.red.training  # en modo inferencia


# --- Pesos W ---


def test_pesos_del_repositorio_cuadran_con_la_red_y_el_contrato():
    tabla = pesos_vigentes()
    assert set(tabla) == set(CLASES) | {ETIQUETA_OTRO}
    for fila in tabla.values():
        assert tuple(fila) == DIMENSIONES
        assert sum(fila.values()) == pytest.approx(1)
    assert set(tabla[ETIQUETA_OTRO].values()) == {0.25}


def test_sin_fichero_de_pesos(tmp_path):
    with pytest.raises(FileNotFoundError):
        cargar_pesos(CLASES, tmp_path / "no_existe.json")


def renombrar_columna(datos):
    datos["columnas"][2] = "espacio_aislamiento_sujeto"


def desordenar_columnas(datos):
    datos["columnas"][0], datos["columnas"][1] = datos["columnas"][1], datos["columnas"][0]


def quitar_una_clase(datos):
    del datos["pesos"]["paisaje"]


def quitar_otro(datos):
    del datos["pesos"][ETIQUETA_OTRO]


def anadir_una_fila(datos):
    datos["pesos"]["comida"] = [0.25, 0.25, 0.25, 0.25]


def fila_que_no_suma_uno(datos):
    datos["pesos"]["animal"] = [0.30, 0.14, 0.32, 0.30]


def peso_negativo(datos):
    datos["pesos"]["animal"] = [0.50, -0.10, 0.30, 0.30]


def fila_corta(datos):
    datos["pesos"]["animal"] = [0.40, 0.30, 0.30]


@pytest.mark.parametrize(
    "estropear",
    [
        renombrar_columna,
        desordenar_columnas,
        quitar_una_clase,
        quitar_otro,
        anadir_una_fila,
        fila_que_no_suma_uno,
        peso_negativo,
        fila_corta,
    ],
)
def test_pesos_desincronizados(tmp_path, estropear):
    datos = json.loads(PESOS_W_PATH.read_text(encoding="utf-8"))
    estropear(datos)
    ruta = tmp_path / "pesos.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    with pytest.raises(ValueError):
        cargar_pesos(CLASES, ruta)


# --- Herramienta completa ---


def validar_contexto(contexto):
    """Invariantes que se cumplen con cualquier imagen."""
    probabilidades = contexto.probabilidades
    assert list(probabilidades) == list(CLASES)
    assert sum(probabilidades.values()) == pytest.approx(1, abs=1e-5)
    assert contexto.confianza == max(probabilidades.values())
    if contexto.confianza < contexto.umbral:
        assert contexto.etiqueta == ETIQUETA_OTRO
    else:
        assert contexto.etiqueta == max(probabilidades, key=probabilidades.get)
    assert contexto.pesos == pesos_vigentes()[contexto.etiqueta]


def test_clasificar_contexto_con_una_imagen_sintetica(tmp_path):
    ruido = np.random.default_rng(0).integers(0, 256, size=(200, 300, 3), dtype=np.uint8)
    ruta = tmp_path / "ruido.png"
    cv2.imwrite(str(ruta), ruido)
    validar_contexto(clasificar_contexto(ruta))


@pytest.mark.integracion
@pytest.mark.parametrize("ruta", parametros_calibracion())
def test_fotos_de_calibracion(ruta):
    contexto = clasificar_contexto(ruta)
    validar_contexto(contexto)

    # Determinismo (R4): la misma foto da exactamente el mismo contexto
    repetido = clasificar_contexto(ruta)
    assert repetido.model_dump() == contexto.model_dump()
