"""Tests de consolidar: aplicable × medible, orden por W, lo no medido y las discrepancias.

Las métricas se construyen con `medida()` y `no_medida()`, con las escalas recalibradas.
"""

from typing import get_args

import pytest
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.consolidar import (
    color_suficiente,
    condiciones,
    consolidar_medidas,
    orden_dimensiones,
)
from tfg_multiagente_composicion_fotografica.metricas import (
    DIMENSIONES,
    AplicaSi,
    InformeHerramienta,
    medida,
    no_medida,
)
from tfg_multiagente_composicion_fotografica.tools.contexto import Contexto
from tfg_multiagente_composicion_fotografica.tools.luz_tono import EvidenciaLuzTono
from tfg_multiagente_composicion_fotografica.triaje import SujetoElegido, Sujetos, Triaje

# Pesos de la fila «animal» de W: espacio (0,32) > luz (0,30) > composición (0,24) > líneas (0,14)
PESOS_ANIMAL = {
    "composicion_espacial": 0.24,
    "lineas_direccion": 0.14,
    "espacio_aislamiento": 0.32,
    "luz_tono": 0.30,
}
UNIFORMES = dict.fromkeys(DIMENSIONES, 0.25)  # fila «otro»


# --- Ayudas ---


class EvidenciaVacia(BaseModel):
    pass


def informe(metricas, evidencia=None) -> InformeHerramienta:
    return InformeHerramienta(
        metricas=metricas, evidencia=evidencia or EvidenciaVacia(), verificacion_path=""
    )


def evidencia_luz(color: bool) -> EvidenciaLuzTono:
    return EvidenciaLuzTono(
        ancho=100, alto=100, ratio_cromatico=0.5 if color else 0.05, color_suficiente=color,
        matices=[], pesos=[], spread=0.0,
    )


def informe_luz(metricas=(), color=True) -> InformeHerramienta:
    return informe(list(metricas), evidencia_luz(color))


def triaje(organizacion="ninguno", descripciones=(), perspectiva=False) -> Triaje:
    sujetos = [
        SujetoElegido(cajas=[n], descripcion=descripcion, papel="principal")
        for n, descripcion in enumerate(descripciones, start=1)
    ]
    return Triaje(
        sujetos=Sujetos(motivo="", organizacion=organizacion, sujetos=sujetos),
        motivo_perspectiva="",
        hay_perspectiva=perspectiva,
    )


def contexto(pesos=None, etiqueta="animal") -> Contexto:
    return Contexto(
        etiqueta=etiqueta, confianza=0.9, pesos=pesos or PESOS_ANIMAL,
        probabilidades={etiqueta: 0.9}, umbral=0.85,
    )


def consolidar(t, globales, sujetos=None, pesos=None):
    return consolidar_medidas(t, contexto(pesos), globales, sujetos)


def ids(consolidacion) -> list[str]:
    return [hecho.id for hecho in consolidacion.hechos]


# --- Aplicabilidad ---


def test_condiciones_cubren_todas_las_de_las_fichas():
    assert set(condiciones(triaje(), True)) == set(get_args(AplicaSi))


@pytest.mark.parametrize(
    ("organizacion", "descripciones", "esperado"),
    [
        ("ninguno", (), False),
        ("patron", (), False),
        ("unico", ("el perro",), True),
        ("grupo", ("la pareja",), True),
        ("varios", ("el perro", "el gato"), True),
    ],
)
def test_hay_sujeto_segun_la_organizacion(organizacion, descripciones, esperado):
    assert condiciones(triaje(organizacion, descripciones), True)["hay_sujeto"] is esperado


def test_condiciones_toman_la_perspectiva_del_triaje_y_el_color_de_luz_y_tono():
    resultado = condiciones(triaje(perspectiva=True), False)
    assert resultado["siempre"] is True
    assert resultado["hay_perspectiva"] is True
    assert resultado["color_suficiente"] is False


@pytest.mark.parametrize("color", [True, False])
def test_color_suficiente_se_lee_de_la_evidencia_de_luz_y_tono(color):
    assert color_suficiente([informe([]), informe_luz(color=color)]) is color


