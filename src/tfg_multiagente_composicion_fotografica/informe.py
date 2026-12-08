"""Informe y registro de cada ejecución: el último paso del Flow (ensamblar).

Cada ejecución deja una carpeta en `outputs/ejecuciones/<AAAAMMDD-HHMMSS>_<foto>/` con:

- `informe.md`: lo que lee el usuario (también se imprime en la terminal). En este orden: tipo
  de foto y escena, crítica medida, lo aplicable que no se pudo medir, observaciones visuales
  no medidas, las medidas citadas con la herramienta que las produjo, las imágenes de
  verificación y lo que costó la ejecución.
- `registro.json`: lo necesario para la evaluación: el estado completo del Flow (con cada
  intento de cada agente y su respuesta), la duración de cada paso, los tokens y el coste.
  Las respuestas guardadas son la única forma de reproducir un informe: el modelo ignora la
  temperatura.
- `verificacion/`: copia de las imágenes de verificación de esta ejecución. Las herramientas
  las guardan en `outputs/verificacion/`, donde la siguiente ejecución de la misma foto las
  sobrescribe (y la de sujetos depende de lo que elija el triaje).
- `foto.png`: la imagen de trabajo sin marcas (la primera que ve el triaje). La interfaz web
  la muestra y resalta encima las cajas de cada sujeto, que van como fracción del ancho y del
  alto.

Las discrepancias no van al informe: son un dato experimental y quedan en el registro.
Solo código: no llama al LLM.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from contextlib import contextmanager
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny, ValidationError

from tfg_multiagente_composicion_fotografica.agentes import MODELO_LLM, Intento
from tfg_multiagente_composicion_fotografica.metricas import (
    NOMBRES_DIMENSIONES,
    InformeHerramienta,
    escalas_vigentes,
    formatear_valor,
)
from tfg_multiagente_composicion_fotografica.tools.verificacion import RAIZ_PROYECTO

if TYPE_CHECKING:  # solo para las anotaciones: main.py importa este módulo
    from tfg_multiagente_composicion_fotografica.main import EstadoAnalisis

DIR_EJECUCIONES = RAIZ_PROYECTO / "outputs" / "ejecuciones"
TARIFA_PATH = Path(__file__).resolve().parent / "parametros" / "tarifa_llm.json"

INFORME = "informe.md"
REGISTRO = "registro.json"
FOTO = "foto.png"
CARPETA_VERIFICACION = "verificacion"

# Campos de `Intento.uso` con los que se calcula el coste (los da CrewAI 1.15.45). Con Gemini,
# `prompt_tokens` incluye los servidos desde su caché y `completion_tokens` los de razonamiento.
CAMPOS_USO = ("prompt_tokens", "cached_prompt_tokens", "completion_tokens")

# Cómo se nombra en el informe cada etiqueta de la CNN, cada organización del triaje, cada
# aspecto de las observaciones y cada herramienta (por la carpeta en la que guarda su imagen)
NOMBRES_CONTEXTOS = {
    "animal": "animales",
    "arquitectura": "arquitectura",
    "paisaje": "paisaje",
    "producto-still_life": "producto o bodegón",
    "retrato-humano": "retrato",
    "otro": "otro",
}
NOMBRES_ORGANIZACIONES = {
    "ninguno": "sin protagonista",
    "unico": "un solo sujeto",
    "grupo": "un grupo, que se mide como un solo sujeto",
    "varios": "varios sujetos",
    "patron": "un patrón: el tema es la repetición, sin protagonista",
}
NOMBRES_ASPECTOS = {
    "horizonte": "Horizonte",
    "lineas_guia": "Líneas guía",
    "encuadre_natural": "Encuadre natural",
    "simetria": "Simetría",
    "ritmo": "Ritmo",
    "planos": "Planos",
    "direccion": "Dirección",
    "distracciones": "Distracciones",
    "luz": "Luz",
    "punto_de_vista": "Punto de vista",
}
NOMBRES_HERRAMIENTAS = {
    "deteccion": "Detección de objetos (cajas de YOLO)",
    "luz_tono": "Luz y tono",
    "lineas": "Líneas y punto de fuga",
    "saliencia": "Saliencia y equilibrio",
    "sujetos": "Sujetos (máscaras de SAM y tercios)",
}


# --- Tarifa del modelo ---


class Tarifa(BaseModel):
    """Precio del modelo por millón de tokens, con su fecha y su fuente."""

    model_config = ConfigDict(extra="forbid")
    modelo: str
    moneda: str = Field(min_length=1)
    entrada_por_millon: float = Field(ge=0)
    entrada_cache_por_millon: float = Field(ge=0)
    salida_por_millon: float = Field(ge=0)
    fecha: str = Field(min_length=1)  # las tarifas cambian: el coste vale para esta fecha
    fuente: str = Field(min_length=1)


def cargar_tarifa(ruta: Path = TARIFA_PATH) -> Tarifa:
    """Carga la tarifa y comprueba que es la del modelo del sistema.

    Fallo ruidoso si no cuadra: con la tarifa de otro modelo, el coste saldría mal sin dar
    ningún síntoma.
    """
    try:
        tarifa = Tarifa.model_validate(json.loads(ruta.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise ValueError(f"Formato incorrecto en {ruta}:\n{error}") from error
    if tarifa.modelo != MODELO_LLM:
        raise ValueError(
            f"La tarifa de {ruta} es del modelo '{tarifa.modelo}' y el sistema usa '{MODELO_LLM}'"
        )
    return tarifa


@cache
def tarifa_vigente() -> Tarifa:
    """La tarifa del sistema, cargada y comprobada una sola vez por ejecución."""
    return cargar_tarifa()


# --- Tiempos, tokens y coste ---


@contextmanager
def cronometrar(segundos: dict[str, float], paso: str):
    """Apunta en `segundos[paso]` lo que tarda el bloque `with`.

    Los pasos que el Flow ejecuta a la vez escriben en claves distintas del mismo diccionario.
    """
    inicio = time.perf_counter()
    yield
    segundos[paso] = round(time.perf_counter() - inicio, 2)


class UsoLLM(BaseModel):
    """Las llamadas al LLM de una tarea (o de toda la ejecución), con sus tokens y su coste."""

    llamadas: int  # una por intento, también los rechazados
    tokens_entrada: int  # incluye los servidos desde la caché de Gemini
    tokens_cache: int  # la parte de la entrada que sale de la caché, a otro precio
    tokens_salida: int  # incluye los de razonamiento
    segundos: float  # esperando al LLM
    coste: float  # en la moneda de la tarifa


def coste(entrada: int, en_cache: int, salida: int, tarifa: Tarifa) -> float:
    """Coste de unos tokens. La caché va dentro de la entrada y se cobra a su propio precio."""
    return (
        (entrada - en_cache) * tarifa.entrada_por_millon
        + en_cache * tarifa.entrada_cache_por_millon
        + salida * tarifa.salida_por_millon
    ) / 1_000_000


def uso_de_intentos(intentos: list[Intento], tarifa: Tarifa) -> UsoLLM:
    """Suma los tokens y el tiempo de unos intentos y calcula su coste.

    Fallo ruidoso si a un intento le faltan los tokens: contarlo como cero daría un coste
    menor que el real sin avisar.
    """
    for intento in intentos:
        if intento.uso is None or any(campo not in intento.uso for campo in CAMPOS_USO):
            raise ValueError(
                f"Un intento no trae los tokens que da CrewAI ({', '.join(CAMPOS_USO)}): "
                "sin ellos no se puede calcular el coste"
            )
    entrada = sum(intento.uso["prompt_tokens"] for intento in intentos)
    en_cache = sum(intento.uso["cached_prompt_tokens"] for intento in intentos)
    salida = sum(intento.uso["completion_tokens"] for intento in intentos)
    return UsoLLM(
        llamadas=len(intentos),
        tokens_entrada=entrada,
        tokens_cache=en_cache,
        tokens_salida=salida,
        segundos=round(sum(intento.segundos for intento in intentos), 2),
        coste=coste(entrada, en_cache, salida, tarifa),
    )


def usos_llm(estado: EstadoAnalisis, tarifa: Tarifa) -> dict[str, UsoLLM]:
    """El uso del LLM de cada tarea («triaje», «observaciones», «critica») y el «total»."""
    intentos = {
        "triaje": estado.triaje.intentos,
        "observaciones": estado.observaciones.intentos,
        "critica": estado.critica.intentos,
    }
    usos = {tarea: uso_de_intentos(lista, tarifa) for tarea, lista in intentos.items()}
    usos["total"] = uso_de_intentos(
        [intento for lista in intentos.values() for intento in lista], tarifa
    )
    return usos


# --- Registro ---


class Registro(BaseModel):
    """Lo que queda de una ejecución para la evaluación (`registro.json`)."""

    fecha: datetime  # inicio de la ejecución
    foto: str  # ruta absoluta
    md5_foto: str  # identifica la foto aunque cambie de nombre o de carpeta
    modelo: str
    tarifa: Tarifa
    version_escalas: str  # de parametros/escalas_lectura.json
    segundos_total: float  # la duración de cada paso está en `estado.segundos`
    uso_llm: dict[str, UsoLLM]  # por tarea y «total»
    # El estado del Flow: detección, contexto, informes de las herramientas con su evidencia,
    # triaje, consolidación (con las discrepancias), crítica y observaciones, con sus intentos
    estado: SerializeAsAny[BaseModel]


def md5(ruta: Path) -> str:
    return hashlib.md5(ruta.read_bytes()).hexdigest()


# --- Imágenes de verificación ---


def informes_herramientas(estado: EstadoAnalisis) -> list[InformeHerramienta]:
    """Los informes de las herramientas que publican métricas; sin sujeto, no hay el de SAM."""
    sujetos = [estado.informe_sujetos] if estado.informe_sujetos else []
    return estado.informes_globales + sujetos


def nombre_herramienta(verificacion_path: str) -> str:
    """Cada herramienta guarda su imagen en `outputs/verificacion/<herramienta>/`."""
    return Path(verificacion_path).parent.name


def copiar_verificaciones(estado: EstadoAnalisis, carpeta: Path) -> dict[str, str]:
    """Copia las imágenes de verificación a `carpeta/verificacion/<herramienta>.png`.

    Devuelve, por herramienta, la ruta de la copia relativa a `carpeta` (la que enlaza el
    informe). La imagen de la detección es la que lleva la clase y la confianza de cada caja.
    """
    rutas = [estado.deteccion.verificacion_path] + [
        informe.verificacion_path for informe in informes_herramientas(estado)
    ]
    (carpeta / CARPETA_VERIFICACION).mkdir()
    copias = {}
    for ruta in rutas:
        herramienta = nombre_herramienta(ruta)
        relativa = f"{CARPETA_VERIFICACION}/{herramienta}{Path(ruta).suffix}"
        shutil.copyfile(ruta, carpeta / relativa)
        copias[herramienta] = relativa
    return copias


# --- Texto del informe ---


def entero(numero: int) -> str:
    """Con punto de millares, como se escribe en castellano: 6181 → '6.181'."""
    return f"{numero:,}".replace(",", ".")


def con_mayuscula(texto: str) -> str:
    return texto[:1].upper() + texto[1:]


def texto_contexto(estado: EstadoAnalisis) -> str:
    contexto = estado.contexto
    if contexto.etiqueta != "otro":
        return (
            f"{NOMBRES_CONTEXTOS[contexto.etiqueta]} "
            f"(confianza de la clasificación: {formatear_valor(contexto.confianza, 2)})"
        )
    probable = max(contexto.probabilidades, key=contexto.probabilidades.get)
    return (
        f"otro: ninguna clase llega a la confianza mínima "
        f"({formatear_valor(contexto.umbral, 2)}); la más probable es "
        f"«{NOMBRES_CONTEXTOS[probable]}» ({formatear_valor(contexto.confianza, 2)})"
    )


def seccion_cabecera(estado: EstadoAnalisis) -> list[str]:
    triaje = estado.triaje.triaje
    organizacion = triaje.sujetos.organizacion
    lineas = [
        f"# Análisis de composición: {Path(estado.ruta_validada).name}",
        "",
        f"- **Tipo de foto:** {texto_contexto(estado)}",
        f"- **Escena:** {NOMBRES_ORGANIZACIONES[organizacion]}",
    ]
    for numero, sujeto in enumerate(triaje.sujetos.sujetos, start=1):
        papel = f" ({sujeto.papel})" if organizacion == "varios" else ""
        lineas.append(f"  - s{numero}: {sujeto.descripcion}{papel}")
    perspectiva = "sí" if triaje.hay_perspectiva else "no"
    lineas.append(f"- **Perspectiva:** {perspectiva}, según el agente visual")
    return lineas


def seccion_critica(estado: EstadoAnalisis) -> list[str]:
    lineas = [
        "## Crítica medida",
        "",
        "Ordenada por la importancia de cada dimensión en este tipo de foto. Cada cifra entre "
        "corchetes es una medida citada tal cual.",
    ]
    for parrafo in estado.critica.critica.parrafos:
        lineas += ["", f"### {NOMBRES_DIMENSIONES[parrafo.dimension]}", "", parrafo.texto]
    return lineas


def seccion_no_medidas(estado: EstadoAnalisis) -> list[str]:
    lineas = ["## Aplicable, pero no se pudo medir", ""]
    no_medidas = estado.consolidacion.no_medidas
    if not no_medidas:
        return lineas + ["Todas las reglas aplicables se pudieron medir."]
    for no_medida in no_medidas:
        sujeto = f" ({no_medida.sujeto})" if no_medida.sujeto else ""
        lineas.append(f"- **{con_mayuscula(no_medida.regla)}**{sujeto}: {no_medida.motivo}")
    return lineas


def seccion_observaciones(estado: EstadoAnalisis) -> list[str]:
    lineas = [
        "## Observaciones visuales no medidas",
        "",
        "Comentarios del agente visual sobre aspectos que ninguna herramienta mide. No hay "
        "ninguna medida detrás: son su lectura de la foto.",
        "",
    ]
    observaciones = estado.observaciones.observaciones.observaciones
    if not observaciones:
        return lineas + ["El agente visual no hizo ninguna observación."]
    for observacion in observaciones:
        lineas.append(f"- **{NOMBRES_ASPECTOS[observacion.aspecto]}:** {observacion.texto}")
    return lineas


def seccion_medidas(estado: EstadoAnalisis, copias: dict[str, str]) -> list[str]:
    """Cada cita con su lectura y la imagen de la herramienta que la produjo."""
    herramienta_de = {
        metrica.id: nombre_herramienta(informe.verificacion_path)
        for informe in informes_herramientas(estado)
        for metrica in informe.metricas
    }
    lineas = [
        "## Medidas citadas",
        "",
        "| Cita | Lectura | Detalle | Herramienta |",
        "|---|---|---|---|",
    ]
    for hecho in estado.consolidacion.hechos:
        herramienta = herramienta_de[hecho.id]
        enlace = f"[{NOMBRES_HERRAMIENTAS[herramienta]}]({copias[herramienta]})"
        lineas.append(f"| `{hecho.cita}` | {hecho.etiqueta} | {hecho.detalle or '—'} | {enlace} |")
    return lineas


def seccion_verificacion(copias: dict[str, str]) -> list[str]:
    lineas = ["## Imágenes de verificación", ""]
    for herramienta, relativa in copias.items():
        lineas.append(f"- {NOMBRES_HERRAMIENTAS[herramienta]}: [{relativa}]({relativa})")
    return lineas


def seccion_ejecucion(estado: EstadoAnalisis, registro: Registro) -> list[str]:
    total = registro.uso_llm["total"]
    reintentos = sum(
        uso.llamadas - 1 for tarea, uso in registro.uso_llm.items() if tarea != "total"
    )
    tarifa = registro.tarifa
    return [
        "## Ejecución",
        "",
        f"- Fecha: {registro.fecha:%Y-%m-%d %H:%M}",
        f"- Duración: {formatear_valor(registro.segundos_total, 1)} s",
        f"- Llamadas al LLM: {total.llamadas} ({reintentos} reintentos), "
        f"{entero(total.tokens_entrada)} tokens de entrada y {entero(total.tokens_salida)} "
        "de salida",
        f"- Coste estimado: {formatear_valor(total.coste, 4)} {tarifa.moneda} "
        f"(tarifa del {tarifa.fecha})",
        f"- Modelo: {registro.modelo}; prompts del agente visual {estado.triaje.version_prompt} "
        f"y del agente técnico {estado.critica.version_prompt}",
        f"- Registro completo: [{REGISTRO}]({REGISTRO})",
    ]


def texto_informe(estado: EstadoAnalisis, registro: Registro, copias: dict[str, str]) -> str:
    """El informe en Markdown. `copias` son las imágenes de verificación de la ejecución."""
    secciones = [
        seccion_cabecera(estado),
        seccion_critica(estado),
        seccion_no_medidas(estado),
        seccion_observaciones(estado),
        seccion_medidas(estado, copias),
        seccion_verificacion(copias),
        seccion_ejecucion(estado, registro),
    ]
    return "\n\n".join("\n".join(lineas) for lineas in secciones) + "\n"


# --- Carpeta de la ejecución ---


def guardar_ejecucion(estado: EstadoAnalisis) -> Path:
    """Escribe la carpeta de la ejecución (informe, registro e imágenes) y devuelve su ruta.

    Nunca sobrescribe otra ejecución: si la carpeta ya existe, falla.
    """
    foto = Path(estado.ruta_validada)
    tarifa = tarifa_vigente()
    registro = Registro(
        fecha=estado.inicio,
        foto=str(foto),
        md5_foto=md5(foto),
        modelo=MODELO_LLM,
        tarifa=tarifa,
        version_escalas=escalas_vigentes().version,
        segundos_total=round((datetime.now() - estado.inicio).total_seconds(), 2),
        uso_llm=usos_llm(estado, tarifa),
        estado=estado,
    )

    carpeta = DIR_EJECUCIONES / f"{estado.inicio:%Y%m%d-%H%M%S}_{foto.stem}"
    carpeta.mkdir(parents=True)
    shutil.copyfile(estado.deteccion.limpia_path, carpeta / FOTO)
    copias = copiar_verificaciones(estado, carpeta)
    (carpeta / REGISTRO).write_text(registro.model_dump_json(indent=2), encoding="utf-8")
    (carpeta / INFORME).write_text(texto_informe(estado, registro, copias), encoding="utf-8")
    return carpeta
