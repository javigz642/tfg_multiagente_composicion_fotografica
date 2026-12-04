"""Recalibración: fiabilidad de las máscaras, textura mínima y escalas de lectura.

Método fijado el 2026-12-04, antes de cruzar ningún dato (memory-bank/metricas.md, sección
«Recalibración: método»). Solo con las fotos de calibración y los sujetos anotados en
data/anotacion_calibracion.json. Las fotos de test no se tocan: están cerradas hasta la fase 3.

Orden (cada paso decide qué valores entran en el siguiente):
    A1. Fiabilidad de una máscara: score mínimo y tope de relleno, frente a «máscara correcta».
    A2. Fiabilidad de un grupo: «todas fiables» o la tolerancia del 10 % de la unión.
    A3. Textura mínima de la separación: P10 de max(var_figura, var_fondo).
    B.  Escalas de lectura: por definición o terciles, redondeadas a los decimales de la cita.

Escribe parametros/escalas_lectura.json y data/recalibracion.json (las medidas y cada decisión,
para la memoria). Los umbrales de A1–A3 son constantes de tools/sujetos.py: se copian a mano.

Uso: uv run python experimentos/recalibrar.py
"""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np
from anotar_calibracion import FICHERO_ANOTACION, AnotacionCalibracion, FotoAnotada

from tfg_multiagente_composicion_fotografica.metricas import (
    ESCALAS_PATH,
    FICHAS,
    Escala,
    EscalasLectura,
    comprobar_escalas,
    leer_etiqueta,
)
from tfg_multiagente_composicion_fotografica.tools.imagen import cargar_imagen, reescalar
from tfg_multiagente_composicion_fotografica.tools.lineas import analizar_lineas
from tfg_multiagente_composicion_fotografica.tools.luz_tono import analizar_luz_tono
from tfg_multiagente_composicion_fotografica.tools.saliencia import (
    analizar_saliencia,
    distancia_al_centro,
)
from tfg_multiagente_composicion_fotografica.tools.sujetos import (
    a_pixeles,
    centroide,
    indice_separacion,
    porcentaje_espacio_negativo,
    punto_fuerte_mas_cercano,
    relleno_caja,
    segmentar,
    union_mascaras,
    varianzas_detalle,
)

RAIZ = Path(__file__).resolve().parents[1]
DIR_CALIBRACION = RAIZ / "data" / "calibracion"
FICHERO_RESULTADOS = RAIZ / "data" / "recalibracion.json"

# A1: candidatas y criterio
SCORES_CANDIDATOS = (0.80, 0.85, 0.88, 0.90, 0.92)
RELLENO_MIN = 0.20  # por definición: menos de una quinta parte de la caja no es el sujeto
RELLENO_MAX_HEREDADO = 0.95
SCORE_HEREDADO = 0.90
PRECISION_MIN = 0.95

# A2: alternativa a «todas fiables»
TOLERANCIA_GRUPO = 0.10

# A3: suelo de ruido de la textura
PERCENTIL_TEXTURA = 10

# B: terciles para las escalas sin base teórica
PERCENTILES_TERCILES = (100 / 3, 200 / 3)


# --- Medidas ---


class Candidata(NamedTuple):
    """Una regla de fiabilidad de la máscara: score mínimo y tope de relleno (None: sin tope)."""

    score_min: float
    relleno_max: float | None

    def describir(self) -> str:
        tope = f"{self.relleno_max:.2f}" if self.relleno_max is not None else "sin tope"
        return f"score >= {self.score_min:.2f}, relleno {RELLENO_MIN:.2f}-{tope}"


HEREDADA = Candidata(SCORE_HEREDADO, RELLENO_MAX_HEREDADO)
CANDIDATAS = [
    Candidata(score, tope) for score in SCORES_CANDIDATOS for tope in (RELLENO_MAX_HEREDADO, None)
]


@dataclass
class CajaMedida:
    score: float
    relleno: float


