"""Tests de los descriptivos de la fase 3 que no llaman a Gemini: D7 (sensibilidad de W) y D8
(contexto de la CNN frente al de la fila)."""

import pytest
from contexto_fila import CLASE_DE_FILA, comprobar_clases, resumir
from sensibilidad_pesos import analizar_foto, orden_critica, variaciones, variar

from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, Hecho
from tfg_multiagente_composicion_fotografica.tools.contexto import cargar_clases, pesos_vigentes

ARQUITECTURA = {
    "composicion_espacial": 0.22,
    "lineas_direccion": 0.37,
    "espacio_aislamiento": 0.17,
    "luz_tono": 0.24,
}


# --- D7 ---


def test_variar_renormaliza_y_suma_uno():
    pesos = variar(ARQUITECTURA, "luz_tono", 1)
    assert sum(pesos.values()) == pytest.approx(1)
    assert pesos["luz_tono"] == pytest.approx(0.29 / 1.05)
    assert pesos["lineas_direccion"] == pytest.approx(0.37 / 1.05)


def test_variar_deja_un_empate_exacto_que_se_resuelve_por_el_orden_de_dimension():
    # 0,17 + 0,05 = 0,22, igual que composición: sin redondear quedaría 0,22000000000000003
    pesos = variar(ARQUITECTURA, "espacio_aislamiento", 1)
    assert pesos["espacio_aislamiento"] == pesos["composicion_espacial"]
    orden = orden_critica(pesos, {"composicion_espacial", "espacio_aislamiento"})
    assert orden == ["composicion_espacial", "espacio_aislamiento"]


def test_variar_falla_si_un_peso_queda_negativo():
    with pytest.raises(ValueError, match="negativo"):
        variar({**ARQUITECTURA, "espacio_aislamiento": 0.03}, "espacio_aislamiento", -1)


def test_ocho_variaciones():
    assert len(variaciones(ARQUITECTURA)) == 8


def test_orden_critica_solo_las_dimensiones_con_hechos():
    assert orden_critica(ARQUITECTURA, {"luz_tono", "lineas_direccion"}) == [
        "lineas_direccion",
        "luz_tono",
    ]


def hecho(dimension: str) -> Hecho:
    return Hecho(
        id="x", dimension=dimension, peso=0.0, regla="r", que_mide="q", sujeto=None,
        etiqueta="e", detalle=None, cita="[x = 1]",
    )


def consolidacion(contexto: str, orden: list[str], dimensiones: list[str]) -> Consolidacion:
    return Consolidacion(
        contexto=contexto, orden_dimensiones=orden, hechos=[hecho(d) for d in dimensiones],
        no_medidas=[], discrepancias=[],
    )


def test_analizar_foto_cuenta_las_variaciones_que_cambian_el_orden():
    w = pesos_vigentes()
    orden = ["lineas_direccion", "luz_tono", "composicion_espacial", "espacio_aislamiento"]
    dato = analizar_foto(
        "f1", consolidacion("arquitectura", orden, ["luz_tono", "composicion_espacial"]), w
    )
    assert dato["orden"] == ["luz_tono", "composicion_espacial"]
    # 0,24 frente a 0,22: se invierten si luz baja o composición sube
    assert sorted(dato["variaciones_que_cambian"]) == [
        "composicion_espacial +0,05",
        "luz_tono -0,05",
    ]
    # Con pesos iguales manda el orden de Dimension: composición antes que luz
    assert dato["cambia_con_pesos_iguales"]


def test_analizar_foto_con_una_dimension_nunca_cambia():
    w = pesos_vigentes()
    orden = ["lineas_direccion", "luz_tono", "composicion_espacial", "espacio_aislamiento"]
    dato = analizar_foto("f1", consolidacion("arquitectura", orden, ["luz_tono"]), w)
    assert dato["variaciones_que_cambian"] == []
    assert not dato["cambia_con_pesos_iguales"]


def test_analizar_foto_falla_si_el_orden_no_es_el_de_la_ejecucion():
    w = pesos_vigentes()
    orden = ["luz_tono", "lineas_direccion", "composicion_espacial", "espacio_aislamiento"]
    with pytest.raises(ValueError, match="no es el de la ejecución"):
        analizar_foto(
            "f1", consolidacion("arquitectura", orden, ["luz_tono", "lineas_direccion"]), w
        )


# --- D8 ---


def test_la_correspondencia_cubre_las_clases_de_la_red():
    comprobar_clases(cargar_clases())


def test_comprobar_clases_falla_si_falta_una():
    with pytest.raises(ValueError, match="no corresponde"):
        comprobar_clases(("animal", "paisaje"))


def test_resumir_acuerdo_y_otro():
    clases = tuple(CLASE_DE_FILA.values())
    fotos = [
        {"fila": "animal", "cnn": "animal", "mas_probable": "animal"},
        {"fila": "animal", "cnn": "otro", "mas_probable": "animal"},
        {"fila": "paisaje", "cnn": "otro", "mas_probable": "arquitectura"},
        {"fila": "paisaje", "cnn": "arquitectura", "mas_probable": "arquitectura"},
    ]
    r = resumir(fotos, clases)
    assert r["acuerdo"]["aciertos"] == 1
    assert r["otro"]["aciertos"] == 2
    assert (r["acuerdo_sin_otro"]["aciertos"], r["acuerdo_sin_otro"]["n"]) == (1, 2)
    assert r["acuerdo_mas_probable"]["aciertos"] == 2
    assert r["matriz"]["paisaje"]["arquitectura"] == 1
    assert r["matriz"]["animal"]["otro"] == 1
