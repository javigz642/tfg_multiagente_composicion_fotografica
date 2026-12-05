"""Observaciones visuales con Gemini sobre fotos de calibración. Cuesta dinero:
`uv run pytest tests/test_observaciones_api.py -m api -s`.

Comprueba que el camino real funciona (imagen, prompt, esquema, verificador y reintentos),
guarda cada resultado en `outputs/observaciones_api/<foto>.json` y muestra las observaciones
para leerlas. No es una evaluación: su calidad se mide en la fase 3, con criterios fijados
antes.

Fotos elegidas por el caso que ponen a prueba:
    f175: perspectiva fuerte (no debe comentar la convergencia, que ya se mide)
    f123: el faro sin caja (la colocación no se mide, pero tampoco la puede comentar)
    f188: el rebaño (repetición: el aspecto «ritmo»)
"""

import json

import pytest
from ayudas import DIR_CALIBRACION, RAIZ

from tfg_multiagente_composicion_fotografica.agente_visual import crear_agente_visual
from tfg_multiagente_composicion_fotografica.observaciones import errores_observaciones, observar
from tfg_multiagente_composicion_fotografica.tools.deteccion import detectar_cajas

FOTOS = ("f175", "f123", "f188")
DIR_SALIDA = RAIZ / "outputs" / "observaciones_api"


@pytest.mark.api
@pytest.mark.parametrize("foto", FOTOS)
def test_observaciones_con_gemini(foto):
    ruta = DIR_CALIBRACION / f"{foto}.jpg"
    if not ruta.is_file():
        pytest.skip(f"no está {ruta}")

    resultado = observar(detectar_cajas(ruta), crear_agente_visual())

    assert errores_observaciones(resultado.observaciones) == []
    assert all(intento.uso for intento in resultado.intentos), "CrewAI no dio los tokens"

    # Cada llamada cuesta dinero: se guarda el resultado completo (con los intentos rechazados)
    DIR_SALIDA.mkdir(parents=True, exist_ok=True)
    (DIR_SALIDA / f"{foto}.json").write_text(
        json.dumps(resultado.model_dump(), ensure_ascii=False, indent=2), "utf-8"
    )

    print(f"\n{foto} ({len(resultado.intentos)} intento/s)")
    for observacion in resultado.observaciones.observaciones:
        print(f"  [{observacion.aspecto}] {observacion.texto}")
    for intento in resultado.intentos[:-1]:
        print(f"  rechazado: {intento.errores}")
    print(f"  uso: {resultado.intentos[-1].uso}")