@dataclass
class SujetoMedido:
    """Un sujeto anotado con caja, con lo que hace falta para A1–A3 y la colocación."""

    foto: str
    numero: int  # 1–3, como en la anotación
    descripcion: str
    correcta: bool  # «máscara correcta» de la anotación
    cajas: list[CajaMedida]
    mascaras: list[np.ndarray] = field(repr=False)  # una por caja, para la tolerancia de A2
    var_figura: float | None = None  # None si la máscara está vacía o no queda fondo
    var_fondo: float | None = None
    d_tercios: float | None = None  # None si la máscara está vacía
    d_centro: float | None = None


@dataclass
class FotoMedida:
    foto: str
    organizacion: str
    hay_perspectiva: bool
    luminosidad_media: float
    contraste: float
    recorte_sombras: float
    recorte_luces: float
    d_equilibrio: float
    fuerza_convergencia: float | None  # None si no es válida
    sujetos: list[SujetoMedido]  # solo los que tienen caja
    todos_con_caja: bool  # False si algún sujeto anotado va sin caja
    espacio_negativo: float | None  # None si no hay sujetos o alguno va sin caja


def valor_metrica(informe, ficha: str) -> float | None:
    """Valor de una métrica global del informe; None si no es válida."""
    for metrica in informe.metricas:
        if metrica.ficha == ficha:
            return metrica.valor if metrica.valida else None
    raise KeyError(f"El informe no tiene la métrica '{ficha}'")


def medir_sujetos(ruta: Path, anotada: FotoAnotada) -> tuple[list[SujetoMedido], float | None]:
    """SAM con los sujetos anotados, como en tools/sujetos.py, sin decidir la fiabilidad.

    Devuelve los sujetos con caja y el espacio negativo (None si algún sujeto va sin caja).
    """
    trabajo = reescalar(cargar_imagen(ruta))
    alto, ancho = trabajo.shape[:2]
    forma = (alto, ancho)
    cajas_px = [[a_pixeles(caja, ancho, alto) for caja in s.cajas] for s in anotada.sujetos]
    segmentos = iter(segmentar(trabajo, [caja for cajas in cajas_px for caja in cajas]))
    por_sujeto = [[next(segmentos) for _ in cajas] for cajas in cajas_px]
    mascaras = [union_mascaras([m for m, _ in segs], forma) for segs in por_sujeto]
    union = union_mascaras(mascaras, forma)
    fondo = ~union

    medidos = []
    for numero, (sujeto, cajas, segs, mascara) in enumerate(
        zip(anotada.sujetos, cajas_px, por_sujeto, mascaras, strict=True), start=1
    ):
        if not cajas:
            continue
        medido = SujetoMedido(
            foto=anotada.foto,
            numero=numero,
            descripcion=sujeto.descripcion,
            correcta=bool(sujeto.mascara_correcta),
            cajas=[
                CajaMedida(score, relleno_caja(m, caja))
                for (m, score), caja in zip(segs, cajas, strict=True)
            ],
            mascaras=[m for m, _ in segs],
        )
        if mascara.any():
            ancla = centroide(mascara)
            medido.d_tercios = punto_fuerte_mas_cercano(ancla, ancho, alto)[1]
            medido.d_centro = distancia_al_centro(ancla, ancho, alto)
            if fondo.any():
                medido.var_figura, medido.var_fondo = varianzas_detalle(trabajo, mascara, fondo)
        medidos.append(medido)

    todos_con_caja = all(s.cajas for s in anotada.sujetos)
    espacio = porcentaje_espacio_negativo(union) if todos_con_caja else None
    return medidos, espacio


def medir_foto(anotada: FotoAnotada) -> FotoMedida:
    ruta = DIR_CALIBRACION / f"{anotada.foto}.jpg"
    luz = analizar_luz_tono(ruta)
    sujetos, espacio = medir_sujetos(ruta, anotada) if anotada.sujetos else ([], None)
    return FotoMedida(
        foto=anotada.foto,
        organizacion=anotada.organizacion,
        hay_perspectiva=anotada.hay_perspectiva,
        luminosidad_media=valor_metrica(luz, "luminosidad_media"),
        contraste=valor_metrica(luz, "contraste"),
        recorte_sombras=valor_metrica(luz, "recorte_sombras"),
        recorte_luces=valor_metrica(luz, "recorte_luces"),
        d_equilibrio=valor_metrica(analizar_saliencia(ruta), "d_equilibrio"),
        fuerza_convergencia=valor_metrica(analizar_lineas(ruta), "fuerza_convergencia"),
        sujetos=sujetos,
        todos_con_caja=all(s.cajas for s in anotada.sujetos),
        espacio_negativo=espacio,
    )


