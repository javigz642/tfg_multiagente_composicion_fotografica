"""El agente visual (VLM): sus textos y su creación. Ve la foto, nunca las cifras.

Hace dos tareas, cada una en su módulo: el triaje (`triaje.py`) y las observaciones visuales no
medidas (`observaciones.py`). Las dos leen sus textos de `prompts/agente_visual.yaml`, que se
carga aquí una sola vez y con sus guardas: cada texto tiene exactamente sus huecos y hay una
definición por cada aspecto de las observaciones.
"""

from functools import cache
from pathlib import Path
from typing import Literal, get_args

from crewai import Agent
from pydantic import BaseModel, ConfigDict, Field

from tfg_multiagente_composicion_fotografica.agentes import (
    HUECOS_CORRECCION,
    TextosAgente,
    comprobar_huecos,
    crear_agente,
    leer_yaml,
)

PROMPTS_PATH = Path(__file__).resolve().parent / "prompts" / "agente_visual.yaml"

# Aspectos que puede comentar el agente en las observaciones: los que no cubre ninguna
# herramienta. La lista es cerrada para que no comente una regla ya medida con otro nombre.
# Su definición, la que lee el agente, está en el YAML.
Aspecto = Literal[
    "horizonte",
    "lineas_guia",
    "encuadre_natural",
    "simetria",
    "ritmo",
    "planos",
    "direccion",
    "distracciones",
    "luz",
    "punto_de_vista",
]
ASPECTOS: tuple[str, ...] = get_args(Aspecto)


# --- Textos del agente (prompts/agente_visual.yaml) ---


class TextosCajas(BaseModel):
    """Lo que el prompt del triaje dice de las cajas, según cuántas tenga la foto."""

    model_config = ConfigDict(extra="forbid")
    ninguna: str
    una: str
    varias: str  # con {n}


class TextosTriaje(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cajas: TextosCajas
    plantilla: str  # con {cajas}
    correccion: str  # con {prompt}, {respuesta} y {errores}


class TextosObservaciones(BaseModel):
    model_config = ConfigDict(extra="forbid")
    aspectos: dict[str, str]  # aspecto → qué comenta, tal como lo lee el agente
    plantilla: str  # con {reglas_medidas} y {aspectos}
    correccion: str  # con {prompt}, {respuesta} y {errores}


class PromptsAgenteVisual(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1)
    agente: TextosAgente
    triaje: TextosTriaje
    observaciones: TextosObservaciones


# Huecos que debe tener cada texto: ni le falta ninguno ni sobra ninguno
HUECOS = {
    "triaje.cajas.ninguna": set(),
    "triaje.cajas.una": set(),
    "triaje.cajas.varias": {"n"},
    "triaje.plantilla": {"cajas"},
    "triaje.correccion": HUECOS_CORRECCION,
    "observaciones.plantilla": {"reglas_medidas", "aspectos"},
    "observaciones.correccion": HUECOS_CORRECCION,
}


def cargar_prompts(ruta: Path = PROMPTS_PATH) -> PromptsAgenteVisual:
    """Carga los textos y comprueba sus huecos y que hay una definición por aspecto."""
    prompts = leer_yaml(ruta, PromptsAgenteVisual)
    comprobar_huecos(prompts, HUECOS, PROMPTS_PATH.name)
    if set(prompts.observaciones.aspectos) != set(ASPECTOS):
        raise ValueError(
            f"{PROMPTS_PATH.name}, observaciones.aspectos: los aspectos son "
            f"{sorted(prompts.observaciones.aspectos)} y deben ser {sorted(ASPECTOS)}"
        )
    return prompts


@cache
def prompts_vigentes() -> PromptsAgenteVisual:
    """Los textos del agente visual, cargados una sola vez por ejecución."""
    return cargar_prompts()


def crear_agente_visual() -> Agent:
    """El agente visual: ve la foto, nunca las cifras (ver memory-bank/patronesSistema.md)."""
    return crear_agente(prompts_vigentes().agente)
