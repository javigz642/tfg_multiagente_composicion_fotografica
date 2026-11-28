# Progreso

## Estado por fase

| Fase | Qué incluye | Termina cuando… | Estado |
|---|---|---|---|
| 0 | Preparación: esqueleto, entorno, modelos, documentación | El esqueleto instala, el Flow arranca, los tests pasan y la documentación está escrita | **Hecha** (2026-11-26) |
| 1 | Herramientas: portar las de la v1, ajuste de convergencia, varios sujetos (imprescindible); conjuntos de calibración y test; recalibración | Tests en verde con imágenes sintéticas y reales | Pendiente |
| 2 | Flow y agentes: triaje con cajas numeradas, agentes técnico y visual, verificador de citas | `crewai run` analiza una foto de principio a fin y pasa `crewai eval` | Pendiente |
| 3 | Evaluación: criterios, anotación del conjunto de test (creado en la fase 1), ejecuciones | Criterios medidos y resultados guardados | Pendiente |
| 4 | Memoria | — | Pendiente |

## Qué funciona

- `uv sync` crea el entorno; todas las dependencias importan (OpenCV contrib con saliencia, MPS
  disponible).
- `uv run kickoff <foto>` ejecuta el Flow (solo valida la entrada) y deja traza en CrewAI AMP.
- `uv run pytest`: 4 tests de la validación de entrada, en verde. `uv run ruff check`: sin avisos.

## Qué falta

Todo lo de las fases 1 a 4.

## Decisiones aplazadas (no olvidar)

Se definen más adelante, pero **en el momento indicado**:

| Qué | Cuándo | Notas |
|---|---|---|
| Criterios de éxito de los experimentos | Antes de la evaluación (fase 3) y **antes de ver ningún resultado** | Como en la v1: no se relajan después. A tener en cuenta: medir con fotos de prueba que no se hayan usado para calibrar y dar intervalos de confianza de κ; anotar cada foto **antes** de ver la salida del sistema; `crewai eval` (un LLM como juez) sirve de comprobación, no de evaluación principal |
| Prompts del triaje | Al construir el triaje (fase 2) | Definición concreta de perspectiva (qué cuenta como líneas que convergen). **Apunte (2026-11-27): pasar dos imágenes al VLM**, la original limpia y la misma con las cajas numeradas. Motivos: el κ 0,77 de perspectiva de la v1 se midió con la original sin cajas (`aplicabilidad_vlm.py`), y las cajas tapan contenido y añaden bordes rectos que meten ruido al juzgar la perspectiva. En el prompt, nombrar cada imagen («1: original; 2: con cajas, solo para elegir sujetos por su número»); mismo tamaño en las dos para que `caja_aprox` coincida con las coordenadas de YOLO; cajas de trazo fino. En 5b, solo la original |
| Recalibración de umbrales | Al final de la fase 1, después de portar las herramientas y de crear los conjuntos | En el Mac y **solo con el conjunto de calibración**. Incluye `escalas_lectura.json` (las escalas de lectura de las 11 métricas; hasta entonces, provisionales). **Los sujetos los marca el usuario** (organización y cajas) en las fotos de calibración: el triaje no existe hasta la fase 2, y así las escalas que dependen del sujeto (`d_tercios`, `d_centro`, `espacio_negativo`, `separacion_detalle`) no arrastran los errores del VLM (2026-11-28) |
| Umbral bajo de YOLO para las cajas numeradas | Fase 1 o 2 | Cuántas cajas se dibujan sin saturar la imagen |
| Conjunto de datos (Unsplash) | Descarga y separación: fase 1, **antes de la recalibración**. Anotación del test: fase 3 | **Volver a descargarlo todo por la API** (en la v1 parte fue manual). Decidir si son las mismas fotos o una selección nueva; añadir la anotación de organización; variantes degradadas a propósito (recortes, desaturadas). **Calibración y test se crean a la vez (2026-11-28):** mismo criterio de selección, separación aleatoria con semilla fija y estratificada por contexto, y lista de ids de cada conjunto guardada. El test queda **cerrado**: no se mira ni se pasa por el sistema hasta la fase 3, donde se fijan los criterios, se anota y solo después se ejecuta |
| Estructura de la memoria | Cuando el sistema funcione de principio a fin | |
| Interfaz gráfica | Al final, solo si sobra tiempo | Se puede adaptar la de Streamlit de la v1 |

## Trabajo futuro (fuera de alcance)

Métricas de relación entre sujetos · comparación formal con la v1 · comparación de modelos ·
anclar los tercios a ojos o cara · reentrenar la CNN.

## Problemas conocidos

Ver `contextoTecnico.md` (aviso `objc` de PyAV y OpenCV; convivencia de las dos variantes de
OpenCV).

## Evolución de las decisiones

| Fecha | Decisión |
|---|---|
| 2026-11-26 | La v2 sustituye a la v1 y apenas se compara con ella; la tutora lo aprueba |
| 2026-11-26 | Arquitectura: Flow, 2 agentes, 3 llamadas al LLM; el código mide, los agentes juzgan |
| 2026-11-26 | Se descarta la delegación entre agentes (rompe el triaje ciego y la reproducibilidad) |
| 2026-11-26 | La CNN fija el contexto y los pesos W; el VLM puede discrepar, pero no los cambia |
| 2026-11-26 | Convergencia: fuera el filtro de apertura; aplicabilidad al VLM; modelo nulo como validez |
| 2026-11-26 | Varios sujetos: solo el nivel imprescindible |
| 2026-11-26 | Todo con `gemini-3.5-flash-lite`; el Mac es la máquina principal; solo terminal |
| 2026-11-26 | Documentación con el patrón memory bank (Cline), en español |
| 2026-11-26 | pytest y ruff aprobados y configurados (misma configuración que la v1) |
| 2026-11-26 | Se versionan el memory bank y los pesos de la CNN |
| 2026-11-26 | El usuario es el único anotador del conjunto de datos; la tutora lo aprueba |
| 2026-11-26 | Fuera el horizonte: era el componente que más fallaba en la v1. Líneas = solo convergencia |
| 2026-11-26 | Contrato común de métricas (regla de la ficha; lectura, cita y motivo calculados en código) y catálogo de 11 métricas (`metricas.md`) |
| 2026-11-26 | Se mantienen contraste y recortes; el alcance de luz y tono pasa a «exposición y color» |
| 2026-11-27 | Una rama por tarea (`tipo/descripcion-corta`), creada y subida a GitHub por el usuario antes de empezar |
| 2026-11-28 | Los conjuntos de calibración y test se crean a la vez en la fase 1, antes de recalibrar (separación aleatoria y estratificada; el test queda cerrado hasta la fase 3). En calibración, los sujetos los marca el usuario |