# --- A1. Fiabilidad de una máscara ---


def caja_fiable(caja: CajaMedida, candidata: Candidata) -> bool:
    if caja.score < candidata.score_min or caja.relleno < RELLENO_MIN:
        return False
    return candidata.relleno_max is None or caja.relleno <= candidata.relleno_max


class Evaluacion(NamedTuple):
    candidata: Candidata
    aceptadas: int
    correctas_aceptadas: int
    correctas: int  # correctas en total
    incorrectas: int  # incorrectas en total

    @property
    def precision(self) -> float | None:
        return self.correctas_aceptadas / self.aceptadas if self.aceptadas else None


def evaluar(sujetos: list[SujetoMedido], candidata: Candidata) -> Evaluacion:
    """Cuántas máscaras acepta la candidata y cuántas de ellas son correctas (una caja)."""
    aceptados = [s for s in sujetos if caja_fiable(s.cajas[0], candidata)]
    return Evaluacion(
        candidata=candidata,
        aceptadas=len(aceptados),
        correctas_aceptadas=sum(s.correcta for s in aceptados),
        correctas=sum(s.correcta for s in sujetos),
        incorrectas=sum(not s.correcta for s in sujetos),
    )


def orden_desempate(evaluacion: Evaluacion) -> tuple:
    """Más correctas aceptadas; después la heredada, el score más alto y con tope."""
    c = evaluacion.candidata
    return (
        -evaluacion.correctas_aceptadas,
        c != HEREDADA,
        -c.score_min,
        c.relleno_max is None,
    )


def elegir_fiabilidad(evaluaciones: list[Evaluacion]) -> tuple[Evaluacion, bool]:
    """La candidata elegida y si cumple la precisión mínima (ver el método en metricas.md)."""
    con_precision = [e for e in evaluaciones if e.precision is not None]
    if not con_precision:
        raise ValueError("Ninguna candidata acepta ninguna máscara")
    cumplen = [e for e in con_precision if e.precision >= PRECISION_MIN]
    if cumplen:
        return min(cumplen, key=orden_desempate), True
    return min(con_precision, key=lambda e: (-e.precision, *orden_desempate(e))), False


# --- A2. Fiabilidad de un grupo ---


def fraccion_no_fiable(sujeto: SujetoMedido, candidata: Candidata) -> float:
    """Parte del área de la unión que aportan solo las máscaras no fiables."""
    forma = sujeto.mascaras[0].shape
    union = union_mascaras(sujeto.mascaras, forma)
    fiables = [m for m, c in zip(sujeto.mascaras, sujeto.cajas, strict=True)
               if caja_fiable(c, candidata)]
    union_fiables = union_mascaras(fiables, forma)
    area = np.count_nonzero(union)
    if area == 0:
        return 1.0
    return float(np.count_nonzero(union & ~union_fiables) / area)


def grupo_fiable(sujeto: SujetoMedido, candidata: Candidata, tolerancia: bool) -> bool:
    """Regla de grupo: todas las máscaras fiables o, con tolerancia, ≤ 10 % no fiable."""
    if tolerancia:
        return fraccion_no_fiable(sujeto, candidata) <= TOLERANCIA_GRUPO
    return all(caja_fiable(c, candidata) for c in sujeto.cajas)


def elegir_tolerancia(grupos: list[SujetoMedido], candidata: Candidata) -> bool:
    """True si se adopta la tolerancia: no acepta ningún grupo incorrecto que «todas» rechace
    y recupera al menos uno correcto."""
    recuperados = [
        g for g in grupos
        if grupo_fiable(g, candidata, tolerancia=True)
        and not grupo_fiable(g, candidata, tolerancia=False)
    ]
    return bool(recuperados) and all(g.correcta for g in recuperados)


