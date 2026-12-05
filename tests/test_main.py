"""Tests del Flow: validación de la imagen de entrada y recorrido de los pasos."""

from types import SimpleNamespace

import pytest
from PIL import Image
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica import main
from tfg_multiagente_composicion_fotografica.critica import Critica, Parrafo
from tfg_multiagente_composicion_fotografica.main import validar_ruta_imagen
from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    InformeHerramienta,
    medida,
)
from tfg_multiagente_composicion_fotografica.observaciones import Observacion, Observaciones
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja, Deteccion
from tfg_multiagente_composicion_fotografica.tools.luz_tono import EvidenciaLuzTono
from tfg_multiagente_composicion_fotografica.triaje import SujetoElegido, Sujetos, Triaje


def guardar_imagen(ruta, ancho=20, alto=10):
    """Imagen gris pequeña en disco: la validación lee su cabecera."""
    Image.new("RGB", (ancho, alto), (128, 128, 128)).save(ruta)
    return ruta


def test_acepta_imagen_existente_y_devuelve_ruta_absoluta(tmp_path):
    foto = guardar_imagen(tmp_path / "foto.JPG")
    ruta = validar_ruta_imagen(str(foto))
    assert ruta.is_absolute()
    assert ruta == foto.resolve()


def test_rechaza_ruta_inexistente(tmp_path):
    with pytest.raises(FileNotFoundError):
        validar_ruta_imagen(str(tmp_path / "no_existe.jpg"))


def test_rechaza_ruta_vacia():
    with pytest.raises(FileNotFoundError):
        validar_ruta_imagen("")


def test_rechaza_formato_no_admitido(tmp_path):
    documento = tmp_path / "foto.pdf"
    documento.write_bytes(b"")
    with pytest.raises(ValueError, match="Formato no admitido"):
        validar_ruta_imagen(str(documento))


def test_rechaza_fichero_que_no_es_una_imagen(tmp_path):
    falsa = tmp_path / "foto.jpg"
    falsa.write_bytes(b"esto no es una imagen")
    with pytest.raises(ValueError, match="No se pudo leer"):
        validar_ruta_imagen(str(falsa))


# --- Tamaño máximo ---
# El límite se baja de forma artificial para no crear imágenes de 80 MP en un test.


def test_rechaza_imagen_mayor_que_el_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LIMITE_MEGAPIXELES", 0.01)  # 10 000 píxeles
    foto = guardar_imagen(tmp_path / "foto.png", ancho=200, alto=100)  # 20 000
    with pytest.raises(ValueError, match="200x100"):
        validar_ruta_imagen(str(foto))


def test_acepta_imagen_justo_en_el_limite(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "LIMITE_MEGAPIXELES", 0.01)
    foto = guardar_imagen(tmp_path / "foto.png", ancho=100, alto=100)  # 10 000
    assert validar_ruta_imagen(str(foto)) == foto.resolve()


def test_rechaza_imagen_que_pil_no_quiere_abrir(tmp_path, monkeypatch):
    # PIL lanza DecompressionBombError con más del doble de MAX_IMAGE_PIXELS (unos 179 MP)
    foto = guardar_imagen(tmp_path / "foto.png", ancho=200, alto=100)  # 20 000
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 5000)
    with pytest.raises(ValueError, match="Redúcela"):
        validar_ruta_imagen(str(foto))


# --- Recorrido del Flow, con herramientas y agente falsos ---


class EvidenciaVacia(BaseModel):
    pass


def informe_vacio() -> InformeHerramienta:
    return InformeHerramienta(metricas=[], evidencia=EvidenciaVacia(), verificacion_path="")


def informe_luz_tono() -> InformeHerramienta:
    """Una métrica y la evidencia de color, que consolidar necesita para el esquema cromático."""
    evidencia = EvidenciaLuzTono(
        ancho=20, alto=10, ratio_cromatico=0.0, color_suficiente=False, matices=[], pesos=[],
        spread=0.0,
    )
    return InformeHerramienta(
        metricas=[medida("luminosidad_media", 50.0)], evidencia=evidencia, verificacion_path=""
    )


def agente_falso(*respuestas: BaseModel) -> SimpleNamespace:
    """Un agente que da la respuesta del esquema que se le pide: el agente visual hace dos
    tareas (triaje y observaciones), cada una con su esquema."""
    por_esquema = {type(respuesta): respuesta for respuesta in respuestas}

    def kickoff(mensaje, response_format=None, input_files=None):
        respuesta = por_esquema[response_format]
        return SimpleNamespace(
            pydantic=respuesta, raw=respuesta.model_dump_json(), usage_metrics=None
        )

    return SimpleNamespace(kickoff=kickoff)


