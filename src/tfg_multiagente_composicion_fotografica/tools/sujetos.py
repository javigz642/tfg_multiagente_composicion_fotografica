"""Sujetos: su colocación, el espacio negativo y su separación del fondo.

Recibe los sujetos ya elegidos (por el triaje o, en la calibración, por la anotación), cada uno
como la unión de una o más cajas del detector. SAM 2.1 recorta la silueta de cada caja, y la
máscara de un sujeto es la unión de las de sus cajas. Así, «único», «grupo» y «varios» se miden
con el mismo código: la organización de la escena no entra en esta herramienta.

Publica (ver memory-bank/metricas.md):
- por sujeto: `d_tercios` y `d_centro` (dónde cae el centroide de su máscara) y
  `separacion_detalle` (detalle del sujeto frente al fondo común);
- global: `espacio_negativo` (la parte del encuadre que no ocupa ningún sujeto).

Proceso:
    imagen de trabajo → SAM en CPU, caja a caja, con el embedding de la imagen calculado una vez
    → fiabilidad de cada máscara (score de SAM y relleno de su caja)
    → máscara de cada sujeto (unión de las de sus cajas) y fondo común (lo que no es ningún sujeto)
    → ancla de cada sujeto (centroide) → distancia al punto fuerte más cercano y al centro
    → varianza del Laplaciano dentro de cada sujeto y en el fondo común
    → 1 − cobertura de la unión de todos los sujetos

Un sujeto sin caja (el detector no lo reconoce) no tiene máscara: sus métricas no se miden, el
motivo lo dice y nunca se mide otro objeto en su lugar.
"""

import math
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator
from ultralytics.models.sam import SAM2Predictor

from tfg_multiagente_composicion_fotografica.metricas import (
    MAX_SUJETOS,
    InformeHerramienta,
    Metrica,
    medida,
    no_medida,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.saliencia import distancia_al_centro
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    AMARILLO,
    BLANCO,
    CIAN,
    GRIS,
    MAGENTA,
    CapaVerificacion,
)

SAM_PATH = Path(__file__).resolve().parents[3] / "models" / "sam" / "sam2.1_b.pt"

# CPU: SAM no funciona en la GPU del Mac (MPS) con PyTorch 2.6. Al reescalar la máscara,
# ultralytics usa `grid_sample` con el borde "border", que MPS no admite (falla según las
# proporciones de la foto). En CPU, el embedding tarda menos de 1 s por foto.
DISPOSITIVO_SAM = "cpu"
# Lado al que SAM lleva la imagen por dentro. Es el valor que pone ultralytics 8.4.219 en
# `SAM.predict`; se fija aquí para que no cambie en silencio con otra versión.
LADO_ENTRADA_SAM = 1024

# Fiabilidad de una máscara (recalibración del 2026-12-04, experimentos/recalibrar.py).
# SCORE_MIN: la calidad que SAM predice para su propia máscara. Elegido frente a la anotación
# «máscara correcta» de los sujetos de una caja: la regla más precisa de las candidatas
# (94,3 %; ninguna llegaba al 95 % fijado, límite declarado).
# Relleno = área de la máscara / área de su caja. Por debajo de RELLENO_MIN, SAM se quedó con
# una parte del objeto (por definición). Sin tope superior: el de 0,95 rechazaba primeros planos
# que llenan su caja con una máscara correcta, y quitarlo no aceptaba ninguna incorrecta.
SCORE_MIN = 0.92
RELLENO_MIN = 0.20

# Separación del fondo.
# MARGEN_FRONTERA: franja que se descuenta a cada lado del contorno, como fracción del lado
# menor de la imagen. En el borde de la silueta el Laplaciano responde al salto entre sujeto y
# fondo, no al detalle de ninguno de los dos.
MARGEN_FRONTERA = 0.01
# Textura mínima: si ni el sujeto ni el fondo llegan a esta varianza, el índice compara ruido
# con ruido y no significa nada. Es un suelo de ruido: el P10 de max(var_figura, var_fondo) en
# los sujetos anotados con máscara fiable de calibración (recalibración del 2026-12-04).
# Depende de la resolución, por eso se mide siempre en la imagen de trabajo.
VAR_LAPLACIANO_MIN = 101.0

