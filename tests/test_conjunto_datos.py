"""Tests del sorteo del conjunto de datos y del criterio de autores."""

from collections import Counter

from conjunto_datos import problemas_de_autores, sortear

ELEGIDAS = {f"F{i:02d}": [f"id{i}_{j}" for j in range(4)] for i in range(50)}


def test_sorteo_reparte_dos_y_dos_por_fila():
    reparto = sortear(ELEGIDAS, semilla=2026)
    for fila, ids in ELEGIDAS.items():
        conjuntos = Counter(reparto[i][0] for i in ids)
        assert conjuntos == {"calibracion": 2, "test": 2}, fila


def test_sorteo_da_nombres_neutros_y_unicos():
    reparto = sortear(ELEGIDAS, semilla=2026)
    nombres = sorted(nombre for _, nombre in reparto.values())
    assert nombres == [f"f{n:03d}.jpg" for n in range(1, 201)]


def test_sorteo_es_reproducible():
    assert sortear(ELEGIDAS, semilla=2026) == sortear(ELEGIDAS, semilla=2026)
    assert sortear(ELEGIDAS, semilla=2026) != sortear(ELEGIDAS, semilla=7)


def test_sorteo_no_depende_del_orden_de_entrada():
    al_reves = {fila: list(reversed(ids)) for fila, ids in reversed(ELEGIDAS.items())}
    assert sortear(al_reves, semilla=2026) == sortear(ELEGIDAS, semilla=2026)


def test_numeracion_no_sigue_las_filas():
    reparto = sortear(ELEGIDAS, semilla=2026)
    primera_fila = sorted(reparto[i][1] for i in ELEGIDAS["F00"])
    assert primera_fila != ["f001.jpg", "f002.jpg", "f003.jpg", "f004.jpg"]


def test_autores_sin_problemas():
    assert problemas_de_autores({"F1": ["ana", "luis"], "F2": ["ana", "eva"]}) == []


def test_autor_repetido_en_una_fila():
    problemas = problemas_de_autores({"F1": ["ana", "ana"]})
    assert len(problemas) == 1 and "F1" in problemas[0]


def test_autor_por_encima_del_maximo_total():
    problemas = problemas_de_autores({f"F{i}": ["ana"] for i in range(4)})
    assert len(problemas) == 1 and "total" in problemas[0]
