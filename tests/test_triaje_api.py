"""Triaje con Gemini sobre fotos de calibración. Cuesta dinero: `uv run pytest -m api -s`.

Comprueba que el camino real funciona (detección, imágenes, agente, esquema y coherencia),
guarda cada resultado en `outputs/triaje_api/<foto>.json` y muestra la respuesta junto a la
anotación de referencia. No es una evaluación: la concordancia
con la anotación se mide en la fase 3, con el conjunto de test y criterios fijados antes.

Fotos elegidas por el caso que ponen a prueba:
    f175: único, con perspectiva y 19 cajas (elegir entre muchas)
    f123: único sin caja, el faro (el caso trampa del límite declarado)
    f017: varios, con perspectiva y 8 cajas
    f188: grupo sin caja con 20 cajas (el detector solo ve parte del rebaño; la foto con más)
    f068: varios con un sujeto sin caja y otro con caja
"""

import json

import pytest
from ayudas import DIR_CALIBRACION, RAIZ

from tfg_multiagente_composicion_fotografica.agente_visual import crear_agente_visual
from tfg_multiagente_composicion_fotografica.tools.deteccion import detectar_cajas
from tfg_multiagente_composicion_fotografica.triaje import decidir_triaje, errores_triaje

FOTOS = ("f175", "f123", "f017", "f188", "f068")
DIR_SALIDA = RAIZ / "outputs" / "triaje_api"


def anotacion(foto: str) -> dict:
    datos = json.loads((RAIZ / "data" / "anotacion_calibracion.json").read_text())
    return next(f for f in datos["fotos"] if f["foto"] == foto)


@pytest.mark.api
@pytest.mark.parametrize("foto", FOTOS)
def test_triaje_con_gemini(foto):
    ruta = DIR_CALIBRACION / f"{foto}.jpg"
    if not ruta.is_file():
        pytest.skip(f"no está {ruta}")

    deteccion = detectar_cajas(ruta)
    resultado = decidir_triaje(deteccion, crear_agente_visual())
    triaje = resultado.triaje

    assert errores_triaje(triaje, len(deteccion.cajas)) == []
    assert all(intento.uso for intento in resultado.intentos), "CrewAI no dio los tokens"

    # Cada llamada cuesta dinero: el resultado completo (con los intentos rechazados) se guarda
    DIR_SALIDA.mkdir(parents=True, exist_ok=True)
    (DIR_SALIDA / f"{foto}.json").write_text(resultado.model_dump_json(indent=2), "utf-8")

    referencia = anotacion(foto)
    print(f"\n{foto} ({len(deteccion.cajas)} cajas, {len(resultado.intentos)} intento/s)")
    print(f"  sistema:  {triaje.model_dump_json(indent=2)}")
    print(f"  anotación: {referencia['organizacion']}, perspectiva {referencia['hay_perspectiva']}")
    print(f"  uso: {resultado.intentos[-1].uso}")
