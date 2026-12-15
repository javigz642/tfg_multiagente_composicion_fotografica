"""Tests del análisis de un lote: estadística, criterios de E1–E4 y descriptivos."""

from pathlib import Path
from types import SimpleNamespace

import analizar_lote
import numpy as np
import pytest
from analizar_lote import (
    VERSIONES_CONGELADAS,
    MascaraCaja,
    comprobar_versiones,
    entra_en_e3,
    esquinas,
    iou,
    kappa,
    matriz_organizacion,
    medir_sujetos,
    precision_fiable,
    proporcion,
    respuesta_sin_caja,
    wilson,
)
from anotar import FotoAnotada, SujetoAnotado

from tfg_multiagente_composicion_fotografica import agente_visual, critica
from tfg_multiagente_composicion_fotografica.agentes import MODELO_LLM
from tfg_multiagente_composicion_fotografica.metricas import escalas_vigentes
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja
from tfg_multiagente_composicion_fotografica.triaje import SujetoElegido, Sujetos, Triaje

LADO = 100  # imagen de trabajo falsa, de 100 × 100 píxeles
FOTOS = Path("fotos")  # SAM es falso: no se abre ninguna foto


def caja(numero: int, x1: float, x2: float) -> Caja:
    return Caja(numero=numero, x1=x1, y1=0.2, x2=x2, y2=0.8, clase="dog", confianza=0.9)


CAJAS = [caja(1, 0.0, 0.3), caja(2, 0.4, 0.6), caja(3, 0.7, 1.0)]


def triaje(organizacion: str, *cajas_por_sujeto: list[int]) -> Triaje:
    sujetos = [
        SujetoElegido(cajas=cajas, descripcion=f"el sujeto {n}", papel="principal")
        for n, cajas in enumerate(cajas_por_sujeto, start=1)
    ]
    return Triaje(
        sujetos=Sujetos(motivo="", organizacion=organizacion, sujetos=sujetos),
        motivo_perspectiva="",
        hay_perspectiva=False,
    )


def anotada(organizacion: str, *sujetos: tuple[list[int], bool | None]) -> FotoAnotada:
    return FotoAnotada(
        foto="f001",
        organizacion=organizacion,
        hay_perspectiva=False,
        sujetos=[
            SujetoAnotado(
                cajas=[CAJAS[n - 1] for n in numeros], descripcion="el perro", papel="principal",
                mascara_correcta=correcta,
            )
            for numeros, correcta in sujetos
        ],
        notas="",
    )


def ejecucion(respuesta: Triaje):
    """Solo lo que usa `medir_sujetos` de una ejecución."""
    return SimpleNamespace(triaje=SimpleNamespace(triaje=respuesta), deteccion=SimpleNamespace(
        cajas=CAJAS))


@pytest.fixture
def sam_falso(monkeypatch):
    """Cada caja da como máscara su rectángulo, con score 0,95 (fiable); la 3, con 0,5."""

    def mascaras_de(ruta, cajas):
        resultado = {}
        for c in cajas:
            px = (c.x1 * LADO, c.y1 * LADO, c.x2 * LADO, c.y2 * LADO)
            mascara = np.zeros((LADO, LADO), bool)
            mascara[round(px[1]):round(px[3]), round(px[0]):round(px[2])] = True
            resultado[esquinas(c)] = MascaraCaja(mascara, 0.5 if c.numero == 3 else 0.95, px)
        return resultado, (LADO, LADO)

    monkeypatch.setattr(analizar_lote, "mascaras_de", mascaras_de)


# --- Estadística ---


def test_wilson_como_en_la_recalibracion():
    bajo, alto = wilson(50, 53)  # memory-bank/metricas.md: [0,85; 0,98]
    assert round(bajo, 2) == 0.85
    assert round(alto, 2) == 0.98


