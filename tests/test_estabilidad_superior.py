"""Tests de D6 (estabilidad del triaje) y D9 (modelo superior), sin llamar a Gemini."""

from datetime import date

import estabilidad_triaje
import pytest
from estabilidad_triaje import identicas, respuesta, triaje_con_relanzamiento
from google.genai.errors import ClientError
from modelo_superior import (
    MODELO_SUPERIOR,
    TARIFA_SUPERIOR,
    decidir,
    medidas_automaticas,
    medidas_juicio,
    usar_modelo,
)

from tfg_multiagente_composicion_fotografica import agentes, informe
from tfg_multiagente_composicion_fotografica.triaje import SujetoElegido, Sujetos, Triaje


def triaje(organizacion: str, cajas: list[list[int]], perspectiva: bool) -> Triaje:
    sujetos = [
        SujetoElegido(cajas=c, descripcion=f"el sujeto {n}", papel="principal")
        for n, c in enumerate(cajas)
    ]
    return Triaje(
        sujetos=Sujetos(motivo="m", organizacion=organizacion, sujetos=sujetos),
        motivo_perspectiva="m",
        hay_perspectiva=perspectiva,
    )


# --- D6 ---


def test_respuesta_no_depende_del_orden_de_los_sujetos_ni_de_las_cajas():
    a = respuesta(triaje("varios", [[3], [1]], False))
    b = respuesta(triaje("varios", [[1], [3]], False))
    assert a == b
    assert respuesta(triaje("grupo", [[2, 1]], True))["cajas"] == [[1, 2]]


def test_identicas_por_aspecto():
    respuestas = [
        respuesta(triaje("unico", [[1]], True)),
        respuesta(triaje("unico", [[2]], True)),
    ]
    assert identicas(respuestas, "organizacion")
    assert identicas(respuestas, "perspectiva")
    assert not identicas(respuestas, "cajas")


def error_cuota():
    return ClientError(429, {"error": {"message": "cuota", "status": "RESOURCE_EXHAUSTED"}})


class Decidir:
    """Un `decidir_triaje` falso: por cada llamada, lanza el error o devuelve el resultado."""

    def __init__(self, *resultados):
        self.resultados = list(resultados)

    def __call__(self, deteccion, agente):
        resultado = self.resultados.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


@pytest.fixture
def sin_agente(monkeypatch):
    monkeypatch.setattr(estabilidad_triaje, "crear_agente_visual", lambda: None)


def test_triaje_relanza_un_error_de_la_api(sin_agente):
    assert triaje_con_relanzamiento(None, Decidir(error_cuota(), "ok")) == "ok"


def test_triaje_dos_errores_de_la_api_devuelven_none(sin_agente):
    assert triaje_con_relanzamiento(None, Decidir(error_cuota(), error_cuota())) is None


def test_triaje_sin_respuesta_valida_es_un_resultado(sin_agente):
    error = RuntimeError("El triaje no dio una respuesta válida en 3 intentos.")
    assert "respuesta válida" in triaje_con_relanzamiento(None, Decidir(error))


# --- D9 ---


def test_usar_modelo_cambia_el_modelo_y_la_tarifa(monkeypatch):
    # monkeypatch guarda los valores originales y los restaura al acabar el test
    monkeypatch.setattr(agentes, "MODELO_LLM", agentes.MODELO_LLM)
    monkeypatch.setattr(informe, "MODELO_LLM", informe.MODELO_LLM)
    monkeypatch.setattr(informe, "tarifa_vigente", informe.tarifa_vigente)
    usar_modelo(MODELO_SUPERIOR, TARIFA_SUPERIOR, hoy=date(2026, 12, 21))
    assert agentes.MODELO_LLM == informe.MODELO_LLM == MODELO_SUPERIOR
    assert informe.tarifa_vigente().modelo == MODELO_SUPERIOR
    assert informe.tarifa_vigente().salida_por_millon == 3.75


def test_usar_modelo_falla_con_la_tarifa_caducada():
    with pytest.raises(ValueError, match="vale hasta"):
        usar_modelo(MODELO_SUPERIOR, TARIFA_SUPERIOR, hoy=date(2027, 1, 1))


def foto(completa, persp_a, persp_s, org_a, org_s, iou):
    return {
        "completa": completa,
        "perspectiva": {"anotacion": persp_a, "sistema": persp_s},
        "organizacion": {"anotacion": org_a, "sistema": org_s},
        "iou": iou,
    }


def test_medidas_automaticas_una_ejecucion_fallida_no_acierta():
    fotos = [
        foto(True, True, True, "unico", "grupo", 0.8),  # acierta las tres
        foto(True, False, True, "ninguno", "patron", None),  # acierta hay sujeto
        foto(False, False, False, "unico", "unico", None),  # falló: nada
        foto(True, False, False, "unico", "unico", 0.3),  # sujeto equivocado
    ]
    medidas = medidas_automaticas({"fotos": fotos})
    assert medidas["acuerdo_perspectiva"] == 2
    assert medidas["acuerdo_hay_sujeto"] == 3
    assert medidas["aciertos_sujeto"] == 1


def test_medidas_juicio_solo_las_fotos_de_la_muestra():
    juicio = {
        "parrafos": [
            {"foto": "f1", "c1_respeta_lectura": True, "c2_solo_medido": True},
            {"foto": "f1", "c1_respeta_lectura": True, "c2_solo_medido": False},
            {"foto": "f9", "c1_respeta_lectura": False, "c2_solo_medido": False},
        ],
        "observaciones": [
            {"foto": "f1", "c3_toca_regla_medida": True, "e8_se_ve": True},
            {"foto": "f1", "c3_toca_regla_medida": False, "e8_se_ve": True},
            {"foto": "f9", "c3_toca_regla_medida": True, "e8_se_ve": False},
        ],
    }
    medidas = medidas_juicio(juicio, ["f1"])
    assert medidas["parrafos_c1_y_c2"] == 0.5
    assert medidas["observaciones_sin_solape"] == 0.5
    assert medidas["observaciones_se_ven"] == 1.0


def medidas(perspectiva=15, sujeto=15, aciertos=10, parrafos=0.9, observaciones=0.8):
    return {
        "acuerdo_perspectiva": perspectiva,
        "acuerdo_hay_sujeto": sujeto,
        "aciertos_sujeto": aciertos,
        "parrafos_c1_y_c2": parrafos,
        "observaciones_sin_solape": observaciones,
    }


def test_mejor_con_dos_mejoras_y_ningun_empeoramiento():
    decision = decidir(medidas(), medidas(perspectiva=17, observaciones=0.9))
    assert decision["mejoras"] == 2
    assert decision["mejor"]


def test_una_diferencia_por_debajo_del_umbral_no_cuenta():
    decision = decidir(medidas(), medidas(perspectiva=16, observaciones=0.89))
    assert decision["mejoras"] == 0
    assert not decision["mejor"]


def test_no_es_mejor_si_empeora_en_alguna():
    decision = decidir(medidas(), medidas(perspectiva=17, sujeto=17, aciertos=8))
    assert (decision["mejoras"], decision["empeoramientos"]) == (2, 1)
    assert not decision["mejor"]
