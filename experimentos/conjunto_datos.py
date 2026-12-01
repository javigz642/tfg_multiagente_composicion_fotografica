"""Construcción del conjunto de datos: 50 filas de la matriz × 4 fotos de Unsplash.

Pasos (desde la raíz del proyecto):
    uv run python experimentos/conjunto_datos.py buscar AN01 AN02   # búsquedas y hojas de contacto
    uv run python experimentos/conjunto_datos.py elegir AN01 "c1#3,c1#7,c1#8,c1#9" "descartes"
    uv run python experimentos/conjunto_datos.py descargar          # baja las elegidas
    uv run python experimentos/conjunto_datos.py repartir           # sorteo y manifiesto (una vez)
    uv run python experimentos/conjunto_datos.py comprobar          # revisa el conjunto terminado

Sin filas, `buscar` recorre toda la matriz. Criterios y procedimiento en
memory-bank/conjuntoDatos.md.

Uso de la API de Unsplash (https://unsplash.com/api-terms): cada búsqueda se guarda en disco y no
se repite; las miniaturas y las fotos se bajan del CDN, que no gasta cuota; cada descarga avisa a
`download_location`, y el manifiesto guarda la atribución.
"""

import csv
import hashlib
import json
import os
import random
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

RAIZ = Path(__file__).resolve().parents[1]
DIR_DATOS = RAIZ / "data"
FICHERO_MATRIZ = DIR_DATOS / "matriz_seleccion.csv"
FICHERO_SELECCION = DIR_DATOS / "seleccion.json"
FICHERO_EXCLUIDOS = DIR_DATOS / "ids_excluidos.txt"
FICHERO_MANIFIESTO = DIR_DATOS / "manifiesto.csv"
DIR_TRABAJO = DIR_DATOS / "_seleccion"
DIR_BUSQUEDAS = DIR_TRABAJO / "busquedas"
DIR_MINIATURAS = DIR_TRABAJO / "miniaturas"
DIR_HOJAS = DIR_TRABAJO / "hojas"
DIR_DESCARGAS = DIR_TRABAJO / "descargas"

API = "https://api.unsplash.com"
USER_AGENT = "tfg-composicion-fotografica/1.0 (seleccion de conjunto de datos)"
POR_PAGINA = 30
PAUSA_S = 1.0
MARGEN_CUOTA = 3

LADO_MINIMO = 2048          # lado mayor mínimo del original
LADO_DESCARGA = 2048        # lado mayor de la foto descargada
FOTOS_POR_FILA = 4
MAX_POR_AUTOR = 3
SEMILLA = 2026

CELDA = 300                 # lado de cada miniatura en la hoja de contacto
COLUMNAS = 5
POR_HOJA = 15


class CuotaAgotada(Exception):
    """Quedan muy pocas peticiones a la API en esta hora."""


# --------------------------------------------------------------------------- lectura de ficheros
def leer_matriz() -> dict[str, dict]:
    """Filas de la matriz por su código; `consultas` pasa a ser una lista."""
    with FICHERO_MATRIZ.open(encoding="utf-8") as f:
        filas = {fila["fila"]: fila for fila in csv.DictReader(f)}
    for fila in filas.values():
        fila["consultas"] = [c.strip() for c in fila["consultas"].split("|")]
    return filas


def leer_seleccion() -> dict:
    if not FICHERO_SELECCION.exists():
        return {}
    return json.loads(FICHERO_SELECCION.read_text(encoding="utf-8"))


def leer_excluidos() -> set[str]:
    lineas = FICHERO_EXCLUIDOS.read_text(encoding="utf-8").splitlines()
    return {linea.strip() for linea in lineas if linea.strip() and not linea.startswith("#")}


def fichero_busqueda(fila: str, n_consulta: int) -> Path:
    return DIR_BUSQUEDAS / f"{fila}_c{n_consulta}.json"


