"""Crítica medida (paso 5a): el agente técnico redacta con los hechos de consolidar.

El agente no ve la imagen, así que no puede inventar contenido visual: solo conoce el contexto
de la CNN, el orden de las dimensiones y los hechos (regla, qué mide, lectura, detalle y cita).
No recibe los pesos W como números, porque podría escribirlos sin cita, ni lo no medido, que lo
escribe el código con el motivo de cada herramienta.

El verificador (`errores_critica`) comprueba con código lo que se puede comprobar:

- todo lo que va entre corchetes es, carácter a carácter, una de las citas de los hechos;
- cada cita está en el párrafo de su dimensión y cada hecho se cita al menos una vez;
- no hay cifras fuera de las citas (el agente no redondea ni inventa números);
- hay un párrafo por cada dimensión con hechos, en el orden de W.

No puede comprobar que el texto respete la lectura (que no diga «fuerte» si la lectura es
«débil»): es un límite declarado, que juzga `crewai eval`. Si hay errores, se repite la llamada
con ellos (ver `agentes.py`); después, fallo ruidoso.
"""

import re
from functools import cache
from pathlib import Path

from crewai import Agent
from pydantic import BaseModel, ConfigDict, Field

from tfg_multiagente_composicion_fotografica.agentes import (
    HUECOS_CORRECCION,
    Intento,
    TextosAgente,
    comprobar_huecos,
    crear_agente,
    leer_yaml,
    pedir_con_reintentos,
)
from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, Hecho
from tfg_multiagente_composicion_fotografica.metricas import NOMBRES_DIMENSIONES, Dimension
from tfg_multiagente_composicion_fotografica.tools.contexto import ETIQUETA_OTRO, cargar_clases

PROMPTS_PATH = Path(__file__).resolve().parent / "prompts" / "agente_tecnico.yaml"

# Todo lo que va entre corchetes, sin corchetes dentro: «[d_tercios_s1 = 0,138]»
PATRON_CORCHETES = re.compile(r"\[[^\[\]]*\]")
# Una cifra con sus separadores: «93», «0,5», «1.000»
PATRON_CIFRA = re.compile(r"\d+(?:[.,]\d+)*")


# --- Esquema de la respuesta ---


class Parrafo(BaseModel):
    dimension: Dimension
    texto: str = Field(description="El párrafo, con la cita de cada medida tras lo que afirma")


class Critica(BaseModel):
    parrafos: list[Parrafo] = Field(description="Un párrafo por dimensión, en el orden dado")


class ResultadoCritica(BaseModel):
    critica: Critica  # la que pasó el verificador
    intentos: list[Intento]  # todos, también los rechazados
    version_prompt: str  # `version` de prompts/agente_tecnico.yaml


# --- Textos del agente (prompts/agente_tecnico.yaml) ---


