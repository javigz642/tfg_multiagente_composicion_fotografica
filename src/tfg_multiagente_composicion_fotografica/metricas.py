"""Contrato común de las métricas: fichas, métricas, informes y escalas de lectura.

Regla de la ficha: una métrica solo se publica y se cita si tiene ficha en `FICHAS`, el
único registro del sistema. De él salen los prompts, los hechos y el verificador de citas.
La etiqueta, el identificador y la cita los calcula este módulo, nunca el LLM.

Las herramientas no construyen `Metrica` a mano: usan `medida()` (calcula la etiqueta con
la escala de lectura) y `no_medida()` (métrica sin cifra, con su motivo).

Los umbrales de lectura no están aquí: viven en `parametros/escalas_lectura.json`, que
produce la recalibración. `cargar_escalas()` lo comprueba al cargar y falla de forma
ruidosa si algo no cuadra. Ver memory-bank/metricas.md.
"""

from __future__ import annotations

import json
import math
from bisect import bisect_right
from functools import cache
from pathlib import Path
from typing import Literal, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializeAsAny,
    ValidationError,
    computed_field,
    model_validator,
)

Dimension = Literal[
    "composicion_espacial", "lineas_direccion", "espacio_aislamiento", "luz_tono"
]  # = columnas de los pesos W
DIMENSIONES: tuple[str, ...] = get_args(Dimension)

# Cómo se nombra cada dimensión en el prompt del agente técnico y en el informe
NOMBRES_DIMENSIONES: dict[str, str] = {
    "composicion_espacial": "Composición espacial",
    "lineas_direccion": "Líneas y dirección",
    "espacio_aislamiento": "Espacio y aislamiento",
    "luz_tono": "Luz y tono",
}

AplicaSi = Literal["siempre", "hay_sujeto", "hay_perspectiva", "color_suficiente"]

MAX_SUJETOS = 3

ESCALAS_PATH = Path(__file__).resolve().parent / "parametros" / "escalas_lectura.json"

# Distancia del centro del encuadre a cualquier punto fuerte, como fracción de la diagonal:
# del centro (W/2, H/2) al punto (W/3, H/3) hay sqrt((W/6)² + (H/6)²) = diagonal / 6, sea
# cual sea la proporción de la foto. Por la desigualdad triangular, d_tercios + d_centro
# >= 1/6, así que si los umbrales de "cerca" y "centrado" suman como mucho 1/6, ningún
# sujeto puede leerse "cerca de un punto fuerte" y "centrado" a la vez.
DISTANCIA_CENTRO_PUNTO_FUERTE = 1 / 6


# --- Fichas ---


class Ficha(BaseModel):
    """Definición de una métrica. Sin ficha no se puede publicar."""

    model_config = ConfigDict(frozen=True)

    nombre: str
    dimension: Dimension  # para ordenar los hechos por W
    regla: str  # regla fotográfica que mide
    aplica_si: AplicaSi
    por_sujeto: bool  # True → una métrica por cada sujeto
    tipo: Literal["continua", "categorica"]
    que_mide: str  # una frase en lenguaje llano; la lee el agente técnico
    unidad: str
    decimales: int = Field(ge=0)  # con cuántos decimales se escribe la cita
    etiquetas: tuple[str, ...]  # de menor a mayor valor; en las categóricas, los valores admitidos
    detalle: str | None = None  # cómo se calcula el detalle, si la métrica lo tiene

    #Comprobar que las etiquetas definidas cumplen las reglas de la arquitectura
    @model_validator(mode="after")
    def _etiquetas_coherentes(self) -> Ficha:
        if len(set(self.etiquetas)) != len(self.etiquetas):
            raise ValueError(f"La ficha '{self.nombre}' repite etiquetas: {self.etiquetas}")
        if self.tipo == "continua" and len(self.etiquetas) < 2:
            raise ValueError(f"La ficha continua '{self.nombre}' necesita al menos 2 etiquetas")
        if self.tipo == "categorica" and not self.etiquetas:
            raise ValueError(f"La ficha categórica '{self.nombre}' no tiene valores admitidos")
        return self


