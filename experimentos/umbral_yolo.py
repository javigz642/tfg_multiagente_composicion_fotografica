"""Experimento: confianza mínima de las cajas de YOLO, antes de anotar la calibración.

Un umbral más bajo deja menos sujetos sin caja (el límite declarado), pero dibuja más cajas en
la imagen del triaje, y con demasiadas el agente visual se confunde de número.

Criterio, fijado antes de ver ningún resultado (2026-12-03): se elige el umbral más bajo de
UMBRALES con el que el percentil 90 del número de cajas por foto sea ≤ MAX_CAJAS_P90 en las
fotos de calibración. Si ninguno lo cumple, no se elige ninguno: se revisa antes de seguir.

Usa el mismo código que la herramienta (`predecir`, sobre la imagen de trabajo). Las fotos de
test no se tocan: el conjunto de test está cerrado hasta la fase 3.

Uso: uv run python experimentos/umbral_yolo.py
"""

from pathlib import Path

import numpy as np

from tfg_multiagente_composicion_fotografica.tools.deteccion import predecir
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar

DIR_CALIBRACION = Path(__file__).resolve().parents[1] / "data" / "calibracion"

UMBRALES = (0.10, 0.15, 0.20, 0.25)
MAX_CAJAS_P90 = 10


def contar_cajas(fotos: list[Path]) -> dict[float, list[int]]:
    """Número de cajas de cada foto con cada umbral: {umbral: [cajas de cada foto]}."""
    conteos = {umbral: [] for umbral in UMBRALES}
    for ruta in fotos:
        trabajo = reescalar(cargar_imagen(ruta))
        for umbral in UMBRALES:
            conteos[umbral].append(len(predecir(trabajo, umbral)))
    return conteos


def elegir_umbral(conteos: dict[float, list[int]]) -> float | None:
    """El umbral más bajo que cumple el criterio, o None si no lo cumple ninguno."""
    for umbral in sorted(conteos):
        if np.percentile(conteos[umbral], 90) <= MAX_CAJAS_P90:
            return umbral
    return None


def main() -> None:
    fotos = sorted(DIR_CALIBRACION.glob("f*.jpg"))
    if not fotos:
        raise SystemExit(f"No hay fotos en {DIR_CALIBRACION}")
    conteos = contar_cajas(fotos)

    print(f"{len(fotos)} fotos de calibración. Criterio: P90 de cajas por foto <= {MAX_CAJAS_P90}")
    print("umbral  mediana  P90   máximo  sin cajas  cumple")
    for umbral in UMBRALES:
        cajas = conteos[umbral]
        p90 = np.percentile(cajas, 90)
        sin_cajas = sum(1 for n in cajas if n == 0)
        cumple = "sí" if p90 <= MAX_CAJAS_P90 else "no"
        print(
            f"{umbral:.2f}    {np.median(cajas):5.1f}  {p90:5.1f}  {max(cajas):5d}  "
            f"{sin_cajas:7d}    {cumple}"
        )

    elegido = elegir_umbral(conteos)
    if elegido is None:
        print("Ningún umbral cumple el criterio: revisar antes de seguir.")
        return
    print(f"\nUmbral elegido: {elegido:.2f}")
    muchas = [
        (ruta.name, n) for ruta, n in zip(fotos, conteos[elegido], strict=True) if n > MAX_CAJAS_P90
    ]
    print(f"Fotos con más de {MAX_CAJAS_P90} cajas: {muchas or 'ninguna'}")


if __name__ == "__main__":
    main()
