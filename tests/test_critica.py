"""Tests de la crítica medida sin llamar a Gemini: prompt, verificador de citas y reintentos.

Los hechos salen de `consolidar_medidas` con métricas sintéticas, como en el Flow. El agente
técnico se sustituye por uno falso que devuelve críticas fijadas de antemano.
"""

from types import SimpleNamespace

import pytest
import yaml
from pydantic import BaseModel, ValidationError

from tfg_multiagente_composicion_fotografica.agentes import MAX_REINTENTOS, rellenar_correccion
from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, consolidar_medidas
from tfg_multiagente_composicion_fotografica.critica import (
    PROMPTS_PATH,
    Critica,
    Parrafo,
    cargar_prompts,
    cifras_sin_cita,
    dimensiones_con_hechos,
    errores_critica,
    linea_hecho,
    prompt_critica,
    prompts_vigentes,
    redactar_critica,
    texto_hechos,
)
from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    NOMBRES_DIMENSIONES,
    InformeHerramienta,
    medida,
    no_medida,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto, cargar_clases
from tfg_multiagente_composicion_fotografica.tools.luz_tono import EvidenciaLuzTono
from tfg_multiagente_composicion_fotografica.triaje import SujetoElegido, Sujetos, Triaje

# Fila «animal» de W: espacio (0,32) > luz (0,30) > composición (0,24) > líneas (0,14)
PESOS_ANIMAL = {
    "composicion_espacial": 0.24,
    "lineas_direccion": 0.14,
    "espacio_aislamiento": 0.32,
    "luz_tono": 0.30,
}
MOTIVO_LINEAS = "Hay muy pocas líneas inclinadas para medir la convergencia."


# --- Ayudas ---


class EvidenciaVacia(BaseModel):
    pass


def informe(metricas, evidencia=None) -> InformeHerramienta:
    return InformeHerramienta(
        metricas=metricas, evidencia=evidencia or EvidenciaVacia(), verificacion_path=""
    )


def consolidacion(descripcion="el perro") -> Consolidacion:
    """Un retrato de animal: sujeto medido, perspectiva sin medir y sin color suficiente."""
    triaje = Triaje(
        sujetos=Sujetos(
            motivo="",
            organizacion="unico",
            sujetos=[SujetoElegido(cajas=[1], descripcion=descripcion, papel="principal")],
        ),
        motivo_perspectiva="",
        hay_perspectiva=True,
    )
    luz = informe(
        [
            medida("luminosidad_media", 50.0),
            medida("contraste", 20.0),
            medida("recorte_sombras", 0.5),
            medida("recorte_luces", 0.0),
        ],
        EvidenciaLuzTono(
            ancho=100, alto=100, ratio_cromatico=0.05, color_suficiente=False, matices=[],
            pesos=[], spread=0.0,
        ),
    )
    lineas = informe([no_medida("fuerza_convergencia", MOTIVO_LINEAS)])
    saliencia = informe([medida("d_equilibrio", 0.05, detalle="hacia arriba")])
    sujetos = informe(
        [
            medida("d_tercios", 0.03, sujeto=1, detalle="punto fuerte superior izquierdo"),
            medida("d_centro", 0.15, sujeto=1),
            medida("separacion_detalle", 0.5, sujeto=1),
            medida("espacio_negativo", 80.0),
        ]
    )
    contexto = Contexto(
        etiqueta="animal", confianza=0.9, pesos=PESOS_ANIMAL, probabilidades={"animal": 0.9},
        umbral=0.85,
    )
    return consolidar_medidas(triaje, contexto, [luz, lineas, saliencia], sujetos)


def critica_valida(c: Consolidacion) -> Critica:
    """Un párrafo por dimensión con hechos, en su orden, que cita todos sus hechos."""
    return Critica(
        parrafos=[
            Parrafo(
                dimension=dimension,
                texto=" ".join(f"Algo {h.cita}." for h in c.hechos if h.dimension == dimension),
            )
            for dimension in dimensiones_con_hechos(c)
        ]
    )