# Los cuatro puntos fuertes (cruces de las líneas de tercios): nombre y posición como fracción
# del ancho y del alto.
PUNTOS_FUERTES = (
    ("superior izquierdo", 1 / 3, 1 / 3),
    ("superior derecho", 2 / 3, 1 / 3),
    ("inferior izquierdo", 1 / 3, 2 / 3),
    ("inferior derecho", 2 / 3, 2 / 3),
)

# Verificación: un color por sujeto
COLORES_SUJETOS = (CIAN, MAGENTA, AMARILLO)


class CajaFraccion(BaseModel):
    """Una caja con sus esquinas como fracción del ancho y del alto de la foto."""

    model_config = ConfigDict(frozen=True)

    x1: float  # esquina superior izquierda
    y1: float
    x2: float  # esquina inferior derecha
    y2: float

    @model_validator(mode="after")
    def _dentro_de_la_foto(self) -> "CajaFraccion":
        if not (0 <= self.x1 < self.x2 <= 1 and 0 <= self.y1 < self.y2 <= 1):
            raise ValueError(
                f"Caja fuera de la foto o sin área: ({self.x1}, {self.y1}, {self.x2}, {self.y2})"
            )
        return self


class SujetoAMedir(BaseModel):
    """Un sujeto elegido: la unión de sus cajas y cómo se llama."""

    cajas: list[CajaFraccion]  # vacía si el detector no tiene ninguna caja para él
    descripcion: str = Field(min_length=1)  # «el perro»: aparece en el motivo de lo no medido


class EvidenciaCaja(BaseModel):
    """Cómo salió la máscara de una caja."""

    caja: CajaFraccion
    score: float  # calidad que SAM predice para su máscara
    relleno: float  # área de la máscara / área de la caja (puede pasar de 1)
    fiable: bool


class EvidenciaSujeto(BaseModel):
    """Datos de un sujeto para rehacer la cuenta.

    Se publican aunque la máscara no sea fiable (sus métricas, en cambio, no): sirven para
    decidir en la recalibración la tolerancia con los grupos. Son None si no hay máscara.
    """

    sujeto: int  # 1–3, como en el id de sus métricas
    descripcion: str
    cajas: list[EvidenciaCaja]  # vacía si no tiene caja
    fiable: bool  # tiene caja y todas sus máscaras son fiables
    cobertura: float | None = None  # fracción del encuadre que ocupa su máscara
    ancla: tuple[float, float] | None = None  # centroide de la máscara, como fracción
    punto_fuerte: tuple[float, float] | None = None  # el más cercano al ancla, como fracción
    var_figura: float | None = None  # varianza del Laplaciano dentro del sujeto
    var_fondo: float | None = None  # y en el fondo común


class EvidenciaSujetos(BaseModel):
    ancho: int  # dimensiones de la foto original, en píxeles
    alto: int
    sujetos: list[EvidenciaSujeto]
    cobertura_total: float  # fracción del encuadre que ocupa la unión de todas las máscaras


# --- Segmentación ---


def cargar_segmentador(ruta: Path = SAM_PATH) -> SAM2Predictor:
    """SAM 2.1 base con sus pesos. Fallo ruidoso si no están: ultralytics intentaría descargarlos.

    Se usa el predictor directamente, y no el envoltorio `SAM`, porque permite calcular el
    embedding de la imagen una vez (`set_image`) y pedir después la máscara de cada caja. Los
    parámetros son los que pone el envoltorio, salvo `conf`: ultralytics descarta por defecto,
    sin avisar, las máscaras con score < 0,25, y aquí la decisión la toma SCORE_MIN.
    """
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No existen los pesos de SAM ({ruta}). Se copian aparte; no se descargan solos."
        )
    return SAM2Predictor(
        overrides={
            "model": str(ruta),
            "task": "segment",
            "mode": "predict",
            "imgsz": LADO_ENTRADA_SAM,
            "device": DISPOSITIVO_SAM,
            "conf": 0.0,
            "retina_masks": True,  # máscaras al tamaño de la imagen que recibe
            "save": False,
            "verbose": False,
        }
    )


