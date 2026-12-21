"""Ejecución del sistema en lote sobre un conjunto de fotos (fase 3, memory-bank/evaluacion.md).

    uv run python experimentos/ejecutar_lote.py calibracion ensayo   # ensayo en calibración
    uv run python experimentos/ejecutar_lote.py test test            # el test, una sola vez

Lanza el Flow completo, como `uv run kickoff`, foto a foto y en orden de nombre. Cada ejecución
deja su carpeta en outputs/ejecuciones/, y el lote apunta en data/lote_<nombre>.json qué
carpeta corresponde a cada foto y qué falló. El lote se guarda después de cada foto: si se
corta, al lanzarlo otra vez sigue por la primera foto que falta, sin repetir (ni pagar) las
que ya están.

Cuesta dinero: cada foto son al menos 3 llamadas a Gemini.

Errores, según el protocolo:
- De la API (red, cuota, servicio de Gemini): la foto se relanza una vez. Si vuelve a fallar,
  el lote se detiene (ya no es un fallo puntual) y la foto queda pendiente para la próxima vez.
  No es un fallo del sistema.
- Del sistema (un agente sin respuesta válida tras los reintentos o una excepción del código):
  cuenta en E9 y no se relanza.
"""

import sys
from collections.abc import Callable
from pathlib import Path

import httpx
from anotar import CONJUNTOS, DIR_DATOS, RAIZ
from google.genai.errors import APIError
from pydantic import BaseModel

from tfg_multiagente_composicion_fotografica.informe import DIR_EJECUCIONES
from tfg_multiagente_composicion_fotografica.main import AnalisisComposicionFlow

INTENTOS_API = 2  # el primero y un relanzamiento


class ResultadoFoto(BaseModel):
    """Cómo terminó la ejecución de una foto."""

    foto: str  # "f001"
    completa: bool
    carpeta: str | None  # carpeta de la ejecución, relativa a la raíz; None si falló
    error: str | None  # el fallo del sistema, si lo hubo
    errores_api: list[str]  # errores de la API antes del relanzamiento (no cuentan como fallo)


class Lote(BaseModel):
    nombre: str
    conjunto: str  # "calibracion" o "test"
    fotos: list[ResultadoFoto]


def ruta_lote(nombre: str) -> Path:
    return DIR_DATOS / f"lote_{nombre}.json"


def leer_lote(nombre: str) -> Lote:
    ruta = ruta_lote(nombre)
    if not ruta.is_file():
        sys.exit(f"No existe {ruta}: lanza antes el lote.")
    return Lote.model_validate_json(ruta.read_text(encoding="utf-8"))


def es_error_api(error: BaseException) -> bool:
    """Si el error viene de la API de Gemini o de la red, y no del sistema.

    Mira también los errores encadenados: CrewAI puede envolver el de la API en otro.
    """
    while error is not None:
        if isinstance(error, (APIError, httpx.TransportError, ConnectionError, TimeoutError)):
            return True
        error = error.__cause__ or error.__context__
    return False


def describir(error: BaseException) -> str:
    return f"{type(error).__name__}: {error}"


def lanzar_flow(ruta: Path) -> Path:
    """Ejecuta el Flow en una foto y devuelve la carpeta que dejó su ejecución.

    La carpeta es la única nueva con el nombre de la foto: el lote ejecuta una foto cada vez.
    """
    antes = set(DIR_EJECUCIONES.glob(f"*_{ruta.stem}"))
    AnalisisComposicionFlow().kickoff(inputs={"ruta_imagen": str(ruta)})
    nuevas = set(DIR_EJECUCIONES.glob(f"*_{ruta.stem}")) - antes
    if len(nuevas) != 1:
        raise RuntimeError(f"Se esperaba una carpeta nueva de {ruta.stem} y hay {len(nuevas)}")
    return nuevas.pop()


def ejecutar_foto(ruta: Path, lanzar: Callable[[Path], Path]) -> ResultadoFoto | None:
    """Ejecuta una foto con su relanzamiento por la API. None si la API falla las dos veces.

    `lanzar` es `lanzar_flow`; los tests pasan uno falso.
    """
    errores_api = []
    for _ in range(INTENTOS_API):
        try:
            carpeta = lanzar(ruta)
        except Exception as error:
            if es_error_api(error):
                errores_api.append(describir(error))
                continue
            return ResultadoFoto(
                foto=ruta.stem, completa=False, carpeta=None, error=describir(error),
                errores_api=errores_api,
            )
        return ResultadoFoto(
            foto=ruta.stem, completa=True, carpeta=str(carpeta.relative_to(RAIZ)), error=None,
            errores_api=errores_api,
        )
    return None


def ejecutar_lote(
    conjunto: str,
    nombre: str,
    lanzar: Callable[[Path], Path] = lanzar_flow,
    solo: list[str] | None = None,
) -> Lote:
    """Ejecuta las fotos del conjunto que faltan en el lote y lo guarda después de cada una.

    Con `solo` (nombres como "f024"), únicamente esas fotos del conjunto (D9).
    """
    ruta = ruta_lote(nombre)
    if ruta.is_file():
        lote = leer_lote(nombre)
        if lote.conjunto != conjunto:
            sys.exit(f"El lote «{nombre}» es del conjunto {lote.conjunto}, no de {conjunto}.")
    else:
        lote = Lote(nombre=nombre, conjunto=conjunto, fotos=[])

    hechas = {resultado.foto for resultado in lote.fotos}
    fotos = sorted(CONJUNTOS[conjunto].fotos.glob("f*.jpg"))
    if solo is not None:
        fotos = [ruta for ruta in fotos if ruta.stem in solo]
        if len(fotos) != len(set(solo)):
            raise ValueError(f"Alguna foto de {solo} no está en el conjunto {conjunto}")
    pendientes = [ruta for ruta in fotos if ruta.stem not in hechas]
    for n, foto in enumerate(pendientes, start=1):
        print(f"\n=== {foto.stem} ({n} de {len(pendientes)}) ===")
        resultado = ejecutar_foto(foto, lanzar)
        if resultado is None:
            sys.exit(f"La API falló dos veces en {foto.stem}: lote detenido. Relánzalo después.")
        lote.fotos.append(resultado)
        ruta.write_text(lote.model_dump_json(indent=2), encoding="utf-8")
    return lote


def resumen(lote: Lote) -> str:
    completas = sum(r.completa for r in lote.fotos)
    relanzadas = sum(bool(r.errores_api) for r in lote.fotos)
    return (
        f"Lote «{lote.nombre}»: {len(lote.fotos)} fotos, {completas} completas, "
        f"{len(lote.fotos) - completas} con fallo del sistema, {relanzadas} relanzadas por la API"
    )


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in CONJUNTOS:
        sys.exit(f"Uso: ejecutar_lote.py {{{', '.join(CONJUNTOS)}}} <nombre del lote>")
    print(resumen(ejecutar_lote(sys.argv[1], sys.argv[2])))