# La crítica que pasa el verificador con el único hecho de las herramientas falsas
CRITICA = Critica(
    parrafos=[Parrafo(dimension="luz_tono", texto="Clave media [luminosidad_media = 50,0].")]
)
OBSERVACIONES = Observaciones(
    observaciones=[Observacion(aspecto="luz", texto="Una luz lateral y suave modela al perro.")]
)


@pytest.fixture
def flow_falso(tmp_path, monkeypatch):
    """Sustituye las herramientas y los agentes del Flow; devuelve una función que lo lanza con
    la respuesta de triaje indicada y apunta qué sujetos recibe SAM."""
    monkeypatch.setenv("CREWAI_TRACING_ENABLED", "false")
    foto = guardar_imagen(tmp_path / "foto.jpg")
    caja = Caja(numero=1, x1=0.1, y1=0.2, x2=0.5, y2=0.9, clase="dog", confianza=0.9)
    deteccion = Deteccion(
        cajas=[caja], confianza_min=0.2, ancho=20, alto=10, limpia_path=str(foto),
        cajas_path=str(foto), verificacion_path=str(foto),
    )
    contexto = Contexto(
        etiqueta="animal", confianza=0.9, pesos=dict.fromkeys(DIMENSIONES, 0.25),
        probabilidades={"animal": 0.9}, umbral=0.85,
    )
    medidos = []

    def medir(ruta, sujetos):
        medidos.append(sujetos)
        return informe_vacio()

    monkeypatch.setattr(main, "detectar_cajas", lambda ruta: deteccion)
    monkeypatch.setattr(main, "clasificar_contexto", lambda ruta: contexto)
    monkeypatch.setattr(main, "analizar_luz_tono", lambda ruta: informe_luz_tono())
    for herramienta in ("analizar_lineas", "analizar_saliencia"):
        monkeypatch.setattr(main, herramienta, lambda ruta: informe_vacio())
    monkeypatch.setattr(main, "analizar_sujetos", medir)
    monkeypatch.setattr(main, "crear_agente_tecnico", lambda: agente_falso(CRITICA))

    def lanzar(triaje: Triaje):
        monkeypatch.setattr(
            main, "crear_agente_visual", lambda: agente_falso(triaje, OBSERVACIONES)
        )
        flow = main.AnalisisComposicionFlow()
        flow.kickoff(inputs={"ruta_imagen": str(foto)})
        return flow.state, medidos

    return lanzar


def test_flow_con_sujeto_mide_los_sujetos_elegidos(flow_falso):
    triaje = Triaje(
        sujetos=Sujetos(
            motivo="un perro", organizacion="unico",
            sujetos=[SujetoElegido(cajas=[1], descripcion="el perro", papel="principal")],
        ),
        motivo_perspectiva="no hay líneas", hay_perspectiva=False,
    )
    estado, medidos = flow_falso(triaje)

    assert estado.contexto.etiqueta == "animal" and len(estado.informes_globales) == 3
    assert estado.triaje.triaje == triaje
    assert [[s.descripcion for s in sujetos] for sujetos in medidos] == [["el perro"]]
    assert medidos[0][0].cajas[0].x1 == 0.1
    assert estado.informe_sujetos is not None
    # consolidar espera a SAM: si se ejecutara antes, fallaría por falta del informe de sujetos
    assert [hecho.id for hecho in estado.consolidacion.hechos] == ["luminosidad_media"]
    assert estado.critica.critica == CRITICA
    assert estado.observaciones.observaciones == OBSERVACIONES


def test_flow_sin_sujeto_no_llama_a_sam(flow_falso):
    triaje = Triaje(
        sujetos=Sujetos(motivo="un paisaje", organizacion="ninguno", sujetos=[]),
        motivo_perspectiva="no hay líneas", hay_perspectiva=False,
    )
    estado, medidos = flow_falso(triaje)

    assert medidos == []
    assert estado.informe_sujetos is None
    assert len(estado.informes_globales) == 3
    assert [hecho.id for hecho in estado.consolidacion.hechos] == ["luminosidad_media"]
    assert estado.consolidacion.contexto == "animal"
    assert estado.critica.critica == CRITICA
    assert estado.observaciones.observaciones == OBSERVACIONES