def _registrar(*fichas: Ficha) -> dict[str, Ficha]:
    """Construye el registro y falla si dos fichas comparten nombre."""
    registro: dict[str, Ficha] = {}
    for ficha in fichas:
        if ficha.nombre in registro:
            raise ValueError(f"Ficha duplicada en el registro: '{ficha.nombre}'")
        registro[ficha.nombre] = ficha
    return registro


# `que_mide`, `unidad`, `decimales` y `detalle` se revisan al portar cada herramienta.
FICHAS: dict[str, Ficha] = _registrar(
    # Composición espacial
    Ficha(
        nombre="d_tercios",
        dimension="composicion_espacial",
        regla="colocación del sujeto",
        aplica_si="hay_sujeto",
        por_sujeto=True,
        tipo="continua",
        que_mide=(
            "Distancia del centro del sujeto al punto fuerte más cercano (los cuatro cruces "
            "de las líneas de tercios), como fracción de la diagonal de la foto. Cuanto "
            "menor, más cerca está el sujeto de un punto fuerte."
        ),
        unidad="fracción de la diagonal",
        decimales=3,
        etiquetas=("sobre un punto fuerte", "cerca", "lejos"),
        detalle=(
            "Cuál de los cuatro puntos fuertes es el más cercano: superior izquierdo, "
            "superior derecho, inferior izquierdo o inferior derecho."
        ),
    ),
    Ficha(
        nombre="d_centro",
        dimension="composicion_espacial",
        regla="colocación del sujeto",
        aplica_si="hay_sujeto",
        por_sujeto=True,
        tipo="continua",
        que_mide=(
            "Distancia del centro del sujeto al centro de la foto, como fracción de la "
            "diagonal."
        ),
        unidad="fracción de la diagonal",
        decimales=3,
        etiquetas=("centrado", "no centrado"),
    ),
    Ficha(
        nombre="d_equilibrio",
        dimension="composicion_espacial",
        regla="equilibrio visual",
        aplica_si="siempre",
        por_sujeto=False,
        tipo="continua",
        que_mide=(
            "Distancia entre el centro del peso visual de la foto (las zonas que más llaman "
            "la atención) y el centro del encuadre, como fracción de la diagonal. Cuanto "
            "menor, mejor repartido está el peso visual."
        ),
        unidad="fracción de la diagonal",
        decimales=3,
        etiquetas=("equilibrado", "algo desplazado", "desplazado"),
        detalle=(
            "Hacia dónde está desplazado el peso visual, en 8 sectores de 45°; solo si no "
            "está equilibrado."
        ),
    ),
    # Líneas y dirección
    Ficha(
        nombre="fuerza_convergencia",
        dimension="lineas_direccion",
        regla="perspectiva",
        aplica_si="hay_perspectiva",
        por_sujeto=False,
        tipo="continua",
        que_mide=(
            "Cuántas veces más apuntan las líneas inclinadas de la foto a un mismo punto de "
            "fuga de lo que cabría esperar por azar."
        ),
        unidad="veces",
        decimales=1,
        etiquetas=("débil", "clara", "fuerte"),
    ),
    # Espacio y aislamiento
    Ficha(
        nombre="espacio_negativo",
        dimension="espacio_aislamiento",
        regla="espacio negativo",
        aplica_si="hay_sujeto",
        por_sujeto=False,
        tipo="continua",
        que_mide="Porcentaje del encuadre que no ocupan los sujetos.",
        unidad="% del encuadre",
        decimales=1,
        etiquetas=("poco", "moderado", "mucho"),
    ),
    Ficha(
        nombre="separacion_detalle",
        dimension="espacio_aislamiento",
        regla="separación sujeto-fondo",
        aplica_si="hay_sujeto",
        por_sujeto=True,
        tipo="continua",
        que_mide=(
            "Diferencia de detalle (textura y bordes finos) entre el sujeto y el fondo, de "
            "−1 a 1: positiva si el sujeto tiene más detalle que el fondo y negativa si lo "
            "tiene el fondo."
        ),
        unidad="índice de −1 a 1",
        decimales=2,
        etiquetas=("fondo con más detalle", "parecido", "sujeto con más detalle"),
    ),
    # Luz y tono
    Ficha(
        nombre="luminosidad_media",
        dimension="luz_tono",
        regla="clave tonal",
        aplica_si="siempre",
        por_sujeto=False,
        tipo="continua",
        que_mide="Luminosidad media de la foto, de 0 (negro) a 100 (blanco).",
        unidad="L* (0 a 100)",
        decimales=1,
        etiquetas=("clave baja", "clave media", "clave alta"),
    ),
    Ficha(
        nombre="contraste",
        dimension="luz_tono",
        regla="contraste tonal",
        aplica_si="siempre",
        por_sujeto=False,
        tipo="continua",
        que_mide=(
            "Dispersión de las luminosidades de la foto (desviación típica, en la escala de "
            "0 a 100): cuanto mayor, más diferencia hay entre las zonas claras y las oscuras."
        ),
        unidad="L* (0 a 100)",
        decimales=1,
        etiquetas=("bajo", "medio", "alto"),
    ),
    Ficha(
        nombre="recorte_sombras",
        dimension="luz_tono",
        regla="recortes de exposición",
        aplica_si="siempre",
        por_sujeto=False,
        tipo="continua",
        que_mide=(
            "Porcentaje del encuadre en negro casi puro (luminosidad menor que 5), donde se "
            "pierde el detalle de las sombras."
        ),
        unidad="% del encuadre",
        decimales=2,
        etiquetas=("sin recorte", "apreciable"),
    ),
    Ficha(
        nombre="recorte_luces",
        dimension="luz_tono",
        regla="recortes de exposición",
        aplica_si="siempre",
        por_sujeto=False,
        tipo="continua",
        que_mide=(
            "Porcentaje del encuadre en blanco casi puro (luminosidad mayor que 95), donde se "
            "pierde el detalle de las luces."
        ),
        unidad="% del encuadre",
        decimales=2,
        etiquetas=("sin recorte", "apreciable"),
    ),
    Ficha(
        nombre="esquema_cromatico",
        dimension="luz_tono",
        regla="armonía de color",
        aplica_si="color_suficiente",
        por_sujeto=False,
        tipo="categorica",
        que_mide=(
            "Relación entre los colores dominantes de las zonas con color de la foto (sin "
            "contar blancos, grises ni negros) en la rueda de color: monocromático si son un "
            "mismo color o casi, análogo si son colores vecinos, complementario si al menos "
            "dos son casi opuestos, y otro si están repartidos sin ninguna de esas relaciones."
        ),
        unidad="",
        decimales=0,
        etiquetas=("monocromático", "análogo", "complementario", "otro"),
        detalle=(
            "Nombres de los colores dominantes, de más a menos peso: el sector de 30° del "
            "círculo de color en el que cae cada matiz (rojo, naranja, amarillo…)."
        ),
    ),
)


