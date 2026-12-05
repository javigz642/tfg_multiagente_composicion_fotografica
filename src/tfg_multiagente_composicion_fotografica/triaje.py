"""Triaje: el agente visual decide qué hay que medir antes de ver ninguna métrica.

Mira la foto y decide dos cosas que las herramientas no pueden decidir porque son semánticas:
la organización de la escena con sus sujetos (elegidos por el número de su caja) y si hay
perspectiva. No recibe ninguna cifra, así que el triaje es ciego por construcción (R3).

Recibe dos imágenes del mismo tamaño, la de trabajo de la detección:
    1. la foto limpia, para la organización y la perspectiva;
    2. la misma con las cajas numeradas, solo para elegir los sujetos por su número
       (Set-of-Mark prompting, Yang et al., 2023).

Los textos del agente están en `prompts/agente_visual.yaml`, con su versión, que se guarda con
cada resultado. Las definiciones del prompt son las de la guía de anotación de calibración
(memory-bank/conjuntoDatos.md), para que el sistema y la anotación de referencia decidan con
las mismas reglas.

El agente solo toma decisiones discretas: elige la organización y números de caja, nunca
escribe coordenadas. El código comprueba que la respuesta es coherente y, si no lo es, repite
la llamada con los errores (hasta MAX_REINTENTOS veces); después, fallo ruidoso.
"""

import string
import time
from functools import cache
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from crewai import LLM, Agent
from crewai_files import ImageFile
from pydantic import BaseModel, ConfigDict, Field

from tfg_multiagente_composicion_fotografica.metricas import MAX_SUJETOS
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja, Deteccion
from tfg_multiagente_composicion_fotografica.tools.sujetos import CajaFraccion, SujetoAMedir

MODELO_LLM = "gemini/gemini-3.5-flash-lite"
PROMPTS_PATH = Path(__file__).resolve().parent / "prompts" / "agente_visual.yaml"

# Llamadas extra cuando la respuesta no es coherente. Cada una cuesta dinero; si con dos no
# basta, el problema está en el prompt y hay que verlo, no seguir reintentando.
MAX_REINTENTOS = 2

Organizacion = Literal["ninguno", "unico", "grupo", "varios", "patron"]
ORGANIZACIONES: tuple[str, ...] = get_args(Organizacion)
ORGANIZACIONES_CON_SUJETO = ("unico", "grupo", "varios")

# Condiciones de aplicabilidad (`aplica_si` de las fichas) que responde el triaje. Las demás
# las decide el código: «siempre» y «color_suficiente» (umbral cromático).
CONDICIONES_DEL_TRIAJE = ("hay_sujeto", "hay_perspectiva")

# Etiquetas del router del Flow
CON_SUJETO = "con_sujeto"
SIN_SUJETO = "sin_sujeto"


# --- Esquema de la respuesta ---
#
# El motivo va antes de la decisión en cada modelo: Gemini rellena los campos en el orden del
# esquema, así que primero describe lo que ve y después decide a partir de esa descripción.
# Las descripciones de los campos forman parte del esquema que recibe el modelo.
#
# La coherencia entre campos (cuántos sujetos según la organización…) no va en un validador
# de Pydantic: si la respuesta no lo pasara, CrewAI haría por su cuenta otra llamada al LLM
# para «convertirla» y, si fallara, devolvería None sin decir por qué. La comprueba
# `errores_triaje`, que da los errores para reintentar.


class SujetoElegido(BaseModel):
    cajas: list[int] = Field(
        description="Números de las cajas cuya unión es el sujeto; lista vacía si no tiene caja"
    )
    descripcion: str = Field(description="Nombre corto con artículo: «el perro», «la pareja»")
    papel: Literal["principal", "secundario"]


class Sujetos(BaseModel):
    motivo: str = Field(description="Qué es el tema de la foto y por qué esa organización")
    organizacion: Organizacion
    sujetos: list[SujetoElegido] = Field(description="Vacía en «ninguno» y «patron»")


class Triaje(BaseModel):
    sujetos: Sujetos
    motivo_perspectiva: str = Field(description="Qué líneas organizan la profundidad, si alguna")
    hay_perspectiva: bool


class IntentoTriaje(BaseModel):
    """Una llamada al agente: lo que respondió y lo que costó. Va al registro de la ejecución."""

    respuesta: str  # texto tal cual lo devolvió el modelo
    errores: list[str]  # vacía si la respuesta es coherente
    uso: dict[str, Any] | None  # tokens, según CrewAI
    segundos: float


