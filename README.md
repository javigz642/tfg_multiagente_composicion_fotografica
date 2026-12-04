# Sistema multiagente para el análisis de la composición fotográfica

Trabajo de Fin de Grado — Grado en Ingeniería en Computadores, Universidad de Alcalá.
**Autor:** Edison Javier Tayan Gualoto · **Tutora:** Sira Elena Palazuelos Cagigas.

Sistema multiagente construido con [CrewAI](https://crewai.com) que analiza la composición de
una fotografía y produce una **crítica basada en métricas medibles**. Herramientas de visión
artificial clásica (OpenCV, YOLO, SAM) miden la composición; agentes LLM (Google Gemini)
deciden qué reglas tienen sentido en cada foto y redactan la crítica citando cada cifra:
`afirmación [métrica = valor]`. Lo que no se puede medir se informa aparte, marcado como tal.

> **Estado:** en desarrollo. Fases 0 (preparación) y 1 (herramientas de visión, conjunto de
> calibración y test, y recalibración) completadas; los agentes y el Flow completo llegan en la
> fase 2. El avance está en [`memory-bank/progreso.md`](memory-bank/progreso.md).

## Qué mide

| Dimensión | Métricas | Técnica |
|---|---|---|
| Composición espacial | Colocación del sujeto (tercios o centro), equilibrio visual | Máscara de SAM, mapa de saliencia |
| Líneas y dirección | Convergencia hacia un punto de fuga | Canny + Hough |
| Espacio y aislamiento | Espacio negativo, separación sujeto-fondo | SAM, varianza del Laplaciano |
| Luz y tono | Clave tonal, contraste, recortes, esquema de color | Histograma (CIELAB), k-means |

Catálogo completo de métricas y cómo se lee cada una:
[`memory-bank/metricas.md`](memory-bank/metricas.md).

## Arquitectura

Un **Flow** de CrewAI en el que el código mide y los agentes juzgan:

1. **Preparar (código):** una CNN propia (ResNet18) clasifica el contexto de la escena, YOLO
   detecta los candidatos a sujeto y se miden las métricas que no dependen del sujeto.
2. **Triaje (agente visual, VLM):** decide qué reglas aplican y cuál es el sujeto, **sin ver
   ninguna métrica**.
3. **Medir (código):** SAM segmenta el sujeto elegido y se miden las métricas que dependen de él.
4. **Crítica (dos agentes en paralelo):** el agente técnico redacta lo medido **sin ver la
   imagen**; el agente visual añade lo que las herramientas no cubren **sin ver las cifras**.
5. **Ensamblar (código):** se comprueban las citas y se genera el informe.

Detalle y justificación de cada decisión en
[`memory-bank/patronesSistema.md`](memory-bank/patronesSistema.md).

## Requisitos

- macOS con Apple Silicon (máquina de referencia) o Windows/Linux con CUDA 12.4.
- Python 3.12 y [uv](https://docs.astral.sh/uv/).
- Una clave de API de Google Gemini.

## Instalación

```bash
uv sync                  # crea .venv e instala dependencias y herramientas de desarrollo
cp .env.example .env     # rellenar GEMINI_API_KEY (y UNSPLASH_ACCESS_KEY para el conjunto de datos)
crewai login             # opcional: trazas de las ejecuciones en CrewAI AMP
```

### Modelos

Van en `models/`. El clasificador de contexto se incluye en el repositorio; YOLO y SAM no, y hay
que descargarlos de [Ultralytics](https://docs.ultralytics.com) y colocarlos en su ruta:

| Fichero | Incluido | MD5 |
|---|---|---|
| `models/clasificador_contexto/pesos_fine_tuning_ligero.pt` (+ `class_to_idx.json`, `umbral.json`) | Sí | `20ce2c480390ccf0a06f3e67bb1225ca` |
| `models/yolo/yolo11m.pt` | No | `2c2bcbb54c3829b20d31a32524ee0f03` |
| `models/sam/sam2.1_b.pt` | No | `e57666d5a782119e02af8f0de6713e32` |

Comprobar los pesos con `md5 -r models/*/*.pt` (macOS) o `md5sum models/*/*.pt` (Linux).

## Ejecución

```bash
uv run kickoff /ruta/a/la/foto.jpg
# o bien
crewai run --inputs '{"ruta_imagen": "/ruta/a/la/foto.jpg"}'

uv run plot              # dibuja el grafo del Flow en un HTML
```

Formatos admitidos: `.jpg`, `.jpeg`, `.png`, `.webp`.

## Tests y estilo

```bash
uv run pytest                   # tests rápidos (imágenes sintéticas)
uv run pytest -m integracion    # fotos reales con los modelos (lento)
uv run pytest -m api            # llaman a la API de Gemini (cuestan dinero)
uv run ruff check               # revisión de estilo y errores
```

## Estructura

```
src/tfg_multiagente_composicion_fotografica/
  main.py          # Flow (AnalisisComposicionFlow) y scripts kickoff / plot
  tools/           # herramientas de visión
tests/             # tests de pytest
models/            # pesos de la CNN, YOLO y SAM
memory-bank/       # documentación del proyecto: alcance, arquitectura, estado
```

## Reproducibilidad

Las versiones están congeladas en `uv.lock` y `torch` está fijado a 2.6.0. No actualizar las
dependencias (`uv lock --upgrade`) sin recalibrar: la máscara de SAM cambia ligeramente entre
versiones de Ultralytics. Los resultados del TFG se producen en una única máquina (Mac).