@cache
def segmentador() -> SAM2Predictor:
    """El segmentador del sistema, cargado una sola vez por ejecución."""
    return cargar_segmentador()


def segmentar(img_bgr: np.ndarray, cajas_px: list[tuple]) -> list[tuple[np.ndarray, float]]:
    """Máscara booleana y score de SAM para cada caja (en píxeles), en el mismo orden.

    El embedding de la imagen, la parte cara, se calcula una vez, y después se pide la máscara
    de cada caja por separado: así lo que sale de una caja no depende de qué otras se elijan.
    """
    if not cajas_px:
        return []
    predictor = segmentador()
    predictor.set_image(img_bgr)
    try:
        resultados = []
        for caja in cajas_px:
            resultado = predictor(bboxes=[list(caja)])[0]
            if resultado.masks is None or len(resultado.masks) != 1:
                raise RuntimeError(f"SAM no devolvió una máscara para la caja {caja}")
            mascara = resultado.masks.data[0].cpu().numpy().astype(bool)
            if mascara.shape != img_bgr.shape[:2]:
                raise RuntimeError(
                    f"Máscara de {mascara.shape} para una imagen de {img_bgr.shape[:2]}"
                )
            resultados.append((mascara, float(resultado.boxes.conf[0])))
    finally:
        predictor.reset_image()
    return resultados


def a_pixeles(caja: CajaFraccion, ancho: int, alto: int) -> tuple[float, float, float, float]:
    """Esquinas de la caja en píxeles de una imagen de ancho × alto."""
    return (caja.x1 * ancho, caja.y1 * alto, caja.x2 * ancho, caja.y2 * alto)


# --- Cálculo ---


def relleno_caja(mascara: np.ndarray, caja_px: tuple[float, float, float, float]) -> float:
    """Área de la máscara / área de su caja (x1, y1, x2, y2 en píxeles).

    Cuenta toda la máscara, también lo que se salga de la caja: por eso puede pasar de 1.
    """
    x1, y1, x2, y2 = caja_px
    area_mascara = np.count_nonzero(mascara)
    area_caja = (x2 - x1) * (y2 - y1)  # en coma flotante, sin redondear las esquinas
    return float(area_mascara / area_caja)


def mascara_fiable(score: float, relleno: float) -> bool:
    """Una máscara es fiable si SAM confía en ella y no se quedó con una parte (ver constantes)."""
    return score >= SCORE_MIN and relleno >= RELLENO_MIN


def union_mascaras(mascaras: list[np.ndarray], forma: tuple[int, int]) -> np.ndarray:
    """Unión de varias máscaras booleanas: un píxel es del resultado si es de alguna.

    `forma` es (alto, ancho): con la lista vacía, la unión es una máscara sin ningún píxel.
    No modifica las máscaras que recibe.
    """
    mascara_base = np.zeros(forma, dtype=bool)
    for mascara in mascaras:
        mascara_base = mascara_base | mascara
    return mascara_base


def centroide(mascara: np.ndarray) -> tuple[float, float]:
    """Centroide de la máscara, (x, y) en píxeles: la media de las posiciones de sus píxeles.

    Es el ancla del sujeto para la colocación. En un grupo es el centroide de la unión.
    Falla si la máscara está vacía: sin píxeles no hay centro.
    """
    if not mascara.any():
        raise ValueError("La máscara no tiene ningún píxel: no hay centroide")
    # Posiciones (fila, columna) de los píxeles de la máscara
    filas, columnas = np.where(mascara)
    media_x = float(np.mean(columnas))
    media_y = float(np.mean(filas))
    return (media_x, media_y)


