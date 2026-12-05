"""Consolidar: cruza lo que decidió el triaje con lo que midieron las herramientas.

Para cada métrica responde a dos preguntas que nunca se mezclan (memory-bank/patronesSistema.md):

- ¿Es aplicable? Lo dice la condición `aplica_si` de su ficha: «siempre», lo que respondió el
  triaje (hay sujeto, hay perspectiva) o el umbral cromático de luz y tono (color suficiente).
- ¿Es medible? Lo dice la herramienta con `valida`.

Con las dos respuestas, cada métrica va a un destino:

    aplicable y válida       → hecho citable, ordenado por los pesos W del contexto
    aplicable y no válida    → «Aplicable, pero no se pudo medir», con el motivo de la herramienta
    no aplicable, válida y con la etiqueta más alta de su escala → discrepancia (al registro)
    no aplicable, el resto   → no aparece

Solo código: no llama al LLM.
"""

from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    FICHAS,
    AplicaSi,
    Dimension,
    InformeHerramienta,
    Metrica,
    obtener_ficha,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto
from tfg_multiagente_composicion_fotografica.tools.luz_tono import EvidenciaLuzTono
from tfg_multiagente_composicion_fotografica.triaje import (
    CONDICIONES_DEL_TRIAJE,
    Triaje,
    hay_sujeto,
)

# Posición de cada ficha en el registro: dentro de una dimensión, los hechos van en este orden
ORDEN_FICHAS = {nombre: posicion for posicion, nombre in enumerate(FICHAS)}


class Hecho(BaseModel):
    """Una métrica aplicable y medida: lo que recibe el agente técnico para redactar."""

    id: str
    dimension: Dimension
    peso: float  # peso W de su dimensión en el contexto de la foto
    regla: str
    que_mide: str
    sujeto: str | None  # descripción del triaje («el perro»); None si la métrica es global
    etiqueta: str
    detalle: str | None
    cita: str  # el agente la copia tal cual; el verificador la compara carácter a carácter


class NoMedida(BaseModel):
    """Una regla aplicable que no se pudo medir.

    Las métricas de la misma regla y el mismo sujeto con el mismo motivo van juntas: `d_tercios`
    y `d_centro` de un sujeto sin caja comparten la frase «…no se pudo medir su colocación».
    """

    ids: list[str]
    dimension: Dimension
    regla: str
    sujeto: str | None
    motivo: str  # lo escribió la herramienta, en lenguaje llano


class Discrepancia(BaseModel):
    """Una regla que el triaje dio por no aplicable, aunque su métrica salió válida y con la
    etiqueta más alta de su escala. Es un dato experimental: va al registro, no al informe."""

    id: str
    condicion: AplicaSi  # la condición del triaje que no se cumplió
    etiqueta: str
    cita: str


class Consolidacion(BaseModel):
    contexto: str  # etiqueta de la CNN
    orden_dimensiones: list[Dimension]  # de más a menos peso
    hechos: list[Hecho]  # en el orden de las dimensiones
    no_medidas: list[NoMedida]  # en el mismo orden
    discrepancias: list[Discrepancia]


# --- Aplicabilidad y orden ---


def color_suficiente(informes: list[InformeHerramienta]) -> bool:
    """Si la foto tiene color suficiente: lo decide luz y tono y lo deja en su evidencia."""
    for informe in informes:
        if isinstance(informe.evidencia, EvidenciaLuzTono):
            return informe.evidencia.color_suficiente
    raise ValueError("Falta el informe de luz y tono: sin él no se sabe si hay color suficiente")


def condiciones(triaje: Triaje, hay_color: bool) -> dict[str, bool]:
    """Si se cumple cada condición de aplicabilidad (`aplica_si` de las fichas)."""
    return {
        "siempre": True,
        "hay_sujeto": hay_sujeto(triaje),
        "hay_perspectiva": triaje.hay_perspectiva,
        "color_suficiente": hay_color,
    }


def orden_dimensiones(pesos: dict[Dimension, float]) -> list[Dimension]:
    """Las dimensiones de más a menos peso. Si dos pesos empatan, van en el orden de
    `Dimension`: así la fila «otro», en la que los cuatro pesos son iguales, da un orden fijo."""
    return sorted(DIMENSIONES, key=lambda d: (-pesos[d], DIMENSIONES.index(d)))


def es_discrepancia(metrica: Metrica) -> bool:
    """Si una métrica que no aplica salió válida y con la etiqueta más alta de su escala.

    Solo cuenta en las reglas que decide el triaje: es lo que se quiere comparar con lo medido.
    En la práctica solo se da con la perspectiva, porque sin sujeto no se llama a SAM.
    """
    ficha = obtener_ficha(metrica.ficha)
    return (
        ficha.aplica_si in CONDICIONES_DEL_TRIAJE
        and metrica.valida
        and metrica.etiqueta == ficha.etiquetas[-1]
    )