class ResultadoTriaje(BaseModel):
    triaje: Triaje  # la respuesta coherente
    intentos: list[IntentoTriaje]  # todos, también los rechazados
    version_prompt: str  # `version` de prompts/agente_visual.yaml


def hay_sujeto(triaje: Triaje) -> bool:
    return triaje.sujetos.organizacion in ORGANIZACIONES_CON_SUJETO


# --- Textos del agente (prompts/agente_visual.yaml) ---


class TextosAgente(BaseModel):
    """Los campos de crewai.Agent que definen al agente."""

    model_config = ConfigDict(extra="forbid")
    role: str
    goal: str
    backstory: str


class TextosCajas(BaseModel):
    """Lo que el prompt dice de las cajas, según cuántas tenga la foto."""

    model_config = ConfigDict(extra="forbid")
    ninguna: str
    una: str
    varias: str  # con {n}


class TextosTriaje(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cajas: TextosCajas
    plantilla: str  # con {cajas}
    correccion: str  # con {prompt}, {respuesta} y {errores}


class PromptsAgenteVisual(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1)
    agente: TextosAgente
    triaje: TextosTriaje


# Huecos que debe tener cada texto: ni le falta ninguno ni sobra ninguno
HUECOS = {
    "triaje.cajas.ninguna": set(),
    "triaje.cajas.una": set(),
    "triaje.cajas.varias": {"n"},
    "triaje.plantilla": {"cajas"},
    "triaje.correccion": {"prompt", "respuesta", "errores"},
}


def huecos(texto: str) -> set[str]:
    """Los nombres entre llaves de un texto: «tiene {n} cajas» → {"n"}."""
    return {campo for _, campo, _, _ in string.Formatter().parse(texto) if campo is not None}


def comprobar_prompts(prompts: PromptsAgenteVisual) -> None:
    """Fallo ruidoso si algún texto no tiene exactamente sus huecos: un hueco mal escrito
    («{caja}») dejaría el prompt sin rellenar, y uno que falta, sin el dato."""
    for ruta, esperados in HUECOS.items():
        texto = prompts
        for parte in ruta.split("."):
            texto = getattr(texto, parte)
        encontrados = huecos(texto)
        if encontrados != esperados:
            raise ValueError(
                f"{PROMPTS_PATH.name}, {ruta}: los huecos son {sorted(encontrados)} y deben ser "
                f"{sorted(esperados)}"
            )


def cargar_prompts(ruta: Path = PROMPTS_PATH) -> PromptsAgenteVisual:
    with open(ruta, encoding="utf-8") as fichero:
        prompts = PromptsAgenteVisual.model_validate(yaml.safe_load(fichero))
    comprobar_prompts(prompts)
    return prompts


@cache
def prompts_vigentes() -> PromptsAgenteVisual:
    """Los textos del agente visual, cargados una sola vez por ejecución."""
    return cargar_prompts()


# --- Coherencia ---


def errores_triaje(triaje: Triaje, n_cajas: int) -> list[str]:
    """Errores de una respuesta del triaje; vacía si es coherente.

    Comprueba la tabla de coherencia de memory-bank/patronesSistema.md (cuántos sujetos y
    cuántas cajas por sujeto según la organización, y el papel), que cada caja existe y que
    ninguna se repite. Los mensajes se le devuelven al agente para que corrija su respuesta.
    """
    organizacion = triaje.sujetos.organizacion
    sujetos = triaje.sujetos.sujetos
    errores = []

    if organizacion in ("ninguno", "patron") and sujetos:
        errores.append(f"En «{organizacion}» la lista de sujetos va vacía.")
    if organizacion in ("unico", "grupo") and len(sujetos) != 1:
        errores.append(f"En «{organizacion}» hay exactamente un sujeto, no {len(sujetos)}.")
    if organizacion == "varios" and not 2 <= len(sujetos) <= MAX_SUJETOS:
        errores.append(f"En «varios» hay de 2 a {MAX_SUJETOS} sujetos, no {len(sujetos)}.")

    for n, sujeto in enumerate(sujetos, start=1):
        if not sujeto.descripcion.strip():
            errores.append(f"El sujeto {n} no tiene descripción.")
        if organizacion in ("unico", "varios") and len(sujeto.cajas) > 1:
            errores.append(
                f"En «{organizacion}» cada sujeto tiene una caja o ninguna; "
                f"el sujeto {n} tiene {len(sujeto.cajas)}."
            )
        if organizacion == "grupo" and len(sujeto.cajas) == 1:
            # Una sola caja sería medir a un miembro como si fuera el grupo
            errores.append(
                "En «grupo» el sujeto tiene dos cajas o más (una por miembro), o ninguna."
            )
        for caja in sujeto.cajas:
            if not 1 <= caja <= n_cajas:
                errores.append(f"La caja {caja} no existe: {texto_cajas(n_cajas)}")

    todas = [caja for sujeto in sujetos for caja in sujeto.cajas]
    for caja in sorted({c for c in todas if todas.count(c) > 1}):
        errores.append(f"La caja {caja} está en más de un sujeto o repetida.")

    papeles = [sujeto.papel for sujeto in sujetos]
    if organizacion == "varios" and "principal" not in papeles:
        errores.append("En «varios» al menos un sujeto es principal.")
    if organizacion in ("unico", "grupo") and "secundario" in papeles:
        errores.append(f"En «{organizacion}» el sujeto es principal.")
    return errores


# --- Prompt ---


def texto_cajas(n_cajas: int) -> str:
    """Cuántas cajas tiene la segunda imagen, dicho para el agente."""
    textos = prompts_vigentes().triaje.cajas
    if n_cajas == 0:
        return textos.ninguna
    if n_cajas == 1:
        return textos.una
    return textos.varias.format(n=n_cajas)


def prompt_triaje(n_cajas: int) -> str:
    return prompts_vigentes().triaje.plantilla.format(cajas=texto_cajas(n_cajas))


def prompt_correccion(prompt: str, respuesta: str, errores: list[str]) -> str:
    """El prompt original, la respuesta rechazada y sus errores, para un nuevo intento."""
    lista = "\n".join(f"- {error}" for error in errores)
    return prompts_vigentes().triaje.correccion.format(
        prompt=prompt, respuesta=respuesta, errores=lista
    )


# --- Agente ---


def crear_agente_visual() -> Agent:
    """El agente visual: ve la foto, nunca las cifras (ver memory-bank/patronesSistema.md)."""
    textos = prompts_vigentes().agente
    return Agent(
        role=textos.role, goal=textos.goal, backstory=textos.backstory, llm=LLM(model=MODELO_LLM)
    )


def decidir_triaje(deteccion: Deteccion, agente) -> ResultadoTriaje:
    """Pide el triaje al agente hasta que da una respuesta coherente.

    `agente` es el agente visual; los tests pasan uno falso con el mismo `kickoff`.
    Lanza RuntimeError si tras MAX_REINTENTOS la respuesta sigue sin ser coherente.
    """
    n_cajas = len(deteccion.cajas)
    prompt = prompt_triaje(n_cajas)
    # El orden importa: Gemini recibe las imágenes en este orden y sin su nombre.
    imagenes = {
        "foto_limpia": ImageFile(source=deteccion.limpia_path),
        "foto_cajas": ImageFile(source=deteccion.cajas_path),
    }

    mensaje = prompt
    intentos = []
    for _ in range(1 + MAX_REINTENTOS):
        inicio = time.perf_counter()
        salida = agente.kickoff(mensaje, response_format=Triaje, input_files=imagenes)
        segundos = time.perf_counter() - inicio

        triaje = salida.pydantic
        if isinstance(triaje, Triaje):
            errores = errores_triaje(triaje, n_cajas)
        else:
            errores = ["La respuesta no sigue el esquema pedido."]
        intentos.append(
            IntentoTriaje(
                respuesta=salida.raw, errores=errores, uso=salida.usage_metrics, segundos=segundos
            )
        )
        if not errores:
            return ResultadoTriaje(
                triaje=triaje, intentos=intentos, version_prompt=prompts_vigentes().version
            )
        mensaje = prompt_correccion(prompt, salida.raw, errores)

    raise RuntimeError(
        f"El triaje no dio una respuesta coherente en {len(intentos)} intentos. "
        f"Últimos errores: {'; '.join(intentos[-1].errores)}"
    )


# --- Del triaje a la medida ---


def sujetos_a_medir(triaje: Triaje, cajas: list[Caja]) -> list[SujetoAMedir]:
    """Los sujetos elegidos, con las coordenadas de sus cajas, como los mide `analizar_sujetos`.

    Solo tiene sentido con una respuesta coherente (cada número de caja existe).
    """
    por_numero = {caja.numero: caja for caja in cajas}
    return [
        SujetoAMedir(
            cajas=[
                CajaFraccion(x1=caja.x1, y1=caja.y1, x2=caja.x2, y2=caja.y2)
                for caja in (por_numero[n] for n in sujeto.cajas)
            ],
            descripcion=sujeto.descripcion,
        )
        for sujeto in triaje.sujetos.sujetos
    ]