def candidatas_de(fila: str, matriz: dict) -> list[tuple[str, dict]]:
    """Candidatas de una fila en orden: todas las de la consulta 1, luego las de la 2…

    Cada una va con su posición, por ejemplo "c1#7" (consulta 1, puesto 7).
    """
    candidatas = []
    for n in range(1, len(matriz[fila]["consultas"]) + 1):
        if not fichero_busqueda(fila, n).exists():
            continue
        resultados = json.loads(fichero_busqueda(fila, n).read_text(encoding="utf-8"))["results"]
        for puesto, candidata in enumerate(resultados, 1):
            candidatas.append((f"c{n}#{puesto}", candidata))
    return candidatas


# --------------------------------------------------------------------------- red
def clave_unsplash() -> str:
    clave = os.environ.get("UNSPLASH_ACCESS_KEY")
    if not clave and (RAIZ / ".env").exists():
        for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
            nombre, _, valor = linea.partition("=")
            if nombre.strip() == "UNSPLASH_ACCESS_KEY":
                clave = valor.strip().strip("'\"")
    if not clave:
        sys.exit("Falta UNSPLASH_ACCESS_KEY en el entorno o en .env")
    return clave


def peticion_api(ruta: str, parametros: dict) -> tuple[dict, int]:
    """Una petición a la API. Devuelve los datos y las peticiones que quedan en esta hora."""
    url = f"{API}{ruta}?{urllib.parse.urlencode(parametros)}"
    peticion = urllib.request.Request(url, headers={
        "Authorization": f"Client-ID {clave_unsplash()}",
        "Accept-Version": "v1",
        "User-Agent": USER_AGENT,
    })
    try:
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            restantes = int(respuesta.headers.get("X-Ratelimit-Remaining", "0"))
            datos = json.load(respuesta)
    except urllib.error.HTTPError as error:
        # Con la cuota a cero, Unsplash responde 403 en vez de dejar pasar la petición.
        if error.code == 403 and error.headers.get("X-Ratelimit-Remaining") == "0":
            raise CuotaAgotada(0) from error
        raise
    print(f"    API {ruta}: quedan {restantes} peticiones esta hora")
    time.sleep(PAUSA_S)
    return datos, restantes


def bajar(url: str) -> bytes:
    peticion = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(peticion, timeout=120) as respuesta:
        return respuesta.read()


# --------------------------------------------------------------------------- buscar
def avisos(candidata: dict, excluidos: set[str]) -> list[str]:
    """Motivos automáticos de descarte (el resto de criterios se miran en la hoja)."""
    motivos = []
    if candidata.get("premium") or candidata.get("plus"):
        motivos.append("de pago")
    if candidata["id"] in excluidos:
        motivos.append("excluida")
    if max(candidata["width"], candidata["height"]) < LADO_MINIMO:
        motivos.append("pequeña")
    return motivos


def buscar(filas: list[str]) -> None:
    """Hace las búsquedas que faltan y rehace las hojas de contacto de esas filas."""
    matriz = leer_matriz()
    desconocidas = [fila for fila in filas if fila not in matriz]
    if desconocidas:
        sys.exit(f"Filas que no están en la matriz: {desconocidas}")
    DIR_BUSQUEDAS.mkdir(parents=True, exist_ok=True)
    for fila in filas or list(matriz):
        for n, consulta in enumerate(matriz[fila]["consultas"], 1):
            if fichero_busqueda(fila, n).exists():
                continue
            print(f"  {fila} (consulta {n}): «{consulta}»")
            parametros = {"query": consulta, "per_page": POR_PAGINA, "page": 1}
            datos, restantes = peticion_api("/search/photos", parametros)
            datos["consulta"] = consulta
            datos["fecha"] = date.today().isoformat()
            fichero_busqueda(fila, n).write_text(json.dumps(datos, ensure_ascii=False))
            if restantes < MARGEN_CUOTA:
                raise CuotaAgotada(restantes)
        hacer_hojas(fila, matriz)


