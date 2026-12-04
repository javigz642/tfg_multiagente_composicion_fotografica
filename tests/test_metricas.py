"""Tests del contrato de métricas: registro de fichas, métricas, informes y escalas."""

import json
import math

import numpy as np
import pytest
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    DISTANCIA_CENTRO_PUNTO_FUERTE,
    ESCALAS_PATH,
    FICHAS,
    Escala,
    EscalasLectura,
    Ficha,
    InformeHerramienta,
    Metrica,
    cargar_escalas,
    escalas_vigentes,
    leer_etiqueta,
    medida,
    no_medida,
    obtener_ficha,
)

# --- Registro de fichas ---


def test_registro_tiene_11_fichas_8_globales_y_3_por_sujeto():
    assert len(FICHAS) == 11
    assert sum(not f.por_sujeto for f in FICHAS.values()) == 8
    assert {n for n, f in FICHAS.items() if f.por_sujeto} == {
        "d_tercios",
        "d_centro",
        "separacion_detalle",
    }


def test_registro_cubre_las_9_reglas_y_las_4_dimensiones():
    assert {f.regla for f in FICHAS.values()} == {
        "colocación del sujeto",
        "equilibrio visual",
        "perspectiva",
        "espacio negativo",
        "separación sujeto-fondo",
        "clave tonal",
        "contraste tonal",
        "recortes de exposición",
        "armonía de color",
    }
    assert {f.dimension for f in FICHAS.values()} == set(DIMENSIONES)


def test_clave_del_registro_es_el_nombre_de_la_ficha():
    assert all(nombre == ficha.nombre for nombre, ficha in FICHAS.items())


def test_obtener_ficha_sin_ficha_falla():
    with pytest.raises(KeyError, match="no tiene ficha"):
        obtener_ficha("horizonte")


def _ficha(**cambios) -> Ficha:
    datos = FICHAS["contraste"].model_dump() | cambios
    return Ficha(**datos)


def test_ficha_rechaza_etiquetas_repetidas():
    with pytest.raises(ValueError, match="repite etiquetas"):
        _ficha(etiquetas=("bajo", "bajo"))


def test_ficha_continua_necesita_dos_etiquetas():
    with pytest.raises(ValueError, match="al menos 2 etiquetas"):
        _ficha(etiquetas=("bajo",))


# --- Métricas ---


def test_metrica_valida_global():
    m = Metrica(ficha="fuerza_convergencia", valida=True, valor=2.31, etiqueta="clara")
    assert m.id == "fuerza_convergencia"
    assert m.cita == "[fuerza_convergencia = 2,3]"


def test_metrica_por_sujeto_lleva_su_identificador():
    m = Metrica(ficha="d_tercios", sujeto=2, valida=True, valor=0.0648, etiqueta="cerca")
    assert m.id == "d_tercios_s2"
    assert m.cita == "[d_tercios_s2 = 0,065]"


def test_metrica_no_valida_no_tiene_cita():
    m = no_medida("fuerza_convergencia", "Hay muy pocas líneas inclinadas para medir.")
    assert m.cita is None
    assert m.id == "fuerza_convergencia"


@pytest.mark.parametrize(
    "datos, error",
    [
        ({"ficha": "contraste", "valida": True, "etiqueta": "medio"}, "necesita valor"),
        ({"ficha": "contraste", "valida": True, "valor": 20.0}, "necesita valor y etiqueta"),
        (
            {"ficha": "contraste", "valida": True, "valor": 20.0, "etiqueta": "medio",
             "motivo": "x"},
            "no lleva motivo",
        ),
        ({"ficha": "contraste", "valida": False}, "necesita un motivo"),
        ({"ficha": "contraste", "valida": False, "motivo": "  "}, "necesita un motivo"),
        ({"ficha": "contraste", "valida": False, "motivo": "x", "valor": 20.0}, "no puede llevar"),
        (
            {"ficha": "d_equilibrio", "valida": False, "motivo": "x", "detalle": "arriba"},
            "no puede llevar",
        ),
        ({"ficha": "contraste", "valida": True, "valor": 20.0, "etiqueta": "regular"}, "fuera"),
        (
            {"ficha": "contraste", "sujeto": 1, "valida": True, "valor": 20.0,
             "etiqueta": "medio"},
            "es global",
        ),
        ({"ficha": "d_centro", "valida": True, "valor": 0.1, "etiqueta": "centrado"}, "sujeto"),
        (
            {"ficha": "d_centro", "sujeto": 4, "valida": True, "valor": 0.1,
             "etiqueta": "centrado"},
            "sujeto",
        ),
        (
            {"ficha": "d_centro", "sujeto": 0, "valida": True, "valor": 0.1,
             "etiqueta": "centrado"},
            "sujeto",
        ),
        ({"ficha": "horizonte", "valida": False, "motivo": "x"}, "no tiene ficha"),
        ({"ficha": "contraste", "valida": True, "valor": "alto", "etiqueta": "alto"}, "continua"),
        ({"ficha": "contraste", "valida": True, "valor": math.nan, "etiqueta": "alto"}, "finito"),
        (
            {"ficha": "esquema_cromatico", "valida": True, "valor": "triádico",
             "etiqueta": "triádico"},
            "fuera",
        ),
        (
            {"ficha": "esquema_cromatico", "valida": True, "valor": "análogo",
             "etiqueta": "complementario"},
            "categórica",
        ),
    ],
)
def test_metrica_incoherente_se_rechaza(datos, error):
    with pytest.raises(ValueError, match=error):
        Metrica(**datos)


