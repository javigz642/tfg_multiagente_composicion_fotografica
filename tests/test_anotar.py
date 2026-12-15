"""Tests de las hojas de anotación: lectura de celdas, coherencia, hojas e importación."""

import numpy as np
import pytest
from anotar import (
    CALIBRACION,
    COLUMNAS,
    COLUMNAS_MASCARAS,
    CONJUNTOS,
    TEST,
    CajasDetectadas,
    a_jpeg,
    asignar_mascaras,
    construir_foto,
    crear_hoja,
    crear_hoja_mascaras,
    esta_pendiente,
    leer_anotacion,
    leer_hoja,
    leer_hoja_mascaras,
    leer_numeros_cajas,
    leer_primera_pasada,
    normalizar,
    resumen,
    texto_celda,
    validar_fila,
)
from openpyxl import load_workbook

from tfg_multiagente_composicion_fotografica.tools.deteccion import Caja

N_CAJAS = 4
CAJAS = [
    Caja(numero=n, x1=0.1 * n, y1=0.1, x2=0.1 * n + 0.05, y2=0.5, clase="dog", confianza=0.9)
    for n in range(1, N_CAJAS + 1)
]


def fila(**campos) -> dict:
    """Una fila de la hoja de sujetos con perspectiva «no» y lo que se indique."""
    return {"organizacion": "unico", "perspectiva": "no", **campos}


def sujeto(n: int, cajas, descripcion: str = "el perro", papel=None) -> dict:
    """Las columnas del sujeto n (s1, s2…)."""
    return {f"s{n}_cajas": cajas, f"s{n}_descripcion": descripcion, f"s{n}_papel": papel}


def errores(fila_hoja: dict) -> list[str]:
    return validar_fila(fila_hoja, N_CAJAS)


def imagen(ancho: int = 60, alto: int = 40):
    """Una imagen pequeña ya comprimida para la hoja."""
    return a_jpeg(np.full((alto, ancho, 3), 128, dtype=np.uint8))


# --- Lectura de las celdas ---


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("2", [2]), ("2,5", [2, 5]), ("2, 5", [2, 5]), ("2;5", [2, 5]), ("1 3 4", [1, 3, 4]),
     ("sin caja", []), ("Sin caja", []), ("  SIN CAJA ", [])],
)
def test_leer_numeros_cajas(texto, esperado):
    assert leer_numeros_cajas(texto) == esperado


@pytest.mark.parametrize("texto", ["", "2.5", "dos", "-1", "2,x"])
def test_leer_numeros_cajas_rechaza_lo_que_no_entiende(texto):
    with pytest.raises(ValueError, match="no es una lista de cajas"):
        leer_numeros_cajas(texto)


def test_texto_celda():
    assert texto_celda(None) == ""
    assert texto_celda(2) == "2"
    assert texto_celda(2.0) == "2"  # la hoja guardó un número entero
    assert texto_celda(2.5) == "2.5"  # «2,5» convertido en número: no vale como cajas
    assert texto_celda("  el perro ") == "el perro"


def test_normalizar_quita_tildes_y_mayusculas():
    assert normalizar("Único") == "unico"
    assert normalizar("SÍ") == "si"
    assert normalizar("patrón") == "patron"
    assert normalizar(None) == ""


def test_fila_pendiente():
    assert esta_pendiente({})
    assert esta_pendiente({"organizacion": None, "perspectiva": "si"})
    assert not esta_pendiente(fila())


# --- Coherencia: filas válidas ---


@pytest.mark.parametrize(
    "fila_hoja",
    [
        fila(organizacion="ninguno"),
        fila(organizacion="patron", perspectiva="si"),
        fila(**sujeto(1, "2")),
        fila(**sujeto(1, "sin caja", "el faro")),
        fila(**sujeto(1, "2", papel="principal")),
        fila(organizacion="grupo", **sujeto(1, "1,3", "la pareja")),
        fila(organizacion="grupo", **sujeto(1, "sin caja", "la bandada")),
        fila(organizacion="varios", **sujeto(1, "1", papel="principal"),
             **sujeto(2, "3", "el gato", "secundario")),
        fila(organizacion="varios", **sujeto(1, "1", papel="principal"),
             **sujeto(2, "sin caja", "el árbol", "principal"),
             **sujeto(3, "4", "el niño", "secundario")),
        fila(organizacion="Único", perspectiva="Sí", **sujeto(1, 2)),  # tildes y número
    ],
)
def test_filas_coherentes(fila_hoja):
    assert errores(fila_hoja) == []