def hacer_hojas(fila: str, matriz: dict) -> None:
    """Hojas de contacto de una fila: miniaturas numeradas con autor, tamaño y avisos."""
    DIR_MINIATURAS.mkdir(parents=True, exist_ok=True)
    DIR_HOJAS.mkdir(parents=True, exist_ok=True)
    excluidos = leer_excluidos()
    fuente = ImageFont.load_default(size=18)
    candidatas = candidatas_de(fila, matriz)
    for inicio in range(0, len(candidatas), POR_HOJA):
        grupo = candidatas[inicio:inicio + POR_HOJA]
        filas_hoja = (len(grupo) + COLUMNAS - 1) // COLUMNAS
        hoja = Image.new("RGB", (COLUMNAS * CELDA, 40 + filas_hoja * (CELDA + 50)), "white")
        dibujo = ImageDraw.Draw(hoja)
        titulo = f"{fila} · {matriz[fila]['descripcion']}"
        dibujo.text((8, 10), titulo, fill="black", font=fuente)
        for i, (posicion, candidata) in enumerate(grupo):
            miniatura = DIR_MINIATURAS / f"{candidata['id']}.jpg"
            if not miniatura.exists():
                miniatura.write_bytes(bajar(candidata["urls"]["small"]))
            with Image.open(miniatura) as imagen:
                reducida = ImageOps.contain(imagen.convert("RGB"), (CELDA - 6, CELDA - 6))
            x = (i % COLUMNAS) * CELDA
            y = 40 + (i // COLUMNAS) * (CELDA + 50)
            hoja.paste(reducida, (x + 3, y))
            texto = f"{posicion} {candidata['user']['username'][:16]}"
            dibujo.text((x + 4, y + CELDA - 4), texto, fill="black", font=fuente)
            motivos = avisos(candidata, excluidos)
            if motivos:
                dibujo.text((x + 4, y + CELDA + 16), ", ".join(motivos), fill="red", font=fuente)
        numero = inicio // POR_HOJA + 1
        hoja.save(DIR_HOJAS / f"{fila}_{numero}.jpg", quality=85)
    print(f"  {fila}: {len(candidatas)} candidatas en {DIR_HOJAS}")


# --------------------------------------------------------------------------- elegir
def elegir(fila: str, posiciones: list[str], descartes: str) -> None:
    """Anota en seleccion.json las candidatas elegidas de una fila y los descartes previos."""
    matriz = leer_matriz()
    por_posicion = dict(candidatas_de(fila, matriz))
    desconocidas = [p for p in posiciones if p not in por_posicion]
    if desconocidas:
        sys.exit(f"Posiciones que no existen en {fila}: {desconocidas}")
    seleccion = leer_seleccion()
    seleccion[fila] = {
        "elegidas": [{"posicion": p, "id": por_posicion[p]["id"]} for p in posiciones],
        "descartes": descartes,
    }
    texto = json.dumps(dict(sorted(seleccion.items())), ensure_ascii=False, indent=1)
    FICHERO_SELECCION.write_text(texto + "\n", encoding="utf-8")
    print(f"  {fila}: {len(posiciones)} elegidas")


# --------------------------------------------------------------------------- descargar
def buscar_candidata(fila: str, id_foto: str, matriz: dict) -> tuple[str, dict]:
    for posicion, candidata in candidatas_de(fila, matriz):
        if candidata["id"] == id_foto:
            return posicion, candidata
    raise ValueError(f"{id_foto} no está entre las candidatas de {fila}")


def problemas_de_autores(autores_por_fila: dict[str, list[str]]) -> list[str]:
    """Incumplimientos del criterio de autores: uno por fila y MAX_POR_AUTOR en total."""
    problemas = []
    for fila, autores in autores_por_fila.items():
        for autor, veces in Counter(autores).items():
            if veces > 1:
                problemas.append(f"{autor} aparece {veces} veces en {fila}")
    total = Counter(a for autores in autores_por_fila.values() for a in autores)
    for autor, veces in total.items():
        if veces > MAX_POR_AUTOR:
            problemas.append(f"{autor} aparece {veces} veces en total (máximo {MAX_POR_AUTOR})")
    return problemas


def descargar() -> None:
    """Baja las fotos elegidas en seleccion.json que aún no están descargadas."""
    matriz = leer_matriz()
    seleccion = leer_seleccion()
    excluidos = leer_excluidos()
    autores_por_fila = {}
    for fila, datos in seleccion.items():
        autores_por_fila[fila] = [
            buscar_candidata(fila, e["id"], matriz)[1]["user"]["username"]
            for e in datos["elegidas"]
        ]
    problemas = problemas_de_autores(autores_por_fila)
    veces = Counter(e["id"] for datos in seleccion.values() for e in datos["elegidas"])
    problemas += [f"{id_foto} está elegida en más de una fila"
                  for id_foto, n in veces.items() if n > 1]
    if problemas:
        sys.exit("No se descarga nada:\n  " + "\n  ".join(problemas))

    DIR_DESCARGAS.mkdir(parents=True, exist_ok=True)
    for fila, datos in seleccion.items():
        for elegida in datos["elegidas"]:
            destino = DIR_DESCARGAS / f"{elegida['id']}.jpg"
            if destino.exists():
                continue
            posicion, candidata = buscar_candidata(fila, elegida["id"], matriz)
            motivos = avisos(candidata, excluidos)
            if motivos:
                sys.exit(f"{fila} {elegida['id']} no cumple: {motivos}")
            print(f"  {fila} {posicion} → {destino.name}")
            ubicacion = urllib.parse.urlparse(candidata["links"]["download_location"])
            parametros = dict(urllib.parse.parse_qsl(ubicacion.query))
            respuesta, restantes = peticion_api(ubicacion.path, parametros)
            tamano = {"fm": "jpg", "q": 90, "fit": "max", "w": LADO_DESCARGA, "h": LADO_DESCARGA}
            separador = "&" if "?" in respuesta["url"] else "?"
            url_foto = respuesta["url"] + separador + urllib.parse.urlencode(tamano)
            destino.write_bytes(bajar(url_foto))
            metadatos = {
                "fila": fila,
                "posicion": posicion,
                "consulta": matriz[fila]["consultas"][int(posicion[1:].split("#")[0]) - 1],
                "unsplash_id": candidata["id"],
                "url": candidata["links"]["html"],
                "autor": candidata["user"]["name"],
                "autor_usuario": candidata["user"]["username"],
                "autor_url": candidata["user"]["links"]["html"],
                "fecha_descarga": date.today().isoformat(),
            }
            destino.with_suffix(".json").write_text(json.dumps(metadatos, ensure_ascii=False))
            if restantes < MARGEN_CUOTA:
                raise CuotaAgotada(restantes)


# --------------------------------------------------------------------------- repartir
def sortear(elegidas: dict[str, list[str]], semilla: int) -> dict[str, tuple[str, str]]:
    """Reparte las fotos de cada fila (la mitad a calibración y la otra mitad a test) y les da
    nombres neutros.

    Devuelve {id: (conjunto, nombre)}. Los números se asignan barajando todas las fotos, así que
    el nombre no dice de qué fila viene la foto ni a qué conjunto va.
    """
    azar = random.Random(semilla)
    conjunto_de = {}
    for fila in sorted(elegidas):
        ids = sorted(elegidas[fila])
        azar.shuffle(ids)
        mitad = len(ids) // 2
        for i, id_foto in enumerate(ids):
            conjunto_de[id_foto] = "calibracion" if i < mitad else "test"
    todas = sorted(conjunto_de)
    azar.shuffle(todas)
    return {id_foto: (conjunto_de[id_foto], f"f{n:03d}.jpg") for n, id_foto in enumerate(todas, 1)}


def md5(ruta: Path) -> str:
    return hashlib.md5(ruta.read_bytes()).hexdigest()


def repartir() -> None:
    """Sorteo, copia a calibracion/ y test/ y manifiesto. Solo se hace una vez."""
    if FICHERO_MANIFIESTO.exists():
        sys.exit("El conjunto ya está repartido: no se vuelve a sortear.")
    matriz = leer_matriz()
    seleccion = leer_seleccion()
    elegidas = {fila: [e["id"] for e in seleccion.get(fila, {}).get("elegidas", [])]
                for fila in matriz}
    incompletas = [fila for fila, ids in elegidas.items() if len(ids) != FOTOS_POR_FILA]
    faltan = [i for ids in elegidas.values() for i in ids
              if not (DIR_DESCARGAS / f"{i}.jpg").exists()]
    if incompletas or faltan:
        sys.exit(f"Aún no se puede repartir. Filas incompletas: {incompletas}. "
                 f"Fotos sin descargar: {len(faltan)}")

    filas_manifiesto = []
    for id_foto, (conjunto, nombre) in sortear(elegidas, SEMILLA).items():
        origen = DIR_DESCARGAS / f"{id_foto}.jpg"
        destino = DIR_DATOS / conjunto / nombre
        destino.parent.mkdir(exist_ok=True)
        shutil.copy2(origen, destino)
        metadatos = json.loads(origen.with_suffix(".json").read_text(encoding="utf-8"))
        with Image.open(destino) as imagen:
            ancho, alto = ImageOps.exif_transpose(imagen).size
        filas_manifiesto.append({
            "nombre": nombre,
            "conjunto": conjunto,
            "fila": metadatos["fila"],
            "contexto": matriz[metadatos["fila"]]["contexto"],
            "unsplash_id": id_foto,
            "url": metadatos["url"],
            "autor": metadatos["autor"],
            "autor_usuario": metadatos["autor_usuario"],
            "autor_url": metadatos["autor_url"],
            "consulta": metadatos["consulta"],
            "posicion": metadatos["posicion"],
            "ancho": ancho,
            "alto": alto,
            "md5": md5(destino),
            "fecha_descarga": metadatos["fecha_descarga"],
        })
    filas_manifiesto.sort(key=lambda f: f["nombre"])
    with FICHERO_MANIFIESTO.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=list(filas_manifiesto[0]))
        escritor.writeheader()
        escritor.writerows(filas_manifiesto)
    print(f"Manifiesto: {FICHERO_MANIFIESTO} ({len(filas_manifiesto)} fotos)")


