"""Tests del triaje sin llamar a Gemini: esquema, coherencia, prompt, reintentos y conversión.

El agente visual se sustituye por uno falso que devuelve respuestas fijadas de antemano.
"""

import base64
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import yaml
from crewai_files import format_multimodal_content
from pydantic import ValidationError

from tfg_multiagente_composicion_fotografica.metricas import FICHAS, MAX_SUJETOS
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja, Deteccion
from tfg_multiagente_composicion_fotografica.triaje import (
    CONDICIONES_DEL_TRIAJE,
    MAX_REINTENTOS,
    ORGANIZACIONES,
    PROMPTS_PATH,
    SujetoElegido,
    Sujetos,
    Triaje,
    cargar_prompts,
    decidir_triaje,
    errores_triaje,
    hay_sujeto,
    huecos,
    prompt_correccion,
    prompt_triaje,
    prompts_vigentes,
    sujetos_a_medir,
    texto_cajas,
)

# --- Ayudas ---


def sujeto(cajas: list[int], descripcion="el perro", papel="principal") -> SujetoElegido:
    return SujetoElegido(cajas=cajas, descripcion=descripcion, papel=papel)


def respuesta(organizacion: str, *sujetos: SujetoElegido, perspectiva=False) -> Triaje:
    return Triaje(
        sujetos=Sujetos(motivo="lo que se ve", organizacion=organizacion, sujetos=list(sujetos)),
        motivo_perspectiva="las líneas",
        hay_perspectiva=perspectiva,
    )


def caja(numero: int, x1: float, x2: float) -> Caja:
    return Caja(numero=numero, x1=x1, y1=0.2, x2=x2, y2=0.8, clase="dog", confianza=0.9)


class AgenteFalso:
    """Devuelve, en orden, las respuestas que recibe; None simula una respuesta sin esquema."""

    def __init__(self, *respuestas: Triaje | None):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def kickoff(self, mensaje, response_format=None, input_files=None):
        self.llamadas.append(
            {"mensaje": mensaje, "response_format": response_format, "input_files": input_files}
        )
        triaje = self.respuestas.pop(0)
        raw = triaje.model_dump_json() if triaje is not None else "texto sin esquema"
        return SimpleNamespace(pydantic=triaje, raw=raw, usage_metrics={"total_tokens": 100})


@pytest.fixture
def deteccion(tmp_path) -> Deteccion:
    """Una detección con 3 cajas y las dos imágenes del triaje en disco (distintas entre sí)."""
    limpia = tmp_path / "limpia.png"
    cajas = tmp_path / "cajas.png"
    cv2.imwrite(str(limpia), np.full((40, 60, 3), 50, np.uint8))
    cv2.imwrite(str(cajas), np.full((40, 60, 3), 200, np.uint8))
    return Deteccion(
        cajas=[caja(1, 0.0, 0.3), caja(2, 0.4, 0.6), caja(3, 0.7, 1.0)],
        confianza_min=0.2,
        ancho=60,
        alto=40,
        limpia_path=str(limpia),
        cajas_path=str(cajas),
        verificacion_path=str(tmp_path / "verificacion.png"),
    )


# --- Esquema ---


def test_el_motivo_va_antes_de_la_decision():
    # Gemini rellena los campos en el orden del esquema: primero describe y después decide
    assert list(Sujetos.model_fields)[0] == "motivo"
    campos = list(Triaje.model_fields)
    assert campos.index("motivo_perspectiva") < campos.index("hay_perspectiva")


def test_el_triaje_responde_todas_las_condiciones_semanticas_de_las_fichas():
    # Las que no decide el código («siempre» y el umbral cromático) las decide el triaje
    condiciones = {ficha.aplica_si for ficha in FICHAS.values()}
    assert condiciones - {"siempre", "color_suficiente"} == set(CONDICIONES_DEL_TRIAJE)


