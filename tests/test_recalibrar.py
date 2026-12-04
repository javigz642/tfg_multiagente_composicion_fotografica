"""Tests de las reglas de decisión de la recalibración, con datos sintéticos."""

import numpy as np
import pytest
from recalibrar import (
    HEREDADA,
    CajaMedida,
    Candidata,
    SujetoMedido,
    caja_fiable,
    elegir_fiabilidad,
    elegir_tolerancia,
    escalas_por_definicion,
    evaluar,
    fraccion_no_fiable,
    l_estrella,
    recuento_etiquetas,
    redondear_umbrales,
    terciles,
    textura_minima,
)

from tfg_multiagente_composicion_fotografica.metricas import (
    DISTANCIA_CENTRO_PUNTO_FUERTE,
    Escala,
    EscalasLectura,
)

FORMA = (10, 10)


def sujeto(cajas, correcta=True, mascaras=None):
    """Sujeto sintético: `cajas` es una lista de (score, relleno)."""
    return SujetoMedido(
        foto="f000",
        numero=1,
        descripcion="el sujeto",
        correcta=correcta,
        cajas=[CajaMedida(score, relleno) for score, relleno in cajas],
        mascaras=mascaras if mascaras is not None else [np.ones(FORMA, bool) for _ in cajas],
    )


def bloque(filas: slice) -> np.ndarray:
    mascara = np.zeros(FORMA, bool)
    mascara[filas] = True
    return mascara


# --- A1 ---


@pytest.mark.parametrize(
    "score, relleno, candidata, fiable",
    [
        (0.90, 0.5, Candidata(0.90, 0.95), True),  # score igual al mínimo: vale
        (0.89, 0.5, Candidata(0.90, 0.95), False),
        (0.95, 0.19, Candidata(0.90, None), False),  # el mínimo de relleno vale siempre
        (0.95, 0.96, Candidata(0.90, 0.95), False),
        (0.95, 0.96, Candidata(0.90, None), True),  # sin tope
        (0.95, 0.95, Candidata(0.90, 0.95), True),  # relleno igual al tope: vale
    ],
)
def test_caja_fiable(score, relleno, candidata, fiable):
    assert caja_fiable(CajaMedida(score, relleno), candidata) is fiable


def test_evaluar_cuenta_aceptadas_y_correctas():
    sujetos = [sujeto([(0.95, 0.5)]), sujeto([(0.95, 0.5)], correcta=False), sujeto([(0.5, 0.5)])]
    e = evaluar(sujetos, Candidata(0.90, 0.95))
    assert (e.aceptadas, e.correctas_aceptadas, e.correctas, e.incorrectas) == (2, 1, 2, 1)
    assert e.precision == 0.5


def test_sin_aceptadas_no_hay_precision():
    assert evaluar([sujeto([(0.5, 0.5)])], Candidata(0.90, 0.95)).precision is None


def test_elige_la_que_acepta_mas_correctas_entre_las_precisas():
    # 20 correctas con score 0,86 y una incorrecta con 0,81
    sujetos = [sujeto([(0.86, 0.5)]) for _ in range(20)] + [sujeto([(0.81, 0.5)], False)]
    evaluaciones = [evaluar(sujetos, c) for c in (Candidata(0.80, 0.95), Candidata(0.85, 0.95),
                                                   Candidata(0.90, 0.95))]
    elegida, cumple = elegir_fiabilidad(evaluaciones)
    assert cumple
    assert elegida.candidata == Candidata(0.85, 0.95)  # 0,80 acepta la incorrecta: 20/21 < 0,95


def test_si_empatan_se_queda_la_heredada():
    sujetos = [sujeto([(0.99, 0.5)]) for _ in range(5)]
    evaluaciones = [evaluar(sujetos, c) for c in (Candidata(0.85, None), HEREDADA)]
    assert elegir_fiabilidad(evaluaciones)[0].candidata == HEREDADA


def test_si_empatan_sin_la_heredada_gana_el_score_mas_alto_y_con_tope():
    sujetos = [sujeto([(0.99, 0.5)]) for _ in range(5)]
    candidatas = (Candidata(0.85, None), Candidata(0.92, None), Candidata(0.92, 0.95))
    elegida, _ = elegir_fiabilidad([evaluar(sujetos, c) for c in candidatas])
    assert elegida.candidata == Candidata(0.92, 0.95)


def test_si_ninguna_es_precisa_se_toma_la_de_mayor_precision():
    sujetos = [sujeto([(0.95, 0.5)]), sujeto([(0.95, 0.5)], False), sujeto([(0.86, 0.5)], False)]
    evaluaciones = [evaluar(sujetos, c) for c in (Candidata(0.85, 0.95), Candidata(0.90, 0.95))]
    elegida, cumple = elegir_fiabilidad(evaluaciones)
    assert not cumple
    assert elegida.candidata == Candidata(0.90, 0.95)  # 1/2 frente a 1/3


