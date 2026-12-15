"""Tests de la hoja de juicio de los textos (E5–E8) y del determinismo de las herramientas."""

from itertools import count
from pathlib import Path

import cv2
import determinismo
import numpy as np
import pytest
from anotar import RAIZ, FotoAnotada, SujetoAnotado
from ejecutar_lote import Lote, ResultadoFoto
from hoja_juicio import (
    COLUMNAS_OBSERVACIONES,
    COLUMNAS_PARRAFOS,
    OBSERVACIONES,
    PARRAFOS,
    TextosFoto,
    calcular,
    crear_hoja,
    fotos_a_juzgar,
    leer_pestana,
    respuestas,
    texto_medidas,
)
from openpyxl import load_workbook
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.consolidar import Consolidacion, Hecho
from tfg_multiagente_composicion_fotografica.critica import Critica, Parrafo, ResultadoCritica
from tfg_multiagente_composicion_fotografica.informe import FOTO
from tfg_multiagente_composicion_fotografica.observaciones import (
    Observacion,
    Observaciones,
    ResultadoObservaciones,
)
from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja


def hecho(id_: str, cita: str, etiqueta: str, detalle=None, sujeto=None) -> Hecho:
    return Hecho(
        id=id_, dimension="luz_tono", peso=0.37, regla="r", que_mide=f"qué mide {id_}",
        sujeto=sujeto, etiqueta=etiqueta, detalle=detalle, cita=cita,
    )


HECHOS = [
    hecho("contraste", "[contraste = 12,1]", "bajo"),
    hecho("esquema_cromatico", "[esquema_cromatico = otro]", "otro", detalle="azul y rojo"),
    hecho("d_centro_s1", "[d_centro_s1 = 0,020]", "centrado", sujeto="el perro"),
]


def textos(foto: str, carpeta: Path, n_observaciones: int = 2) -> TextosFoto:
    parrafos = [
        Parrafo(dimension="luz_tono", texto="Contraste bajo [contraste = 12,1]."),
        Parrafo(dimension="composicion_espacial", texto="El perro centrado [d_centro_s1 = 0,020]."),
    ]
    observaciones = [
        Observacion(aspecto=aspecto, texto=f"Texto de {aspecto}.")
        for aspecto in ("luz", "planos", "ritmo")[:n_observaciones]
    ]
    return TextosFoto(
        foto=foto,
        carpeta=carpeta,
        critica=ResultadoCritica(
            critica=Critica(parrafos=parrafos), intentos=[], version_prompt="x"
        ),
        consolidacion=Consolidacion.model_construct(hechos=HECHOS),
        observaciones=ResultadoObservaciones(
            observaciones=Observaciones(observaciones=observaciones), intentos=[],
            version_prompt="x",
        ),
    )


@pytest.fixture
def hoja(tmp_path):
    carpeta = tmp_path / "ejecucion"
    carpeta.mkdir()
    cv2.imwrite(str(carpeta / FOTO), np.full((60, 90, 3), 128, np.uint8))
    ruta = tmp_path / "juicio.xlsx"
    crear_hoja([textos("f001", carpeta), textos("f002", carpeta, n_observaciones=0)], ruta)
    return ruta


# --- Crear la hoja ---


def test_medidas_de_un_parrafo_son_las_que_cita():
    texto = texto_medidas("Sin color [esquema_cromatico = otro].", Consolidacion.model_construct(
        hechos=HECHOS))
    assert texto == (
        "[esquema_cromatico = otro] lectura: otro; detalle: azul y rojo; "
        "qué mide: qué mide esquema_cromatico"
    )


def test_medida_de_un_sujeto_lleva_su_descripcion():
    texto = texto_medidas("[d_centro_s1 = 0,020]", Consolidacion.model_construct(hechos=HECHOS))
    assert "sujeto: el perro" in texto


def test_hoja_con_una_fila_por_parrafo_y_por_observacion(hoja):
    libro = load_workbook(hoja)
    parrafos, observaciones = libro[PARRAFOS], libro[OBSERVACIONES]
    assert [c.value for c in parrafos[1]] == COLUMNAS_PARRAFOS
    assert [c.value for c in observaciones[1]] == COLUMNAS_OBSERVACIONES
    assert [fila[0] for fila in parrafos.iter_rows(min_row=2, values_only=True)] == [
        "f001", "f001", "f002", "f002",
    ]
    assert parrafos.cell(2, 2).value == "Luz y tono"
    assert parrafos.cell(2, 4).value.startswith("[contraste = 12,1] lectura: bajo")
    # f002 no tiene observaciones: solo las dos de f001, cada una con la foto limpia
    assert observaciones.max_row == 3
    assert len(observaciones._images) == 2
    assert observaciones.cell(2, 3).value == "Luz"
    assert "dirección y calidad de la luz" in observaciones.cell(2, 4).value


def test_hoja_sin_pesos_w(hoja):
    libro = load_workbook(hoja)
    textos_hoja = [str(c) for h in libro for f in h.iter_rows(values_only=True) for c in f]
    assert not any("0,37" in t or "0.37" in t for t in textos_hoja)


