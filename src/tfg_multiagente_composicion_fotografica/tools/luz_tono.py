"""Luz y tono: exposición (canal L* de CIELAB) y esquema cromático (k-means sobre el matiz).

Publica cinco métricas globales (ver memory-bank/metricas.md):
- `luminosidad_media`, `contraste`, `recorte_sombras` y `recorte_luces`: siempre aplican y
  siempre son válidas, porque toda imagen tiene luminosidad.
- `esquema_cromatico`: solo aplica si la foto tiene color suficiente (`RATIO_CROMATICO_MIN`).
  Si no lo tiene, la métrica no se publica: no es que no se pudiera medir, es que en un
  blanco y negro la regla no tiene sentido.

Las constantes del color se calibraron con este cálculo exacto (filtro, k-means, fusión y
cortes del esquema): si se cambia el cálculo, dejan de valer.
"""

import cv2
import numpy as np
from pydantic import BaseModel
from sklearn.cluster import KMeans

from tfg_multiagente_composicion_fotografica.metricas import InformeHerramienta, medida
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    BLANCO,
    GRIS,
    CapaVerificacion,
)

# --- Exposición ---
L_RECORTE_SOMBRAS = 5.0  # L* < 5: negro casi puro, sin detalle
L_RECORTE_LUCES = 95.0  # L* > 95: blanco casi puro, sin detalle

# --- Color ---
# Píxeles sin color: con poca saturación o muy oscuros el matiz no está definido (es ruido).
SAT_MIN = 0.15
VAL_MIN = 0.15
# Fracción mínima de píxeles con color para que la armonía de color aplique (κ 0,91 frente a
# la anotación humana). Por debajo: blanco y negro, escena nocturna o clave alta desaturada.
RATIO_CROMATICO_MIN = 0.17

K_GRUPOS = 5
SEMILLA_KMEANS = 0
N_INIT_KMEANS = 10
# Más píxeles no dan más precisión y hacen lento el k-means. Se submuestrea con paso fijo
# (no al azar) para que el resultado no dependa de ninguna semilla.
MAX_PIXELES_KMEANS = 50_000
# Dos grupos a menos de 15° son el mismo matiz partido en rodajas por k-means: se fusionan.
UMBRAL_FUSION_MATIZ = 15.0
# Un grupo con menos del 5 % del peso no es un matiz dominante, es un resto de pedir 5 grupos.
PESO_MIN_MATIZ = 0.05
# El matiz se redondea a 1 decimal: k-means no es exacto bit a bit entre ejecuciones (el orden
# de las sumas depende de los hilos), y así la misma foto da siempre los mismos matices.
DECIMALES_MATIZ = 1

# Cortes del esquema, en grados del círculo de color
SPREAD_MONOCROMATICO = 30.0  # por debajo: un solo matiz
SPREAD_ANALOGO = 60.0  # por debajo: matices vecinos
COMPLEMENTARIO_CENTRO = 180.0  # un par de matices opuestos...
COMPLEMENTARIO_TOLERANCIA = 30.0  # ...con esta holgura

# Nombres del detalle: 12 sectores de 30° centrados en 0°, 30°, 60°… (rojo en 0°). Solo
# nombran el matiz: un marrón o un tono de piel se nombran "naranja".
NOMBRES_COLOR = (
    "rojo", "naranja", "amarillo", "verde lima", "verde", "verde azulado",
    "cian", "azul celeste", "azul", "violeta", "magenta", "rosa",
)
GRADOS_SECTOR = 360 / len(NOMBRES_COLOR)


class EvidenciaLuzTono(BaseModel):
    """Datos con los que un tercero puede rehacer las cuentas de luz y tono."""

    ancho: int  # dimensiones de la foto original, en píxeles
    alto: int
    ratio_cromatico: float  # fracción de píxeles con color, de 0 a 1
    color_suficiente: bool  # ratio_cromatico >= RATIO_CROMATICO_MIN
    matices: list[float]  # matices dominantes en grados, de más a menos peso; [] sin color
    pesos: list[float]  # peso de cada matiz dominante (fracción del color de la foto)
    spread: float  # mayor distancia entre dos matices dominantes, en grados


# --- Exposición ---


def medir_exposicion(img_bgr: np.ndarray) -> dict[str, float]:
    """Media, desviación típica y recortes del canal L* de CIELAB, en [0, 100].

    Se convierte en coma flotante: así L* sale directamente en [0, 100], sin el escalón de
    0,4 que deja la conversión en 8 bits.
    """
    lab = cv2.cvtColor(img_bgr.astype(np.float32) / 255.0, cv2.COLOR_BGR2LAB)
    canal_l = lab[:, :, 0].astype(np.float64)
    return {
        "luminosidad_media": float(canal_l.mean()),
        "contraste": float(canal_l.std()),
        "recorte_sombras": float((canal_l < L_RECORTE_SOMBRAS).mean() * 100.0),
        "recorte_luces": float((canal_l > L_RECORTE_LUCES).mean() * 100.0),
    }