def test_wilson_en_los_extremos_queda_dentro_de_0_y_1():
    assert wilson(0, 10)[0] == pytest.approx(0)
    assert wilson(10, 10)[1] == pytest.approx(1)


def test_proporcion_con_criterio():
    assert proporcion(7, 10, 0.7)["cumple"] is True  # el criterio se aplica al valor medido
    assert proporcion(6, 10, 0.7)["cumple"] is False
    assert proporcion(6, 10)["cumple"] is None
    assert proporcion(0, 0, 0.7)["valor"] is None


def test_kappa_coincide_con_la_formula():
    referencia, sistema = [True, True, False, False], [True, False, False, False]
    resultado = kappa(referencia, sistema, 0.41)
    # pₒ = 0,75; pₑ = 0,5·0,25 + 0,5·0,75 = 0,5; κ = (0,75 − 0,5) / (1 − 0,5)
    assert resultado["acuerdo"] == 0.75
    assert resultado["acuerdo_azar"] == 0.5
    assert resultado["kappa"] == pytest.approx(0.5)
    assert resultado["cumple"] is True
    # ET = √(0,75 · 0,25 / (4 · 0,5²)) ≈ 0,433: el extremo superior se recorta a 1
    assert resultado["intervalo"][0] == pytest.approx(0.5 - 1.96 * 0.4330127)
    assert resultado["intervalo"][1] == 1.0


def test_kappa_acuerdo_perfecto_e_indefinido():
    assert kappa([True, False], [True, False], 0.61)["kappa"] == pytest.approx(1)
    constante = kappa([False, False], [False, False], 0.61)
    assert constante["kappa"] is None
    assert constante["cumple"] is None


def test_iou():
    a = np.zeros((4, 4), bool)
    b = np.zeros((4, 4), bool)
    a[:, :2] = True
    b[:, 1:3] = True
    assert iou(a, b) == pytest.approx(4 / 12)
    assert iou(a, a) == 1.0
    assert iou(a, np.zeros((4, 4), bool)) == 0.0
    with pytest.raises(ValueError):
        iou(np.zeros((2, 2), bool), np.zeros((2, 2), bool))


# --- E3 y E4 ---


def medir(foto: FotoAnotada, respuesta: Triaje) -> dict:
    return medir_sujetos(foto, ejecucion(respuesta), FOTOS)


def test_entra_en_e3():
    assert entra_en_e3(anotada("unico", ([2], True)), triaje("unico", [2]))
    assert not entra_en_e3(anotada("unico", ([2], True)), triaje("ninguno"))
    assert not entra_en_e3(anotada("ninguno"), triaje("unico", [2]))
    assert not entra_en_e3(anotada("unico", ([], None)), triaje("unico", [2]))  # sin caja


def test_misma_caja_da_iou_1(sam_falso):
    resultado = medir(anotada("unico", ([2], True)), triaje("unico", [2]))
    assert resultado["iou"] == 1.0


def test_otra_caja_da_iou_0(sam_falso):
    resultado = medir(anotada("unico", ([2], True)), triaje("unico", [1]))
    assert resultado["iou"] == 0.0


def test_sistema_sin_caja_da_iou_0(sam_falso):
    resultado = medir(anotada("unico", ([2], True)), triaje("unico", []))
    assert resultado["iou"] == 0.0


def test_iou_con_la_union_de_las_cajas(sam_falso):
    # La anotación es un grupo de 1 y 2; el sistema elige solo la 2
    foto = anotada("grupo", ([1, 2], True))
    resultado = medir(foto, triaje("unico", [2]))
    area_1, area_2 = 30 * 60, 20 * 60
    assert resultado["iou"] == pytest.approx(area_2 / (area_1 + area_2))


def test_sin_e3_si_el_triaje_no_ve_sujeto_pero_si_e4(sam_falso):
    resultado = medir(anotada("unico", ([3], False)), triaje("patron"))
    assert resultado["iou"] is None
    assert resultado["sujetos"] == [
        {"sujeto": "s1", "n_cajas": 1, "fiable": False, "mascara_correcta": False}
    ]