def obtener_ficha(nombre: str) -> Ficha:
    """Devuelve la ficha de una métrica; sin ficha no hay métrica (regla de la ficha)."""
    try:
        return FICHAS[nombre]
    except KeyError:
        raise KeyError(f"La métrica '{nombre}' no tiene ficha en el registro") from None


# --- Métricas ---


def formatear_valor(valor: float, decimales: int) -> str:
    """Escribe un valor como en la cita: decimales fijos y coma decimal (2.31 → '2,3')."""
    texto = f"{valor:.{decimales}f}"
    if float(texto) == 0:
        texto = texto.lstrip("-")  # un -0,00 se escribe 0,00
    return texto.replace(".", ",")


class Metrica(BaseModel):
    """Lo que mide una herramienta en una foto concreta."""

    model_config = ConfigDict(frozen=True)

    ficha: str  # nombre de su ficha
    sujeto: int | None = None  # 1–3 si la ficha es por sujeto; None si es global
    valida: bool
    valor: float | str | None = None  # None si no es válida: no hay cifra que citar
    etiqueta: str | None = None  # una de las etiquetas de la ficha; None si no es válida
    detalle: str | None = None
    motivo: str | None = None  # solo si no es válida, en lenguaje llano

    @model_validator(mode="after")
    def _coherente(self) -> Metrica:
        if self.ficha not in FICHAS:  # ValueError: Pydantic solo envuelve este tipo de error
            raise ValueError(f"La métrica '{self.ficha}' no tiene ficha en el registro")
        ficha = FICHAS[self.ficha]

        if ficha.por_sujeto:
            if self.sujeto is None or not 1 <= self.sujeto <= MAX_SUJETOS:
                raise ValueError(
                    f"'{self.ficha}' es por sujeto: necesita un sujeto entre 1 y {MAX_SUJETOS}"
                )
        elif self.sujeto is not None:
            raise ValueError(f"'{self.ficha}' es global: no lleva sujeto")

        if not self.valida:
            if self.valor is not None or self.etiqueta is not None or self.detalle is not None:
                raise ValueError(
                    f"'{self.ficha}' no es válida: no puede llevar valor, etiqueta ni detalle"
                )
            if not (self.motivo and self.motivo.strip()):
                raise ValueError(f"'{self.ficha}' no es válida: necesita un motivo")
            return self

        if self.motivo is not None:
            raise ValueError(f"'{self.ficha}' es válida: no lleva motivo")
        if self.valor is None or self.etiqueta is None:
            raise ValueError(f"'{self.ficha}' es válida: necesita valor y etiqueta")
        if self.etiqueta not in ficha.etiquetas:
            raise ValueError(
                f"Etiqueta '{self.etiqueta}' fuera de la ficha '{self.ficha}': {ficha.etiquetas}"
            )
        if ficha.tipo == "continua":
            if not isinstance(self.valor, float) or not math.isfinite(self.valor):
                raise ValueError(f"'{self.ficha}' es continua: el valor debe ser un número finito")
        elif self.valor != self.etiqueta:
            raise ValueError(
                f"'{self.ficha}' es categórica: el valor es su etiqueta "
                f"('{self.valor}' ≠ '{self.etiqueta}')"
            )
        return self

    @computed_field
    @property
    def id(self) -> str:
        """'fuerza_convergencia' (global) o 'd_tercios_s2' (por sujeto)."""
        return self.ficha if self.sujeto is None else f"{self.ficha}_s{self.sujeto}"

    @computed_field
    @property
    def cita(self) -> str | None:
        """'[fuerza_convergencia = 2,3]'; None si no es válida (no hay cifra que citar)."""
        if not self.valida:
            return None
        if isinstance(self.valor, str):
            return f"[{self.id} = {self.valor}]"
        return f"[{self.id} = {formatear_valor(self.valor, obtener_ficha(self.ficha).decimales)}]"