# --- Guardas ---


def comprobar_entrada(
    triaje: Triaje, informes: list[InformeHerramienta], informe_sujetos: InformeHerramienta | None
) -> None:
    """Fallo ruidoso si lo que midieron las herramientas no cuadra con lo que decidió el triaje."""
    if hay_sujeto(triaje) and informe_sujetos is None:
        raise ValueError("El triaje eligió sujetos, pero falta el informe de sujetos")
    if not hay_sujeto(triaje) and informe_sujetos is not None:
        raise ValueError(
            f"El triaje no eligió sujetos («{triaje.sujetos.organizacion}»), pero hay un "
            "informe de sujetos"
        )

    ids = [metrica.id for informe in informes for metrica in informe.metricas]
    repetidos = sorted({i for i in ids if ids.count(i) > 1})
    if repetidos:
        raise ValueError(f"Métricas repetidas en dos informes: {repetidos}")

    n_sujetos = len(triaje.sujetos.sujetos)
    for informe in informes:
        for metrica in informe.metricas:
            if metrica.sujeto is not None and metrica.sujeto > n_sujetos:
                raise ValueError(
                    f"La métrica '{metrica.id}' es de un sujeto que el triaje no eligió "
                    f"(eligió {n_sujetos})"
                )


# --- Consolidación ---


def clave_orden(metrica: Metrica, orden: list[Dimension]) -> tuple[int, int, int]:
    """Dimensión (por W), posición de la ficha en el registro y número de sujeto."""
    ficha = obtener_ficha(metrica.ficha)
    return (orden.index(ficha.dimension), ORDEN_FICHAS[metrica.ficha], metrica.sujeto or 0)


def consolidar_medidas(
    triaje: Triaje,
    contexto: Contexto,
    informes_globales: list[InformeHerramienta],
    informe_sujetos: InformeHerramienta | None,
) -> Consolidacion:
    """Reparte cada métrica en su destino: hecho, no medida, discrepancia o nada.

    `informe_sujetos` es None si la escena no tiene sujeto (entonces no se llama a SAM).
    """
    informes = informes_globales + ([informe_sujetos] if informe_sujetos else [])
    comprobar_entrada(triaje, informes, informe_sujetos)

    se_cumple = condiciones(triaje, color_suficiente(informes_globales))
    orden = orden_dimensiones(contexto.pesos)
    metricas = sorted(
        (metrica for informe in informes for metrica in informe.metricas),
        key=lambda metrica: clave_orden(metrica, orden),
    )

    hechos: list[Hecho] = []
    no_medidas: dict[tuple, NoMedida] = {}  # por (regla, sujeto, motivo), en orden de aparición
    discrepancias: list[Discrepancia] = []

    for metrica in metricas:
        ficha = obtener_ficha(metrica.ficha)
        sujeto = None
        if metrica.sujeto is not None:
            sujeto = triaje.sujetos.sujetos[metrica.sujeto - 1].descripcion

        if not se_cumple[ficha.aplica_si]:
            if ficha.aplica_si == "color_suficiente":
                # Luz y tono no publica el esquema sin color suficiente: si llega, algo falla
                raise ValueError(f"Se publicó '{metrica.id}' en una foto sin color suficiente")
            if es_discrepancia(metrica):
                discrepancias.append(
                    Discrepancia(
                        id=metrica.id,
                        condicion=ficha.aplica_si,
                        etiqueta=metrica.etiqueta,
                        cita=metrica.cita,
                    )
                )
            continue

        if metrica.valida:
            hechos.append(
                Hecho(
                    id=metrica.id,
                    dimension=ficha.dimension,
                    peso=contexto.pesos[ficha.dimension],
                    regla=ficha.regla,
                    que_mide=ficha.que_mide,
                    sujeto=sujeto,
                    etiqueta=metrica.etiqueta,
                    detalle=metrica.detalle,
                    cita=metrica.cita,
                )
            )
            continue

        clave = (ficha.regla, sujeto, metrica.motivo)
        if clave in no_medidas:
            no_medidas[clave].ids.append(metrica.id)
        else:
            no_medidas[clave] = NoMedida(
                ids=[metrica.id],
                dimension=ficha.dimension,
                regla=ficha.regla,
                sujeto=sujeto,
                motivo=metrica.motivo,
            )

    return Consolidacion(
        contexto=contexto.etiqueta,
        orden_dimensiones=orden,
        hechos=hechos,
        no_medidas=list(no_medidas.values()),
        discrepancias=discrepancias,
    )