def con_texto(critica: Critica, posicion: int, texto: str) -> Critica:
    """La misma crítica con el texto de un párrafo cambiado."""
    parrafos = list(critica.parrafos)
    parrafos[posicion] = Parrafo(dimension=parrafos[posicion].dimension, texto=texto)
    return Critica(parrafos=parrafos)


class AgenteFalso:
    def __init__(self, *respuestas: Critica):
        self.respuestas = list(respuestas)
        self.llamadas = []

    def kickoff(self, mensaje, response_format=None, input_files=None):
        self.llamadas.append(
            {"mensaje": mensaje, "response_format": response_format, "input_files": input_files}
        )
        critica = self.respuestas.pop(0)
        return SimpleNamespace(
            pydantic=critica, raw=critica.model_dump_json(), usage_metrics={"total_tokens": 50}
        )


# --- Fichero de prompts ---


def guardar_prompts_modificados(tmp_path, cambiar):
    datos = yaml.safe_load(PROMPTS_PATH.read_text(encoding="utf-8"))
    cambiar(datos)
    ruta = tmp_path / "prompts.yaml"
    ruta.write_text(yaml.safe_dump(datos, allow_unicode=True), encoding="utf-8")
    return ruta


def test_el_fichero_de_prompts_del_sistema_carga():
    prompts = cargar_prompts()
    assert prompts.version
    assert prompts.agente.role and prompts.agente.goal and prompts.agente.backstory
    assert set(prompts.critica.contextos) == {*cargar_clases(), "otro"}