def test_e4_aunque_la_ejecucion_fallara(sam_falso):
    resultado = medir_sujetos(anotada("varios", ([], None), ([2], True)), None, FOTOS)
    assert resultado["iou"] is None
    assert resultado["sujetos"] == [
        {"sujeto": "s2", "n_cajas": 1, "fiable": True, "mascara_correcta": True}
    ]


def test_un_grupo_es_fiable_si_lo_son_todas_sus_mascaras(sam_falso):
    resultado = medir_sujetos(anotada("grupo", ([2, 3], True)), None, FOTOS)
    assert resultado["sujetos"][0]["fiable"] is False  # la 3 no es fiable


def test_precision_de_fiable_solo_con_sujetos_de_una_caja():
    sujetos = [
        {"n_cajas": 1, "fiable": True, "mascara_correcta": True},
        {"n_cajas": 1, "fiable": True, "mascara_correcta": False},
        {"n_cajas": 1, "fiable": False, "mascara_correcta": True},
        {"n_cajas": 2, "fiable": True, "mascara_correcta": False},  # grupo: aparte
    ]
    resultado = precision_fiable(sujetos)
    assert (resultado["aciertos"], resultado["n"]) == (1, 2)
    assert resultado["sujetos_una_caja"] == 3
    assert resultado["correctas"] == 2
    assert resultado["cumple"] is False


# --- Descriptivos y comprobaciones ---


def test_matriz_de_organizacion():
    pares = [("unico", "unico"), ("grupo", "patron"), ("ninguno", "ninguno")]
    resultado = matriz_organizacion(pares)
    assert resultado["matriz"]["grupo"]["patron"] == 1
    assert resultado["matriz"]["unico"]["unico"] == 1
    assert sum(sum(fila.values()) for fila in resultado["matriz"].values()) == 3
    assert resultado["acuerdo_exacto"]["aciertos"] == 2


@pytest.mark.parametrize(
    ("respuesta", "esperado"),
    [
        (triaje("ninguno"), "sin_sujeto"),
        (triaje("patron"), "sin_sujeto"),
        (triaje("unico", []), "sin_caja"),
        (triaje("varios", [1], []), "sin_caja"),
        (triaje("unico", [2]), "otra_caja"),
    ],
)
def test_respuesta_con_sujeto_anotado_sin_caja(respuesta, esperado):
    assert respuesta_sin_caja(respuesta) == esperado


def test_versiones_distintas_en_un_lote_fallan():
    una = SimpleNamespace(versiones={"prompt_triaje": "2026-12-10", "escalas": "x"})
    otra = SimpleNamespace(versiones={"prompt_triaje": "2026-12-05", "escalas": "x"})
    assert comprobar_versiones([una, una]) == una.versiones
    with pytest.raises(ValueError, match="mismas versiones"):
        comprobar_versiones([una, otra])


def test_versiones_distintas_de_las_congeladas_fallan():
    una = SimpleNamespace(versiones={"prompt_triaje": "2026-12-10", "escalas": "x"})
    assert comprobar_versiones([una], congeladas=dict(una.versiones)) == una.versiones
    with pytest.raises(ValueError, match="congeladas"):
        comprobar_versiones([una], congeladas={"prompt_triaje": "2026-12-05", "escalas": "x"})


def test_las_versiones_congeladas_son_las_del_codigo():
    """Si cambia el modelo, un prompt o las escalas, el código ya no es el congelado."""
    assert VERSIONES_CONGELADAS == {
        "modelo": MODELO_LLM,
        "escalas": escalas_vigentes().version,
        "prompt_triaje": agente_visual.prompts_vigentes().version,
        "prompt_observaciones": agente_visual.prompts_vigentes().version,
        "prompt_critica": critica.prompts_vigentes().version,
    }