def sujeto_fiable(sujeto: SujetoMedido, candidata: Candidata, tolerancia: bool) -> bool:
    if len(sujeto.cajas) == 1:
        return caja_fiable(sujeto.cajas[0], candidata)
    return grupo_fiable(sujeto, candidata, tolerancia)


# --- A3. Textura mínima ---


def textura_minima(maximos: list[float]) -> float:
    """P10 de max(var_figura, var_fondo), redondeado a un entero."""
    if not maximos:
        raise ValueError("No hay sujetos fiables con fondo para fijar la textura mínima")
    return float(round(np.percentile(maximos, PERCENTIL_TEXTURA)))


# --- B. Escalas de lectura ---


def l_estrella(reflectancia: float) -> float:
    """L* de CIELAB de una reflectancia (luminancia relativa Y, en (0,008856; 1])."""
    return 116 * reflectancia ** (1 / 3) - 16


def redondear_umbrales(nombre: str, umbrales: list[float]) -> list[float]:
    """Umbrales a los decimales de la cita; fallo ruidoso si dejan de ser crecientes."""
    redondeados = [round(u, FICHAS[nombre].decimales) for u in umbrales]
    if any(a >= b for a, b in zip(redondeados, redondeados[1:], strict=False)):
        raise ValueError(f"Los umbrales de '{nombre}' dejan de ser crecientes: {redondeados}")
    return redondeados


def terciles(nombre: str, valores: list[float]) -> list[float]:
    if len(valores) < 3:
        raise ValueError(f"Hacen falta al menos 3 valores para los terciles de '{nombre}'")
    return redondear_umbrales(nombre, list(np.percentile(valores, PERCENTILES_TERCILES)))


def escalas_por_definicion() -> dict[str, Escala]:
    """Las escalas con base teórica (no dependen de los datos)."""
    definiciones = {
        "luminosidad_media": (
            [l_estrella(0.09), l_estrella(0.36)],
            "por definición: L* de las reflectancias 9 % y 36 %, un paso (1 EV) por debajo y "
            "por encima del gris medio del 18 % (zonas IV y VI)",
        ),
        "recorte_sombras": ([1.0], "por definición: más del 1 % del encuadre es una zona visible"),
        "recorte_luces": ([1.0], "por definición: más del 1 % del encuadre es una zona visible"),
        "d_tercios": (
            [1 / 24, 1 / 12],
            "por definición: del centro a un punto fuerte hay 1/6 de la diagonal; la mitad "
            "cercana al punto es «cerca» (1/12) y «sobre» es la mitad de «cerca» (1/24)",
        ),
        "d_centro": ([1 / 12], "por definición: la mitad del camino entre el centro y un punto "
                               "fuerte (1/12 de la diagonal)"),
        "separacion_detalle": (
            [-1 / 3, 1 / 3],
            "por definición: una zona con el doble de varianza que la otra, (2 − 1) / (2 + 1)",
        ),
    }
    return {
        nombre: Escala(umbrales=redondear_umbrales(nombre, umbrales), origen=origen)
        for nombre, (umbrales, origen) in definiciones.items()
    }


def escalas_por_terciles(valores: dict[str, list[float]], fuentes: dict[str, str]) -> dict:
    return {
        nombre: Escala(
            umbrales=terciles(nombre, vals),
            origen=f"terciles (P33 y P67) de {fuentes[nombre]}, n = {len(vals)}",
        )
        for nombre, vals in valores.items()
    }


# --- Informe ---


def recuento_etiquetas(nombre: str, valores: list[float], escalas: EscalasLectura) -> dict:
    """Cuántos valores caen en cada etiqueta, leídos redondeados como en la cita."""
    decimales = FICHAS[nombre].decimales
    etiquetas = [leer_etiqueta(nombre, round(v, decimales), escalas) for v in valores]
    return {e: etiquetas.count(e) for e in FICHAS[nombre].etiquetas}


