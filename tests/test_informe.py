"""Tests del informe y del registro de cada ejecución, con un estado del Flow hecho a mano."""

import json
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica import informe
from tfg_multiagente_composicion_fotografica.agente_visual import ASPECTOS
from tfg_multiagente_composicion_fotografica.agentes import MODELO_LLM, Intento
from tfg_multiagente_composicion_fotografica.consolidar import (
    Consolidacion,
    Discrepancia,
    Hecho,
    NoMedida,
)
from tfg_multiagente_composicion_fotografica.critica import Critica, Parrafo, ResultadoCritica
from tfg_multiagente_composicion_fotografica.informe import (
    Tarifa,
    cargar_tarifa,
    coste,
    cronometrar,
    guardar_ejecucion,
    uso_de_intentos,
    usos_llm,
)
from tfg_multiagente_composicion_fotografica.main import EstadoAnalisis
from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    InformeHerramienta,
    medida,
)
from tfg_multiagente_composicion_fotografica.observaciones import (
    Observacion,
    Observaciones,
    ResultadoObservaciones,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto, cargar_clases
from tfg_multiagente_composicion_fotografica.tools.deteccion import Deteccion
from tfg_multiagente_composicion_fotografica.triaje import (
    ORGANIZACIONES,
    ResultadoTriaje,
    SujetoElegido,
    Sujetos,
    Triaje,
)

TARIFA = Tarifa(
    modelo=MODELO_LLM, moneda="USD", entrada_por_millon=0.30, entrada_cache_por_millon=0.03,
    salida_por_millon=2.50, fecha="2026-12-08", fuente="página de precios",
)


def intento(entrada=1000, en_cache=0, salida=100, segundos=1.0, errores=()) -> Intento:
    uso = {"prompt_tokens": entrada, "cached_prompt_tokens": en_cache, "completion_tokens": salida}
    return Intento(respuesta="{}", errores=list(errores), uso=uso, segundos=segundos)


# --- Tarifa ---


def escribir_tarifa(tmp_path, **cambios) -> Path:
    datos = TARIFA.model_dump() | cambios
    ruta = tmp_path / "tarifa.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_la_tarifa_del_sistema_es_la_de_su_modelo():
    tarifa = cargar_tarifa()
    assert tarifa.modelo == MODELO_LLM
    assert tarifa.fecha and tarifa.fuente


def test_rechaza_la_tarifa_de_otro_modelo(tmp_path):
    ruta = escribir_tarifa(tmp_path, modelo="gemini/otro-modelo")
    with pytest.raises(ValueError, match="otro-modelo"):
        cargar_tarifa(ruta)


@pytest.mark.parametrize(
    "cambios",
    [{"salida_por_millon": -1.0}, {"fecha": ""}, {"campo_que_sobra": 1}],
    ids=["precio negativo", "sin fecha", "campo desconocido"],
)
def test_rechaza_una_tarifa_mal_escrita(tmp_path, cambios):
    with pytest.raises(ValueError, match="Formato incorrecto"):
        cargar_tarifa(escribir_tarifa(tmp_path, **cambios))


# --- Tokens y coste ---


def test_coste_con_la_tarifa_por_millon():
    # 1 000 000 de entrada a 0,30 y 1 000 000 de salida a 2,50
    assert coste(1_000_000, 0, 1_000_000, TARIFA) == pytest.approx(2.80)


def test_la_entrada_de_la_cache_se_cobra_a_su_precio():
    # De 1 000 000 de entrada, la mitad sale de la caché: 0,15 + 0,015
    assert coste(1_000_000, 500_000, 0, TARIFA) == pytest.approx(0.165)


def test_uso_suma_todos_los_intentos_tambien_los_rechazados():
    intentos = [
        intento(entrada=1000, salida=100, segundos=1.5, errores=["falta una cita"]),
        intento(entrada=1200, en_cache=200, salida=150, segundos=2.0),
    ]
    uso = uso_de_intentos(intentos, TARIFA)
    assert (uso.llamadas, uso.tokens_entrada, uso.tokens_cache, uso.tokens_salida) == (
        2, 2200, 200, 250,
    )
    assert uso.segundos == 3.5
    assert uso.coste == pytest.approx(coste(2200, 200, 250, TARIFA))


@pytest.mark.parametrize(
    "uso", [None, {"prompt_tokens": 10, "completion_tokens": 5}], ids=["sin uso", "falta uno"]
)
def test_sin_tokens_no_hay_coste(uso):
    sin_tokens = Intento(respuesta="{}", errores=[], uso=uso, segundos=1.0)
    with pytest.raises(ValueError, match="tokens"):
        uso_de_intentos([intento(), sin_tokens], TARIFA)


def test_cronometrar_apunta_la_duracion_del_paso():
    segundos = {}
    with cronometrar(segundos, "detectar"):
        pass
    assert list(segundos) == ["detectar"] and segundos["detectar"] >= 0


# --- Estado del Flow hecho a mano ---


class EvidenciaVacia(BaseModel):
    pass


def guardar_imagen(ruta):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (20, 10), (128, 128, 128)).save(ruta)
    return str(ruta)