class InformeHerramienta(BaseModel):
    """Lo que publica una herramienta: sus métricas, su evidencia y su imagen de verificación."""

    metricas: list[Metrica]
    # SerializeAsAny: sin él, Pydantic serializaría la evidencia con los campos de BaseModel
    # (ninguno) y el informe perdería en silencio los datos para rehacer la cuenta.
    evidencia: SerializeAsAny[BaseModel]
    verificacion_path: str

    @model_validator(mode="after")
    def _ids_unicos(self) -> InformeHerramienta:
        ids = [m.id for m in self.metricas]
        repetidos = sorted({i for i in ids if ids.count(i) > 1})
        if repetidos:
            raise ValueError(f"Métricas repetidas en el informe: {repetidos}")
        return self


# --- Escalas de lectura ---


class Escala(BaseModel):
    model_config = ConfigDict(extra="forbid")

    umbrales: list[float]  # n − 1 umbrales crecientes para n etiquetas
    origen: str = Field(min_length=1)  # percentiles de la calibración, "por definición"…


class EscalasLectura(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str
    provisional: bool  # True hasta la recalibración: ningún resultado de la memoria con ellas
    escalas: dict[str, Escala]


def comprobar_escalas(escalas: EscalasLectura) -> None:
    """Guarda de las escalas: lanza ValueError con todos los problemas que encuentre."""
    continuas = {n for n, f in FICHAS.items() if f.tipo == "continua"}
    problemas: list[str] = []

    if faltan := sorted(continuas - escalas.escalas.keys()):
        problemas.append(f"faltan las escalas de {faltan}")
    if sobran := sorted(escalas.escalas.keys() - continuas):
        problemas.append(f"sobran escalas sin ficha continua: {sobran}")

    for nombre in sorted(continuas & escalas.escalas.keys()):
        umbrales = escalas.escalas[nombre].umbrales
        n_etiquetas = len(FICHAS[nombre].etiquetas)
        if len(umbrales) != n_etiquetas - 1:
            problemas.append(
                f"'{nombre}' tiene {n_etiquetas} etiquetas y necesita {n_etiquetas - 1} "
                f"umbrales, no {len(umbrales)}"
            )
        if not all(math.isfinite(u) for u in umbrales):
            problemas.append(f"'{nombre}' tiene umbrales no finitos: {umbrales}")
        elif any(a >= b for a, b in zip(umbrales, umbrales[1:], strict=False)):
            problemas.append(f"los umbrales de '{nombre}' no son estrictamente crecientes")

    if not problemas:  # la restricción solo tiene sentido con las dos escalas bien formadas
        cerca = escalas.escalas["d_tercios"].umbrales[FICHAS["d_tercios"].etiquetas.index("cerca")]
        centrado = escalas.escalas["d_centro"].umbrales[
            FICHAS["d_centro"].etiquetas.index("centrado")
        ]
        if cerca + centrado > DISTANCIA_CENTRO_PUNTO_FUERTE:
            problemas.append(
                f"restricción de colocación: 'cerca' de d_tercios ({cerca}) + 'centrado' de "
                f"d_centro ({centrado}) supera 1/6 de la diagonal; un sujeto podría leerse "
                "cerca de un punto fuerte y centrado a la vez"
            )

    if problemas:
        raise ValueError("Escalas de lectura incoherentes: " + "; ".join(problemas))


def cargar_escalas(ruta: Path = ESCALAS_PATH) -> EscalasLectura:
    """Carga y comprueba las escalas. Sin fichero no hay lectura: no se cae a ningún valor."""
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No existe el fichero de escalas de lectura ({ruta}). Las etiquetas no se "
            "calculan sin él y no se sustituye por umbrales fijos."
        )
    try:
        escalas = EscalasLectura.model_validate(json.loads(ruta.read_text(encoding="utf-8")))
    except ValidationError as error:
        raise ValueError(f"Formato incorrecto en {ruta}:\n{error}") from error
    comprobar_escalas(escalas)
    return escalas