def test_sin_informe_de_luz_y_tono_falla():
    with pytest.raises(ValueError, match="luz y tono"):
        color_suficiente([informe([])])


# --- Orden por W ---


def test_orden_de_mas_a_menos_peso():
    assert orden_dimensiones(PESOS_ANIMAL) == [
        "espacio_aislamiento", "luz_tono", "composicion_espacial", "lineas_direccion"
    ]


def test_con_pesos_iguales_se_ordena_como_dimension():
    assert orden_dimensiones(UNIFORMES) == list(DIMENSIONES)


def test_un_empate_parcial_se_desempata_como_dimension():
    pesos = {
        "composicion_espacial": 0.2,
        "lineas_direccion": 0.3,
        "espacio_aislamiento": 0.2,
        "luz_tono": 0.3,
    }
    assert orden_dimensiones(pesos) == [
        "lineas_direccion", "luz_tono", "composicion_espacial", "espacio_aislamiento"
    ]


def test_los_hechos_siguen_el_orden_de_las_dimensiones():
    globales = [
        informe_luz([medida("luminosidad_media", 50.0)]),
        informe([medida("fuerza_convergencia", 2.5)]),
        informe([medida("d_equilibrio", 0.05)]),
    ]
    sujetos = informe([medida("espacio_negativo", 80.0)])
    resultado = consolidar(triaje("unico", ("el perro",), True), globales, sujetos)

    assert ids(resultado) == [
        "espacio_negativo", "luminosidad_media", "d_equilibrio", "fuerza_convergencia"
    ]
    assert [hecho.peso for hecho in resultado.hechos] == [0.32, 0.30, 0.24, 0.14]
    assert resultado.orden_dimensiones == orden_dimensiones(PESOS_ANIMAL)
    assert resultado.contexto == "animal"


def test_dentro_de_una_dimension_van_por_ficha_y_despues_por_sujeto():
    sujetos = informe([
        medida("d_centro", 0.2, sujeto=2),
        medida("d_tercios", 0.2, sujeto=2),
        medida("d_centro", 0.2, sujeto=1),
        medida("d_tercios", 0.2, sujeto=1),
    ])
    globales = [informe_luz(), informe([medida("d_equilibrio", 0.05)])]
    resultado = consolidar(triaje("varios", ("el perro", "el gato")), globales, sujetos)

    assert ids(resultado) == [
        "d_tercios_s1", "d_tercios_s2", "d_centro_s1", "d_centro_s2", "d_equilibrio"
    ]


# --- Destinos ---


def test_aplicable_y_valida_es_un_hecho_con_todo_lo_que_necesita_el_agente():
    metrica = medida("d_equilibrio", 0.1, detalle="hacia arriba")
    resultado = consolidar(triaje(), [informe_luz(), informe([metrica])])

    (hecho,) = resultado.hechos
    assert hecho.id == "d_equilibrio"
    assert hecho.dimension == "composicion_espacial"
    assert hecho.peso == 0.24
    assert hecho.regla == "equilibrio visual"
    assert hecho.que_mide.startswith("Distancia entre el centro del peso visual")
    assert hecho.sujeto is None
    assert hecho.etiqueta == metrica.etiqueta == "desplazado"
    assert hecho.detalle == "hacia arriba"
    assert hecho.cita == metrica.cita == "[d_equilibrio = 0,100]"
    assert resultado.no_medidas == [] and resultado.discrepancias == []


def test_las_metricas_de_un_sujeto_llevan_su_descripcion():
    sujetos = informe([medida("d_centro", 0.01, sujeto=1), medida("espacio_negativo", 80.0)])
    resultado = consolidar(triaje("unico", ("el perro",)), [informe_luz()], sujetos)

    assert {hecho.id: hecho.sujeto for hecho in resultado.hechos} == {
        "espacio_negativo": None,  # global, aunque salga de SAM
        "d_centro_s1": "el perro",
    }