@pytest.mark.parametrize(
    "nombre, valor, sujeto, cita",
    [
        ("fuerza_convergencia", 2.31, None, "[fuerza_convergencia = 2,3]"),
        ("d_equilibrio", 0.0339, None, "[d_equilibrio = 0,034]"),
        ("espacio_negativo", 93.9, None, "[espacio_negativo = 93,9]"),
        ("separacion_detalle", -0.001, 1, "[separacion_detalle_s1 = 0,00]"),  # nunca -0,00
        ("separacion_detalle", -0.55, 3, "[separacion_detalle_s3 = -0,55]"),
        ("esquema_cromatico", "complementario", None, "[esquema_cromatico = complementario]"),
    ],
)
def test_formato_de_la_cita(nombre, valor, sujeto, cita):
    assert medida(nombre, valor, sujeto=sujeto).cita == cita


def test_la_cita_sale_al_serializar():
    datos = medida("contraste", 26.1039).model_dump()
    assert datos["id"] == "contraste"
    assert datos["cita"] == "[contraste = 26,1]"


# --- Lectura de las cifras ---


ESCALAS_PRUEBA = EscalasLectura(
    version="prueba",
    provisional=True,
    escalas={"d_equilibrio": Escala(umbrales=[0.02, 0.14], origen="prueba")},
)


@pytest.mark.parametrize(
    "valor, etiqueta",
    [
        (0.0, "equilibrado"),
        (0.0199, "equilibrado"),
        (0.02, "algo desplazado"),  # igual al umbral → etiqueta superior
        (0.1399, "algo desplazado"),
        (0.14, "desplazado"),
        (0.5, "desplazado"),
    ],
)
def test_lectura_en_los_umbrales(valor, etiqueta):
    assert leer_etiqueta("d_equilibrio", valor, ESCALAS_PRUEBA) == etiqueta


def test_medida_calcula_la_etiqueta_con_la_escala():
    m = medida("d_equilibrio", 0.0339, detalle="hacia la derecha", escalas=ESCALAS_PRUEBA)
    assert (m.valida, m.etiqueta, m.detalle) == (True, "algo desplazado", "hacia la derecha")


@pytest.mark.parametrize(
    "valor, etiqueta",
    [
        (0.0196, "algo desplazado"),  # se cita «0,020», igual al umbral → etiqueta superior
        (0.01949, "equilibrado"),  # se cita «0,019»
        (0.1396, "desplazado"),  # se cita «0,140»
    ],
)
def test_la_etiqueta_se_lee_del_valor_citado(valor, etiqueta):
    m = medida("d_equilibrio", valor, escalas=ESCALAS_PRUEBA)
    assert m.etiqueta == etiqueta


def test_medida_conserva_el_valor_sin_redondear():
    assert medida("d_equilibrio", 0.0196, escalas=ESCALAS_PRUEBA).valor == 0.0196


def test_medida_acepta_float_de_numpy():
    m = medida("d_equilibrio", np.float32(0.5), escalas=ESCALAS_PRUEBA)
    assert type(m.valor) is float


def test_medida_categorica_usa_el_valor_como_etiqueta():
    m = medida("esquema_cromatico", "análogo", detalle="naranja y amarillo")
    assert m.etiqueta == "análogo"


def test_categorica_no_tiene_escala():
    with pytest.raises(ValueError, match="categórica"):
        leer_etiqueta("esquema_cromatico", 1.0, escalas_vigentes())