def punto_fuerte_mas_cercano(
    punto: tuple[float, float], ancho: int, alto: int
) -> tuple[int, float]:
    """Cuál de PUNTOS_FUERTES está más cerca del punto y a qué distancia.

    Devuelve (índice en PUNTOS_FUERTES, distancia como fracción de la diagonal).
    """
    distancias = []
    for _, fx, fy in PUNTOS_FUERTES:
        # El punto fuerte está en fracción del ancho y del alto: se pasa a píxeles
        dx = fx * ancho - punto[0]
        dy = fy * alto - punto[1]
        distancias.append(math.hypot(dx, dy))
    dist_min = min(distancias)
    indice = distancias.index(dist_min)
    diagonal = math.hypot(ancho, alto)
    return (indice, dist_min / diagonal)


def porcentaje_espacio_negativo(union: np.ndarray) -> float:
    """Porcentaje del encuadre que no ocupa ningún sujeto: 100 · (1 − cobertura de la unión)."""
    cobertura = np.count_nonzero(union) / union.size  # fracción del encuadre que ocupan
    return float(100 * (1 - cobertura))


def varianzas_detalle(
    img_bgr: np.ndarray, figura: np.ndarray, fondo: np.ndarray
) -> tuple[float, float]:
    """Varianza del Laplaciano dentro de la figura y dentro del fondo: (var_figura, var_fondo).

    El Laplaciano responde a los cambios bruscos de intensidad (bordes finos, textura): su
    varianza en una región mide cuánto detalle tiene. Antes de medir se descuenta una franja
    junto al contorno de cada región. Las dos regiones no pueden estar vacías.
    """
    alto, ancho = img_bgr.shape[:2]
    img_gris = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    # En coma flotante: en 8 bits los valores negativos del Laplaciano se recortarían a 0
    img_laplaciano = cv2.Laplacian(img_gris, cv2.CV_64F)

    # Se encogen las regiones (qué píxeles cuentan)
    margen = int(min(alto, ancho) * MARGEN_FRONTERA)
    figura_interior = erosionar(figura, margen)
    fondo_interior = erosionar(fondo, margen)
    # Un sujeto minúsculo (o uno que ocupa casi todo) se queda sin interior: se miden las dos
    # regiones sin margen
    if not figura_interior.any() or not fondo_interior.any():
        figura_interior, fondo_interior = figura, fondo

    var_figura = float(img_laplaciano[figura_interior].var())
    var_fondo = float(img_laplaciano[fondo_interior].var())
    return var_figura, var_fondo


def erosionar(mascara: np.ndarray, margen: int) -> np.ndarray:
    """Encoge la máscara `margen` píxeles por cada lado: se queda con su interior.

    Usa un núcleo cuadrado de lado 2·margen + 1. Con margen 0 la devuelve sin tocar.
    """
    if margen < 1:
        return mascara
    lado = 2 * margen + 1
    nucleo = cv2.getStructuringElement(cv2.MORPH_RECT, (lado, lado))
    # OpenCV trabaja con uint8: se convierte y se vuelve a booleana
    return cv2.erode(mascara.astype(np.uint8), nucleo) > 0


def indice_separacion(var_figura: float, var_fondo: float) -> float:
    """(var_figura − var_fondo) / (var_figura + var_fondo), en [−1, 1].

    Positivo: el sujeto tiene más detalle que el fondo; negativo: lo tiene el fondo. Mide
    densidad de detalle, no enfoque: un sujeto nítido pero liso da un valor negativo.
    Falla si las dos varianzas son 0: no hay detalle que comparar.
    """
    if var_figura + var_fondo == 0:
        raise ValueError("Ni el sujeto ni el fondo tienen detalle: no hay nada que comparar")
    return (var_figura - var_fondo) / (var_figura + var_fondo)