@cache
def escalas_vigentes() -> EscalasLectura:
    """Las escalas del sistema, cargadas una sola vez por ejecución."""
    return cargar_escalas()


def leer_etiqueta(nombre: str, valor: float, escalas: EscalasLectura) -> str:
    """Etiqueta de un valor continuo. Un valor igual a un umbral lleva la etiqueta superior."""
    ficha = obtener_ficha(nombre)
    if ficha.tipo != "continua":
        raise ValueError(f"'{nombre}' es categórica: no tiene escala de lectura")
    umbrales = escalas.escalas[nombre].umbrales
    return ficha.etiquetas[bisect_right(umbrales, valor)]


def medida(
    nombre: str,
    valor: float | str,
    sujeto: int | None = None,
    detalle: str | None = None,
    escalas: EscalasLectura | None = None,
) -> Metrica:
    """Métrica válida. La etiqueta la calcula la escala; en las categóricas es el valor.

    La etiqueta se lee del valor redondeado a los decimales de la cita: así la cifra que se cita
    y su etiqueta nunca se contradicen (0,0826 se cita «0,083» y, con un umbral de 0,083, lleva
    la etiqueta superior, como un valor igual al umbral).
    """
    ficha = obtener_ficha(nombre)
    if ficha.tipo == "categorica":
        return Metrica(
            ficha=nombre, sujeto=sujeto, valida=True, valor=valor, etiqueta=valor, detalle=detalle
        )
    valor = float(valor)  # acepta también los float de numpy
    redondeado = round(valor, ficha.decimales)
    etiqueta = leer_etiqueta(nombre, redondeado, escalas or escalas_vigentes())
    return Metrica(
        ficha=nombre, sujeto=sujeto, valida=True, valor=valor, etiqueta=etiqueta, detalle=detalle
    )


def no_medida(nombre: str, motivo: str, sujeto: int | None = None) -> Metrica:
    """Métrica que aplica pero no se pudo medir: sin cifra y con el motivo en lenguaje llano."""
    return Metrica(ficha=nombre, sujeto=sujeto, valida=False, motivo=motivo)
