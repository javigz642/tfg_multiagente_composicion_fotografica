"""Imágenes de verificación: una copia de la foto con las marcas de cada herramienta.

Cada herramienta guarda la suya en `outputs/verificacion/<herramienta>/`, para que un tercero
compruebe a ojo lo que se ha medido. Las primitivas de dibujo se añaden según las necesitan
las herramientas.
"""

import unicodedata
from pathlib import Path

import cv2
import numpy as np

RAIZ_PROYECTO = Path(__file__).resolve().parents[3]
VERIFICACION_PATH = RAIZ_PROYECTO / "outputs" / "verificacion"

# Colores en BGR
BLANCO = (255, 255, 255)
NEGRO = (0, 0, 0)
GRIS = (150, 150, 150)
CIAN = (255, 255, 0)
MAGENTA = (255, 0, 255)
ROJO = (0, 0, 255)
AMARILLO = (0, 255, 255)
VERDE = (0, 255, 0)
NARANJA = (0, 165, 255)

FUENTE = cv2.FONT_HERSHEY_SIMPLEX
OPACIDAD_FONDO_TEXTO = 0.35  # brillo que conserva la foto debajo del texto


def solo_ascii(texto: str) -> str:
    """Quita las tildes: la fuente de OpenCV solo dibuja ASCII y escribiría '?' en su lugar."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    return descompuesto.encode("ascii", "ignore").decode("ascii")


class CapaVerificacion:
    """Copia de la imagen sobre la que se dibuja. Nunca modifica la imagen que recibe."""

    def __init__(self, ruta_imagen, herramienta: str, img: np.ndarray):
        self.ruta_imagen = Path(ruta_imagen)
        self.carpeta = VERIFICACION_PATH / herramienta
        self.img = img.copy()
        self.alto, self.ancho = self.img.shape[:2]
        menor = min(self.ancho, self.alto)
        self.grosor = max(1, int(menor * 0.003))
        self.escala = max(0.4, menor * 0.0009)
        self.radio = max(3, int(menor * 0.008))

    def linea(self, p1, p2, color) -> None:
        cv2.line(self.img, _px(p1), _px(p2), color, self.grosor, cv2.LINE_AA)

    def punto(self, p, color, factor: float = 1.0) -> None:
        """Círculo relleno; `factor` agranda el radio base para destacar un punto."""
        cv2.circle(self.img, _px(p), max(1, int(self.radio * factor)), color, cv2.FILLED)

    def rectangulo(self, p1, p2, color, relleno: bool = False) -> None:
        grosor = cv2.FILLED if relleno else self.grosor
        cv2.rectangle(self.img, _px(p1), _px(p2), color, grosor)

    def contorno(self, mascara: np.ndarray, color) -> None:
        """Borde exterior de una máscara booleana (la silueta de un sujeto)."""
        contornos, _ = cv2.findContours(
            mascara.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        cv2.drawContours(self.img, contornos, -1, color, self.grosor)

    def etiqueta(self, p, texto: str, color) -> None:
        """Texto corto en negro sobre un recuadro relleno de `color`, con su esquina superior
        izquierda en p.

        Sirve para numerar cajas: el fondo del color de la caja dice a cuál pertenece el número.
        Si no cabe en la imagen (una caja pegada al borde derecho o al inferior), se desplaza
        hacia dentro para que se lea entero.
        """
        texto = solo_ascii(texto)
        (ancho_texto, alto_texto), base = cv2.getTextSize(texto, FUENTE, self.escala, self.grosor)
        margen = self.grosor + 2
        ancho_recuadro = ancho_texto + 2 * margen
        alto_recuadro = alto_texto + base + 2 * margen

        x = min(max(0, int(p[0])), self.ancho - ancho_recuadro)
        y = min(max(0, int(p[1])), self.alto - alto_recuadro)
        cv2.rectangle(
            self.img, (x, y), (x + ancho_recuadro - 1, y + alto_recuadro - 1), color, cv2.FILLED
        )
        origen = (x + margen, y + margen + alto_texto)
        cv2.putText(
            self.img, texto, origen, FUENTE, self.escala, NEGRO, self.grosor, cv2.LINE_AA
        )

    def texto(self, lineas: list[tuple[str, tuple]], y_inicial: int = 0) -> None:
        """Bloque de líneas (texto, color) arriba a la izquierda, sobre un panel oscuro."""
        margen = 10
        alto_linea = int(32 * self.escala)
        lineas = [(solo_ascii(contenido), color) for contenido, color in lineas]

        # Se oscurece el fondo del bloque para que el texto se lea también sobre zonas claras.
        ancho_texto = max(
            cv2.getTextSize(contenido, FUENTE, self.escala, self.grosor)[0][0]
            for contenido, _ in lineas
        )
        x_fin = min(self.ancho, ancho_texto + 2 * margen)
        y_fin = min(self.alto, y_inicial + alto_linea * len(lineas) + 2 * margen)
        fondo = self.img[y_inicial:y_fin, :x_fin]
        fondo[:] = (fondo * OPACIDAD_FONDO_TEXTO).astype(np.uint8)

        for i, (contenido, color) in enumerate(lineas):
            origen = (margen, y_inicial + margen + alto_linea * (i + 1) - alto_linea // 4)
            cv2.putText(
                self.img, contenido, origen, FUENTE, self.escala, color, self.grosor, cv2.LINE_AA
            )

    def guardar(self, sufijo: str) -> str:
        """Guarda la imagen como `<foto>_<sufijo>.png` y devuelve su ruta."""
        self.carpeta.mkdir(parents=True, exist_ok=True)
        destino = self.carpeta / f"{self.ruta_imagen.stem}_{sufijo}.png"
        cv2.imwrite(str(destino), self.img)
        return str(destino)


def _px(p) -> tuple[int, int]:
    """OpenCV exige coordenadas enteras."""
    return (int(p[0]), int(p[1]))