def informe_herramienta(tmp_path, herramienta: str, metricas) -> InformeHerramienta:
    """Con la imagen en `<herramienta>/`, como la guardan las herramientas."""
    ruta = guardar_imagen(tmp_path / "verificacion" / herramienta / f"foto_{herramienta}.png")
    return InformeHerramienta(metricas=metricas, evidencia=EvidenciaVacia(), verificacion_path=ruta)


def hecho(id_, dimension, etiqueta, cita, detalle=None, sujeto=None) -> Hecho:
    return Hecho(
        id=id_, dimension=dimension, peso=0.25, regla="regla", que_mide="qué mide",
        sujeto=sujeto, etiqueta=etiqueta, detalle=detalle, cita=cita,
    )


OBSERVACION = Observacion(aspecto="lineas_guia", texto="El muelle lleva al faro.")


def crear_estado(
    tmp_path,
    organizacion="unico",
    sujetos=("el faro",),
    etiqueta_contexto="paisaje",
    observaciones=(OBSERVACION,),
    no_medidas=None,
    intentos_critica=None,
) -> EstadoAnalisis:
    """Un estado como el que deja el Flow antes de ensamblar: un hecho de luz y tono, la
    colocación del sujeto sin medir y una discrepancia de perspectiva."""
    foto = guardar_imagen(tmp_path / "f123.jpg")
    luminosidad = medida("luminosidad_media", 31.5)
    luz_tono = informe_herramienta(tmp_path, "luz_tono", [luminosidad])
    lineas = informe_herramienta(tmp_path, "lineas", [medida("fuerza_convergencia", 3.6)])
    saliencia = informe_herramienta(tmp_path, "saliencia", [medida("d_equilibrio", 0.076)])

    triaje = Triaje(
        sujetos=Sujetos(
            motivo="motivo", organizacion=organizacion,
            sujetos=[
                SujetoElegido(cajas=[], descripcion=descripcion, papel="principal")
                for descripcion in sujetos
            ],
        ),
        motivo_perspectiva="mar abierto", hay_perspectiva=False,
    )
    hechos = [
        hecho("luminosidad_media", "luz_tono", "clave baja", luminosidad.cita),
        hecho("d_equilibrio", "composicion_espacial", "desplazado", "[d_equilibrio = 0,076]",
              detalle="hacia abajo"),
    ]
    if no_medidas is None:
        no_medidas = [
            NoMedida(
                ids=["d_tercios_s1", "d_centro_s1"], dimension="composicion_espacial",
                regla="colocación del sujeto", sujeto="el faro",
                motivo="El detector no reconoce este tipo de sujeto (el faro).",
            )
        ]
    critica = Critica(
        parrafos=[
            Parrafo(dimension="luz_tono", texto="Clave baja [luminosidad_media = 31,5]."),
            Parrafo(dimension="composicion_espacial", texto="Peso [d_equilibrio = 0,076]."),
        ]
    )
    return EstadoAnalisis(
        ruta_imagen=foto,
        ruta_validada=foto,
        inicio=datetime(2026, 12, 8, 10, 15, 30),
        segundos={"detectar": 1.2, "triaje": 2.0},
        deteccion=Deteccion(
            cajas=[], confianza_min=0.2, ancho=20, alto=10,
            limpia_path=guardar_imagen(tmp_path / "f123_limpia.png"), cajas_path=foto,
            verificacion_path=guardar_imagen(tmp_path / "verificacion/deteccion/foto.png"),
        ),
        contexto=Contexto(
            etiqueta=etiqueta_contexto, confianza=0.74, pesos=dict.fromkeys(DIMENSIONES, 0.25),
            probabilidades={"paisaje": 0.74, "animal": 0.26}, umbral=0.85,
        ),
        informes_globales=[luz_tono, lineas, saliencia],
        triaje=ResultadoTriaje(triaje=triaje, intentos=[intento()], version_prompt="v-visual"),
        consolidacion=Consolidacion(
            contexto=etiqueta_contexto,
            orden_dimensiones=["luz_tono", "composicion_espacial", "espacio_aislamiento",
                               "lineas_direccion"],
            hechos=hechos,
            no_medidas=no_medidas,
            discrepancias=[
                Discrepancia(id="fuerza_convergencia", condicion="hay_perspectiva",
                             etiqueta="fuerte", cita="[fuerza_convergencia = 3,6]")
            ],
        ),
        critica=ResultadoCritica(
            critica=critica, intentos=intentos_critica or [intento()],
            version_prompt="v-tecnico",
        ),
        observaciones=ResultadoObservaciones(
            observaciones=Observaciones(observaciones=list(observaciones)),
            intentos=[intento()], version_prompt="v-visual",
        ),
    )