def test_aplicable_y_no_valida_va_a_no_medidas_con_su_motivo():
    motivo = "Hay muy pocas líneas inclinadas para medir la convergencia."
    resultado = consolidar(
        triaje(perspectiva=True),
        [informe_luz(), informe([no_medida("fuerza_convergencia", motivo)])],
    )

    assert resultado.hechos == []
    (no_medida_,) = resultado.no_medidas
    assert no_medida_.ids == ["fuerza_convergencia"]
    assert no_medida_.regla == "perspectiva"
    assert no_medida_.dimension == "lineas_direccion"
    assert no_medida_.sujeto is None
    assert no_medida_.motivo == motivo


def test_no_aplicable_valida_y_con_la_etiqueta_mas_alta_es_una_discrepancia():
    resultado = consolidar(
        triaje(perspectiva=False), [informe_luz(), informe([medida("fuerza_convergencia", 3.5)])]
    )

    assert resultado.hechos == [] and resultado.no_medidas == []
    (discrepancia,) = resultado.discrepancias
    assert discrepancia.id == "fuerza_convergencia"
    assert discrepancia.condicion == "hay_perspectiva"
    assert discrepancia.etiqueta == "fuerte"
    assert discrepancia.cita == "[fuerza_convergencia = 3,5]"


@pytest.mark.parametrize(
    "metrica",
    [
        medida("fuerza_convergencia", 2.5),  # «clara»: no es la etiqueta más alta
        medida("fuerza_convergencia", 1.2),  # «débil»
        no_medida("fuerza_convergencia", "Hay muy pocas líneas inclinadas."),
    ],
    ids=["clara", "debil", "no_valida"],
)
def test_no_aplicable_y_sin_la_etiqueta_mas_alta_desaparece(metrica):
    resultado = consolidar(triaje(perspectiva=False), [informe_luz(), informe([metrica])])
    assert resultado.hechos == [] and resultado.no_medidas == [] and resultado.discrepancias == []


def test_aplicable_y_fuerte_es_un_hecho_y_no_una_discrepancia():
    resultado = consolidar(
        triaje(perspectiva=True), [informe_luz(), informe([medida("fuerza_convergencia", 3.5)])]
    )
    assert ids(resultado) == ["fuerza_convergencia"]
    assert resultado.discrepancias == []


def test_el_esquema_cromatico_con_color_es_un_hecho():
    globales = [informe_luz([medida("esquema_cromatico", "análogo", detalle="naranja")])]
    resultado = consolidar(triaje(), globales)
    assert ids(resultado) == ["esquema_cromatico"]
    assert resultado.hechos[0].cita == "[esquema_cromatico = análogo]"


# --- Lo no medido, agrupado ---


def test_mismo_motivo_de_la_misma_regla_y_sujeto_va_junto():
    colocacion = "El detector no reconoce este tipo de sujeto (el faro), así que no se pudo..."
    separacion = "El detector no reconoce este tipo de sujeto (el faro), así que no..."
    sujetos = informe([
        no_medida("d_tercios", colocacion, sujeto=1),
        no_medida("d_centro", colocacion, sujeto=1),
        no_medida("separacion_detalle", separacion, sujeto=1),
        no_medida("espacio_negativo", "No se pudo medir el espacio negativo."),
    ])
    resultado = consolidar(triaje("unico", ("el faro",)), [informe_luz()], sujetos)

    # Orden de animal: espacio y aislamiento antes que composición espacial
    assert [(n.regla, n.ids) for n in resultado.no_medidas] == [
        ("espacio negativo", ["espacio_negativo"]),
        ("separación sujeto-fondo", ["separacion_detalle_s1"]),
        ("colocación del sujeto", ["d_tercios_s1", "d_centro_s1"]),
    ]
    assert resultado.no_medidas[2].sujeto == "el faro"
    assert resultado.no_medidas[2].motivo == colocacion


def test_el_mismo_motivo_en_dos_sujetos_no_se_junta():
    motivo = "No se pudo recortar la silueta."
    sujetos = informe([
        no_medida("d_tercios", motivo, sujeto=1),
        no_medida("d_tercios", motivo, sujeto=2),
    ])
    resultado = consolidar(triaje("varios", ("el perro", "el gato")), [informe_luz()], sujetos)

    assert [(n.sujeto, n.ids) for n in resultado.no_medidas] == [
        ("el perro", ["d_tercios_s1"]),
        ("el gato", ["d_tercios_s2"]),
    ]