@pytest.mark.parametrize(
    ("organizacion", "esperado"),
    [("ninguno", False), ("unico", True), ("grupo", True), ("varios", True), ("patron", False)],
)
def test_hay_sujeto_segun_la_organizacion(organizacion, esperado):
    assert organizacion in ORGANIZACIONES
    assert hay_sujeto(respuesta(organizacion)) is esperado


# --- Coherencia ---


@pytest.mark.parametrize(
    "triaje",
    [
        respuesta("ninguno"),
        respuesta("patron"),
        respuesta("unico", sujeto([2])),
        respuesta("unico", sujeto([])),
        respuesta("grupo", sujeto([1, 3], "la pareja")),
        respuesta("grupo", sujeto([1, 2, 3], "la familia")),
        respuesta("grupo", sujeto([], "el rebaño")),
        respuesta("varios", sujeto([1], "el perro"), sujeto([3], "el gato", "secundario")),
        respuesta("varios", sujeto([1], "el perro"), sujeto([2], "el gato")),
        respuesta(
            "varios",
            sujeto([3], "el perro", "secundario"),
            sujeto([], "el faro"),
            sujeto([1], "el gato", "secundario"),
        ),
    ],
    ids=lambda t: f"{t.sujetos.organizacion}-{[s.cajas for s in t.sujetos.sujetos]}",
)
def test_respuestas_coherentes_no_dan_errores(triaje):
    assert errores_triaje(triaje, n_cajas=3) == []


@pytest.mark.parametrize(
    ("triaje", "fragmento"),
    [
        (respuesta("ninguno", sujeto([1])), "lista de sujetos va vacía"),
        (respuesta("patron", sujeto([])), "lista de sujetos va vacía"),
        (respuesta("unico"), "exactamente un sujeto, no 0"),
        (respuesta("unico", sujeto([1]), sujeto([2])), "exactamente un sujeto, no 2"),
        (respuesta("grupo"), "exactamente un sujeto, no 0"),
        (respuesta("varios", sujeto([1])), "de 2 a 3 sujetos, no 1"),
        (
            respuesta("varios", *(sujeto([n], f"el perro {n}") for n in range(1, 5))),
            "de 2 a 3 sujetos, no 4",
        ),
        (respuesta("unico", sujeto([1, 2])), "una caja o ninguna"),
        (respuesta("varios", sujeto([1, 2]), sujeto([3])), "una caja o ninguna"),
        (respuesta("grupo", sujeto([2], "la pareja")), "dos cajas o más"),
        (respuesta("unico", sujeto([4])), "La caja 4 no existe"),
        (respuesta("unico", sujeto([0])), "La caja 0 no existe"),
        (respuesta("grupo", sujeto([1, 1], "la pareja")), "La caja 1 está en más de un sujeto"),
        (respuesta("varios", sujeto([2]), sujeto([2], "el gato")), "La caja 2 está en más"),
        (
            respuesta("varios", sujeto([1], papel="secundario"), sujeto([2], papel="secundario")),
            "al menos un sujeto es principal",
        ),
        (respuesta("unico", sujeto([1], papel="secundario")), "el sujeto es principal"),
        (respuesta("unico", sujeto([1], descripcion="  ")), "no tiene descripción"),
    ],
)
def test_respuestas_incoherentes_dan_su_error(triaje, fragmento):
    errores = errores_triaje(triaje, n_cajas=3)
    assert any(fragmento in error for error in errores), errores


def test_sin_cajas_cualquier_numero_de_caja_es_un_error():
    assert errores_triaje(respuesta("unico", sujeto([])), n_cajas=0) == []
    errores = errores_triaje(respuesta("unico", sujeto([1])), n_cajas=0)
    assert errores == [f"La caja 1 no existe: {texto_cajas(0)}"]


def test_el_maximo_de_sujetos_es_el_del_contrato():
    tres = [sujeto([n], f"el perro {n}") for n in range(1, MAX_SUJETOS + 1)]
    assert errores_triaje(respuesta("varios", *tres), n_cajas=MAX_SUJETOS) == []


# --- Fichero de prompts ---


