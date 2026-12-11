"""Tests del índice de las ejecuciones que lee la interfaz web."""

import csv
import json
from datetime import datetime

import pytest
from test_informe import crear_estado, intento  # el estado que deja el Flow antes de ensamblar

from tfg_multiagente_composicion_fotografica import informe
from tfg_multiagente_composicion_fotografica.indice import (
    INDICE,
    MANIFIESTO_PATH,
    catalogo,
    escribir_indice,
    leer_autores,
    nombres,
)
from tfg_multiagente_composicion_fotografica.informe import guardar_ejecucion, md5
from tfg_multiagente_composicion_fotografica.metricas import (
    FICHAS,
    NOMBRES_DIMENSIONES,
    escalas_vigentes,
)


@pytest.fixture
def ejecuciones(tmp_path, monkeypatch):
    """Las ejecuciones se escriben en `tmp_path / "ejecuciones"`."""
    monkeypatch.setattr(informe, "DIR_EJECUCIONES", tmp_path / "ejecuciones")
    return tmp_path / "ejecuciones"


def escribir_manifiesto(ruta, filas):
    """Un manifiesto con las columnas que lee el índice."""
    with ruta.open("w", encoding="utf-8", newline="") as fichero:
        escritor = csv.DictWriter(fichero, fieldnames=["nombre", "md5", "url", "autor",
                                                       "autor_url"])
        escritor.writeheader()
        escritor.writerows(filas)
    return ruta


def leer_indice(directorio) -> dict:
    return json.loads((directorio / INDICE).read_text(encoding="utf-8"))


# --- Catálogo y nombres ---


def test_el_catalogo_tiene_todas_las_fichas_con_su_escala():
    fichas = {ficha["nombre"]: ficha for ficha in catalogo()["fichas"]}
    assert list(fichas) == list(FICHAS)
    escalas = escalas_vigentes().escalas
    for nombre, ficha in fichas.items():
        assert ficha["unidad"] == FICHAS[nombre].unidad
        assert list(ficha["etiquetas"]) == list(FICHAS[nombre].etiquetas)
        if FICHAS[nombre].tipo == "continua":
            assert ficha["umbrales"] == escalas[nombre].umbrales
            assert ficha["origen"] == escalas[nombre].origen
        else:
            assert ficha["umbrales"] is None


def test_el_catalogo_lleva_la_version_de_las_escalas():
    assert catalogo()["version_escalas"] == escalas_vigentes().version


def test_los_nombres_son_los_del_informe():
    assert nombres() == {
        "dimensiones": NOMBRES_DIMENSIONES,
        "contextos": informe.NOMBRES_CONTEXTOS,
        "aspectos": informe.NOMBRES_ASPECTOS,
        "herramientas": informe.NOMBRES_HERRAMIENTAS,
    }


# --- Autores de Unsplash ---


def test_el_manifiesto_del_conjunto_tiene_autor_de_cada_foto():
    autores = leer_autores(MANIFIESTO_PATH)
    assert len(autores) == 200
    assert all(autor["autor"] and autor["autor_url"] for autor in autores.values())


def test_el_autor_se_busca_por_md5(tmp_path):
    manifiesto = escribir_manifiesto(tmp_path / "manifiesto.csv", [
        {"nombre": "f123.jpg", "md5": "abc", "url": "https://u/foto", "autor": "Ana",
         "autor_url": "https://u/@ana"},
    ])
    assert leer_autores(manifiesto) == {
        "abc": {"autor": "Ana", "autor_url": "https://u/@ana", "foto_url": "https://u/foto"},
    }


# --- Índice ---


def test_una_fila_por_ejecucion_con_su_resumen(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path, intentos_critica=[intento(errores=["x"]), intento()])
    carpeta = guardar_ejecucion(estado)
    escribir_indice(ejecuciones, escribir_manifiesto(tmp_path / "manifiesto.csv", []))

    [fila] = leer_indice(ejecuciones)["ejecuciones"]
    registro = json.loads((carpeta / informe.REGISTRO).read_text(encoding="utf-8"))
    assert fila == {
        "carpeta": "20261208-101530_f123",
        "fecha": "2026-12-08T10:15:30",
        "foto": "f123.jpg",
        "md5": md5(tmp_path / "f123.jpg"),
        "unsplash": None,
        "contexto": "paisaje",
        "organizacion": "unico",
        "hay_perspectiva": False,
        "hechos": 2,
        "no_medidas": 1,
        "segundos": registro["segundos_total"],
        "tokens": 4 * (1000 + 100),  # 4 llamadas, una de ellas rechazada
        "coste": registro["uso_llm"]["total"]["coste"],
        "moneda": "USD",
    }