# --- Coherencia: filas con errores ---


@pytest.mark.parametrize(
    ("fila_hoja", "mensaje"),
    [
        (fila(organizacion="unos"), "organización «unos»"),
        (fila(organizacion="ninguno", perspectiva=None), "perspectiva"),
        (fila(organizacion="ninguno", **sujeto(1, "2")), "no hay sujetos"),
        (fila(organizacion="patron", **sujeto(1, "sin caja")), "no hay sujetos"),
        (fila(), "un solo sujeto"),
        (fila(**sujeto(1, "1"), **sujeto(2, "2")), "un solo sujeto"),
        (fila(**sujeto(1, "1,2")), "cada sujeto es una caja"),
        (fila(organizacion="grupo", **sujeto(1, "2")), "un grupo son 2 cajas o más"),
        (fila(organizacion="varios", **sujeto(1, "1", papel="principal")), "de 2 a 3 sujetos"),
        (fila(organizacion="varios", **sujeto(1, "1", papel="principal"), **sujeto(2, "2")),
         "cada sujeto lleva su papel"),
        (fila(organizacion="varios", **sujeto(1, "1", papel="secundario"),
              **sujeto(2, "2", papel="secundario")), "al menos un sujeto es principal"),
        (fila(**sujeto(1, "2", papel="secundario")), "el sujeto es principal"),
        (fila(**sujeto(1, "2", papel="jefe")), "papel «jefe»"),
        (fila(**sujeto(1, "5")), "no existe la 5"),
        (fila(**sujeto(1, "0")), "no existe la 0"),
        (fila(organizacion="grupo", **sujeto(1, "2,2")), "la caja 2 está repetida"),
        (fila(organizacion="varios", **sujeto(1, "2", papel="principal"),
              **sujeto(2, "2", papel="secundario")), "la caja 2 está repetida"),
        (fila(**sujeto(1, "2", descripcion=None)), "falta la descripción"),
        (fila(**sujeto(1, None)), "faltan las cajas"),
        (fila(**sujeto(1, "2.5")), "no es una lista de cajas"),
        (fila(organizacion="varios", **sujeto(1, "1", papel="principal"),
              **sujeto(3, "2", papel="secundario")), "sin dejar huecos"),
    ],
)
def test_filas_incoherentes(fila_hoja, mensaje):
    encontrados = errores(fila_hoja)
    assert any(mensaje in e for e in encontrados), encontrados


# --- Construcción de la anotación ---


def test_construir_foto_con_coordenadas_de_las_cajas():
    anotada = construir_foto(
        "f001",
        fila(organizacion="Grupo", perspectiva="Sí", notas=" en la playa ",
             **sujeto(1, "3, 1", "la pareja")),
        CAJAS,
    )
    assert anotada.organizacion == "grupo"
    assert anotada.hay_perspectiva is True
    assert anotada.notas == "en la playa"
    [s1] = anotada.sujetos
    assert [c.numero for c in s1.cajas] == [3, 1]  # en el orden anotado
    assert s1.cajas[0] == CAJAS[2]  # con sus coordenadas, clase y confianza
    assert s1.papel == "principal"  # sin papel en «grupo», es principal
    assert s1.mascara_correcta is None  # hasta la segunda pasada


def test_construir_foto_varios():
    anotada = construir_foto(
        "f001",
        fila(organizacion="varios", **sujeto(1, "1", papel="principal"),
             **sujeto(2, "sin caja", "el faro", "secundario")),
        CAJAS,
    )
    assert [s.descripcion for s in anotada.sujetos] == ["el perro", "el faro"]
    assert [s.papel for s in anotada.sujetos] == ["principal", "secundario"]
    assert anotada.sujetos[1].cajas == []


def test_construir_foto_sin_sujetos():
    anotada = construir_foto("f001", fila(organizacion="patron", perspectiva="no"), CAJAS)
    assert anotada.sujetos == []
    assert anotada.hay_perspectiva is False


