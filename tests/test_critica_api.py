"""Crítica medida con Gemini sobre fotos de calibración. Cuesta dinero: `uv run pytest -m api -s`.

Los hechos salen de las herramientas reales con los sujetos de la anotación de calibración en
lugar del triaje: así la crítica se prueba sin pagar también la llamada del agente visual.
Comprueba que el camino real funciona (prompt, esquema, verificador y reintentos), guarda cada
resultado en `outputs/critica_api/<foto>.json` y muestra la crítica para leerla. No es una
evaluación: la calidad de la crítica se mide en la fase 3, con criterios fijados antes.

Fotos elegidas por el caso que ponen a prueba:
    f175: retrato con sujeto medido y perspectiva fuerte (las cuatro dimensiones con hechos)
    f123: el faro sin caja (sin hechos del sujeto: solo luz y tono y equilibrio)
"""

import json

import pytest
from ayudas import DIR_CALIBRACION, RAIZ

from tfg_multiagente_composicion_fotografica.consolidar import consolidar_medidas
from tfg_multiagente_composicion_fotografica.critica import (
    crear_agente_tecnico,
    errores_critica,
    redactar_critica,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import clasificar_contexto
from tfg_multiagente_composicion_fotografica.tools.lineas import analizar_lineas
from tfg_multiagente_composicion_fotografica.tools.luz_tono import analizar_luz_tono
from tfg_multiagente_composicion_fotografica.tools.saliencia import analizar_saliencia
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    CajaFraccion,
    SujetoAMedir,
    analizar_sujetos,
)
from tfg_multiagente_composicion_fotografica.triaje import (
    SujetoElegido,
    Sujetos,
    Triaje,
    hay_sujeto,
)

FOTOS = ("f175", "f123")
DIR_SALIDA = RAIZ / "outputs" / "critica_api"


def anotacion(foto: str) -> dict:
    datos = json.loads((RAIZ / "data" / "anotacion_calibracion.json").read_text())
    return next(f for f in datos["fotos"] if f["foto"] == foto)


def triaje_anotado(referencia: dict) -> Triaje:
    """La anotación de calibración escrita como una respuesta del triaje."""
    sujetos = [
        SujetoElegido(
            cajas=[caja["numero"] for caja in s["cajas"]],
            descripcion=s["descripcion"],
            papel=s["papel"],
        )
        for s in referencia["sujetos"]
    ]
    return Triaje(
        sujetos=Sujetos(
            motivo="anotación", organizacion=referencia["organizacion"], sujetos=sujetos
        ),
        motivo_perspectiva="anotación",
        hay_perspectiva=referencia["hay_perspectiva"],
    )


def sujetos_anotados(referencia: dict) -> list[SujetoAMedir]:
    return [
        SujetoAMedir(
            cajas=[
                CajaFraccion(x1=c["x1"], y1=c["y1"], x2=c["x2"], y2=c["y2"]) for c in s["cajas"]
            ],
            descripcion=s["descripcion"],
        )
        for s in referencia["sujetos"]
    ]


@pytest.mark.api
@pytest.mark.parametrize("foto", FOTOS)
def test_critica_con_gemini(foto):
    ruta = DIR_CALIBRACION / f"{foto}.jpg"
    if not ruta.is_file():
        pytest.skip(f"no está {ruta}")

    referencia = anotacion(foto)
    triaje = triaje_anotado(referencia)
    globales = [analizar_luz_tono(ruta), analizar_lineas(ruta), analizar_saliencia(ruta)]
    informe_sujetos = None
    if hay_sujeto(triaje):
        informe_sujetos = analizar_sujetos(ruta, sujetos_anotados(referencia))
    consolidacion = consolidar_medidas(triaje, clasificar_contexto(ruta), globales, informe_sujetos)

    resultado = redactar_critica(consolidacion, crear_agente_tecnico())

    assert errores_critica(resultado.critica, consolidacion) == []
    assert all(intento.uso for intento in resultado.intentos), "CrewAI no dio los tokens"

    # Cada llamada cuesta dinero: se guardan los hechos y el resultado completo (con los
    # intentos rechazados)
    DIR_SALIDA.mkdir(parents=True, exist_ok=True)
    salida = {
        "consolidacion": consolidacion.model_dump(),
        "resultado": resultado.model_dump(),
    }
    (DIR_SALIDA / f"{foto}.json").write_text(
        json.dumps(salida, ensure_ascii=False, indent=2), "utf-8"
    )

    print(f"\n{foto} ({consolidacion.contexto}, {len(resultado.intentos)} intento/s)")
    for parrafo in resultado.critica.parrafos:
        print(f"  [{parrafo.dimension}] {parrafo.texto}")
    for intento in resultado.intentos[:-1]:
        print(f"  rechazado: {intento.errores}")
    print(f"  uso: {resultado.intentos[-1].uso}")