@pytest.fixture
def ejecuciones(tmp_path, monkeypatch):
    """Las ejecuciones se escriben en `tmp_path / "ejecuciones"`."""
    monkeypatch.setattr(informe, "DIR_EJECUCIONES", tmp_path / "ejecuciones")
    return tmp_path / "ejecuciones"


def texto(estado) -> str:
    """El informe que escribe `guardar_ejecucion`."""
    return (guardar_ejecucion(estado) / informe.INFORME).read_text(encoding="utf-8")


# --- Nombres en el informe ---


def test_todas_las_etiquetas_de_la_cnn_tienen_nombre():
    assert set(informe.NOMBRES_CONTEXTOS) == set(cargar_clases()) | {"otro"}


def test_todas_las_organizaciones_y_aspectos_tienen_nombre():
    assert set(informe.NOMBRES_ORGANIZACIONES) == set(ORGANIZACIONES)
    assert set(informe.NOMBRES_ASPECTOS) == set(ASPECTOS)


# --- Texto del informe ---


def test_secciones_en_orden(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    titulos = [linea for linea in contenido.splitlines() if linea.startswith("#")]
    assert titulos == [
        "# Análisis de composición: f123.jpg",
        "## Crítica medida",
        "### Luz y tono",
        "### Composición espacial",
        "## Aplicable, pero no se pudo medir",
        "## Observaciones visuales no medidas",
        "## Medidas citadas",
        "## Imágenes de verificación",
        "## Ejecución",
    ]


def test_cabecera_con_contexto_y_sujetos(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert "- **Tipo de foto:** paisaje (confianza de la clasificación: 0,74)" in contenido
    assert "- **Escena:** un solo sujeto\n  - s1: el faro\n" in contenido
    assert "- **Perspectiva:** no, según el agente visual" in contenido


def test_contexto_otro_nombra_la_clase_mas_probable(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path, etiqueta_contexto="otro"))
    assert "otro: ninguna clase llega a la confianza mínima (0,85)" in contenido
    assert "la más probable es «paisaje» (0,74)" in contenido


def test_en_varios_cada_sujeto_lleva_su_papel(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path, organizacion="varios", sujetos=("la lancha", "el faro"))
    contenido = texto(estado)
    assert "  - s1: la lancha (principal)\n  - s2: el faro (principal)" in contenido


def test_la_critica_va_tal_cual_bajo_su_dimension(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert "### Luz y tono\n\nClave baja [luminosidad_media = 31,5]." in contenido


def test_lo_no_medido_lleva_regla_sujeto_y_motivo(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert (
        "- **Colocación del sujeto** (el faro): El detector no reconoce este tipo de sujeto "
        "(el faro)." in contenido
    )


def test_sin_nada_no_medido_lo_dice(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path, no_medidas=[]))
    assert "Todas las reglas aplicables se pudieron medir." in contenido


def test_observaciones_con_su_aspecto(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert "- **Líneas guía:** El muelle lleva al faro." in contenido
    assert "No hay ninguna medida detrás" in contenido


def test_sin_observaciones_lo_dice(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path, observaciones=()))
    assert "El agente visual no hizo ninguna observación." in contenido


def test_cada_cita_enlaza_la_imagen_de_su_herramienta(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert (
        "| `[luminosidad_media = 31,5]` | clave baja | — | "
        "[Luz y tono](verificacion/luz_tono.png) |" in contenido
    )
    assert (
        "| `[d_equilibrio = 0,076]` | desplazado | hacia abajo | "
        "[Saliencia y equilibrio](verificacion/saliencia.png) |" in contenido
    )


def test_las_discrepancias_no_van_al_informe(tmp_path, ejecuciones):
    contenido = texto(crear_estado(tmp_path))
    assert "fuerza_convergencia" not in contenido


def test_ejecucion_con_reintentos_tokens_y_coste(tmp_path, ejecuciones):
    rechazado = intento(errores=["falta una cita"])
    estado = crear_estado(tmp_path, intentos_critica=[rechazado, intento()])
    contenido = texto(estado)
    # 4 llamadas de 1000 tokens de entrada y 100 de salida
    precio = coste(4000, 0, 400, TARIFA)
    assert "- Fecha: 2026-12-08 10:15" in contenido
    assert "- Llamadas al LLM: 4 (1 reintentos), 4.000 tokens de entrada y 400 de salida" in (
        contenido
    )
    assert f"- Coste estimado: {f'{precio:.4f}'.replace('.', ',')} USD" in contenido
    assert "prompts del agente visual v-visual y del agente técnico v-tecnico" in contenido


# --- Carpeta de la ejecución ---


def test_la_carpeta_lleva_informe_registro_e_imagenes(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    carpeta = guardar_ejecucion(estado)

    assert carpeta == ejecuciones / "20261208-101530_f123"
    assert sorted(p.name for p in carpeta.iterdir()) == ["foto.png", "informe.md",
                                                          "registro.json", "verificacion"]
    assert sorted(p.name for p in (carpeta / "verificacion").iterdir()) == [
        "deteccion.png", "lineas.png", "luz_tono.png", "saliencia.png",
    ]


def test_la_foto_es_la_imagen_limpia_de_la_deteccion(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    carpeta = guardar_ejecucion(estado)
    assert (carpeta / informe.FOTO).read_bytes() == Path(estado.deteccion.limpia_path).read_bytes()


def test_el_registro_guarda_el_estado_y_lo_que_costo(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    carpeta = guardar_ejecucion(estado)
    registro = json.loads((carpeta / informe.REGISTRO).read_text(encoding="utf-8"))

    assert registro["modelo"] == MODELO_LLM
    assert registro["tarifa"]["fecha"] == cargar_tarifa().fecha
    assert len(registro["md5_foto"]) == 32
    assert set(registro["uso_llm"]) == {"triaje", "observaciones", "critica", "total"}
    assert registro["uso_llm"]["total"]["llamadas"] == 3
    assert registro["estado"]["segundos"] == {"detectar": 1.2, "triaje": 2.0}
    # Lo que no va al informe se queda en el registro, con las evidencias de las herramientas
    assert registro["estado"]["consolidacion"]["discrepancias"][0]["id"] == "fuerza_convergencia"
    assert registro["estado"]["triaje"]["intentos"][0]["uso"]["prompt_tokens"] == 1000
    assert "evidencia" in registro["estado"]["informes_globales"][0]


def test_usos_por_tarea_y_total(tmp_path):
    estado = crear_estado(tmp_path, intentos_critica=[intento(errores=["x"]), intento()])
    usos = usos_llm(estado, TARIFA)
    assert [usos[tarea].llamadas for tarea in ("triaje", "observaciones", "critica")] == [1, 1, 2]
    assert usos["total"].llamadas == 4
    assert usos["total"].coste == pytest.approx(sum(
        usos[tarea].coste for tarea in ("triaje", "observaciones", "critica")
    ))


def test_nunca_sobrescribe_otra_ejecucion(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    guardar_ejecucion(estado)
    with pytest.raises(FileExistsError):
        guardar_ejecucion(estado)


def test_con_sujeto_copia_tambien_la_imagen_de_sam(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    estado.informe_sujetos = informe_herramienta(tmp_path, "sujetos", [])
    carpeta = guardar_ejecucion(estado)
    assert (carpeta / "verificacion" / "sujetos.png").is_file()
    assert "- Sujetos (máscaras de SAM y tercios): [verificacion/sujetos.png]" in (
        (carpeta / informe.INFORME).read_text(encoding="utf-8")
    )
