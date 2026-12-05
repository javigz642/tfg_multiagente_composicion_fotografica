"""Piezas comunes de los agentes: modelo, textos en YAML y llamadas con reintentos.

Todos los agentes llaman a Gemini del mismo modo (ver memory-bank/patronesSistema.md):

- Sus textos están en `prompts/<agente>.yaml`, con una `version` que se guarda con cada
  resultado. Al cargarlos se comprueba que cada texto tiene exactamente sus huecos ({n}…).
- Cada llamada pide una salida estructurada (Pydantic). Las reglas entre campos no van en
  validadores del esquema: si la respuesta no los pasara, CrewAI haría por su cuenta otra
  llamada al LLM para «convertirla» y, si fallara, devolvería None sin decir por qué. Las
  comprueba una función de cada agente que devuelve los errores en lenguaje llano.
- Si hay errores, se repite la llamada con ellos (hasta MAX_REINTENTOS veces); después, fallo
  ruidoso. Cada intento, también los rechazados, se guarda con su respuesta, tokens y latencia.
"""

import re
import string
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import yaml
from crewai import LLM, Agent
from pydantic import BaseModel, ConfigDict

MODELO_LLM = "gemini/gemini-3.5-flash-lite"

# Llamadas extra cuando la respuesta no es válida. Cada una cuesta dinero; si con dos no basta,
# el problema está en el prompt y hay que verlo, no seguir reintentando.
MAX_REINTENTOS = 2

SIN_ESQUEMA = "La respuesta no sigue el esquema pedido."

# Una cifra con sus separadores: «93», «0,5», «1.000». Los verificadores buscan cifras que el
# agente no puede tener: fuera de las citas en la crítica, en cualquier sitio en las observaciones.
PATRON_CIFRA = re.compile(r"\d+(?:[.,]\d+)*")

# Huecos de la plantilla de corrección, la misma forma en todos los agentes
HUECOS_CORRECCION = {"prompt", "respuesta", "errores"}

Modelo = TypeVar("Modelo", bound=BaseModel)


class TextosAgente(BaseModel):
    """Los campos de crewai.Agent que definen a un agente."""

    model_config = ConfigDict(extra="forbid")
    role: str
    goal: str
    backstory: str


class Intento(BaseModel):
    """Una llamada a un agente: lo que respondió y lo que costó. Va al registro de la ejecución."""

    respuesta: str  # texto tal cual lo devolvió el modelo
    errores: list[str]  # vacía si la respuesta es válida
    uso: dict[str, Any] | None  # tokens, según CrewAI
    segundos: float


# --- Textos en YAML ---


def huecos(texto: str) -> set[str]:
    """Los nombres entre llaves de un texto: «tiene {n} cajas» → {"n"}."""
    return {campo for _, campo, _, _ in string.Formatter().parse(texto) if campo is not None}


def comprobar_huecos(prompts: BaseModel, esperados: dict[str, set[str]], fichero: str) -> None:
    """Fallo ruidoso si algún texto no tiene exactamente sus huecos: un hueco mal escrito
    («{caja}») dejaría el prompt sin rellenar, y uno que falta, sin el dato.

    `esperados` va de la ruta del texto en el fichero («triaje.plantilla») a sus huecos.
    """
    for ruta, huecos_texto in esperados.items():
        texto = prompts
        for parte in ruta.split("."):
            texto = getattr(texto, parte)
        encontrados = huecos(texto)
        if encontrados != huecos_texto:
            raise ValueError(
                f"{fichero}, {ruta}: los huecos son {sorted(encontrados)} y deben ser "
                f"{sorted(huecos_texto)}"
            )


def leer_yaml(ruta: Path, modelo: type[Modelo]) -> Modelo:
    """Lee un fichero de prompts y comprueba su estructura con `modelo`."""
    with open(ruta, encoding="utf-8") as fichero:
        return modelo.model_validate(yaml.safe_load(fichero))


# --- Llamadas ---


def crear_agente(textos: TextosAgente) -> Agent:
    return Agent(
        role=textos.role, goal=textos.goal, backstory=textos.backstory, llm=LLM(model=MODELO_LLM)
    )


def rellenar_correccion(plantilla: str, prompt: str, respuesta: str, errores: list[str]) -> str:
    """El prompt original, la respuesta rechazada y sus errores, para un nuevo intento."""
    lista = "\n".join(f"- {error}" for error in errores)
    return plantilla.format(prompt=prompt, respuesta=respuesta, errores=lista)


def pedir_con_reintentos(
    agente,
    prompt: str,
    formato: type[Modelo],
    errores_de: Callable[[Modelo], list[str]],
    correccion: str,
    nombre: str,
    input_files: dict | None = None,
) -> tuple[Modelo, list[Intento]]:
    """Llama al agente hasta que da una respuesta sin errores; la devuelve con todos los intentos.

    `errores_de` da los errores de una respuesta que sigue el esquema (vacía si es válida);
    `correccion` es la plantilla del nuevo intento, con {prompt}, {respuesta} y {errores}.
    `nombre` («el triaje») aparece en el error. `agente` es un crewai.Agent; los tests pasan uno
    falso con el mismo `kickoff`. Lanza RuntimeError si tras MAX_REINTENTOS sigue habiendo
    errores.
    """
    mensaje = prompt
    intentos = []
    for _ in range(1 + MAX_REINTENTOS):
        inicio = time.perf_counter()
        salida = agente.kickoff(mensaje, response_format=formato, input_files=input_files)
        segundos = time.perf_counter() - inicio

        respuesta = salida.pydantic
        errores = errores_de(respuesta) if isinstance(respuesta, formato) else [SIN_ESQUEMA]
        intentos.append(
            Intento(
                respuesta=salida.raw, errores=errores, uso=salida.usage_metrics, segundos=segundos
            )
        )
        if not errores:
            return respuesta, intentos
        mensaje = rellenar_correccion(correccion, prompt, salida.raw, errores)

    raise RuntimeError(
        f"{nombre.capitalize()} no dio una respuesta válida en {len(intentos)} intentos. "
        f"Últimos errores: {'; '.join(intentos[-1].errores)}"
    )
