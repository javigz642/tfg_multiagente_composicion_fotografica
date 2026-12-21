"""Tests de las tablas de la memoria (tablas_memoria.py), con resultados sintéticos."""

import csv

import pytest
from hoja_juicio import COLUMNAS_OBSERVACIONES, COLUMNAS_PARRAFOS, OBSERVACIONES, PARRAFOS
from openpyxl import Workbook
from tablas_memoria import (
    MARKDOWN,
    Tabla,
    cifra,
    comprobar_juicio,
    diferencia_d9,
    escribir,
    intervalo,
    kappa_texto,
    leer_juicio_hoja,
    nombre_variacion,
    proporcion_texto,
    tabla_aspectos,
    tabla_criterios,
    tabla_organizacion,
    tabla_parrafos,
    valor_d9,
)


def prop(aciertos: int, n: int, cumple: bool | None = None) -> dict:
    return {"n": n, "aciertos": aciertos, "valor": aciertos / n, "intervalo": [0.5, 0.9],
            "cumple": cumple}


def kappa(valor: float) -> dict:
    return {"n": 99, "kappa": valor, "intervalo": [valor - 0.1, 1.0], "cumple": True}


def analisis() -> dict:
    return {
        "E1_perspectiva": kappa(0.8958),
        "E2_hay_sujeto": kappa(0.9552),
        "E3_sujeto_correcto": prop(53, 56, True),
        "E4_precision_fiable": prop(53, 58, True),
        "E9_completas": prop(99, 100, True),
        "D1_organizacion": {
            "matriz": {
                a: {s: (3 if a == s else 0) for s in ("ninguno", "unico", "grupo", "varios",
                                                     "patron")}
                for a in ("ninguno", "unico", "grupo", "varios", "patron")
            } | {"grupo": {"ninguno": 0, "unico": 2, "grupo": 1, "varios": 0, "patron": 0}},
            "acuerdo_exacto": prop(13, 15),
        },
        "D4_observaciones": {"aspectos": {"luz": 2, "planos": 2, "ritmo": 1}},
    }


def juicio() -> dict:
    return {
        "E5_respeta_lectura": prop(2, 3, True),
        "E6_solo_medido": prop(3, 3, True),
        "E7_toca_regla_medida": prop(2, 5, False),
        "E8_se_ve": prop(4, 5, True),
    }


DETERMINISMO = {"fotos": 100, "identicas": 100, "valor": 1.0, "cumple": True}


# --- Formato ---


@pytest.mark.parametrize(
    ("valor", "decimales", "esperado"),
    [
        (7.55, 1, "7,6"),  # en coma flotante es 7,5499…: el formato de Python daría 7,5
        (4.05, 1, "4,1"),
        (0.8958, 2, "0,90"),
        (1.0, 2, "1,00"),
        (0.0036416, 4, "0,0036"),
        (-0.039, 2, "−0,04"),
    ],
)
def test_cifra_redondea_la_mitad_hacia_arriba_con_coma(valor, decimales, esperado):
    assert cifra(valor, decimales) == esperado


def test_intervalo_y_proporcion():
    dato = {"n": 56, "aciertos": 53, "valor": 53 / 56, "intervalo": [0.8539, 0.9816]}
    assert intervalo(dato) == "[0,85; 0,98]"
    assert proporcion_texto(dato) == "0,95 (53 de 56)"
    assert intervalo({"intervalo": None}) == "—"


def test_kappa_texto():
    assert kappa_texto({"kappa": 0.8958, "n": 99}) == "κ = 0,90 (n = 99)"


def test_nombre_variacion():
    assert nombre_variacion("composicion_espacial -0,05") == "Composición espacial −0,05"
    assert nombre_variacion("luz_tono +0,05") == "Luz y tono +0,05"


# --- Tablas ---


def test_criterios_e7_es_un_maximo_y_no_cumple():
    tabla = tabla_criterios(analisis(), analisis(), juicio(), DETERMINISMO, DETERMINISMO)
    e7 = next(f for f in tabla.filas if f[0] == "E7")
    assert e7[2:6] == ["0,40 (2 de 5)", "[0,50; 0,90]", "≤ 0,15", "No"]
    assert e7[6] == "—"  # el juicio no tiene ensayo
    assert next(f for f in tabla.filas if f[0] == "E1")[4] == "κ ≥ 0,61"
    assert len(tabla.filas) == 10  # E1–E8 y E9 dos veces
    assert all(len(f) == len(tabla.cabecera) for f in tabla.filas)


def test_organizacion_suma_filas_y_columnas():
    tabla = tabla_organizacion(analisis())
    grupo = next(f for f in tabla.filas if f[0] == "Grupo")
    assert grupo == ["Grupo", "0", "2", "1", "0", "0", "3"]
    total = tabla.filas[-1]
    assert total == ["Total", "3", "5", "1", "3", "3", "15"]
    assert "0,87 (13 de 15)" in tabla.nota


def observacion(aspecto: str, toca: bool, se_ve: bool) -> dict:
    return {"aspecto": aspecto, "c3_toca_regla_medida": toca, "e8_se_ve": se_ve}


OBSERVACIONES_JUZGADAS = [
    observacion("Luz", True, True),
    observacion("Luz", True, True),
    observacion("Planos", False, True),
    observacion("Planos", False, False),
    observacion("Ritmo", False, True),
]


def test_aspectos_de_mas_a_menos_frecuente_con_total():
    tabla = tabla_aspectos(OBSERVACIONES_JUZGADAS, analisis(), juicio())
    # luz y planos empatan con 2: van en el orden de NOMBRES_ASPECTOS (planos antes que luz)
    assert [f[0] for f in tabla.filas] == ["Planos", "Luz", "Ritmo", "Total"]
    assert tabla.filas[1] == ["Luz", "2", "2 de 2 (1,00)", "2 de 2 (1,00)"]
    assert tabla.filas[-1] == ["Total", "5", "2 de 5 (0,40)", "4 de 5 (0,80)"]