# --- Informe de una herramienta ---


class EvidenciaPrueba(BaseModel):
    n_lineas: int
    punto_fuga: tuple[float, float]


def test_la_evidencia_se_conserva_al_serializar():
    informe = InformeHerramienta(
        metricas=[medida("fuerza_convergencia", 2.31)],
        evidencia=EvidenciaPrueba(n_lineas=24, punto_fuga=(0.4, 0.6)),
        verificacion_path="outputs/lineas.png",
    )
    datos = json.loads(informe.model_dump_json())
    assert datos["evidencia"] == {"n_lineas": 24, "punto_fuga": [0.4, 0.6]}
    assert datos["metricas"][0]["cita"] == "[fuerza_convergencia = 2,3]"


def test_informe_rechaza_metricas_repetidas():
    with pytest.raises(ValueError, match="repetidas"):
        InformeHerramienta(
            metricas=[medida("d_centro", 0.1, sujeto=1), no_medida("d_centro", "x", sujeto=1)],
            evidencia=EvidenciaPrueba(n_lineas=0, punto_fuga=(0, 0)),
            verificacion_path="x.png",
        )


# --- Escalas de lectura: guarda al cargar ---


def test_las_escalas_reales_cargan_y_no_son_provisionales():
    escalas = cargar_escalas()
    assert not escalas.provisional  # salen de la recalibración


def test_los_umbrales_reales_tienen_los_decimales_de_la_cita():
    for nombre, escala in cargar_escalas().escalas.items():
        decimales = FICHAS[nombre].decimales
        assert all(u == round(u, decimales) for u in escala.umbrales), nombre


def test_restriccion_de_colocacion_en_las_escalas_reales():
    escalas = cargar_escalas().escalas
    cerca = escalas["d_tercios"].umbrales[FICHAS["d_tercios"].etiquetas.index("cerca")]
    centrado = escalas["d_centro"].umbrales[FICHAS["d_centro"].etiquetas.index("centrado")]
    assert cerca + centrado <= DISTANCIA_CENTRO_PUNTO_FUERTE


@pytest.mark.parametrize("ancho, alto", [(3, 2), (4, 3), (1, 1), (9, 16)])
def test_del_centro_a_un_punto_fuerte_hay_un_sexto_de_la_diagonal(ancho, alto):
    distancia = math.dist((ancho / 2, alto / 2), (ancho / 3, alto / 3))
    assert distancia / math.hypot(ancho, alto) == pytest.approx(DISTANCIA_CENTRO_PUNTO_FUERTE)


def _escribir_escalas(tmp_path, modificar):
    """Copia las escalas reales, les aplica `modificar` y las escribe en tmp_path."""
    datos = json.loads(ESCALAS_PATH.read_text(encoding="utf-8"))
    modificar(datos)
    ruta = tmp_path / "escalas_lectura.json"
    ruta.write_text(json.dumps(datos), encoding="utf-8")
    return ruta


def test_sin_fichero_de_escalas_falla(tmp_path):
    with pytest.raises(FileNotFoundError):
        cargar_escalas(tmp_path / "no_existe.json")


@pytest.mark.parametrize(
    "modificar, error",
    [
        (lambda d: d["escalas"].pop("contraste"), "faltan las escalas"),
        (
            lambda d: d["escalas"].update(horizonte={"umbrales": [1.0], "origen": "x"}),
            "sobran escalas",
        ),
        (
            lambda d: d["escalas"].update(esquema_cromatico={"umbrales": [1.0], "origen": "x"}),
            "sobran escalas",
        ),
        (lambda d: d["escalas"]["contraste"].update(umbrales=[15.0]), "necesita 2"),
        (lambda d: d["escalas"]["contraste"].update(umbrales=[25.0, 15.0]), "crecientes"),
        (lambda d: d["escalas"]["contraste"].update(umbrales=[15.0, 15.0]), "crecientes"),
        (lambda d: d["escalas"]["contraste"].update(origen=""), "Formato incorrecto"),
        (lambda d: d["escalas"]["contraste"].update(umbral=[1.0]), "Formato incorrecto"),
        (lambda d: d.pop("provisional"), "Formato incorrecto"),
        (
            lambda d: d["escalas"]["d_tercios"].update(umbrales=[0.03, 0.09]),
            "restricción de colocación",
        ),
    ],
)
def test_escalas_incoherentes_fallan(tmp_path, modificar, error):
    with pytest.raises(ValueError, match=error):
        cargar_escalas(_escribir_escalas(tmp_path, modificar))