def guardar_prompts_modificados(tmp_path, cambiar) -> str:
    """Copia de prompts/agente_visual.yaml con un cambio, para probar la guarda al cargar."""
    datos = yaml.safe_load(PROMPTS_PATH.read_text(encoding="utf-8"))
    cambiar(datos)
    ruta = tmp_path / "prompts.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    return ruta


def test_el_fichero_de_prompts_del_sistema_carga():
    prompts = cargar_prompts()
    assert prompts.version
    assert prompts.agente.role and prompts.agente.goal and prompts.agente.backstory


def test_huecos_de_un_texto():
    assert huecos("tiene {n} cajas, del 1 al {n}") == {"n"}
    assert huecos("sin huecos") == set()
    assert huecos("{prompt}\n{respuesta} y {errores}") == {"prompt", "respuesta", "errores"}


@pytest.mark.parametrize(
    ("cambiar", "mensaje"),
    [
        (lambda d: d["triaje"].update(plantilla="Sobre las cajas: {caja}"), "triaje.plantilla"),
        (lambda d: d["triaje"].update(plantilla="Sin el dato de las cajas"), "triaje.plantilla"),
        (lambda d: d["triaje"]["cajas"].update(varias="tiene cajas"), "triaje.cajas.varias"),
        (lambda d: d["triaje"]["cajas"].update(una="la caja {n}"), "triaje.cajas.una"),
        (lambda d: d["triaje"].update(correccion="{prompt} {respuesta}"), "triaje.correccion"),
    ],
)
def test_falla_si_un_texto_no_tiene_exactamente_sus_huecos(tmp_path, cambiar, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


@pytest.mark.parametrize(
    "cambiar",
    [
        lambda d: d.pop("version"),
        lambda d: d.update(version=""),
        lambda d: d["agente"].pop("backstory"),
        lambda d: d["triaje"].update(plantila="campo mal escrito"),
    ],
    ids=["sin_version", "version_vacia", "falta_un_campo", "campo_desconocido"],
)
def test_falla_si_el_fichero_no_tiene_la_estructura_esperada(tmp_path, cambiar):
    with pytest.raises(ValidationError):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


# --- Prompt ---


def test_texto_cajas_segun_cuantas_hay():
    assert "no tiene cajas" in texto_cajas(0) and "lista de cajas vacía" in texto_cajas(0)
    assert texto_cajas(1) == "la segunda imagen tiene 1 caja, la número 1."
    assert texto_cajas(7) == "la segunda imagen tiene 7 cajas, numeradas del 1 al 7."


def test_el_prompt_dice_cuantas_cajas_hay_y_no_deja_huecos_sin_rellenar():
    prompt = prompt_triaje(5)
    assert texto_cajas(5) in prompt
    assert "{" not in prompt and "}" not in prompt


def test_el_prompt_lleva_las_definiciones_de_la_guia():
    prompt = prompt_triaje(3)
    for organizacion in ORGANIZACIONES:
        assert f"- {organizacion}:" in prompt
    for clave in ("entero o casi", "sin caja", "un grupo parcial", "líneas rectas", "escorzo"):
        assert clave in prompt


def test_el_prompt_de_correccion_lleva_la_respuesta_y_los_errores():
    mensaje = prompt_correccion("PROMPT", '{"a": 1}', ["error uno", "error dos"])
    assert mensaje.startswith("PROMPT")
    assert '{"a": 1}' in mensaje
    assert "- error uno\n- error dos" in mensaje


# --- Llamada al agente y reintentos ---


def test_respuesta_coherente_a_la_primera(deteccion):
    buena = respuesta("unico", sujeto([2]), perspectiva=True)
    agente = AgenteFalso(buena)
    resultado = decidir_triaje(deteccion, agente)

    assert resultado.triaje == buena
    assert resultado.version_prompt == prompts_vigentes().version
    assert len(resultado.intentos) == 1
    intento = resultado.intentos[0]
    assert intento.errores == [] and intento.uso == {"total_tokens": 100}
    assert intento.respuesta == buena.model_dump_json() and intento.segundos >= 0

    llamada = agente.llamadas[0]
    assert llamada["mensaje"] == prompt_triaje(3)
    assert llamada["response_format"] is Triaje


def test_le_pasa_la_foto_limpia_y_despues_la_de_cajas(deteccion):
    agente = AgenteFalso(respuesta("ninguno"))
    decidir_triaje(deteccion, agente)

    imagenes = agente.llamadas[0]["input_files"]
    fuentes = [str(imagen.source.path) for imagen in imagenes.values()]
    assert fuentes == [deteccion.limpia_path, deteccion.cajas_path]


def test_gemini_recibe_el_texto_y_las_imagenes_en_ese_orden(deteccion):
    # Gemini no recibe el nombre de cada imagen: el prompt se refiere a ellas por su orden
    agente = AgenteFalso(respuesta("ninguno"))
    decidir_triaje(deteccion, agente)

    bloques = format_multimodal_content(
        agente.llamadas[0]["input_files"], provider="gemini", text="prompt"
    )
    datos = [base64.b64decode(b["inlineData"]["data"]) for b in bloques if "inlineData" in b]
    assert "text" in bloques[0] and len(bloques) == 3
    assert [cv2.imdecode(np.frombuffer(d, np.uint8), 1)[0, 0, 0] for d in datos] == [50, 200]


def test_reintenta_con_los_errores_y_acepta_la_correccion(deteccion):
    mala = respuesta("grupo", sujeto([2], "la pareja"))
    buena = respuesta("grupo", sujeto([1, 2], "la pareja"))
    agente = AgenteFalso(mala, buena)
    resultado = decidir_triaje(deteccion, agente)

    assert resultado.triaje == buena
    assert [bool(i.errores) for i in resultado.intentos] == [True, False]
    segundo = agente.llamadas[1]["mensaje"]
    assert segundo.startswith(prompt_triaje(3))
    assert mala.model_dump_json() in segundo
    assert resultado.intentos[0].errores[0] in segundo


def test_una_respuesta_sin_esquema_tambien_se_reintenta(deteccion):
    agente = AgenteFalso(None, respuesta("patron"))
    resultado = decidir_triaje(deteccion, agente)

    assert resultado.intentos[0].errores == ["La respuesta no sigue el esquema pedido."]
    assert resultado.triaje.sujetos.organizacion == "patron"


def test_falla_de_forma_ruidosa_si_nunca_es_coherente(deteccion):
    mala = respuesta("unico", sujeto([9]))
    agente = AgenteFalso(*[mala] * (1 + MAX_REINTENTOS))

    with pytest.raises(RuntimeError, match="La caja 9 no existe"):
        decidir_triaje(deteccion, agente)
    assert len(agente.llamadas) == 1 + MAX_REINTENTOS


# --- Del triaje a la medida ---


def test_sujetos_a_medir_lleva_las_coordenadas_de_sus_cajas(deteccion):
    triaje = respuesta(
        "varios", sujeto([3], "el perro"), sujeto([], "el faro"), sujeto([1], "el gato")
    )
    sujetos = sujetos_a_medir(triaje, deteccion.cajas)

    assert [s.descripcion for s in sujetos] == ["el perro", "el faro", "el gato"]
    assert [(c.x1, c.x2) for c in sujetos[0].cajas] == [(0.7, 1.0)]
    assert sujetos[1].cajas == []
    assert [(c.x1, c.y1, c.x2, c.y2) for c in sujetos[2].cajas] == [(0.0, 0.2, 0.3, 0.8)]


def test_un_grupo_es_un_sujeto_con_todas_sus_cajas(deteccion):
    triaje = respuesta("grupo", sujeto([3, 1], "la pareja"))
    (grupo,) = sujetos_a_medir(triaje, deteccion.cajas)
    assert [c.x1 for c in grupo.cajas] == [0.7, 0.0]  # en el orden que eligió el agente


def test_sin_sujeto_no_hay_nada_que_medir(deteccion):
    assert sujetos_a_medir(respuesta("ninguno"), deteccion.cajas) == []