def test_aspectos_falla_si_la_hoja_no_cuadra_con_el_analisis():
    with pytest.raises(ValueError, match="Ritmo"):
        tabla_aspectos(OBSERVACIONES_JUZGADAS[:-1], analisis(), juicio())


def parrafo(dimension: str, c1: bool, c2: bool) -> dict:
    return {"dimension": dimension, "c1_respeta_lectura": c1, "c2_solo_medido": c2}


def test_parrafos_por_dimension_en_el_orden_de_las_dimensiones():
    parrafos = [parrafo("Luz y tono", True, True), parrafo("Composición espacial", False, True),
                parrafo("Luz y tono", True, True)]
    tabla = tabla_parrafos(parrafos, juicio())
    assert [f[0] for f in tabla.filas] == ["Composición espacial", "Luz y tono", "Total"]
    assert tabla.filas[0] == ["Composición espacial", "1", "0 de 1 (0,00)", "1 de 1 (1,00)"]


def test_parrafos_falla_con_una_dimension_desconocida():
    with pytest.raises(ValueError, match="dimensión desconocida"):
        tabla_parrafos([parrafo("Otra cosa", True, True)], juicio())


def test_comprobar_juicio_falla_si_la_hoja_no_da_lo_mismo_que_el_json():
    parrafos = [parrafo("Luz y tono", True, True)] * 2 + [parrafo("Luz y tono", False, True)]
    observaciones = OBSERVACIONES_JUZGADAS
    comprobar_juicio(parrafos, observaciones, juicio())  # 2, 3, 2 y 4: coincide
    with pytest.raises(ValueError, match="E8_se_ve"):
        comprobar_juicio(parrafos, observaciones[:-1], juicio())


def test_d9_aciertos_de_sujeto_sin_total_y_diferencias_con_signo():
    modelo = {"fotos": 20, "aciertos_sujeto": 9, "acuerdo_perspectiva": 19, "parrafos": 56,
              "parrafos_c1_y_c2": 53 / 56}
    assert valor_d9(modelo, "aciertos_sujeto") == "9"
    assert valor_d9(modelo, "acuerdo_perspectiva") == "19 de 20"
    assert valor_d9(modelo, "parrafos_c1_y_c2") == "0,95 (53 de 56)"
    assert diferencia_d9({"diferencia": 1}, "acuerdo_perspectiva") == "+1"
    assert diferencia_d9({"diferencia": 0}, "aciertos_sujeto") == "0"
    assert diferencia_d9({"diferencia": -0.039}, "parrafos_c1_y_c2") == "−0,04"


# --- Lectura de la hoja y escritura ---


def test_leer_juicio_hoja_guarda_la_dimension_y_el_aspecto(tmp_path):
    libro = Workbook()
    parrafos = libro.active
    parrafos.title = PARRAFOS
    parrafos.append(COLUMNAS_PARRAFOS)
    parrafos.append(["f001", "Luz y tono", "texto", "medidas", "si", "no", None])
    observaciones = libro.create_sheet(OBSERVACIONES)
    observaciones.append(COLUMNAS_OBSERVACIONES)
    observaciones.append(["f001", None, "Luz", "definición", "texto", "si", "si", "nota"])
    ruta = tmp_path / "juicio.xlsx"
    libro.save(ruta)
    leidos_p, leidas_o = leer_juicio_hoja(ruta)
    assert leidos_p[0]["dimension"] == "Luz y tono"
    assert leidos_p[0]["c2_solo_medido"] is False
    assert leidas_o[0]["aspecto"] == "Luz"
    assert leidas_o[0]["c3_toca_regla_medida"] is True


def test_leer_juicio_hoja_falla_si_falta_una_respuesta(tmp_path):
    libro = Workbook()
    parrafos = libro.active
    parrafos.title = PARRAFOS
    parrafos.append(COLUMNAS_PARRAFOS)
    parrafos.append(["f001", "Luz y tono", "texto", "medidas", "si", None, None])
    libro.create_sheet(OBSERVACIONES).append(COLUMNAS_OBSERVACIONES)
    ruta = tmp_path / "juicio.xlsx"
    libro.save(ruta)
    with pytest.raises(ValueError, match="por completar"):
        leer_juicio_hoja(ruta)


def test_escribir_csv_para_excel_y_markdown(tmp_path):
    tabla = Tabla("01_prueba", "Una prueba", ["A", "B"], [["x", "0,95"], ["y", "[0,1; 0,2]"]],
                  "prueba.json", "Una nota.")
    escribir([tabla], tmp_path)
    contenido = (tmp_path / "01_prueba.csv").read_bytes()
    assert contenido.startswith(b"\xef\xbb\xbf")  # BOM: Excel lee bien las tildes
    with open(tmp_path / "01_prueba.csv", encoding="utf-8-sig", newline="") as f:
        assert list(csv.reader(f, delimiter=";")) == [["A", "B"], ["x", "0,95"],
                                                      ["y", "[0,1; 0,2]"]]
    markdown = (tmp_path / MARKDOWN).read_text(encoding="utf-8")
    assert "## Tabla 1. Una prueba" in markdown
    assert "| y | [0,1; 0,2] |" in markdown
    assert "Una nota." in markdown


def test_escribir_falla_si_una_fila_no_tiene_el_ancho_de_la_cabecera(tmp_path):
    tabla = Tabla("01_mal", "Mal", ["A", "B"], [["x"]], "prueba.json")
    with pytest.raises(ValueError, match="01_mal"):
        escribir([tabla], tmp_path)