# --- Métricas ---


def motivo_sujeto(sujeto: SujetoAMedir, que: str) -> str:
    """Por qué no se midió algo de un sujeto, en lenguaje llano. `que`: «su colocación»…"""
    if not sujeto.cajas:
        return (
            f"El detector no reconoce este tipo de sujeto ({sujeto.descripcion}), así que no "
            f"se pudo medir {que}."
        )
    return (
        f"No se pudo recortar con fiabilidad la silueta del sujeto ({sujeto.descripcion}), "
        f"así que no se pudo medir {que}."
    )


def medir_tercios(numero: int, indice: int, distancia: float) -> Metrica:
    """`d_tercios`; el punto fuerte más cercano va en el detalle si no sale «lejos».

    Con un sujeto lejos de todos los puntos fuertes (por ejemplo, centrado), los cuatro están
    casi a la misma distancia y nombrar uno sería ruido.
    """
    metrica = medida("d_tercios", distancia, sujeto=numero)
    if metrica.etiqueta == "lejos":
        return metrica
    detalle = f"punto fuerte {PUNTOS_FUERTES[indice][0]}"
    return medida("d_tercios", distancia, sujeto=numero, detalle=detalle)


def medir_separacion(
    numero: int, sujeto: SujetoAMedir, var_figura: float | None, var_fondo: float | None
) -> Metrica:
    """`separacion_detalle` de un sujeto con máscara fiable, o el motivo por el que no se mide."""
    if var_figura is None or var_fondo is None:
        motivo = "Los sujetos ocupan toda la foto: no queda fondo con el que comparar su detalle."
        return no_medida("separacion_detalle", motivo, sujeto=numero)
    if max(var_figura, var_fondo) < VAR_LAPLACIANO_MIN:
        motivo = (
            f"Ni el sujeto ({sujeto.descripcion}) ni el fondo tienen detalle suficiente para "
            "comparar su separación."
        )
        return no_medida("separacion_detalle", motivo, sujeto=numero)
    valor = indice_separacion(var_figura, var_fondo)
    return medida("separacion_detalle", valor, sujeto=numero)


def evaluar_cajas(
    sujeto: SujetoAMedir, cajas_px: list[tuple], segmentos: list[tuple[np.ndarray, float]]
) -> list[EvidenciaCaja]:
    """Score, relleno y fiabilidad de la máscara de cada caja del sujeto."""
    evidencias = []
    for caja, caja_px, (mascara, score) in zip(sujeto.cajas, cajas_px, segmentos, strict=True):
        relleno = relleno_caja(mascara, caja_px)
        evidencias.append(
            EvidenciaCaja(
                caja=caja, score=score, relleno=relleno, fiable=mascara_fiable(score, relleno)
            )
        )
    return evidencias