def test_si_ninguna_acepta_nada_falla():
    evaluaciones = [evaluar([sujeto([(0.5, 0.5)])], Candidata(0.90, 0.95))]
    with pytest.raises(ValueError, match="Ninguna candidata"):
        elegir_fiabilidad(evaluaciones)


# --- A2 ---


def test_fraccion_no_fiable_de_una_mascara_aparte():
    # Dos bloques de 5 filas; el segundo no es fiable y aporta la mitad de la unión
    g = sujeto([(0.95, 0.5), (0.5, 0.5)], mascaras=[bloque(slice(0, 5)), bloque(slice(5, 10))])
    assert fraccion_no_fiable(g, HEREDADA) == 0.5


def test_una_mascara_no_fiable_tapada_por_otra_no_aporta_nada():
    g = sujeto([(0.95, 0.5), (0.5, 0.5)], mascaras=[bloque(slice(0, 8)), bloque(slice(2, 6))])
    assert fraccion_no_fiable(g, HEREDADA) == 0.0


def test_sin_ninguna_mascara_fiable_todo_es_no_fiable():
    g = sujeto([(0.5, 0.5), (0.5, 0.5)])
    assert fraccion_no_fiable(g, HEREDADA) == 1.0


def tapado(correcta: bool) -> SujetoMedido:
    """Grupo que «todas» rechaza y la tolerancia acepta (máscara mala tapada por otra)."""
    return sujeto([(0.95, 0.5), (0.5, 0.5)], correcta,
                  mascaras=[bloque(slice(0, 8)), bloque(slice(2, 6))])


def test_la_tolerancia_se_adopta_si_recupera_un_grupo_correcto():
    assert elegir_tolerancia([tapado(True)], HEREDADA)


def test_la_tolerancia_no_se_adopta_si_recupera_un_grupo_incorrecto():
    assert not elegir_tolerancia([tapado(True), tapado(False)], HEREDADA)


def test_la_tolerancia_no_se_adopta_si_no_recupera_nada():
    todas_fiables = sujeto([(0.95, 0.5), (0.95, 0.5)], correcta=False)
    assert not elegir_tolerancia([todas_fiables], HEREDADA)


# --- A3 ---


def test_textura_minima_es_el_p10_redondeado():
    assert textura_minima(list(range(0, 1001, 10))) == 100.0  # 101 valores: P10 = 100
    assert textura_minima([100.4, 100.4]) == 100.0


def test_textura_minima_sin_sujetos_falla():
    with pytest.raises(ValueError):
        textura_minima([])


# --- B ---


def test_l_estrella_del_gris_medio():
    assert l_estrella(0.18) == pytest.approx(49.5, abs=0.05)
    assert l_estrella(1.0) == pytest.approx(100)


def test_escalas_por_definicion():
    escalas = {n: e.umbrales for n, e in escalas_por_definicion().items()}
    assert escalas == {
        "luminosidad_media": [36.0, 66.5],
        "recorte_sombras": [1.0],
        "recorte_luces": [1.0],
        "d_tercios": [0.042, 0.083],
        "d_centro": [0.083],
        "separacion_detalle": [-0.33, 0.33],
    }
    # Restricción de colocación: «cerca» + «centrado» <= 1/6
    assert escalas["d_tercios"][1] + escalas["d_centro"][0] <= DISTANCIA_CENTRO_PUNTO_FUERTE


def test_terciles_redondeados_a_los_decimales_de_la_cita():
    assert terciles("contraste", [10.0, 20.0, 30.0, 40.0]) == [20.0, 30.0]
    assert terciles("contraste", [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]) == [2.0, 4.0]


def test_terciles_con_pocos_valores_fallan():
    with pytest.raises(ValueError, match="al menos 3"):
        terciles("contraste", [1.0, 2.0])


def test_umbrales_que_se_juntan_al_redondear_fallan():
    with pytest.raises(ValueError, match="crecientes"):
        redondear_umbrales("contraste", [20.01, 20.04])


def test_recuento_lee_el_valor_redondeado():
    escalas = EscalasLectura(
        version="prueba",
        provisional=True,
        escalas={"contraste": Escala(umbrales=[15.0, 25.0], origen="prueba")},
    )
    # 14,96 se cita «15,0»: etiqueta «medio», como en `medida`
    assert recuento_etiquetas("contraste", [14.96, 14.94, 30.0], escalas) == {
        "bajo": 1, "medio": 1, "alto": 1
    }