def test_hoja_con_desplegables_de_si_o_no(hoja):
    libro = load_workbook(hoja)
    for pestana, columnas in ((PARRAFOS, "E2:E5 F2:F5"), (OBSERVACIONES, "F2:F3 G2:G3")):
        [validacion] = libro[pestana].data_validations.dataValidation
        assert validacion.formula1 == '"si,no"'
        assert str(validacion.sqref) == columnas


def test_muestra_sorteada_con_semilla_y_en_orden():
    lote = Lote(nombre="x", conjunto="calibracion", fotos=[
        ResultadoFoto(foto=f"f{n:03d}", completa=n != 4, carpeta=f"c{n}" if n != 4 else None,
                      error=None, errores_api=[])
        for n in range(1, 11)
    ])
    muestra = fotos_a_juzgar(lote, 5)
    assert muestra == fotos_a_juzgar(lote, 5)  # misma semilla, misma muestra
    assert [f for f, _ in muestra] == sorted(f for f, _ in muestra)
    assert "f004" not in [f for f, _ in muestra]  # solo ejecuciones completas
    assert len(fotos_a_juzgar(lote, None)) == 9
    assert fotos_a_juzgar(lote, None)[0][1] == RAIZ / "c1"


# --- Leer el juicio ---


def test_juicio_incompleto_da_errores(hoja):
    filas = leer_pestana(load_workbook(hoja)[PARRAFOS])
    _, errores = respuestas(filas, PARRAFOS)
    assert len(errores) == 8  # 4 párrafos × 2 preguntas
    assert errores[0] == "Parrafos, fila 2 (f001): falta c1_respeta_lectura"


def test_juicio_completo_se_lee(hoja):
    libro = load_workbook(hoja)
    pagina = libro[OBSERVACIONES]
    for fila, (c3, e8) in enumerate((("No", "Sí"), ("si", "no")), start=2):
        pagina.cell(fila, COLUMNAS_OBSERVACIONES.index("c3_toca_regla_medida") + 1, c3)
        pagina.cell(fila, COLUMNAS_OBSERVACIONES.index("e8_se_ve") + 1, e8)
    libro.save(hoja)
    leidas, errores = respuestas(leer_pestana(load_workbook(hoja)[OBSERVACIONES]), OBSERVACIONES)
    assert errores == []
    assert [(o["c3_toca_regla_medida"], o["e8_se_ve"]) for o in leidas] == [
        (False, True), (True, False),
    ]


def test_e7_es_un_maximo():
    parrafos = [{"c1_respeta_lectura": True, "c2_solo_medido": True}] * 10
    sin_solape = [{"c3_toca_regla_medida": False, "e8_se_ve": True}] * 20
    resultado = calcular(parrafos, sin_solape[:17] + [{"c3_toca_regla_medida": True,
                                                       "e8_se_ve": True}] * 3)
    assert resultado["E7_toca_regla_medida"]["valor"] == 0.15
    assert resultado["E7_toca_regla_medida"]["cumple"] is True  # 15 % justo: cumple
    resultado = calcular(parrafos, sin_solape[:16] + [{"c3_toca_regla_medida": True,
                                                       "e8_se_ve": False}] * 4)
    assert resultado["E7_toca_regla_medida"]["cumple"] is False
    assert resultado["E8_se_ve"]["valor"] == 0.8
    assert resultado["E8_se_ve"]["cumple"] is True
    assert resultado["E5_respeta_lectura"]["cumple"] is True


# --- Determinismo ---


def test_sujetos_de_la_anotacion():
    caja = Caja(numero=2, x1=0.1, y1=0.2, x2=0.5, y2=0.9, clase="dog", confianza=0.9)
    anotada = FotoAnotada(
        foto="f001", organizacion="varios", hay_perspectiva=False, notas="",
        sujetos=[
            SujetoAnotado(cajas=[caja], descripcion="el perro", papel="principal",
                          mascara_correcta=True),
            SujetoAnotado(cajas=[], descripcion="el faro", papel="secundario",
                          mascara_correcta=None),
        ],
    )
    sujetos = determinismo.sujetos_anotados(anotada)
    assert [(s.descripcion, len(s.cajas)) for s in sujetos] == [("el perro", 1), ("el faro", 0)]
    assert sujetos[0].cajas[0].x2 == 0.5
    assert "sujetos" in determinismo.herramientas(anotada)
    sin_sujeto = anotada.model_copy(update={"organizacion": "ninguno", "sujetos": []})
    assert "sujetos" not in determinismo.herramientas(sin_sujeto)


class Informe(BaseModel):
    valor: float


def test_distintas_detecta_un_informe_que_cambia(monkeypatch):
    contador = count()
    monkeypatch.setattr(determinismo, "herramientas", lambda anotada: {
        "estable": lambda ruta: Informe(valor=1.0),
        "inestable": lambda ruta: Informe(valor=next(contador)),
    })
    assert determinismo.distintas(None, "f001.jpg") == ["inestable"]