def test_primera_pasada_informa_de_pendientes_y_errores():
    cajas = CajasDetectadas(confianza_min=0.2, fotos={"f001": CAJAS, "f002": [], "f003": []})
    filas = {"f001": fila(**sujeto(1, "2")), "f002": fila(organizacion="unos")}
    anotadas, encontrados = leer_primera_pasada(cajas, filas)
    assert [a.foto for a in anotadas] == ["f001"]
    assert len(encontrados) == 2
    assert encontrados[0].startswith("f002: organización")
    assert encontrados[1] == "f003: sin anotar"


# --- Segunda pasada: máscara correcta ---


def anotadas_de_prueba():
    """f001 con un sujeto con caja y otro sin caja; f002 sin sujetos."""
    return [
        construir_foto(
            "f001",
            fila(organizacion="varios", **sujeto(1, "2", papel="principal"),
                 **sujeto(2, "sin caja", "el faro", "secundario")),
            CAJAS,
        ),
        construir_foto("f002", fila(organizacion="ninguno"), CAJAS),
    ]


def test_asignar_mascaras():
    anotadas = anotadas_de_prueba()
    filas = {("f001", "s1"): {"cajas": "2", "mascara_correcta": "No"}}
    assert asignar_mascaras(anotadas, filas) == []
    assert anotadas[0].sujetos[0].mascara_correcta is False
    assert anotadas[0].sujetos[1].mascara_correcta is None  # sin caja: no hay máscara


def test_asignar_mascaras_exige_la_marca():
    filas = {("f001", "s1"): {"cajas": "2", "mascara_correcta": None}}
    encontrados = asignar_mascaras(anotadas_de_prueba(), filas)
    assert encontrados == ["f001 s1: falta «máscara correcta» (si o no)"]


def test_asignar_mascaras_detecta_hojas_desincronizadas():
    falta = asignar_mascaras(anotadas_de_prueba(), {})
    assert "no coincide con la hoja de máscaras" in falta[0]
    otras_cajas = {("f001", "s1"): {"cajas": "3", "mascara_correcta": "si"}}
    assert "no coincide" in asignar_mascaras(anotadas_de_prueba(), otras_cajas)[0]
    sobra = {
        ("f001", "s1"): {"cajas": "2", "mascara_correcta": "si"},
        ("f002", "s1"): {"cajas": "1", "mascara_correcta": "si"},
    }
    assert asignar_mascaras(anotadas_de_prueba(), sobra) == [
        "f002 s1: sobra en la hoja de máscaras"
    ]


def test_resumen():
    anotadas = anotadas_de_prueba()
    asignar_mascaras(anotadas, {("f001", "s1"): {"cajas": "2", "mascara_correcta": "si"}})
    datos = resumen(anotadas)
    assert datos["fotos"] == 2
    assert datos["organizacion"]["varios"] == 1
    assert datos["organizacion"]["ninguno"] == 1
    assert datos["sujetos"] == 2
    assert datos["sujetos_sin_caja"] == 1
    assert datos["hay_perspectiva"] == 0
    assert datos["mascaras_correctas"] == "1 de 1"


# --- Las hojas ---


@pytest.fixture
def hoja(tmp_path):
    cajas = CajasDetectadas(confianza_min=0.2, fotos={"f001": CAJAS, "f003": []})
    imagenes = {"f001": (imagen(), imagen()), "f003": (imagen(40, 60), imagen(40, 60))}
    ruta = tmp_path / "sujetos.xlsx"
    crear_hoja(cajas, imagenes, ruta)
    return ruta


def test_hoja_tiene_una_fila_por_foto(hoja):
    filas = leer_hoja(hoja)
    assert list(filas) == ["f001", "f003"]
    assert filas["f001"]["n_cajas"] == N_CAJAS
    assert filas["f003"]["n_cajas"] == 0
    assert all(esta_pendiente(f) for f in filas.values())


