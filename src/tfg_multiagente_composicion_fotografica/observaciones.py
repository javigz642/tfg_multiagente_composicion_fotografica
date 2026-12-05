"""Observaciones visuales no medidas (paso 5b): el agente visual comenta lo que no se mide.

El agente solo ve la foto limpia: no recibe ninguna cifra, así que no puede contradecir lo
medido, ni el contexto de la CNN ni los sujetos del triaje. Recibe los nombres de las reglas
que ya miden las herramientas (salen del registro de fichas) para no comentarlas, y elige de 0
a 3 aspectos de una lista cerrada (`ASPECTOS`, en `agente_visual.py`). El informe los presenta
aparte, marcados como no medidos (R2).

El verificador (`errores_observaciones`) comprueba con código lo que se puede comprobar:

- como mucho MAX_OBSERVACIONES, sin repetir aspecto y ninguna sin texto;
- ninguna cifra: el agente no tiene ninguna medida, así que sería inventada;
- ningún corchete: el texto no puede parecer una cita de una medida.

No puede comprobar que el texto no hable de una regla medida (que diga «el sujeto está
centrado» dentro de otro aspecto): es un límite declarado, que juzga `crewai eval`. Si hay
errores, se repite la llamada con ellos (ver `agentes.py`); después, fallo ruidoso.
"""

from crewai_files import ImageFile
from pydantic import BaseModel, Field

from tfg_multiagente_composicion_fotografica.agente_visual import Aspecto, prompts_vigentes
from tfg_multiagente_composicion_fotografica.agentes import (
    PATRON_CIFRA,
    Intento,
    pedir_con_reintentos,
)
from tfg_multiagente_composicion_fotografica.metricas import FICHAS
from tfg_multiagente_composicion_fotografica.tools.deteccion import Deteccion

# Más observaciones serían relleno: la crítica medida es el centro del informe
MAX_OBSERVACIONES = 3


# --- Esquema de la respuesta ---
#
# Sin límites en el esquema (max_length…): una respuesta que no los cumpliera haría que CrewAI
# llamara otra vez al LLM por su cuenta (ver `agentes.py`). Los comprueba el verificador.


class Observacion(BaseModel):
    aspecto: Aspecto
    texto: str = Field(description="Lo que se ve y qué efecto tiene en la composición, sin cifras")


class Observaciones(BaseModel):
    observaciones: list[Observacion] = Field(
        description=f"De 0 a {MAX_OBSERVACIONES}, sin repetir aspecto"
    )


class ResultadoObservaciones(BaseModel):
    observaciones: Observaciones  # las que pasaron el verificador
    intentos: list[Intento]  # todos, también los rechazados
    version_prompt: str  # `version` de prompts/agente_visual.yaml


# --- Prompt ---


def reglas_medidas() -> list[str]:
    """Las reglas que cubren las herramientas, sin repetir y en el orden del registro."""
    return list(dict.fromkeys(ficha.regla for ficha in FICHAS.values()))


def prompt_observaciones() -> str:
    textos = prompts_vigentes().observaciones
    reglas = "\n".join(f"- {regla}" for regla in reglas_medidas())
    aspectos = "\n".join(f"- {aspecto}: {texto}" for aspecto, texto in textos.aspectos.items())
    return textos.plantilla.format(reglas_medidas=reglas, aspectos=aspectos)


# --- Verificador ---


def errores_observaciones(respuesta: Observaciones) -> list[str]:
    """Errores de unas observaciones; vacía si pasan el verificador.

    Los mensajes se le devuelven al agente para que corrija su respuesta.
    """
    observaciones = respuesta.observaciones
    errores = []

    if len(observaciones) > MAX_OBSERVACIONES:
        errores.append(
            f"Hay {len(observaciones)} observaciones y el máximo es {MAX_OBSERVACIONES}: "
            "quédate con las que más pesen en la composición."
        )

    aspectos = [observacion.aspecto for observacion in observaciones]
    for aspecto in sorted({a for a in aspectos if aspectos.count(a) > 1}):
        errores.append(f"El aspecto «{aspecto}» está repetido: une sus observaciones en una.")

    for observacion in observaciones:
        aspecto = observacion.aspecto
        if not observacion.texto.strip():
            errores.append(f"La observación de «{aspecto}» no tiene texto.")
        for cifra in PATRON_CIFRA.findall(observacion.texto):
            errores.append(
                f"En la observación de «{aspecto}» hay una cifra: {cifra}. No escribas cifras: "
                "no tienes ninguna medida."
            )
        if "[" in observacion.texto or "]" in observacion.texto:
            errores.append(
                f"En la observación de «{aspecto}» hay corchetes: no los uses, parecerían la "
                "cita de una medida."
            )
    return errores


# --- Agente ---


def observar(deteccion: Deteccion, agente) -> ResultadoObservaciones:
    """Pide las observaciones al agente hasta que pasan el verificador.

    Solo usa la foto limpia de la detección (la imagen de trabajo, sin cajas). `agente` es el
    agente visual; los tests pasan uno falso con el mismo `kickoff`. Lanza RuntimeError si tras
    los reintentos las observaciones siguen sin pasar el verificador.
    """
    observaciones, intentos = pedir_con_reintentos(
        agente,
        prompt_observaciones(),
        Observaciones,
        errores_observaciones,
        prompts_vigentes().observaciones.correccion,
        "el paso de las observaciones",
        input_files={"foto_limpia": ImageFile(source=deteccion.limpia_path)},
    )
    return ResultadoObservaciones(
        observaciones=observaciones, intentos=intentos, version_prompt=prompts_vigentes().version
    )
