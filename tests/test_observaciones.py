"""Tests de las observaciones visuales no medidas sin llamar a Gemini: textos, prompt,
verificador y reintentos.

El agente visual se sustituye por uno falso que devuelve respuestas fijadas de antemano.
"""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from tfg_multiagente_composicion_fotografica.agente_visual import (
    ASPECTOS,
    PROMPTS_PATH,
    cargar_prompts,
    prompts_vigentes,
)
from tfg_multiagente_composicion_fotografica.agentes import (
    MAX_REINTENTOS,
    SIN_ESQUEMA,
    rellenar_correccion,
)
from tfg_multiagente_composicion_fotografica.metricas import FICHAS
from tfg_multiagente_composicion_fotografica.observaciones import (
    MAX_OBSERVACIONES,
    Observacion,
    Observaciones,
    errores_observaciones,
    observar,
    prompt_observaciones,
    reglas_medidas,
)
from tfg_multiagente_composicion_fotografica.tools.deteccion import Deteccion

# --- Ayudas ---


def respuesta(*pares: tuple[str, str]) -> Observaciones:
    """Observaciones a partir de pares (aspecto, texto)."""
    return Observaciones(
        observaciones=[Observacion(aspecto=aspecto, texto=texto) for aspecto, texto in pares]
    )


BUENA = respuesta(
    ("horizonte", "El horizonte cae un poco hacia la derecha."),
    ("luz", "Una luz lateral y suave da volumen al perro."),
)


class AgenteFalso:
    """Devuelve, en orden, las respuestas que recibe; None simula una respuesta sin esquema."""

    def __init__(self, *respuestas: Observaciones | None):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def kickoff(self, mensaje, response_format=None, input_files=None):
        self.llamadas.append(
            {"mensaje": mensaje, "response_format": response_format, "input_files": input_files}
        )
        salida = self.respuestas.pop(0)
        raw = salida.model_dump_json() if salida is not None else "texto sin esquema"
        return SimpleNamespace(pydantic=salida, raw=raw, usage_metrics={"total_tokens": 80})


@pytest.fixture
def deteccion(tmp_path) -> Deteccion:
    """Una detección con la foto limpia y la de cajas en disco (distintas entre sí)."""
    limpia = tmp_path / "limpia.png"
    cajas = tmp_path / "cajas.png"
    cv2.imwrite(str(limpia), np.full((40, 60, 3), 50, np.uint8))
    cv2.imwrite(str(cajas), np.full((40, 60, 3), 200, np.uint8))
    return Deteccion(
        cajas=[],
        confianza_min=0.2,
        ancho=60,
        alto=40,
        limpia_path=str(limpia),
        cajas_path=str(cajas),
        verificacion_path=str(tmp_path / "verificacion.png"),
    )


# --- Fichero de prompts (sección de las observaciones) ---


def guardar_prompts_modificados(tmp_path, cambiar):
    """Copia de prompts/agente_visual.yaml con un cambio, para probar la guarda al cargar."""
    datos = yaml.safe_load(PROMPTS_PATH.read_text(encoding="utf-8"))
    cambiar(datos)
    ruta = tmp_path / "prompts.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    return ruta


def test_hay_una_definicion_por_aspecto():
    assert set(cargar_prompts().observaciones.aspectos) == set(ASPECTOS)