def test_motivos_distintos_de_la_misma_regla_no_se_juntan():
    sujetos = informe([
        no_medida("d_tercios", "Motivo uno.", sujeto=1),
        no_medida("d_centro", "Motivo dos.", sujeto=1),
    ])
    resultado = consolidar(triaje("unico", ("el perro",)), [informe_luz()], sujetos)
    assert [n.ids for n in resultado.no_medidas] == [["d_tercios_s1"], ["d_centro_s1"]]


# --- Guardas ---


def test_falla_si_hay_sujeto_y_falta_el_informe_de_sujetos():
    with pytest.raises(ValueError, match="falta el informe de sujetos"):
        consolidar(triaje("unico", ("el perro",)), [informe_luz()], None)


@pytest.mark.parametrize("organizacion", ["ninguno", "patron"])
def test_falla_si_no_hay_sujeto_y_llega_un_informe_de_sujetos(organizacion):
    with pytest.raises(ValueError, match="no eligió sujetos"):
        consolidar(triaje(organizacion), [informe_luz()], informe([]))


def test_falla_con_una_metrica_de_un_sujeto_que_el_triaje_no_eligio():
    sujetos = informe([medida("d_centro", 0.2, sujeto=2)])
    with pytest.raises(ValueError, match="d_centro_s2"):
        consolidar(triaje("unico", ("el perro",)), [informe_luz()], sujetos)


def test_falla_si_dos_informes_publican_la_misma_metrica():
    globales = [informe_luz(), informe([medida("d_equilibrio", 0.05)])]
    with pytest.raises(ValueError, match="d_equilibrio"):
        consolidar(triaje(), globales + [informe([medida("d_equilibrio", 0.06)])])


def test_falla_si_se_publica_el_esquema_sin_color_suficiente():
    globales = [informe_luz([medida("esquema_cromatico", "otro")], color=False)]
    with pytest.raises(ValueError, match="sin color suficiente"):
        consolidar(triaje(), globales)


# --- Una foto completa ---


def test_foto_con_un_sujeto_sin_caja_y_sin_perspectiva():
    """Como el faro de calibración: el sujeto aplica pero no se mide; la perspectiva no aplica."""
    globales = [
        informe_luz([
            medida("luminosidad_media", 70.0),
            medida("contraste", 20.0),
            medida("recorte_sombras", 0.0),
            medida("recorte_luces", 3.0),
            medida("esquema_cromatico", "complementario", detalle="naranja y azul"),
        ]),
        informe([medida("fuerza_convergencia", 2.0)]),  # «débil» y no aplica: desaparece
        informe([medida("d_equilibrio", 0.02)]),
    ]
    motivo = "El detector no reconoce este tipo de sujeto (el faro), así que no se pudo medir"
    sujetos = informe([
        no_medida("d_tercios", f"{motivo} su colocación.", sujeto=1),
        no_medida("d_centro", f"{motivo} su colocación.", sujeto=1),
        no_medida("separacion_detalle", f"{motivo} su separación del fondo.", sujeto=1),
        no_medida("espacio_negativo", f"{motivo} el espacio negativo."),
    ])
    resultado = consolidar(
        triaje("unico", ("el faro",)), globales, sujetos, pesos={
            "composicion_espacial": 0.24,
            "lineas_direccion": 0.19,
            "espacio_aislamiento": 0.22,
            "luz_tono": 0.35,
        },  # paisaje
    )

    assert ids(resultado) == [
        "luminosidad_media", "contraste", "recorte_sombras", "recorte_luces",
        "esquema_cromatico", "d_equilibrio",
    ]
    assert [n.ids for n in resultado.no_medidas] == [
        ["d_tercios_s1", "d_centro_s1"], ["espacio_negativo"], ["separacion_detalle_s1"]
    ]
    assert resultado.discrepancias == []
