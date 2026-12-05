"""Tests de las piezas comunes de los agentes: huecos de los textos y llamadas con reintentos.

Los reintentos se prueban también a través de cada agente (test_triaje.py y test_critica.py).
"""

from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.agentes import (
    MAX_REINTENTOS,
    SIN_ESQUEMA,
    comprobar_huecos,
    huecos,
    pedir_con_reintentos,
    rellenar_correccion,
)

CORRECCION = "{prompt}|{respuesta}|{errores}"


class Respuesta(BaseModel):
    valor: int


class AgenteFalso:
    """Devuelve, en orden, las respuestas que recibe; None simula una respuesta sin esquema."""

    def __init__(self, *respuestas: Respuesta | None):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def kickoff(self, mensaje, response_format=None, input_files=None):
        self.llamadas.append((mensaje, response_format, input_files))
        respuesta = self.respuestas.pop(0)
        raw = respuesta.model_dump_json() if respuesta is not None else "sin esquema"
        return SimpleNamespace(pydantic=respuesta, raw=raw, usage_metrics={"total_tokens": 7})


def errores_par(respuesta: Respuesta) -> list[str]:
    return [] if respuesta.valor % 2 == 0 else [f"{respuesta.valor} no es par."]


def pedir(agente, **opciones):
    return pedir_con_reintentos(
        agente, "PROMPT", Respuesta, errores_par, CORRECCION, "el ejemplo", **opciones
    )


# --- Huecos ---


def test_huecos_de_un_texto():
    assert huecos("tiene {n} cajas, del 1 al {n}") == {"n"}
    assert huecos("sin huecos") == set()
    assert huecos("{prompt}\n{respuesta} y {errores}") == {"prompt", "respuesta", "errores"}


class Interior(BaseModel):
    texto: str


class Textos(BaseModel):
    interior: Interior


def test_comprobar_huecos_sigue_la_ruta_del_texto():
    textos = Textos(interior=Interior(texto="{a} y {b}"))
    comprobar_huecos(textos, {"interior.texto": {"a", "b"}}, "fichero.yaml")  # no falla


@pytest.mark.parametrize("texto", ["{a}", "{a} {b} {c}", "{a} {bb}"])
def test_comprobar_huecos_falla_si_falta_o_sobra_alguno(texto):
    with pytest.raises(ValueError, match="fichero.yaml, interior.texto"):
        comprobar_huecos(
            Textos(interior=Interior(texto=texto)), {"interior.texto": {"a", "b"}}, "fichero.yaml"
        )


def test_rellenar_correccion():
    assert rellenar_correccion(CORRECCION, "P", "R", ["uno", "dos"]) == "P|R|- uno\n- dos"


# --- Llamadas con reintentos ---


def test_respuesta_valida_a_la_primera():
    agente = AgenteFalso(Respuesta(valor=2))
    respuesta, intentos = pedir(agente)

    assert respuesta == Respuesta(valor=2)
    assert len(intentos) == 1 and intentos[0].errores == []
    assert intentos[0].uso == {"total_tokens": 7} and intentos[0].segundos >= 0
    assert agente.llamadas == [("PROMPT", Respuesta, None)]


def test_pasa_las_imagenes_en_cada_intento():
    agente = AgenteFalso(Respuesta(valor=1), Respuesta(valor=2))
    pedir(agente, input_files={"foto": "imagen"})
    assert [llamada[2] for llamada in agente.llamadas] == [{"foto": "imagen"}] * 2


def test_reintenta_con_la_respuesta_y_los_errores():
    agente = AgenteFalso(Respuesta(valor=3), None, Respuesta(valor=4))
    respuesta, intentos = pedir(agente)

    assert respuesta == Respuesta(valor=4)
    assert [i.errores for i in intentos] == [["3 no es par."], [SIN_ESQUEMA], []]
    assert agente.llamadas[1][0] == 'PROMPT|{"valor":3}|- 3 no es par.'
    # Cada corrección parte del prompt original, no de la corrección anterior
    assert agente.llamadas[2][0] == f"PROMPT|sin esquema|- {SIN_ESQUEMA}"


def test_falla_de_forma_ruidosa_tras_los_reintentos():
    agente = AgenteFalso(*[Respuesta(valor=5)] * (1 + MAX_REINTENTOS))
    intentos = 1 + MAX_REINTENTOS
    with pytest.raises(RuntimeError, match=rf"^El ejemplo no dio .* {intentos} intentos.*5 no es"):
        pedir(agente)
    assert len(agente.llamadas) == 1 + MAX_REINTENTOS