# --------------------------------------------------------------------------- comprobar
def comprobar() -> None:
    """Comprueba el conjunto repartido contra el manifiesto y los criterios."""
    matriz = leer_matriz()
    excluidos = leer_excluidos()
    with FICHERO_MANIFIESTO.open(encoding="utf-8") as f:
        fotos = list(csv.DictReader(f))

    problemas = []
    esperadas = len(matriz) * FOTOS_POR_FILA
    if len(fotos) != esperadas:
        problemas.append(f"Hay {len(fotos)} fotos y se esperaban {esperadas}")
    ids = [foto["unsplash_id"] for foto in fotos]
    if len(set(ids)) != len(ids):
        problemas.append("Hay fotos repetidas")
    problemas += [f"{i} está excluida" for i in ids if i in excluidos]

    por_fila = Counter((foto["fila"], foto["conjunto"]) for foto in fotos)
    for fila in matriz:
        for conjunto in ("calibracion", "test"):
            if por_fila[(fila, conjunto)] != FOTOS_POR_FILA // 2:
                problemas.append(f"{fila}: {por_fila[(fila, conjunto)]} fotos en {conjunto}")

    for foto in fotos:
        ruta = DIR_DATOS / foto["conjunto"] / foto["nombre"]
        if not ruta.exists():
            problemas.append(f"Falta {ruta}")
        elif md5(ruta) != foto["md5"]:
            problemas.append(f"El MD5 de {ruta} no coincide con el manifiesto")

    autores_por_fila = {}
    for foto in fotos:
        autores_por_fila.setdefault(foto["fila"], []).append(foto["autor_usuario"])
    problemas += problemas_de_autores(autores_por_fila)

    if problemas:
        sys.exit("Problemas:\n  " + "\n  ".join(problemas))
    print(f"Conjunto correcto: {len(fotos)} fotos.")


if __name__ == "__main__":
    ordenes = {"buscar": None, "elegir": None, "descargar": descargar, "repartir": repartir,
               "comprobar": comprobar}
    if len(sys.argv) < 2 or sys.argv[1] not in ordenes:
        sys.exit(f"Uso: conjunto_datos.py {{{', '.join(ordenes)}}} [argumentos]")
    try:
        if sys.argv[1] == "buscar":
            buscar(sys.argv[2:])
        elif sys.argv[1] == "elegir":
            # elegir FILA "c1#3,c1#7,c1#8,c1#12" "c1#1: centrado; c1#2: ..."
            elegir(sys.argv[2], sys.argv[3].split(","), sys.argv[4])
        else:
            ordenes[sys.argv[1]]()
    except CuotaAgotada as e:
        print(f"Parada por cuota (quedan {e} peticiones). Vuelve a lanzarlo dentro de una hora.")