def medir_sujeto(
    trabajo: np.ndarray,
    numero: int,
    sujeto: SujetoAMedir,
    cajas: list[EvidenciaCaja],
    mascara: np.ndarray,
    fondo: np.ndarray,
) -> tuple[list[Metrica], EvidenciaSujeto]:
    """Las tres métricas de un sujeto (medidas o con su motivo) y su evidencia.

    `mascara` es la unión de las de sus cajas y `fondo`, lo que no es ningún sujeto. Si algún
    sujeto no tiene caja, su zona cuenta como fondo: no hay máscara con la que apartarla.
    """
    alto, ancho = mascara.shape
    fiable = bool(cajas) and all(caja.fiable for caja in cajas)

    # La evidencia se calcula siempre que haya máscara, aunque no sea fiable
    cobertura = ancla = punto_fuerte = var_figura = var_fondo = None
    if mascara.any():
        x, y = centroide(mascara)
        indice, d_tercios = punto_fuerte_mas_cercano((x, y), ancho, alto)
        d_centro = distancia_al_centro((x, y), ancho, alto)
        cobertura = float(np.count_nonzero(mascara) / mascara.size)
        ancla = (x / ancho, y / alto)
        punto_fuerte = PUNTOS_FUERTES[indice][1:]
        if fondo.any():
            var_figura, var_fondo = varianzas_detalle(trabajo, mascara, fondo)

    evidencia = EvidenciaSujeto(
        sujeto=numero,
        descripcion=sujeto.descripcion,
        cajas=cajas,
        fiable=fiable,
        cobertura=cobertura,
        ancla=ancla,
        punto_fuerte=punto_fuerte,
        var_figura=var_figura,
        var_fondo=var_fondo,
    )

    if not fiable:
        colocacion = motivo_sujeto(sujeto, "su colocación")
        metricas = [
            no_medida("d_tercios", colocacion, sujeto=numero),
            no_medida("d_centro", colocacion, sujeto=numero),
            no_medida(
                "separacion_detalle", motivo_sujeto(sujeto, "su separación del fondo"), numero
            ),
        ]
        return metricas, evidencia

    # Una máscara fiable nunca está vacía (relleno ≥ RELLENO_MIN): el ancla está calculada
    metricas = [
        medir_tercios(numero, indice, d_tercios),
        medida("d_centro", d_centro, sujeto=numero),
        medir_separacion(numero, sujeto, var_figura, var_fondo),
    ]
    return metricas, evidencia


def medir_espacio_negativo(
    sujetos: list[SujetoAMedir], evidencias: list[EvidenciaSujeto], union: np.ndarray
) -> Metrica:
    """`espacio_negativo`: solo si todos los sujetos tienen caja y máscaras fiables.

    Si a un sujeto le falta la máscara (o no es fiable), faltaría su área o estaría mal medida.
    """
    for sujeto, evidencia in zip(sujetos, evidencias, strict=True):
        if not evidencia.fiable:
            return no_medida("espacio_negativo", motivo_sujeto(sujeto, "el espacio negativo"))
    return medida("espacio_negativo", porcentaje_espacio_negativo(union))


# --- Herramienta ---


def analizar_sujetos(ruta_imagen, sujetos: list[SujetoAMedir]) -> InformeHerramienta:
    """Mide la colocación, el espacio negativo y la separación de 1 a 3 sujetos.

    Guarda su imagen de verificación. En «ninguno» y «patrón» no hay sujetos y esta herramienta
    no se llama.
    """
    if not 1 <= len(sujetos) <= MAX_SUJETOS:
        raise ValueError(f"Hacen falta de 1 a {MAX_SUJETOS} sujetos, no {len(sujetos)}")

    original = cargar_imagen(ruta_imagen)
    alto, ancho = original.shape[:2]
    trabajo = reescalar(original)
    alto_t, ancho_t = trabajo.shape[:2]

    # 1. Una máscara por caja, con el embedding de la imagen calculado una sola vez
    cajas_px = [[a_pixeles(caja, ancho_t, alto_t) for caja in s.cajas] for s in sujetos]
    segmentos = iter(segmentar(trabajo, [caja for cajas in cajas_px for caja in cajas]))
    segmentos_sujeto = [[next(segmentos) for _ in cajas] for cajas in cajas_px]

    # 2. Máscara de cada sujeto (unión de las de sus cajas) y fondo común
    forma = (alto_t, ancho_t)
    mascaras = [union_mascaras([m for m, _ in segs], forma) for segs in segmentos_sujeto]
    union = union_mascaras(mascaras, forma)
    fondo = ~union

    # 3. Métricas y evidencia de cada sujeto, y el espacio negativo
    metricas, evidencias = [], []
    for numero, (sujeto, cajas, segs, mascara) in enumerate(
        zip(sujetos, cajas_px, segmentos_sujeto, mascaras, strict=True), start=1
    ):
        evaluadas = evaluar_cajas(sujeto, cajas, segs)
        medidas, evidencia = medir_sujeto(trabajo, numero, sujeto, evaluadas, mascara, fondo)
        metricas += medidas
        evidencias.append(evidencia)
    metricas.append(medir_espacio_negativo(sujetos, evidencias, union))

    evidencia = EvidenciaSujetos(
        ancho=ancho,
        alto=alto,
        sujetos=evidencias,
        cobertura_total=float(np.count_nonzero(union) / union.size),
    )
    verificacion_path = dibujar_verificacion(ruta_imagen, trabajo, mascaras, evidencias, metricas)
    return InformeHerramienta(
        metricas=metricas, evidencia=evidencia, verificacion_path=verificacion_path
    )