def imprimir_a1(evaluaciones: list[Evaluacion], elegida: Evaluacion, cumple: bool) -> None:
    e0 = evaluaciones[0]
    print(f"\nA1. Fiabilidad de la máscara ({e0.correctas + e0.incorrectas} sujetos de una "
          f"caja: {e0.correctas} correctas, {e0.incorrectas} incorrectas)")
    print("  candidata                                 aceptadas  correctas  precisión")
    for e in evaluaciones:
        precision = f"{e.precision:.3f}" if e.precision is not None else "—"
        marca = "  <- elegida" if e is elegida else ""
        print(f"  {e.candidata.describir():42s}{e.aceptadas:6d}{e.correctas_aceptadas:11d}"
              f"{precision:>11s}{marca}")
    if not cumple:
        print(f"  Ninguna llega a la precisión {PRECISION_MIN}: se declara como límite.")


def main() -> None:
    anotacion = AnotacionCalibracion.model_validate_json(
        FICHERO_ANOTACION.read_text(encoding="utf-8")
    )
    fotos = []
    for anotada in anotacion.fotos:
        fotos.append(medir_foto(anotada))
        print(f"{anotada.foto}: {len(fotos[-1].sujetos)} sujetos con caja", flush=True)

    sujetos = [s for f in fotos for s in f.sujetos]
    una_caja = [s for s in sujetos if len(s.cajas) == 1]
    grupos = [s for s in sujetos if len(s.cajas) > 1]

    # A1
    evaluaciones = [evaluar(una_caja, c) for c in CANDIDATAS]
    elegida, cumple = elegir_fiabilidad(evaluaciones)
    candidata = elegida.candidata
    imprimir_a1(evaluaciones, elegida, cumple)

    # A2
    tolerancia = elegir_tolerancia(grupos, candidata)
    print(f"\nA2. Grupos ({len(grupos)} con caja)")
    print("  foto  sujeto  cajas  fiables  no fiable  correcta  todas  tolerancia")
    for g in grupos:
        fiables = sum(caja_fiable(c, candidata) for c in g.cajas)
        print(f"  {g.foto}  s{g.numero}  {len(g.cajas):7d}  {fiables:7d}"
              f"  {fraccion_no_fiable(g, candidata):9.3f}  {'sí' if g.correcta else 'no':>8s}"
              f"  {'sí' if grupo_fiable(g, candidata, False) else 'no':>5s}"
              f"  {'sí' if grupo_fiable(g, candidata, True) else 'no':>10s}")
    print(f"  Regla elegida: {'tolerancia del 10 %' if tolerancia else 'todas fiables'}")

    # A3
    fiables = [s for s in sujetos if sujeto_fiable(s, candidata, tolerancia)]
    con_fondo = [s for s in fiables if s.var_figura is not None]
    maximos = [max(s.var_figura, s.var_fondo) for s in con_fondo]
    var_min = textura_minima(maximos)
    rechazados = [s for s in con_fondo if max(s.var_figura, s.var_fondo) < var_min]
    print(f"\nA3. Textura mínima: P{PERCENTIL_TEXTURA} de {len(maximos)} sujetos = {var_min:.0f}"
          f" (heredada: 2594)")
    for s in rechazados:
        print(f"  rechazado: {s.foto} s{s.numero} ({s.descripcion}), "
              f"max var = {max(s.var_figura, s.var_fondo):.0f}")

    # B
    fiable_foto = {
        f.foto: f.todos_con_caja and all(sujeto_fiable(s, candidata, tolerancia) for s in f.sujetos)
        for f in fotos
    }
    datos = {
        "d_equilibrio": [f.d_equilibrio for f in fotos],
        "contraste": [f.contraste for f in fotos],
        "espacio_negativo": [
            f.espacio_negativo for f in fotos if f.sujetos and fiable_foto[f.foto]
        ],
        "fuerza_convergencia": [
            f.fuerza_convergencia for f in fotos
            if f.hay_perspectiva and f.fuerza_convergencia is not None
        ],
    }
    fuentes = {
        "d_equilibrio": "las fotos de calibración",
        "contraste": "las fotos de calibración",
        "espacio_negativo": "las fotos de calibración con sujeto y medida válida",
        "fuerza_convergencia": "las fotos de calibración con perspectiva y medida válida",
    }
    nombres = [n for n, f in FICHAS.items() if f.tipo == "continua"]  # orden del registro
    todas = escalas_por_definicion() | escalas_por_terciles(datos, fuentes)
    escalas = EscalasLectura(
        version=f"{date.today().isoformat()}-recalibracion",
        provisional=False,
        escalas={n: todas[n] for n in nombres},
    )
    comprobar_escalas(escalas)

    # Recuento de etiquetas con las escalas nuevas (descriptivo)
    con_ancla = [s for s in fiables if s.d_tercios is not None]
    valores = dict(datos) | {
        "luminosidad_media": [f.luminosidad_media for f in fotos],
        "recorte_sombras": [f.recorte_sombras for f in fotos],
        "recorte_luces": [f.recorte_luces for f in fotos],
        "d_tercios": [s.d_tercios for s in con_ancla],
        "d_centro": [s.d_centro for s in con_ancla],
        "separacion_detalle": [
            indice_separacion(s.var_figura, s.var_fondo) for s in con_fondo
            if max(s.var_figura, s.var_fondo) >= var_min
        ],
    }
    print("\nB. Escalas de lectura")
    recuentos = {}
    for nombre in nombres:
        escala = escalas.escalas[nombre]
        print(f"  {nombre}: {escala.umbrales}  ({escala.origen})")
        if nombre in valores:
            recuentos[nombre] = recuento_etiquetas(nombre, valores[nombre], escalas)
            print(f"    {recuentos[nombre]}")

    ESCALAS_PATH.write_text(
        json.dumps(escalas.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    resultados = {
        "fecha": date.today().isoformat(),
        "metodo": "memory-bank/metricas.md, «Recalibración: método» (2026-12-04)",
        "a1_fiabilidad": {
            "candidatas": [
                {
                    "score_min": e.candidata.score_min,
                    "relleno_max": e.candidata.relleno_max,
                    "aceptadas": e.aceptadas,
                    "correctas_aceptadas": e.correctas_aceptadas,
                    "precision": e.precision,
                }
                for e in evaluaciones
            ],
            "elegida": {"score_min": candidata.score_min, "relleno_max": candidata.relleno_max},
            "cumple_precision": cumple,
        },
        "a2_grupos": {
            "tolerancia": tolerancia,
            "grupos": [
                {
                    "foto": g.foto,
                    "sujeto": g.numero,
                    "cajas": len(g.cajas),
                    "fraccion_no_fiable": fraccion_no_fiable(g, candidata),
                    "correcta": g.correcta,
                }
                for g in grupos
            ],
        },
        "a3_textura_minima": {
            "valor": var_min,
            "n": len(maximos),
            "rechazados": [f"{s.foto} s{s.numero}" for s in rechazados],
        },
        "b_recuentos": recuentos,
        "sujetos": [
            {
                "foto": s.foto,
                "sujeto": s.numero,
                "correcta": s.correcta,
                "cajas": [{"score": c.score, "relleno": c.relleno} for c in s.cajas],
                "var_figura": s.var_figura,
                "var_fondo": s.var_fondo,
                "d_tercios": s.d_tercios,
                "d_centro": s.d_centro,
            }
            for s in sujetos
        ],
        "fotos": [
            {
                "foto": f.foto,
                "luminosidad_media": f.luminosidad_media,
                "contraste": f.contraste,
                "recorte_sombras": f.recorte_sombras,
                "recorte_luces": f.recorte_luces,
                "d_equilibrio": f.d_equilibrio,
                "fuerza_convergencia": f.fuerza_convergencia,
                "espacio_negativo": f.espacio_negativo,
            }
            for f in fotos
        ],
    }
    FICHERO_RESULTADOS.write_text(
        json.dumps(resultados, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nEscritos: {ESCALAS_PATH}\n          {FICHERO_RESULTADOS}")
    print(f"Copiar a tools/sujetos.py: SCORE_MIN = {candidata.score_min}, RELLENO_MAX = "
          f"{candidata.relleno_max}, VAR_LAPLACIANO_MIN = {var_min}, tolerancia = {tolerancia}")


if __name__ == "__main__":
    main()