# --- Color ---


def dif_matiz(a, b):
    """Distancia entre matices en el círculo de color, en [0, 180]: 350° y 10° distan 20°."""
    d = np.abs(np.asarray(a) - np.asarray(b)) % 360.0
    return np.minimum(d, 360.0 - d)


def pixeles_cromaticos(img_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Matiz (grados) y peso (saturación × valor) de los píxeles con color, y su fracción."""
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    # OpenCV guarda el matiz en [0, 179] (la mitad de los grados) y S y V en [0, 255].
    matiz = hsv[:, :, 0].astype(np.float64) * 2.0
    sat = hsv[:, :, 1].astype(np.float64) / 255.0
    val = hsv[:, :, 2].astype(np.float64) / 255.0

    cromatico = (sat >= SAT_MIN) & (val >= VAL_MIN)
    ratio = float(cromatico.mean())
    # Un píxel pálido y oscuro aporta menos al color de la foto que uno saturado y luminoso.
    peso = sat[cromatico] * val[cromatico]
    return matiz[cromatico], peso, ratio


def fusionar_matices(centros, masas) -> tuple[np.ndarray, np.ndarray]:
    """Une el par de matices más cercano hasta que todos disten al menos UMBRAL_FUSION_MATIZ.

    El matiz unido es la media circular ponderada por la masa: la media aritmética de 350° y
    10° daría 180°, el color opuesto.
    """
    centros, masas = list(centros), list(masas)
    while len(centros) > 1:
        c = np.array(centros)
        d = dif_matiz(c[:, None], c[None, :])
        np.fill_diagonal(d, np.inf)  # un grupo no se fusiona consigo mismo
        i, j = np.unravel_index(np.argmin(d), d.shape)
        if d[i, j] >= UMBRAL_FUSION_MATIZ:
            break
        rad_i, rad_j = np.radians(centros[i]), np.radians(centros[j])
        x = masas[i] * np.cos(rad_i) + masas[j] * np.cos(rad_j)
        y = masas[i] * np.sin(rad_i) + masas[j] * np.sin(rad_j)
        masa_unida = masas[i] + masas[j]
        for k in sorted((i, j), reverse=True):  # de mayor a menor: no desplaza el otro índice
            centros.pop(k)
            masas.pop(k)
        centros.append(float(np.degrees(np.arctan2(y, x)) % 360.0))
        masas.append(masa_unida)
    return np.array(centros), np.array(masas)


def matices_dominantes(matiz: np.ndarray, peso: np.ndarray) -> tuple[list[float], list[float]]:
    """Matices dominantes (grados, redondeados) y su peso, de más a menos peso."""
    if len(matiz) > MAX_PIXELES_KMEANS:
        paso = len(matiz) // MAX_PIXELES_KMEANS + 1
        matiz, peso = matiz[::paso], peso[::paso]

    # k-means sobre el círculo unidad, no sobre el ángulo: en grados, 359° y 1° estarían a
    # 358 de distancia y el rojo se partiría en dos.
    rad = np.radians(matiz)
    puntos = np.column_stack([np.cos(rad), np.sin(rad)])
    km = KMeans(n_clusters=K_GRUPOS, random_state=SEMILLA_KMEANS, n_init=N_INIT_KMEANS)
    km.fit(puntos, sample_weight=peso)

    centros = np.degrees(np.arctan2(km.cluster_centers_[:, 1], km.cluster_centers_[:, 0]))
    centros = centros % 360.0
    masas = np.array([peso[km.labels_ == i].sum() for i in range(K_GRUPOS)])
    masas = masas / masas.sum()

    # Primero se fusiona y después se filtra por masa: al revés, un matiz secundario partido
    # en rodajas que por separado no llegan al mínimo desaparecería.
    centros, masas = fusionar_matices(centros, masas)
    orden = np.argsort(-masas)
    # El % 360 va después del redondeo: 359,96° redondea a 360,0, que es el mismo rojo que 0°.
    centros = np.round(centros[orden], DECIMALES_MATIZ) % 360.0
    masas = masas[orden]

    fuertes = masas >= PESO_MIN_MATIZ
    return [float(c) for c in centros[fuertes]], [float(m) for m in masas[fuertes]]


def calcular_spread(matices: list[float]) -> float:
    """Mayor distancia entre dos matices dominantes; 0 si solo hay uno."""
    if len(matices) < 2:
        return 0.0
    c = np.array(matices)
    return float(dif_matiz(c[:, None], c[None, :]).max())


def clasificar_esquema(matices: list[float], spread: float) -> str:
    """Esquema cromático según la dispersión de los matices dominantes.

    Se comprueba en este orden: con poca dispersión no puede haber un par opuesto, así que
    "complementario" solo se mira cuando ya no es monocromático ni análogo.
    """
    if spread < SPREAD_MONOCROMATICO:
        return "monocromático"
    if spread < SPREAD_ANALOGO:
        return "análogo"
    c = np.array(matices)
    pares = dif_matiz(c[:, None], c[None, :])
    if np.any(np.abs(pares - COMPLEMENTARIO_CENTRO) <= COMPLEMENTARIO_TOLERANCIA):
        return "complementario"
    return "otro"


def nombre_color(matiz: float) -> str:
    """Nombre del sector de 30° en el que cae el matiz. Un límite va al sector siguiente."""
    sector = int((matiz + GRADOS_SECTOR / 2) // GRADOS_SECTOR) % len(NOMBRES_COLOR)
    return NOMBRES_COLOR[sector]


def nombres_colores(matices: list[float]) -> str:
    """Nombres de los matices, de más a menos peso y sin repetir: 'rojo, verde y azul'."""
    nombres = list(dict.fromkeys(nombre_color(m) for m in matices))
    if len(nombres) == 1:
        return nombres[0]
    return ", ".join(nombres[:-1]) + " y " + nombres[-1]


# --- Herramienta ---


def analizar_luz_tono(ruta_imagen) -> InformeHerramienta:
    """Mide la exposición y el color de la foto y guarda su imagen de verificación."""
    original = cargar_imagen(ruta_imagen)
    alto, ancho = original.shape[:2]
    trabajo = reescalar(original)

    exposicion = medir_exposicion(trabajo)
    metricas = [medida(nombre, valor) for nombre, valor in exposicion.items()]

    matiz, peso, ratio = pixeles_cromaticos(trabajo)
    color_suficiente = ratio >= RATIO_CROMATICO_MIN
    matices, pesos = matices_dominantes(matiz, peso) if color_suficiente else ([], [])
    spread = calcular_spread(matices)
    if color_suficiente:
        esquema = clasificar_esquema(matices, spread)
        metricas.append(medida("esquema_cromatico", esquema, detalle=nombres_colores(matices)))

    evidencia = EvidenciaLuzTono(
        ancho=ancho,
        alto=alto,
        ratio_cromatico=ratio,
        color_suficiente=color_suficiente,
        matices=matices,
        pesos=pesos,
        spread=spread,
    )
    verificacion_path = dibujar_verificacion(ruta_imagen, trabajo, metricas, evidencia)
    return InformeHerramienta(
        metricas=metricas, evidencia=evidencia, verificacion_path=verificacion_path
    )


def dibujar_verificacion(ruta_imagen, trabajo, metricas, evidencia: EvidenciaLuzTono) -> str:
    """Franja con los matices dominantes (ancho según su peso) y las citas con su lectura."""
    capa = CapaVerificacion(ruta_imagen, "luz_tono", trabajo)

    alto_franja = max(8, capa.alto // 20)
    x = 0
    for matiz, masa in zip(evidencia.matices, evidencia.pesos, strict=True):
        ancho = round(masa * capa.ancho)
        # Se pinta el matiz puro para que se distinga aunque en la foto esté apagado.
        puro = np.uint8([[[round(matiz / 2) % 180, 255, 255]]])
        bgr = cv2.cvtColor(puro, cv2.COLOR_HSV2BGR)[0, 0]
        capa.rectangulo((x, 0), (x + ancho, alto_franja), tuple(int(v) for v in bgr), True)
        x += ancho

    # En la categórica la etiqueta es el propio valor: basta con la cita.
    lineas = [
        (m.cita if isinstance(m.valor, str) else f"{m.cita} -> {m.etiqueta}", BLANCO)
        for m in metricas
    ]
    if evidencia.color_suficiente:
        lineas.append((f"colores: {nombres_colores(evidencia.matices)}", BLANCO))
        lineas.append((f"spread = {evidencia.spread:.1f} grados", BLANCO))
    else:
        lineas.append(("esquema_cromatico: no aplica (poco color)", GRIS))
    lineas.append((
        f"pixeles con color = {evidencia.ratio_cromatico:.3f} (minimo {RATIO_CROMATICO_MIN})",
        BLANCO if evidencia.color_suficiente else GRIS,
    ))
    capa.texto(lineas, y_inicial=alto_franja)
    return capa.guardar("luz_tono")