def dibujar_verificacion(
    ruta_imagen,
    trabajo: np.ndarray,
    mascaras: list[np.ndarray],
    evidencias: list[EvidenciaSujeto],
    metricas: list[Metrica],
) -> str:
    """Siluetas de los sujetos sobre la rejilla de tercios, con lo que mide cada métrica.

    - Gris: rejilla de tercios y sus cuatro puntos fuertes.
    - Un color por sujeto: sus cajas, el contorno de su máscara y su ancla (punto grande).
    - Línea del color del sujeto: del ancla al punto fuerte más cercano (`d_tercios`).
    - Línea blanca: del ancla al centro del encuadre (`d_centro`).

    El panel de texto se dibuja antes que las marcas, para que no tape a un sujeto que esté
    arriba a la izquierda.
    """
    capa = CapaVerificacion(ruta_imagen, "sujetos", trabajo)
    ancho, alto = capa.ancho, capa.alto
    centro = (ancho / 2, alto / 2)
    capa.texto(lineas_verificacion(evidencias, metricas))

    for f in (1 / 3, 2 / 3):
        capa.linea((f * ancho, 0), (f * ancho, alto), GRIS)
        capa.linea((0, f * alto), (ancho, f * alto), GRIS)
    for _, fx, fy in PUNTOS_FUERTES:
        capa.punto((fx * ancho, fy * alto), GRIS)
    capa.punto(centro, BLANCO, factor=1.5)

    for evidencia, mascara in zip(evidencias, mascaras, strict=True):
        color = COLORES_SUJETOS[evidencia.sujeto - 1]
        for caja in evidencia.cajas:
            x1, y1, x2, y2 = a_pixeles(caja.caja, ancho, alto)
            capa.rectangulo((x1, y1), (x2, y2), color)
            capa.etiqueta((x1, y1), f"s{evidencia.sujeto}", color)
        capa.contorno(mascara, color)
        if evidencia.ancla is not None:
            ancla = (evidencia.ancla[0] * ancho, evidencia.ancla[1] * alto)
            punto_fuerte = (evidencia.punto_fuerte[0] * ancho, evidencia.punto_fuerte[1] * alto)
            capa.linea(ancla, punto_fuerte, color)
            capa.linea(ancla, centro, BLANCO)
            capa.punto(ancla, color, factor=2)
    return capa.guardar("sujetos")


def lineas_verificacion(
    evidencias: list[EvidenciaSujeto], metricas: list[Metrica]
) -> list[tuple[str, tuple]]:
    """Texto de la verificación: cuántas máscaras de cada sujeto son fiables y cada métrica."""
    lineas = []
    for evidencia in evidencias:
        resumen = f"s{evidencia.sujeto} ({evidencia.descripcion}): "
        if evidencia.cajas:
            fiables = sum(caja.fiable for caja in evidencia.cajas)
            resumen += f"{fiables} de {len(evidencia.cajas)} mascaras fiables"
        else:
            resumen += "sin caja"
        lineas.append((resumen, COLORES_SUJETOS[evidencia.sujeto - 1]))

    for metrica in metricas:
        if metrica.valida:
            lineas.append((f"{metrica.cita} -> {metrica.etiqueta}", BLANCO))
        else:
            lineas.append((f"{metrica.id}: no medida", GRIS))
    return lineas