class TextosCritica(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contextos: dict[str, str]  # etiqueta de la CNN → frase que presenta el tipo de foto
    plantilla: str  # con {contexto} y {hechos}
    correccion: str  # con {prompt}, {respuesta} y {errores}


class PromptsAgenteTecnico(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1)
    agente: TextosAgente
    critica: TextosCritica


# Huecos que debe tener cada texto: ni le falta ninguno ni sobra ninguno
HUECOS = {
    "critica.plantilla": {"contexto", "hechos"},
    "critica.correccion": HUECOS_CORRECCION,
}


def cargar_prompts(ruta: Path = PROMPTS_PATH) -> PromptsAgenteTecnico:
    """Carga los textos y comprueba sus huecos y que hay una frase por cada contexto."""
    prompts = leer_yaml(ruta, PromptsAgenteTecnico)
    comprobar_huecos(prompts, HUECOS, PROMPTS_PATH.name)
    esperados = {*cargar_clases(), ETIQUETA_OTRO}
    if set(prompts.critica.contextos) != esperados:
        raise ValueError(
            f"{PROMPTS_PATH.name}, critica.contextos: las etiquetas son "
            f"{sorted(prompts.critica.contextos)} y deben ser {sorted(esperados)}"
        )
    return prompts


@cache
def prompts_vigentes() -> PromptsAgenteTecnico:
    """Los textos del agente técnico, cargados una sola vez por ejecución."""
    return cargar_prompts()


# --- Prompt ---


def dimensiones_con_hechos(consolidacion: Consolidacion) -> list[Dimension]:
    """Las dimensiones que tienen algún hecho, en el orden de W: un párrafo por cada una."""
    con_hechos = {hecho.dimension for hecho in consolidacion.hechos}
    return [d for d in consolidacion.orden_dimensiones if d in con_hechos]


def linea_hecho(hecho: Hecho) -> str:
    """Un hecho tal como lo lee el agente."""
    linea = f"- {hecho.regla[0].upper()}{hecho.regla[1:]}."
    if hecho.sujeto:
        linea += f" Sujeto: {hecho.sujeto}."
    linea += f" Qué mide: {hecho.que_mide} Lectura: {hecho.etiqueta}."
    if hecho.detalle:
        linea += f" Detalle: {hecho.detalle}."
    return f"{linea} Cita: {hecho.cita}"


def texto_hechos(consolidacion: Consolidacion) -> str:
    """Los hechos agrupados por dimensión, en el orden de W, sin los pesos."""
    bloques = []
    for numero, dimension in enumerate(dimensiones_con_hechos(consolidacion), start=1):
        lineas = [f"### {numero}. {NOMBRES_DIMENSIONES[dimension]} (dimension: {dimension})"]
        lineas += [linea_hecho(h) for h in consolidacion.hechos if h.dimension == dimension]
        bloques.append("\n".join(lineas))
    return "\n\n".join(bloques)


def prompt_critica(consolidacion: Consolidacion) -> str:
    textos = prompts_vigentes().critica
    return textos.plantilla.format(
        contexto=textos.contextos[consolidacion.contexto], hechos=texto_hechos(consolidacion)
    )


# --- Verificador ---


def cifras_sin_cita(texto: str, descripciones: list[str]) -> list[str]:
    """Las cifras de un texto que no están dentro de una cita.

    Se quitan también los nombres de los sujetos: el agente los copia tal como se los da el
    triaje, y pueden llevar un número («la oveja 2»).
    """
    limpio = PATRON_CORCHETES.sub(" ", texto)
    for descripcion in descripciones:
        limpio = re.sub(re.escape(descripcion), " ", limpio, flags=re.IGNORECASE)
    return PATRON_CIFRA.findall(limpio)


def errores_critica(critica: Critica, consolidacion: Consolidacion) -> list[str]:
    """Errores de una crítica frente a sus hechos; vacía si pasa el verificador.

    Los mensajes se le devuelven al agente para que corrija su respuesta.
    """
    errores = []

    esperadas = dimensiones_con_hechos(consolidacion)
    recibidas = [parrafo.dimension for parrafo in critica.parrafos]
    if recibidas != esperadas:
        errores.append(
            f"Tiene que haber un párrafo por dimensión, en este orden: {', '.join(esperadas)}. "
            f"Hay: {', '.join(recibidas) or 'ninguno'}."
        )

    dimension_de_cita = {hecho.cita: hecho.dimension for hecho in consolidacion.hechos}
    descripciones = sorted({h.sujeto for h in consolidacion.hechos if h.sujeto})
    citadas = set()
    for parrafo in critica.parrafos:
        nombre = NOMBRES_DIMENSIONES[parrafo.dimension]
        for cita in PATRON_CORCHETES.findall(parrafo.texto):
            if cita not in dimension_de_cita:
                errores.append(
                    f"{cita} no es ninguna de las citas de las medidas: cópiala tal cual o quítala."
                )
            elif dimension_de_cita[cita] != parrafo.dimension:
                propia = NOMBRES_DIMENSIONES[dimension_de_cita[cita]]
                errores.append(f"{cita} es de «{propia}» y está en el párrafo de «{nombre}».")
            else:
                citadas.add(cita)
        for cifra in cifras_sin_cita(parrafo.texto, descripciones):
            errores.append(
                f"En el párrafo de «{nombre}» hay una cifra fuera de las citas: {cifra}."
            )

    for hecho in consolidacion.hechos:
        if hecho.cita not in citadas:
            nombre = NOMBRES_DIMENSIONES[hecho.dimension]
            errores.append(f"Falta citar {hecho.cita} en el párrafo de «{nombre}».")
    return errores


# --- Agente ---


def crear_agente_tecnico() -> Agent:
    """El agente técnico: ve las cifras, nunca la foto (ver memory-bank/patronesSistema.md)."""
    return crear_agente(prompts_vigentes().agente)


def redactar_critica(consolidacion: Consolidacion, agente) -> ResultadoCritica:
    """Pide la crítica al agente hasta que pasa el verificador.

    `agente` es el agente técnico; los tests pasan uno falso con el mismo `kickoff`.
    Lanza RuntimeError si tras los reintentos la crítica sigue sin pasar el verificador.
    """
    if not consolidacion.hechos:
        # No pasa nunca: la luz, el tono y el equilibrio se miden en todas las fotos
        raise ValueError("No hay ningún hecho medido con el que escribir la crítica")
    critica, intentos = pedir_con_reintentos(
        agente,
        prompt_critica(consolidacion),
        Critica,
        lambda respuesta: errores_critica(respuesta, consolidacion),
        prompts_vigentes().critica.correccion,
        "la crítica",
    )
    return ResultadoCritica(
        critica=critica, intentos=intentos, version_prompt=prompts_vigentes().version
    )
