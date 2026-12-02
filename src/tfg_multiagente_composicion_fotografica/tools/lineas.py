"""Líneas y dirección: convergencia de las líneas hacia un punto de fuga (Canny + Hough).

Publica una métrica global (ver memory-bank/metricas.md):
- `fuerza_convergencia` = score / score_nulo: cuántas veces más apuntan las líneas inclinadas
  a un mismo punto de lo que cabría esperar por azar con ese número de líneas.

Si la regla aplica (hay perspectiva) lo decide el triaje, no esta herramienta. Aquí solo se
decide si la medida es válida: al menos 2 líneas en la banda de fuga y un score mayor que el
del modelo nulo (`parametros/modelo_nulo_fuga.json`).

Proceso:
    gris → desenfoque → Canny → Hough probabilístico → segmentos
    → solo los de la banda de fuga (15°–75°)
    → hipótesis: el cruce de cada par de líneas
    → votación: qué líneas apuntan a cada hipótesis → gana la más votada
    → score = votos de la ganadora / líneas de la banda

El modelo nulo se simuló con este estimador exacto: si cambia cualquier constante del núcleo
de consenso (o la forma de votar), la tabla deja de valer.
"""

import json
from functools import cache
from pathlib import Path

import cv2
import numpy as np
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.metricas import (
    InformeHerramienta,
    Metrica,
    medida,
    no_medida,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.verificacion import (
    BLANCO,
    CIAN,
    GRIS,
    MAGENTA,
    ROJO,
    CapaVerificacion,
)

MODELO_NULO_PATH = Path(__file__).resolve().parents[1] / "parametros" / "modelo_nulo_fuga.json"

# --- Detección de segmentos ---
# El desenfoque no está para quitar ruido del sensor, sino para BORRAR LA TEXTURA antes de que
# Canny la trace: con sigma 1,0 una masa de vegetación daba 1988 segmentos (más que cualquier
# fachada), porque Canny dibujaba el contorno de cada hoja; con 2,0 baja a 148 y la arquitectura
# conserva 189. Con 3,0 se pierde también la estructura.
SIGMA_DESENFOQUE = 2.0
CANNY_UMBRAL_BAJO = 40  # histéresis: un borde débil solo se queda si toca uno fuerte
CANNY_UMBRAL_ALTO = 70
HOUGH_VOTOS_MIN = 55  # píxeles de borde mínimos para aceptar una recta
# 50 px sobre 1024 es el 4,9 % del encuadre. Con 80 muchas fotos se quedaban sin las dos rectas
# mínimas. La detección es permisiva a propósito: el ruido lo rechaza el modelo nulo.
HOUGH_LONGITUD_MIN = 50
HOUGH_HUECO_MAX = 10  # hueco máximo, en píxeles, para unir dos trozos del mismo segmento

# --- Banda de fuga ---
# Solo alimentan el punto de fuga las líneas con 15° < |ángulo| < 75°. Las casi horizontales y
# las casi verticales se descartan: son paralelas al plano de la imagen y sus cruces son
# inestables. La banda forma parte del modelo nulo (`banda_angular_grados`): tocarla lo invalida.
ANGULO_MIN_FUGA_GRADOS = 15.0
ANGULO_MAX_FUGA_GRADOS = 75.0

# --- Núcleo de consenso (todas forman parte del modelo nulo) ---
# Una línea vota por un punto si apunta a él con un error de como mucho 2°. Se mide en grados y
# no en píxeles: un error de t píxeles es un error angular que depende de lo lejos que esté el
# punto, así que el mismo número significaría cosas distintas.
UMBRAL_INLIER_GRADOS = 2.0
# Dos líneas casi paralelas se cortan en un punto numéricamente basura: el par no da hipótesis.
UMBRAL_PAR_MIN_GRADOS = 3.0
# Un punto de fuga fuera del encuadre es legítimo, pero muy lejos es indistinguible de líneas
# paralelas: se descartan los cruces a más de 2 diagonales del centro.
MAX_DIAGONALES_FUGA = 2.0
# Techo de memoria (la votación es una matriz hipótesis × líneas): las hipótesis salen de los
# pares de las 250 líneas más largas. En las fotos reales casi nunca se llega.
MAX_LINEAS_HIPOTESIS = 250
# Si el punto cae encima del propio segmento, la dirección hacia él no está definida (cualquier
# ruido la gira 180°): esa línea no vota. Fracción de la diagonal. No está en los parámetros
# del JSON, pero también forma parte del estimador con el que se simuló el modelo nulo.
DISTANCIA_MIN_VOTO = 0.01
# Mínimo aritmético: hacen falta 2 rectas para tener un cruce.
MIN_LINEAS_FUGA = 2

# --- Validez ---
# El modelo nulo guarda score_nulo con 4 decimales. El score se redondea igual antes de
# compararlo: si no, un score idéntico al azar (4/7 = 0,571429 frente a 0,5714) lo "superaría"
# solo por el redondeo de la tabla.
DECIMALES_NULO = 4


class EvidenciaLineas(BaseModel):
    """Datos con los que un tercero puede rehacer la cuenta de la convergencia."""

    ancho: int  # dimensiones de la foto original, en píxeles
    alto: int
    n_lineas: int  # segmentos que detecta Hough, de cualquier ángulo
    n_lineas_fuga: int  # los que caen en la banda de fuga
    n_inliers: int  # los que votan por el punto ganador
    score: float  # n_inliers / n_lineas_fuga; 0 si no hay punto
    score_nulo: float  # score esperable por azar con n_lineas_fuga líneas
    # Punto de fuga como fracción del ancho y del alto (puede caer fuera de [0, 1], porque el
    # punto puede estar fuera del encuadre). None si no hubo ninguna hipótesis.
    punto_fuga: tuple[float, float] | None


# --- Detección y banda de fuga ---


def detectar_segmentos(img_bgr: np.ndarray) -> np.ndarray:
    """Segmentos rectos de la imagen: gris → desenfoque → Canny → Hough probabilístico.

    Recibe la imagen BGR ya reescalada al lado de trabajo.
    Devuelve un array de forma (N, 4) con una fila [x1, y1, x2, y2] por segmento, en píxeles
    de la imagen recibida. Si no hay ninguno, un array vacío de forma (0, 4), no None.

    Se usa HoughLinesP y no HoughLines porque HoughLines da rectas infinitas (rho, theta), sin
    extremos ni longitud, y la longitud hace falta para elegir las hipótesis.
    """
    # Pasar a gris
    img_gris = cv2.cvtColor(src=img_bgr, code=cv2.COLOR_BGR2GRAY)
    # Desenfoque gaussiano: borra la textura (hojas, césped) para que Canny no la trace.
    # ksize=(0, 0): OpenCV calcula el tamaño del núcleo a partir de sigma
    img_desenfocada = cv2.GaussianBlur(src=img_gris, ksize=(0, 0), sigmaX=SIGMA_DESENFOQUE)
    # Canny: bordes donde la intensidad cambia bruscamente. L2gradient calcula la magnitud del
    # gradiente con la norma euclídea, más precisa
    img_canny = cv2.Canny(
        image=img_desenfocada,
        threshold1=CANNY_UMBRAL_BAJO,
        threshold2=CANNY_UMBRAL_ALTO,
        apertureSize=3,
        L2gradient=True,
    )
    # Hough probabilístico: segmentos rectos con sus extremos (theta en radianes: 1°)
    segmentos = cv2.HoughLinesP(
        image=img_canny,
        rho=1,
        theta=np.pi / 180,
        threshold=HOUGH_VOTOS_MIN,
        minLineLength=HOUGH_LONGITUD_MIN,
        maxLineGap=HOUGH_HUECO_MAX,
    )

    # Sin segmentos, HoughLinesP devuelve None; con ellos, un array (N, 1, 4)
    if segmentos is None:
        return np.empty((0, 4), dtype=np.int32)
    return segmentos.reshape(-1, 4)


def angulos_grados(segmentos: np.ndarray) -> np.ndarray:
    """Orientación de cada segmento respecto a la horizontal, en grados, dentro de [-90, 90).

    Recibe un array (N, 4) de [x1, y1, x2, y2] y devuelve un array (N,).

    Convenciones:
      - El eje y de la imagen crece hacia ABAJO: un ángulo positivo significa que el extremo
        derecho está más abajo que el izquierdo. 0 = horizontal; -90 = vertical.
      - Un segmento no tiene sentido de recorrido: A→B y B→A son la misma línea y deben dar el
        mismo ángulo. Por eso el resultado se pliega a un intervalo de 180°.
    """
    s = segmentos.astype(float)  # los segmentos de Hough son enteros
    dx = s[:, 2] - s[:, 0]  # x2 - x1
    dy = s[:, 3] - s[:, 1]  # y2 - y1
    angulos = np.degrees(np.arctan2(dy, dx))  # en (-180, 180]
    # Plegar a [-90, 90): A→B y B→A son la misma línea
    return (angulos + 90) % 180 - 90


def filtrar_fuga(segmentos: np.ndarray) -> np.ndarray:
    """Los segmentos de la banda de fuga: 15° < |ángulo| < 75°.

    Los límites son ANGULO_MIN_FUGA_GRADOS y ANGULO_MAX_FUGA_GRADOS, y son estrictos: una línea
    de exactamente 15° o 75° se descarta. Recibe (N, 4) y devuelve (M, 4) con M ≤ N, en el mismo
    orden. Si no queda ninguna, (0, 4).
    """
    inclinacion = np.abs(angulos_grados(segmentos))
    en_banda = (inclinacion > ANGULO_MIN_FUGA_GRADOS) & (inclinacion < ANGULO_MAX_FUGA_GRADOS)
    return segmentos[en_banda]


# --- Geometría de las líneas ---


def dif_angular(a, b):
    """Diferencia entre dos ORIENTACIONES de recta, en [0, 90] grados.

    Acepta números o arrays (con broadcasting de NumPy) y devuelve lo mismo.
    Una recta no tiene sentido de recorrido: 179° y 1° no difieren en 178°, sino en 2°. Y 0° y
    180° son la misma recta: difieren en 0°. Si se olvida este plegado, líneas perfectamente
    alineadas con el punto de fuga saldrían como el peor voto posible.
    """
    d = np.abs(a - b) % 180  # en [0, 180)
    # Las dos rectas forman d y 180 − d: se toma el menor
    return np.minimum(d, 180 - d)


def preparar_segmentos(segmentos: np.ndarray):
    """Lo que necesita la votación de cada segmento. Devuelve (rectas, medios, angulos, longitudes).

    Recibe (N, 4) y devuelve, todo en float:
      - `rectas` (N, 3): la recta infinita que contiene al segmento en coordenadas homogéneas
        (a, b, c), es decir, a·x + b·y + c = 0.
      - `medios` (N, 2): el punto medio de cada segmento.
      - `angulos` (N,): su orientación, con `angulos_grados`.
      - `longitudes` (N,): su longitud en píxeles.

    Coordenadas homogéneas: el punto (x, y) se escribe (x, y, 1). En esa forma,
      - la recta que pasa por dos puntos es el PRODUCTO VECTORIAL de los dos puntos;
      - el cruce de dos rectas es el producto vectorial de las dos rectas, (X, Y, W), y el punto
        es (X / W, Y / W). Si W ≈ 0, las rectas son paralelas (se cortan "en el infinito").
    Así no hacen falta casos especiales para las rectas verticales (pendiente infinita).
    """
    s = segmentos.astype(float)
    x1, y1, x2, y2 = s[:, 0], s[:, 1], s[:, 2], s[:, 3]

    # Recta que pasa por los dos extremos: producto vectorial de los extremos en homogéneas
    unos = np.ones(len(s))
    extremos_a = np.column_stack([x1, y1, unos])
    extremos_b = np.column_stack([x2, y2, unos])
    rectas = np.cross(extremos_a, extremos_b)

    medios = np.column_stack([(x1 + x2) / 2, (y1 + y2) / 2])
    angulos = angulos_grados(s)
    longitudes = np.hypot(x2 - x1, y2 - y1)
    return rectas, medios, angulos, longitudes


# --- Consenso: hipótesis, votación y ganadora ---


def hipotesis_fuga(rectas, angulos, longitudes, ancho: int, alto: int) -> np.ndarray:
    """Candidatos a punto de fuga: el cruce de cada par de líneas. Devuelve un array (K, 2).

    Recibe lo que devuelve `preparar_segmentos` (sin los medios) y las dimensiones de la imagen
    de trabajo. Pasos, en este orden:
      1. Quedarse con las MAX_LINEAS_HIPOTESIS líneas más largas, de más larga a más corta.
      2. Formar todos los pares de esas líneas, cada par una sola vez.
      3. Descartar los pares casi paralelos (diferencia < UMBRAL_PAR_MIN_GRADOS).
      4. Cortar cada par (producto vectorial de sus rectas) y descartar los que tienen
         |W| ≤ 1e-9 (paralelas exactas: evita dividir por cero).
      5. Pasar a (x, y) dividiendo por W.
      6. Descartar los cruces a más de MAX_DIAGONALES_FUGA diagonales del centro de la imagen
         (un cruce justo a esa distancia se queda).
    Si no queda ningún cruce, devuelve un array vacío de forma (0, 2).

    El orden de las hipótesis importa: el desempate de la votación depende de él. Por eso la
    ordenación es estable (las líneas de igual longitud conservan su orden original) y cada
    paso solo quita filas, sin reordenarlas. Con 250 líneas hay hasta 31 125 pares.
    """
    diagonal = float(np.hypot(ancho, alto))

    # 1. Las líneas más largas
    orden = np.argsort(-longitudes, kind="stable")[:MAX_LINEAS_HIPOTESIS]

    # 2. Cada par una sola vez: posiciones (i, j) con i < j, traducidas a índices de línea
    pos_a, pos_b = np.triu_indices(len(orden), k=1)
    linea_a, linea_b = orden[pos_a], orden[pos_b]

    # 3. Fuera los pares casi paralelos: su cruce es numéricamente inestable
    no_paralelas = dif_angular(angulos[linea_a], angulos[linea_b]) >= UMBRAL_PAR_MIN_GRADOS
    linea_a, linea_b = linea_a[no_paralelas], linea_b[no_paralelas]

    # 4 y 5. Cruce de cada par en homogéneas (X, Y, W) y paso a (X / W, Y / W)
    cruces = np.cross(rectas[linea_a], rectas[linea_b])
    w = cruces[:, 2]
    finito = np.abs(w) > 1e-9
    puntos = cruces[finito, :2] / w[finito, None]

    # 6. Fuera los cruces demasiado lejos del centro: no se distinguen de líneas paralelas
    distancia_centro = np.hypot(puntos[:, 0] - ancho / 2, puntos[:, 1] - alto / 2)
    return puntos[distancia_centro <= MAX_DIAGONALES_FUGA * diagonal]


def votar(puntos, medios, angulos, diagonal: float):
    """Qué líneas apuntan a cada hipótesis. Devuelve (inliers, error), dos matrices (K, N).

    Recibe las K hipótesis (K, 2), los medios (N, 2) y los ángulos (N,) de TODAS las líneas de
    la banda (no solo de las que formaron hipótesis) y la diagonal de la imagen de trabajo.

    Para la hipótesis k y la línea n:
      - `error[k, n]`: diferencia angular (`dif_angular`) entre la orientación de la línea n y
        la dirección que va de su punto medio a la hipótesis k.
      - `inliers[k, n]`: True si la línea vota por la hipótesis, es decir, si
        error ≤ UMBRAL_INLIER_GRADOS Y la hipótesis está a más de DISTANCIA_MIN_VOTO × diagonal
        de su punto medio.

    La dirección hacia el punto no se pliega: `dif_angular` ya trata 0° y 180° como la misma
    recta, así que una línea también vota por un punto que tiene detrás.
    """
    # Broadcasting: (K, 1) − (1, N) da una matriz (K, N), sin bucles
    dx = puntos[:, None, 0] - medios[None, :, 0]
    dy = puntos[:, None, 1] - medios[None, :, 1]
    direccion = np.degrees(np.arctan2(dy, dx))
    error = dif_angular(direccion, angulos[None, :])

    # Si el punto cae encima del segmento, la dirección hacia él no está definida
    lejos = np.hypot(dx, dy) > DISTANCIA_MIN_VOTO * diagonal
    inliers = (error <= UMBRAL_INLIER_GRADOS) & lejos
    return inliers, error


def elegir_ganadora(inliers, error) -> int:
    """Índice de la hipótesis ganadora: la más votada, con desempate determinista.

    Recibe las dos matrices (K, N) de `votar`. Reglas, en orden:
      1. Gana la que tiene más votos (más True en su fila).
      2. Si empatan, la de menor error total, sumando el error SOLO de sus inliers.
      3. Si siguen empatadas, la de menor índice.
    Sin desempate determinista, la misma foto podría dar puntos de fuga distintos (R4).
    """
    votos = inliers.sum(axis=1)
    empatadas = np.flatnonzero(votos == votos.max())
    # Error total de cada empatada, contando solo las líneas que la votan
    error_inliers = np.where(inliers[empatadas], error[empatadas], 0.0).sum(axis=1)
    # argmin devuelve el primer mínimo: la regla 3 sale sola
    return int(empatadas[np.argmin(error_inliers)])


def estimar_punto_fuga(segmentos: np.ndarray, ancho: int, alto: int) -> dict:
    """Punto de fuga más votado entre todos los pares de líneas de la banda.

    No hay nada aleatorio: se prueban todos los pares, así que la misma foto da siempre el
    mismo score. Nunca lanza: sin material, devuelve score 0 y punto None; si eso cuenta como
    medida lo decide `medir_convergencia`.
    """
    n = len(segmentos)
    vacio = {
        "n_lineas": n,
        "n_inliers": 0,
        "score": 0.0,
        "punto_fuga": None,
        "inliers": np.zeros(n, dtype=bool),
    }
    if n < MIN_LINEAS_FUGA:
        return vacio

    rectas, medios, angulos, longitudes = preparar_segmentos(segmentos)
    puntos = hipotesis_fuga(rectas, angulos, longitudes, ancho, alto)
    if len(puntos) == 0:
        return vacio

    inliers, error = votar(puntos, medios, angulos, float(np.hypot(ancho, alto)))
    ganadora = elegir_ganadora(inliers, error)
    n_inliers = int(inliers[ganadora].sum())
    return {
        "n_lineas": n,
        "n_inliers": n_inliers,
        "score": n_inliers / n,
        "punto_fuga": (float(puntos[ganadora, 0]), float(puntos[ganadora, 1])),
        "inliers": inliers[ganadora],
    }


# --- Modelo nulo y validez ---


def cargar_modelo_nulo(ruta: Path = MODELO_NULO_PATH) -> dict:
    """Carga la tabla score_nulo(n) y comprueba que describe a este estimador.

    Fallo ruidoso en los dos casos: sin la tabla no se puede decidir la validez, y no se
    sustituye por ningún umbral fijo; y si la tabla se generó con otras constantes, compararía
    contra el azar de otro algoritmo sin dar ningún síntoma.
    """
    if not ruta.is_file():
        raise FileNotFoundError(
            f"No existe la tabla del modelo nulo ({ruta}). Sin ella no se puede decidir si la "
            "convergencia supera al azar, y no se sustituye por ningún umbral fijo."
        )
    tabla = json.loads(ruta.read_text(encoding="utf-8"))

    # Las dos listas se leen en paralelo: si no midieran lo mismo, la tabla devolvería el nulo
    # de otro n sin dar ningún síntoma.
    if len(tabla["rejilla_n"]) != len(tabla["score_nulo"]):
        raise ValueError(
            f"{ruta.name}: 'rejilla_n' y 'score_nulo' tienen distinta longitud "
            f"({len(tabla['rejilla_n'])} y {len(tabla['score_nulo'])})."
        )
    # La comparación de `medir_convergencia` redondea el score a DECIMALES_NULO: solo es justa
    # si la tabla tiene esos mismos decimales.
    if any(valor != round(valor, DECIMALES_NULO) for valor in tabla["score_nulo"]):
        raise ValueError(
            f"{ruta.name}: 'score_nulo' tiene más de {DECIMALES_NULO} decimales; la comparación "
            "con el score redondea a DECIMALES_NULO."
        )

    esperado = {
        "umbral_inlier_grados": UMBRAL_INLIER_GRADOS,
        "umbral_par_min_grados": UMBRAL_PAR_MIN_GRADOS,
        "max_diagonales_fuga": MAX_DIAGONALES_FUGA,
        "max_lineas_hipotesis": MAX_LINEAS_HIPOTESIS,
        "banda_angular_grados": [ANGULO_MIN_FUGA_GRADOS, ANGULO_MAX_FUGA_GRADOS],
    }
    for clave, valor in esperado.items():
        if tabla["parametros"][clave] != valor:
            raise ValueError(
                f"{ruta.name} se generó con {clave} = {tabla['parametros'][clave]}, pero el "
                f"estimador usa {valor}: la tabla ya no describe su azar y hay que regenerarla."
            )
    return tabla


@cache
def tabla_nulo() -> dict:
    """La tabla del modelo nulo, cargada una sola vez por ejecución."""
    return cargar_modelo_nulo()


def score_nulo(tabla: dict, n: int) -> float:
    """Score esperable por azar con n líneas: interpolación lineal en la rejilla.

    Fuera del rango se mantiene el valor del extremo (es lo que hace `np.interp`).
    """
    return float(np.interp(n, tabla["rejilla_n"], tabla["score_nulo"]))


def medir_convergencia(n_lineas: int, score: float, nulo: float) -> Metrica:
    """`fuerza_convergencia` si la medida es válida; si no, sin cifra y con el motivo.

    Válida si hay al menos MIN_LINEAS_FUGA líneas en la banda y el score SUPERA al nulo. La
    comparación es estricta: con 2 o 3 líneas el score y el nulo valen 1, y eso es aritmética,
    no convergencia. El score se compara con los mismos decimales que la tabla (DECIMALES_NULO).
    """
    if n_lineas < MIN_LINEAS_FUGA:
        return no_medida(
            "fuerza_convergencia", "Hay muy pocas líneas inclinadas para medir la convergencia."
        )
    if round(score, DECIMALES_NULO) <= nulo:
        return no_medida(
            "fuerza_convergencia",
            "Las líneas inclinadas de la foto no apuntan a un mismo punto más de lo que cabría "
            "esperar por azar.",
        )
    return medida("fuerza_convergencia", score / nulo)


# --- Herramienta ---


def analizar_lineas(ruta_imagen) -> InformeHerramienta:
    """Mide la convergencia de las líneas de la foto y guarda su imagen de verificación."""
    original = cargar_imagen(ruta_imagen)
    alto, ancho = original.shape[:2]
    trabajo = reescalar(original)
    alto_t, ancho_t = trabajo.shape[:2]

    segmentos = detectar_segmentos(trabajo)
    fuga = filtrar_fuga(segmentos)
    resultado = estimar_punto_fuga(fuga, ancho_t, alto_t)
    nulo = score_nulo(tabla_nulo(), len(fuga))
    metrica = medir_convergencia(len(fuga), resultado["score"], nulo)

    # El punto se publica como fracción del ancho y del alto: así vale igual para la foto
    # original que para la de trabajo.
    punto = resultado["punto_fuga"]
    punto_relativo = None if punto is None else (punto[0] / ancho_t, punto[1] / alto_t)
    evidencia = EvidenciaLineas(
        ancho=ancho,
        alto=alto,
        n_lineas=len(segmentos),
        n_lineas_fuga=len(fuga),
        n_inliers=resultado["n_inliers"],
        score=resultado["score"],
        score_nulo=nulo,
        punto_fuga=punto_relativo,
    )
    verificacion_path = dibujar_verificacion(
        ruta_imagen, trabajo, segmentos, fuga, resultado, metrica, evidencia
    )
    return InformeHerramienta(
        metricas=[metrica], evidencia=evidencia, verificacion_path=verificacion_path
    )


def dibujar_verificacion(
    ruta_imagen, trabajo, segmentos, fuga, resultado, metrica: Metrica, evidencia: EvidenciaLineas
) -> str:
    """Segmentos, inliers prolongados hasta el punto de fuga y la cuenta de la convergencia.

    Se dibuja sobre la imagen de trabajo, que es donde están las coordenadas de Hough.
    - Gris: segmentos fuera de la banda de fuga o que no votan por el punto.
    - Cian: los que votan, prolongados hasta el punto; así se ve si el consenso es real o son
      líneas sueltas que se cruzan por casualidad.
    - Punto magenta si la medida es válida, rojo si no. Si cae fuera del encuadre no se ve, pero
      sus coordenadas van en el texto.
    """
    capa = CapaVerificacion(ruta_imagen, "lineas", trabajo)
    punto = resultado["punto_fuga"]

    for x1, y1, x2, y2 in segmentos:
        capa.linea((x1, y1), (x2, y2), GRIS)
    for (x1, y1, x2, y2), vota in zip(fuga, resultado["inliers"], strict=True):
        if vota:
            capa.linea((x1, y1), (x2, y2), CIAN)
            capa.linea(((x1 + x2) / 2, (y1 + y2) / 2), punto, CIAN)
    if punto is not None:
        capa.punto(punto, MAGENTA if metrica.valida else ROJO, factor=1.5)

    if metrica.valida:
        lineas = [(f"{metrica.cita} -> {metrica.etiqueta}", BLANCO)]
    else:
        lineas = [("fuerza_convergencia: no medida", GRIS)]
    lineas += [
        (f"lineas = {evidencia.n_lineas}   en la banda = {evidencia.n_lineas_fuga}"
         f"   votan = {evidencia.n_inliers}", BLANCO),
        (f"score = {evidencia.score:.3f}   azar = {evidencia.score_nulo:.3f}", BLANCO),
    ]
    if evidencia.punto_fuga is not None:
        x, y = evidencia.punto_fuga
        lineas.append((f"punto de fuga = ({x:.2f}, {y:.2f}) del encuadre", BLANCO))
    capa.texto(lineas)
    return capa.guardar("lineas")