def test_hoja_lleva_las_dos_imagenes_de_cada_foto(hoja):
    pagina = load_workbook(hoja).active
    assert len(pagina._images) == 4
    celdas = sorted((i.anchor._from.row, i.anchor._from.col) for i in pagina._images)
    limpia, cajas = COLUMNAS.index("foto_limpia"), COLUMNAS.index("foto_cajas")
    assert celdas == [(1, limpia), (1, cajas), (2, limpia), (2, cajas)]  # desde 0


def validaciones(pagina) -> dict[str, object]:
    """Las listas desplegables de la hoja, por sus opciones."""
    return {v.formula1: v for v in pagina.data_validations.dataValidation}


def test_hoja_desplegables_y_cajas_como_texto(hoja):
    pagina = load_workbook(hoja).active
    assert [c.value for c in pagina[1]] == COLUMNAS
    opciones = validaciones(pagina)
    assert '"ninguno,unico,grupo,varios,patron"' in opciones
    assert '"si,no"' in opciones
    assert '"principal,secundario"' in opciones
    assert opciones['"si,no"'].errorStyle in (None, "stop")  # rechaza otro valor
    assert pagina.cell(2, COLUMNAS.index("s1_cajas") + 1).number_format == "@"


def celdas_de(validacion) -> set[str]:
    return {str(rango) for rango in validacion.sqref.ranges}


def test_hoja_desplegable_de_cajas_con_las_de_cada_foto(hoja):
    pagina = load_workbook(hoja).active
    opciones = validaciones(pagina)
    con_cajas = opciones['"sin caja,1,2,3,4"']  # f001, fila 2, con 4 cajas
    sin_cajas = opciones['"sin caja"']  # f003, fila 3, sin cajas
    letras = [pagina.cell(1, COLUMNAS.index(f"s{n}_cajas") + 1).column_letter for n in (1, 2, 3)]
    assert celdas_de(con_cajas) == {f"{letra}2" for letra in letras}
    assert celdas_de(sin_cajas) == {f"{letra}3" for letra in letras}
    # Otro valor solo avisa: un grupo se escribe «2,5»
    assert con_cajas.errorStyle == "warning"
    assert con_cajas.showErrorMessage


def test_hoja_anotada_se_lee(hoja):
    libro = load_workbook(hoja)
    pagina = libro.active
    valores = {"organizacion": "grupo", "perspectiva": "si", "s1_cajas": "1,2",
               "s1_descripcion": "la pareja"}
    for nombre, valor in valores.items():
        pagina.cell(2, COLUMNAS.index(nombre) + 1, valor)
    libro.save(hoja)

    fila_leida = leer_hoja(hoja)["f001"]
    assert validar_fila(fila_leida, N_CAJAS) == []
    anotada = construir_foto("f001", fila_leida, CAJAS)
    assert [c.numero for c in anotada.sujetos[0].cajas] == [1, 2]


def test_conjuntos_no_comparten_ficheros():
    assert set(CONJUNTOS.values()) == {CALIBRACION, TEST}
    assert set(CALIBRACION).isdisjoint(TEST)
    assert TEST.fotos.name == "test"
    assert TEST.anotacion.name == "anotacion_test.json"


def test_anotacion_de_calibracion_se_sigue_leyendo():
    """La anotación ya escrita de calibración se lee con los modelos de ahora."""
    if not CALIBRACION.anotacion.is_file():
        pytest.skip("no está la anotación de calibración")
    anotacion = leer_anotacion(CALIBRACION)
    assert len(anotacion.fotos) == 100


def test_hoja_mascaras_una_fila_por_sujeto_con_caja(tmp_path):
    [f001, _] = anotadas_de_prueba()
    ruta = tmp_path / "mascaras.xlsx"
    crear_hoja_mascaras([("f001", 1, f001.sujetos[0], imagen())], ruta)

    pagina = load_workbook(ruta).active
    assert [c.value for c in pagina[1]] == COLUMNAS_MASCARAS
    assert len(pagina._images) == 1
    [opciones] = [v.formula1 for v in pagina.data_validations.dataValidation]
    assert opciones == '"si,no"'

    filas = leer_hoja_mascaras(ruta)
    assert list(filas) == [("f001", "s1")]
    assert filas[("f001", "s1")]["cajas"] == "2"
    assert filas[("f001", "s1")]["descripcion"] == "el perro"