def test_una_foto_del_conjunto_lleva_su_autor(tmp_path, ejecuciones):
    estado = crear_estado(tmp_path)
    guardar_ejecucion(estado)
    manifiesto = escribir_manifiesto(tmp_path / "manifiesto.csv", [
        {"nombre": "f123.jpg", "md5": md5(tmp_path / "f123.jpg"), "url": "https://u/foto",
         "autor": "Ana", "autor_url": "https://u/@ana"},
    ])
    escribir_indice(ejecuciones, manifiesto)
    [fila] = leer_indice(ejecuciones)["ejecuciones"]
    assert fila["unsplash"]["autor"] == "Ana"


def test_de_la_mas_reciente_a_la_mas_antigua(tmp_path, ejecuciones):
    for hora in (9, 11, 10):
        estado = crear_estado(tmp_path)
        estado.inicio = datetime(2026, 12, 8, hora, 0, 0)
        guardar_ejecucion(estado)
    escribir_indice(ejecuciones, escribir_manifiesto(tmp_path / "manifiesto.csv", []))
    assert [fila["carpeta"] for fila in leer_indice(ejecuciones)["ejecuciones"]] == [
        "20261208-110000_f123", "20261208-100000_f123", "20261208-090000_f123",
    ]


def test_las_ejecuciones_repetidas_de_una_foto_se_conservan_con_el_mismo_md5(
    tmp_path, ejecuciones
):
    for hora in (9, 10):
        estado = crear_estado(tmp_path)
        estado.inicio = datetime(2026, 12, 8, hora, 0, 0)
        guardar_ejecucion(estado)
    escribir_indice(ejecuciones, escribir_manifiesto(tmp_path / "manifiesto.csv", []))
    filas = leer_indice(ejecuciones)["ejecuciones"]
    assert len(filas) == 2
    assert {fila["md5"] for fila in filas} == {md5(tmp_path / "f123.jpg")}


def test_una_carpeta_sin_registro_no_entra(tmp_path, ejecuciones):
    guardar_ejecucion(crear_estado(tmp_path))
    (ejecuciones / "20261208-120000_rota").mkdir()
    escribir_indice(ejecuciones, escribir_manifiesto(tmp_path / "manifiesto.csv", []))
    assert len(leer_indice(ejecuciones)["ejecuciones"]) == 1


def test_se_rehace_entero_cada_vez(tmp_path, ejecuciones):
    manifiesto = escribir_manifiesto(tmp_path / "manifiesto.csv", [])
    primera = guardar_ejecucion(crear_estado(tmp_path))
    escribir_indice(ejecuciones, manifiesto)

    segunda = crear_estado(tmp_path)
    segunda.inicio = datetime(2026, 12, 8, 12, 0, 0)
    guardar_ejecucion(segunda)
    escribir_indice(ejecuciones, manifiesto)
    assert len(leer_indice(ejecuciones)["ejecuciones"]) == 2

    for ruta in primera.iterdir():  # borrar una ejecución a mano
        if ruta.is_file():
            ruta.unlink()
    escribir_indice(ejecuciones, manifiesto)
    assert len(leer_indice(ejecuciones)["ejecuciones"]) == 1


def test_el_indice_lleva_catalogo_y_nombres(tmp_path, ejecuciones):
    guardar_ejecucion(crear_estado(tmp_path))
    escribir_indice(ejecuciones, escribir_manifiesto(tmp_path / "manifiesto.csv", []))
    indice = leer_indice(ejecuciones)
    assert indice["catalogo"] == json.loads(json.dumps(catalogo()))
    assert indice["nombres"] == nombres()
