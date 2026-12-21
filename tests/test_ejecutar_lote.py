"""Tests de la ejecución en lote: errores de la API frente a fallos del sistema y reanudación."""

from pathlib import Path

import ejecutar_lote as modulo_lote
import httpx
import pytest
from anotar import RAIZ, Conjunto
from ejecutar_lote import ejecutar_foto, ejecutar_lote, es_error_api, leer_lote
from google.genai.errors import ClientError, ServerError


def error_cuota():
    return ClientError(429, {"error": {"message": "cuota", "status": "RESOURCE_EXHAUSTED"}})


class Lanzador:
    """Un `lanzar` falso: por cada llamada, lanza el error de la lista o devuelve una carpeta."""

    def __init__(self, *resultados):
        self.resultados = list(resultados)
        self.llamadas = []

    def __call__(self, ruta: Path) -> Path:
        self.llamadas.append(ruta.stem)
        resultado = self.resultados.pop(0)
        if isinstance(resultado, Exception):
            raise resultado
        return RAIZ / "outputs" / "ejecuciones" / f"20261213-000000_{ruta.stem}"


# --- Qué es un error de la API ---


@pytest.mark.parametrize(
    "error",
    [
        error_cuota(),
        ServerError(503, {"error": {"message": "no disponible"}}),
        httpx.ConnectError("sin red"),
        httpx.ReadTimeout("tarda"),
        ConnectionError("sin red"),
        TimeoutError(),
    ],
)
def test_errores_de_la_api(error):
    assert es_error_api(error)


def test_error_de_la_api_envuelto_en_otro():
    try:
        try:
            raise error_cuota()
        except ClientError as interno:
            raise RuntimeError("fallo del agente") from interno
    except RuntimeError as externo:
        assert es_error_api(externo)


@pytest.mark.parametrize(
    "error",
    [
        RuntimeError("El triaje no dio una respuesta válida en 3 intentos."),
        ValueError("métrica incoherente"),
        KeyError("x"),
    ],
)
def test_fallos_del_sistema(error):
    assert not es_error_api(error)


# --- Una foto ---


def test_foto_completa():
    resultado = ejecutar_foto(Path("f001.jpg"), Lanzador("ok"))
    assert resultado.completa
    assert resultado.carpeta == "outputs/ejecuciones/20261213-000000_f001"
    assert resultado.error is None
    assert resultado.errores_api == []


def test_fallo_del_sistema_no_se_relanza():
    lanzar = Lanzador(RuntimeError("El triaje no dio una respuesta válida"))
    resultado = ejecutar_foto(Path("f001.jpg"), lanzar)
    assert not resultado.completa
    assert resultado.carpeta is None
    assert resultado.error.startswith("RuntimeError: El triaje")
    assert lanzar.llamadas == ["f001"]


def test_error_de_la_api_se_relanza_una_vez():
    lanzar = Lanzador(error_cuota(), "ok")
    resultado = ejecutar_foto(Path("f001.jpg"), lanzar)
    assert resultado.completa
    assert len(resultado.errores_api) == 1
    assert "ClientError" in resultado.errores_api[0]
    assert lanzar.llamadas == ["f001", "f001"]


def test_dos_errores_de_la_api_dejan_la_foto_pendiente():
    assert ejecutar_foto(Path("f001.jpg"), Lanzador(error_cuota(), error_cuota())) is None


# --- El lote ---


@pytest.fixture
def conjunto(tmp_path, monkeypatch):
    """Un conjunto de tres fotos (vacías: el lanzador falso no las abre) y data/ temporal."""
    fotos = tmp_path / "fotos"
    fotos.mkdir()
    for nombre in ("f003", "f001", "f002"):
        (fotos / f"{nombre}.jpg").touch()
    datos = Conjunto(fotos, *(tmp_path / n for n in ("c.json", "h.xlsx", "m.xlsx", "a.json")))
    monkeypatch.setattr(modulo_lote, "CONJUNTOS", {"prueba": datos})
    monkeypatch.setattr(modulo_lote, "DIR_DATOS", tmp_path)
    return datos


def test_lote_en_orden_de_nombre_y_guardado(conjunto):
    lanzar = Lanzador("ok", RuntimeError("fallo"), "ok")
    lote = ejecutar_lote("prueba", "ensayo", lanzar)
    assert lanzar.llamadas == ["f001", "f002", "f003"]
    assert [r.completa for r in lote.fotos] == [True, False, True]
    assert leer_lote("ensayo") == lote


def test_lote_se_detiene_si_la_api_falla_dos_veces_y_sigue_despues(conjunto):
    with pytest.raises(SystemExit, match="f002"):
        ejecutar_lote("prueba", "ensayo", Lanzador("ok", error_cuota(), error_cuota()))
    assert [r.foto for r in leer_lote("ensayo").fotos] == ["f001"]

    lanzar = Lanzador("ok", "ok")
    lote = ejecutar_lote("prueba", "ensayo", lanzar)
    assert lanzar.llamadas == ["f002", "f003"]  # no repite (ni paga) f001
    assert [r.foto for r in lote.fotos] == ["f001", "f002", "f003"]


def test_lote_no_repite_los_fallos_del_sistema(conjunto):
    ejecutar_lote("prueba", "ensayo", Lanzador("ok", RuntimeError("fallo"), "ok"))
    lanzar = Lanzador()
    ejecutar_lote("prueba", "ensayo", lanzar)
    assert lanzar.llamadas == []


def test_un_lote_no_cambia_de_conjunto(conjunto, monkeypatch):
    ejecutar_lote("prueba", "ensayo", Lanzador("ok", "ok", "ok"))
    monkeypatch.setitem(modulo_lote.CONJUNTOS, "otro", conjunto)
    with pytest.raises(SystemExit, match="es del conjunto prueba"):
        ejecutar_lote("otro", "ensayo", Lanzador())


def test_lote_solo_con_algunas_fotos(conjunto):
    lanzar = Lanzador("ok", "ok")
    lote = ejecutar_lote("prueba", "superior", lanzar, solo=["f003", "f001"])
    assert lanzar.llamadas == ["f001", "f003"]
    assert [r.foto for r in lote.fotos] == ["f001", "f003"]


def test_lote_solo_falla_si_una_foto_no_esta_en_el_conjunto(conjunto):
    with pytest.raises(ValueError, match="no está en el conjunto"):
        ejecutar_lote("prueba", "superior", Lanzador(), solo=["f001", "f999"])