@pytest.mark.parametrize(
    ("cambiar", "mensaje"),
    [
        (
            lambda d: d["observaciones"].update(plantilla="{reglas_medidas} sin aspectos"),
            "observaciones.plantilla",
        ),
        (
            lambda d: d["observaciones"].update(plantilla="{reglas_medidas} {aspecto}"),
            "observaciones.plantilla",
        ),
        (
            lambda d: d["observaciones"].update(correccion="{prompt} {errores}"),
            "observaciones.correccion",
        ),
        (lambda d: d["observaciones"]["aspectos"].pop("luz"), "observaciones.aspectos"),
        (
            lambda d: d["observaciones"]["aspectos"].update(color="la armonía de color"),
            "observaciones.aspectos",
        ),
    ],
)
def test_falla_si_un_texto_no_cuadra(tmp_path, cambiar, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


@pytest.mark.parametrize(
    "cambiar",
    [
        lambda d: d.pop("observaciones"),
        lambda d: d["observaciones"].pop("correccion"),
        lambda d: d["observaciones"].update(plantila="campo mal escrito"),
    ],
    ids=["sin_seccion", "falta_un_campo", "campo_desconocido"],
)
def test_falla_si_la_seccion_no_tiene_la_estructura_esperada(tmp_path, cambiar):
    with pytest.raises(ValidationError):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


# --- Prompt ---


def test_las_reglas_medidas_salen_del_registro_sin_repetir():
    reglas = reglas_medidas()
    assert len(reglas) == len(set(reglas))
    assert set(reglas) == {ficha.regla for ficha in FICHAS.values()}
    # Las 9 reglas que cubren las herramientas (memory-bank/metricas.md)
    assert len(reglas) == 9
    assert reglas[0] == "colocación del sujeto"  # orden del registro


def test_el_prompt_lleva_las_reglas_medidas_y_los_aspectos():
    prompt = prompt_observaciones()
    for regla in reglas_medidas():
        assert f"- {regla}\n" in prompt
    for aspecto, texto in prompts_vigentes().observaciones.aspectos.items():
        assert f"- {aspecto}: {texto}" in prompt
    assert "{" not in prompt and "}" not in prompt


def test_el_prompt_no_lleva_ninguna_medida():
    # El agente visual no recibe cifras: ningún identificador ni ninguna cita de métrica
    prompt = prompt_observaciones()
    assert "[" not in prompt
    # «contraste» es también una palabra corriente, que el prompt usa para nombrar la regla
    for nombre in FICHAS.keys() - {"contraste"}:
        assert nombre not in prompt


# --- Verificador ---


def test_unas_observaciones_correctas_no_dan_errores():
    assert errores_observaciones(BUENA) == []


def test_cero_observaciones_es_una_respuesta_valida():
    # Si ningún aspecto destaca, el agente calla antes que inventar
    assert errores_observaciones(respuesta()) == []


def test_el_maximo_de_observaciones():
    aspectos = ASPECTOS[: MAX_OBSERVACIONES + 1]
    justas = respuesta(*[(a, "Algo que se ve.") for a in aspectos[:-1]])
    de_mas = respuesta(*[(a, "Algo que se ve.") for a in aspectos])
    assert errores_observaciones(justas) == []
    assert errores_observaciones(de_mas) == [
        f"Hay {MAX_OBSERVACIONES + 1} observaciones y el máximo es {MAX_OBSERVACIONES}: "
        "quédate con las que más pesen en la composición."
    ]


def test_un_aspecto_repetido():
    repetida = respuesta(("luz", "Luz lateral."), ("luz", "Luz suave."))
    assert errores_observaciones(repetida) == [
        "El aspecto «luz» está repetido: une sus observaciones en una."
    ]


@pytest.mark.parametrize("texto", ["", "   "])
def test_una_observacion_sin_texto(texto):
    assert errores_observaciones(respuesta(("simetria", texto))) == [
        "La observación de «simetria» no tiene texto."
    ]


@pytest.mark.parametrize(
    ("texto", "cifras"),
    [
        ("El horizonte se inclina unos 5°.", ["5"]),
        ("El cielo ocupa un 60 % y el suelo 0,4.", ["60", "0,4"]),
        ("La regla de los 3 tercios.", ["3"]),
    ],
)
def test_ninguna_cifra(texto, cifras):
    assert errores_observaciones(respuesta(("horizonte", texto))) == [
        f"En la observación de «horizonte» hay una cifra: {cifra}. No escribas cifras: "
        "no tienes ninguna medida."
        for cifra in cifras
    ]


@pytest.mark.parametrize("texto", ["El horizonte [inclinado].", "Una nota] suelta."])
def test_ningun_corchete(texto):
    assert errores_observaciones(respuesta(("horizonte", texto))) == [
        "En la observación de «horizonte» hay corchetes: no los uses, parecerían la cita de "
        "una medida."
    ]


def test_un_aspecto_fuera_de_la_lista_no_sigue_el_esquema():
    # La lista cerrada la impone el esquema: «color» es una regla que ya se mide
    with pytest.raises(ValidationError):
        Observacion(aspecto="color", texto="Colores complementarios.")


# --- Llamada al agente y reintentos ---


def test_observaciones_validas_a_la_primera(deteccion):
    agente = AgenteFalso(BUENA)
    resultado = observar(deteccion, agente)

    assert resultado.observaciones == BUENA
    assert resultado.version_prompt == prompts_vigentes().version
    assert len(resultado.intentos) == 1
    intento = resultado.intentos[0]
    assert intento.errores == [] and intento.uso == {"total_tokens": 80}

    llamada = agente.llamadas[0]
    assert llamada["mensaje"] == prompt_observaciones()
    assert llamada["response_format"] is Observaciones


def test_solo_ve_la_foto_limpia(deteccion):
    agente = AgenteFalso(BUENA)
    observar(deteccion, agente)

    imagenes = agente.llamadas[0]["input_files"]
    assert [str(imagen.source.path) for imagen in imagenes.values()] == [deteccion.limpia_path]


def test_reintenta_con_los_errores_del_verificador(deteccion):
    mala = respuesta(("luz", "Ilumina un 80 % del encuadre."))
    agente = AgenteFalso(mala, BUENA)
    resultado = observar(deteccion, agente)

    assert resultado.observaciones == BUENA
    assert [bool(i.errores) for i in resultado.intentos] == [True, False]
    assert agente.llamadas[1]["mensaje"] == rellenar_correccion(
        prompts_vigentes().observaciones.correccion,
        prompt_observaciones(),
        mala.model_dump_json(),
        resultado.intentos[0].errores,
    )
    # El nuevo intento vuelve a llevar la foto
    assert agente.llamadas[1]["input_files"] == agente.llamadas[0]["input_files"]


def test_una_respuesta_sin_esquema_tambien_se_reintenta(deteccion):
    agente = AgenteFalso(None, BUENA)
    resultado = observar(deteccion, agente)

    assert resultado.intentos[0].errores == [SIN_ESQUEMA]
    assert resultado.observaciones == BUENA


def test_falla_de_forma_ruidosa_si_nunca_pasa_el_verificador(deteccion):
    mala = respuesta(("luz", "Luz lateral."), ("luz", "Luz suave."))
    agente = AgenteFalso(*[mala] * (1 + MAX_REINTENTOS))

    with pytest.raises(RuntimeError, match="^El paso de las observaciones no dio una respuesta"):
        observar(deteccion, agente)
    assert len(agente.llamadas) == 1 + MAX_REINTENTOS