@pytest.mark.parametrize(
    ("cambiar", "mensaje"),
    [
        (lambda d: d["critica"].update(plantilla="{contexto} sin hechos"), "critica.plantilla"),
        (lambda d: d["critica"].update(plantilla="{contexto} {hecho}"), "critica.plantilla"),
        (lambda d: d["critica"].update(correccion="{prompt} {errores}"), "critica.correccion"),
        (lambda d: d["critica"]["contextos"].pop("paisaje"), "critica.contextos"),
        (lambda d: d["critica"]["contextos"].update(retrato="Es un retrato."), "critica.contextos"),
    ],
)
def test_falla_si_un_texto_no_cuadra(tmp_path, cambiar, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


@pytest.mark.parametrize(
    "cambiar",
    [
        lambda d: d.pop("version"),
        lambda d: d["agente"].pop("goal"),
        lambda d: d["critica"].update(plantila="campo mal escrito"),
    ],
    ids=["sin_version", "falta_un_campo", "campo_desconocido"],
)
def test_falla_si_el_fichero_no_tiene_la_estructura_esperada(tmp_path, cambiar):
    with pytest.raises(ValidationError):
        cargar_prompts(guardar_prompts_modificados(tmp_path, cambiar))


def test_hay_un_nombre_por_dimension():
    assert set(NOMBRES_DIMENSIONES) == set(DIMENSIONES)


# --- Prompt ---


def test_solo_las_dimensiones_con_hechos_en_el_orden_de_w():
    # Líneas tiene una métrica, pero no medida: no tiene hechos ni párrafo
    assert dimensiones_con_hechos(consolidacion()) == [
        "espacio_aislamiento", "luz_tono", "composicion_espacial"
    ]


def test_linea_de_un_hecho_global_y_de_uno_por_sujeto():
    hechos = {h.id: h for h in consolidacion().hechos}
    assert linea_hecho(hechos["luminosidad_media"]) == (
        "- Clave tonal. Qué mide: Luminosidad media de la foto, de 0 (negro) a 100 (blanco). "
        "Lectura: clave media. Cita: [luminosidad_media = 50,0]"
    )
    linea = linea_hecho(hechos["d_tercios_s1"])
    assert linea.startswith("- Colocación del sujeto. Sujeto: el perro. Qué mide: Distancia")
    assert linea.endswith(
        "Lectura: sobre un punto fuerte. Detalle: punto fuerte superior izquierdo. "
        "Cita: [d_tercios_s1 = 0,030]"
    )


def test_los_hechos_van_bajo_su_dimension_en_orden():
    texto = texto_hechos(consolidacion())
    encabezados = [linea for linea in texto.splitlines() if linea.startswith("###")]
    assert encabezados == [
        "### 1. Espacio y aislamiento (dimension: espacio_aislamiento)",
        "### 2. Luz y tono (dimension: luz_tono)",
        "### 3. Composición espacial (dimension: composicion_espacial)",
    ]


def test_el_prompt_lleva_el_contexto_y_todas_las_citas():
    c = consolidacion()
    prompt = prompt_critica(c)
    assert prompts_vigentes().critica.contextos["animal"] in prompt
    for hecho in c.hechos:
        assert hecho.cita in prompt
    assert "{" not in prompt and "}" not in prompt


def test_el_prompt_no_lleva_los_pesos_ni_lo_no_medido():
    c = consolidacion()
    prompt = prompt_critica(c)
    for peso in PESOS_ANIMAL.values():
        assert f"{peso:.2f}".replace(".", ",") not in prompt
        assert str(peso) not in prompt
    assert MOTIVO_LINEAS not in prompt
    assert "Líneas y dirección" not in prompt
    assert c.no_medidas  # la perspectiva sí estaba entre lo no medido


# --- Verificador ---


def test_una_critica_que_cita_todo_bien_no_da_errores():
    c = consolidacion()
    assert errores_critica(critica_valida(c), c) == []


def test_se_puede_citar_un_hecho_mas_de_una_vez():
    c = consolidacion()
    critica = critica_valida(c)
    otra_vez = " Y otra vez [espacio_negativo = 80,0]."
    repetida = con_texto(critica, 0, critica.parrafos[0].texto + otra_vez)
    assert errores_critica(repetida, c) == []


@pytest.mark.parametrize(
    "cita",
    [
        "[espacio_negativo = 80]",  # sin los decimales de la cita
        "[espacio_negativo = 80.0]",  # punto decimal
        "[espacio_negativo=80,0]",  # sin espacios
        "[espacio_negativos = 80,0]",  # id inventado
        "[nota]",  # corchetes para otra cosa
    ],
)
def test_lo_que_va_entre_corchetes_tiene_que_ser_una_cita_exacta(cita):
    c = consolidacion()
    critica = critica_valida(c)
    texto = critica.parrafos[0].texto.replace("[espacio_negativo = 80,0]", cita)
    errores = errores_critica(con_texto(critica, 0, texto), c)
    assert errores == [
        f"{cita} no es ninguna de las citas de las medidas: cópiala tal cual o quítala.",
        "Falta citar [espacio_negativo = 80,0] en el párrafo de «Espacio y aislamiento».",
    ]


def test_una_cita_en_el_parrafo_de_otra_dimension():
    c = consolidacion()
    critica = critica_valida(c)
    # Se lleva la cita de la luminosidad del párrafo de luz (1) al de composición (2)
    luz = critica.parrafos[1].texto.replace("[luminosidad_media = 50,0]", "")
    movida = con_texto(con_texto(critica, 1, luz), 2, "Algo [luminosidad_media = 50,0].")
    errores = errores_critica(movida, c)
    assert (
        "[luminosidad_media = 50,0] es de «Luz y tono» y está en el párrafo de «Composición "
        "espacial»." in errores
    )
    assert "Falta citar [luminosidad_media = 50,0] en el párrafo de «Luz y tono»." in errores


def test_falta_citar_un_hecho():
    c = consolidacion()
    critica = critica_valida(c)
    sin_contraste = critica.parrafos[1].texto.replace("[contraste = 20,0]", "")
    errores = errores_critica(con_texto(critica, 1, sin_contraste), c)
    assert errores == ["Falta citar [contraste = 20,0] en el párrafo de «Luz y tono»."]


@pytest.mark.parametrize(
    ("anadido", "cifra"),
    [
        ("Ocupa un 80 % del encuadre.", "80"),
        ("La luminosidad ronda 50,0.", "50,0"),
        ("Está a 0.15 del centro.", "0.15"),
        ("Gira unos 45°.", "45"),
    ],
)
def test_no_puede_haber_cifras_fuera_de_las_citas(anadido, cifra):
    c = consolidacion()
    critica = critica_valida(c)
    errores = errores_critica(con_texto(critica, 0, f"{critica.parrafos[0].texto} {anadido}"), c)
    assert errores == [
        f"En el párrafo de «Espacio y aislamiento» hay una cifra fuera de las citas: {cifra}."
    ]


def test_el_nombre_de_un_sujeto_puede_llevar_un_numero():
    c = consolidacion(descripcion="la oveja 2")
    critica = critica_valida(c)
    texto = f"La oveja 2 tiene más detalle que el fondo. {critica.parrafos[0].texto}"
    assert errores_critica(con_texto(critica, 0, texto), c) == []


def test_cifras_sin_cita():
    texto = "Un 80 % [espacio_negativo = 80,0] y el perro 3 a 0,5 [d_tercios_s1 = 0,030]."
    assert cifras_sin_cita(texto, []) == ["80", "3", "0,5"]
    assert cifras_sin_cita(texto, ["el perro 3"]) == ["80", "0,5"]


@pytest.mark.parametrize(
    "dimensiones",
    [
        ["luz_tono", "espacio_aislamiento", "composicion_espacial"],  # orden cambiado
        ["espacio_aislamiento", "luz_tono"],  # falta una
        ["espacio_aislamiento", "luz_tono", "composicion_espacial", "lineas_direccion"],  # sobra
        ["espacio_aislamiento", "luz_tono", "luz_tono", "composicion_espacial"],  # repetida
    ],
    ids=["orden", "falta", "sobra", "repetida"],
)
def test_un_parrafo_por_dimension_con_hechos_en_el_orden_de_w(dimensiones):
    c = consolidacion()
    critica = Critica(parrafos=[Parrafo(dimension=d, texto="Sin citas.") for d in dimensiones])
    errores = errores_critica(critica, c)
    assert errores[0] == (
        "Tiene que haber un párrafo por dimensión, en este orden: espacio_aislamiento, "
        f"luz_tono, composicion_espacial. Hay: {', '.join(dimensiones)}."
    )


def test_una_critica_vacia():
    c = consolidacion()
    errores = errores_critica(Critica(parrafos=[]), c)
    assert errores[0].endswith("Hay: ninguno.")
    assert len(errores) == 1 + len(c.hechos)  # el orden y una cita que falta por hecho


# --- Llamada al agente y reintentos ---


def test_critica_valida_a_la_primera():
    c = consolidacion()
    buena = critica_valida(c)
    agente = AgenteFalso(buena)
    resultado = redactar_critica(c, agente)

    assert resultado.critica == buena
    assert resultado.version_prompt == prompts_vigentes().version
    assert len(resultado.intentos) == 1 and resultado.intentos[0].errores == []
    llamada = agente.llamadas[0]
    assert llamada["mensaje"] == prompt_critica(c)
    assert llamada["response_format"] is Critica
    assert llamada["input_files"] is None  # el agente técnico no ve la foto


def test_reintenta_con_los_errores_del_verificador():
    c = consolidacion()
    buena = critica_valida(c)
    mala = con_texto(buena, 0, buena.parrafos[0].texto + " Un 80 %.")
    agente = AgenteFalso(mala, buena)
    resultado = redactar_critica(c, agente)

    assert resultado.critica == buena
    assert [bool(i.errores) for i in resultado.intentos] == [True, False]
    assert agente.llamadas[1]["mensaje"] == rellenar_correccion(
        prompts_vigentes().critica.correccion,
        prompt_critica(c),
        mala.model_dump_json(),
        resultado.intentos[0].errores,
    )


def test_falla_de_forma_ruidosa_si_nunca_pasa_el_verificador():
    c = consolidacion()
    mala = Critica(parrafos=[])
    agente = AgenteFalso(*[mala] * (1 + MAX_REINTENTOS))
    with pytest.raises(RuntimeError, match="^La crítica no dio una respuesta válida"):
        redactar_critica(c, agente)
    assert len(agente.llamadas) == 1 + MAX_REINTENTOS


def test_sin_hechos_no_se_llama_al_agente():
    vacia = Consolidacion(
        contexto="otro", orden_dimensiones=list(DIMENSIONES), hechos=[], no_medidas=[],
        discrepancias=[],
    )
    agente = AgenteFalso()
    with pytest.raises(ValueError, match="ningún hecho"):
        redactar_critica(vacia, agente)
    assert agente.llamadas == []
