# Contexto técnico

## Tecnologías

| Pieza | Versión | Para qué |
|---|---|---|
| Python | 3.12 (`.python-version`) | |
| uv | 0.11 | Dependencias y entorno virtual (nunca pip) |
| CrewAI | 1.15.45 (Flow) | Orquestación y agentes; extras `file-processing` y `google-genai` |
| crewai-files | 1.15.45 | `ImageFile`: pasar la foto al VLM |
| Gemini | `gemini/gemini-3.5-flash-lite` | Único modelo LLM (agentes visual y técnico) |
| OpenCV contrib | 5.1.0 | Canny, Hough, saliencia espectral, Lab, Laplaciano |
| Ultralytics | 8.4.219 | YOLO11m (detección) y SAM 2.1 base (segmentación) |
| PyTorch / torchvision | 2.6.0 / 0.21.0 (fijados) | CNN de contexto (ResNet18) |
| scikit-learn | 1.9 | k-means de la paleta |
| Pillow | 12 | Lectura de imágenes |

Las versiones exactas están congeladas en `uv.lock`.

## Máquinas

- **Mac (Apple Silicon, MPS disponible):** máquina principal. Desarrollo, calibración,
  experimentos y resultados.
- **Windows (RTX 4060, CUDA 12.4):** solo para comparar. El `pyproject.toml` instala ahí torch con
  CUDA desde el índice de PyTorch.
- **Dispositivo de cada modelo** (medido el 2026-12-04; ya no se elige por reproducibilidad):
  la CNN usa la GPU si la hay (CUDA o MPS); YOLO, CPU (en MPS da las mismas cajas y no es más
  rápido); SAM, CPU (no funciona en MPS con PyTorch 2.6). En Windows, YOLO y SAM también van en
  CPU porque el dispositivo está fijado en el código, aunque allí CUDA los admitiría.
  YOLO también, porque sus cajas van a SAM (2026-12-03).
- Dos máquinas distintas no dan resultados idénticos bit a bit: los resultados de la memoria se
  producen solo en el Mac.

## Puesta en marcha

```bash
uv sync                                   # crea .venv e instala todo
cp .env.example .env                      # y rellenar las claves
crewai login                              # una vez, para las trazas en CrewAI AMP
uv run kickoff /ruta/a/la/foto.jpg        # lanzar el Flow
uv run crewai run --inputs '{"ruta_imagen": "/ruta/a/la/foto.jpg"}'   # alternativa, trazada
uv run crewai eval --run <execution_id> --no-open   # evaluar esa ejecución (eval.jsonc)
uv run plot                               # dibujar el grafo del Flow
```

**`crewai eval` en la práctica** (CrewAI 1.15.45, comprobado el 2026-12-10):
- Siempre con `--run <id>` (el id está en `.crewai/last_run.json` tras `crewai run`). Sin él,
  si algún fichero del proyecto cambió desde la última traza, relanza el Flow **sin entradas**
  y falla (nuestro Flow necesita `ruta_imagen`).
- Usar `uv run crewai`: el `crewai` de la terminal es una instalación global (hoy la misma
  versión, pero no tiene por qué).
- AMP guarda **una evaluación por ejecución**: evaluarla otra vez devuelve la guardada, aunque
  cambie `eval.jsonc` o haya salido sin veredicto. Para otros criterios, otra ejecución. Las
  que fallan por un error de `eval.jsonc` no se guardan.
- `eval.jsonc` con **un solo caso**, que se aplica a cualquier ejecución; con varios, AMP exige
  uno por ejecución. Formato: `assertions` es un diccionario (`contains` admite una lista,
  `regex` una cadena).
- Alrededor del 40 % de las evaluaciones salen **INCONCLUSIVE**: AMP descarta el juicio si no
  encuentra literal en el informe la frase que cita el juez. Y a veces el envío de la traza
  falla por tiempo («Failed to export spans batch»): la ejecución termina, pero sin traza que
  evaluar (3 de 24 el 2026-12-10).
- AMP cuenta mal los tokens de entrada (0) y da otro coste: el que vale es el de
  `registro.json`.
- Cada evaluación se guarda en `.crewai/evaluations/<id>/` (no versionado): `report.md` y
  `run/checks.md` con el juicio de cada criterio.

Para ver los informes en la web: servir la raíz del proyecto con Live Server (VS Code; el
puerto está en `.vscode/settings.json`) o con `python3 -m http.server --bind 127.0.0.1`, y
abrir `web/index.html`. Live Server solo escucha en `127.0.0.1` por defecto: no activar la
opción de la IP local, porque sirve toda la carpeta, `.env` incluido.

Variables de `.env` (plantilla en `.env.example`): `GEMINI_API_KEY`, `MODEL`,
`CREWAI_TRACING_ENABLED=true`, `UNSPLASH_ACCESS_KEY`. El modelo del sistema se fija en el código;
`MODEL` solo sirve para experimentar.

## Modelos (`models/`)

| Fichero | MD5 | ¿Versionado? |
|---|---|---|
| `yolo/yolo11m.pt` | `2c2bcbb54c3829b20d31a32524ee0f03` | No |
| `sam/sam2.1_b.pt` | `e57666d5a782119e02af8f0de6713e32` | No |
| `clasificador_contexto/pesos_fine_tuning_ligero.pt` | `20ce2c480390ccf0a06f3e67bb1225ca` | Sí (no se puede descargar) |
| `clasificador_contexto/class_to_idx.json` | `90fb1aba7d88ace9ad401b25081c4339` | Sí |
| `clasificador_contexto/umbral.json` | `e365997253e68cd6829e97f5e9e64c7b` | Sí |

Copiados de la v1 el 2026-11-26; los MD5 de YOLO y SAM coinciden con los de referencia de la v1.

## Estructura del repositorio

```
src/tfg_multiagente_composicion_fotografica/
  main.py          # Flow (AnalisisComposicionFlow), validación de la entrada (formato y
                   # límite de 80 MP) y scripts kickoff / plot
  metricas.py      # contrato: fichas, métricas, informes y escalas de lectura
  agentes.py       # piezas comunes: modelo, YAML con sus huecos, reintentos, Intento
  agente_visual.py # textos del agente visual (sus dos tareas), aspectos y crear_agente_visual
  triaje.py        # agente visual: esquema, coherencia y cajas → SujetoAMedir
  consolidar.py    # aplicable × medible: hechos ordenados por W, no medido y discrepancias
  critica.py       # agente técnico: prompt con los hechos y verificador de citas
  observaciones.py # agente visual (5b): aspectos no medidos, sin cifras, y su verificador
  informe.py       # informe y registro de cada ejecución: tiempos, tokens, coste y carpeta
                   # en outputs/ejecuciones/<AAAAMMDD-HHMMSS>_<foto>/
  indice.py        # outputs/ejecuciones/indice.json para la web: ejecuciones, catálogo y
                   # nombres del informe
  prompts/         # textos de los agentes, un YAML por agente con su `version`
                   # (agente_visual.yaml, agente_tecnico.yaml); los carga el módulo del
                   # agente (agente_visual.py, critica.py), con su guarda
  parametros/      # escalas_lectura.json, modelo_nulo_fuga.json, pesos_contextuales.json (W),
                   # tarifa_llm.json (precio del modelo con su fecha y su fuente)
  tools/           # herramientas de visión (fase 1)
    imagen.py        # carga y reescalado al lado de trabajo (1024 px)
    contexto.py      # CNN de contexto y pesos W
    verificacion.py  # imágenes de verificación → outputs/verificacion/<herramienta>/
    luz_tono.py      # exposición y esquema cromático
    lineas.py        # convergencia hacia un punto de fuga (Canny + Hough, modelo nulo)
    saliencia.py     # equilibrio visual (residuo espectral, centro de masa)
    deteccion.py     # YOLO: cajas numeradas para el triaje
    sujetos.py       # SAM: colocación, espacio negativo y separación de 1 a 3 sujetos
tests/             # tests de pytest (ayudas.py y conftest.py: fotos de calibración y limpieza)
web/               # visor de los informes: index.html, css/styles.css, js/ (datos.js, ui.js,
                   # app.js, views/inicio.js y views/informe.js); ver patronesSistema.md
experimentos/      # conjunto_datos.py (selección y reparto), umbral_yolo.py,
                   # anotar.py (hojas de anotación de calibración y test, máscaras e importación),
                   # ejecutar_lote.py, analizar_lote.py, determinismo.py, hoja_juicio.py,
                   # sensibilidad_pesos.py, contexto_fila.py, estabilidad_triaje.py y
                   # modelo_superior.py y tablas_memoria.py (fase 3) y
                   # recalibrar.py (fiabilidad de SAM, textura mínima y escalas de lectura)
models/            # pesos de YOLO, SAM y la CNN
memory-bank/       # este memory bank
data/  outputs/    # fotos y salidas regenerables (no versionados)
```

## Restricciones técnicas

- **No ejecutar `uv lock --upgrade`** sin recalibrar: en la v1, la máscara de SAM cambiaba entre
  versiones de ultralytics (del 0,1 al 0,3 % de los píxeles).
- **Solo `opencv-contrib-python`** (2026-12-02): ultralytics pide `opencv-python`, pero las dos
  escriben el mismo binario (`cv2/cv2.abi3.so`) y gana la última en instalarse, aunque tengan la
  misma versión. Si gana la básica, `cv2.saliency` queda vacío (pasó en este entorno; en la v1
  funciona por el orden de instalación). `[tool.uv] exclude-dependencies = ["opencv-python"]`
  la quita del lock; contrib la contiene entera. Comprobado: luz y tono y líneas dan informes
  idénticos con los dos binarios en las 100 fotos de calibración. Si alguna vez desaparece
  contrib: `uv sync --reinstall-package opencv-contrib-python`.
- **`gemini-3.5-flash-lite` ignora la temperatura** (y top-p y top-k), según la documentación de
  Google; la semilla solo es de mejor esfuerzo. La reproducibilidad del LLM no se consigue
  fijando parámetros, sino guardando sus respuestas.
- **Cómo se llama a un agente en CrewAI 1.15.45** (comprobado en el código instalado,
  2026-12-04): `Agent.kickoff(mensaje, response_format=Modelo, input_files={...})`, sin crew.
  Devuelve `.pydantic`, `.raw` y `.usage_metrics` (tokens de entrada y salida). Si la respuesta
  no pasa la validación del modelo, CrewAI hace **otra llamada al LLM** para convertirla y, si
  falla, devuelve `pydantic=None` sin avisar: por eso las reglas entre campos no van en
  validadores del esquema (ver `patronesSistema.md`).
- **Imágenes a Gemini:** llegan después del texto, en el orden del diccionario `input_files` y
  **sin su nombre**; el prompt se refiere a ellas por su orden (lo comprueba un test). CrewAI
  no las reescala.
- **Pasos del Flow en paralelo:** los métodos síncronos se ejecutan en hilos y los que escuchan
  al mismo paso se lanzan a la vez (así van `detectar` y `medir_globales`).
- **Unir dos ramas:** `@listen(and_(medir_globales, or_(medir_sujetos, SIN_SUJETO)))` espera
  a las medidas globales y a SAM, o a la etiqueta del router si no hay sujeto. Comprobado con
  un Flow de juguete (2026-12-05): se ejecuta una sola vez y al final en los 4 casos (con y
  sin sujeto, termine antes una rama u otra).

## Problemas conocidos

- **Aviso `objc ... AVFFrameReceiver is implemented in both`** al importar `crewai_files` y
  OpenCV juntos: PyAV (`av`, dependencia de crewai-files) y OpenCV incluyen la misma librería de
  captura de vídeo de macOS. No afecta porque el sistema no usa vídeo.
- **Ultralytics instala `pi-heif` por su cuenta** (visto el 2026-12-04): sustituye `Image.open`
  de PIL y, cuando PIL no reconoce un fichero, ejecuta `check_requirements("pi-heif")`, que lo
  instala en `.venv` fuera del `uv.lock`. Lo dispara algún test rápido (probablemente el de un
  fichero que no es una imagen en `test_main.py`). `uv sync` lo vuelve a quitar. El sistema no
  lo usa: solo añade la lectura de HEIC a PIL, y las herramientas leen con OpenCV
  (`cargar_imagen`). No se desactiva (decisión del usuario, 2026-12-04). Si algún día molestara,
  la variable de entorno `YOLO_AUTOINSTALL=false` lo evita.
- **Ruido de CrewAI en la consola** al llamar a un agente: paneles «LiteAgent Started /
  Completed» (aunque `verbose=False`) y avisos `DeprecationWarning` de su propio código
  (`function_calling_llm`, `allow_code_execution`, `reasoning`), no del nuestro. No afectan.
- **Aviso «Using an approximate input token count for model 'gemini-3.5-flash-lite'»** en
  cada llamada (visto el 2026-12-08): sale de `BaseLLM.get_input_tokens_count`, una
  estimación previa (un token por cada 4 caracteres) con la que CrewAI comprueba si el mensaje
  cabe en la ventana de contexto. **No afecta al coste:** los tokens del registro los devuelve
  Gemini en su respuesta (`usage_metadata`). Se ve en las cifras: el triaje registra unos
  2.960 tokens de entrada, con las dos imágenes; contando caracteres saldrían unos 700.

## Herramientas de desarrollo

Grupo `dev` del `pyproject.toml` (se instala con `uv sync`, no forma parte del sistema).

- **pytest:** tests en `tests/test_*.py`. Tres grupos por marcador:

  | Comando | Qué ejecuta |
  |---|---|
  | `uv run pytest` | Solo los rápidos (imágenes sintéticas, segundos) |
  | `uv run pytest -m integracion` | Fotos reales con YOLO, SAM y la CNN (minutos) |
  | `uv run pytest -m api` | Llamadas a Gemini (cuestan dinero) |
  | `uv run pytest -m ""` | Todo |

  `--strict-markers` hace que un marcador mal escrito sea un error. `tests/` está en el
  `pythonpath` para poder importar módulos de ayuda de los tests.
- **openpyxl** (3.1.5): crea y lee las hojas de anotación de calibración. Viene con CrewAI y no
  se declara en el `pyproject.toml` (decisión del usuario, 2026-12-04).
- **PyYAML** (6.0): lee `prompts/*.yaml`. Como openpyxl, viene con CrewAI y no se declara.
- **Tests con Gemini** (`-m api`): guardan cada resultado en `outputs/triaje_api/<foto>.json`,
  `outputs/critica_api/<foto>.json` y `outputs/observaciones_api/<foto>.json`, para no tener
  que repetir una llamada si se pierde la salida de la consola. `-m api` lanza todos (10
  llamadas como mínimo); para uno solo, con su
  fichero: `uv run pytest tests/test_critica_api.py -m api -s`. Los de la crítica usan la
  anotación de calibración como triaje, para no pagar también la llamada del agente visual.
- **ruff:** `uv run ruff check` (y `--fix` para lo seguro). Líneas de 100 caracteres; reglas
  E, W, F, I, B y UP. No se usa `ruff format`.
- Se ejecutan los dos después de cada cambio de código.

## Servicios externos

- **CrewAI AMP:** sesión iniciada; `CREWAI_TRACING_ENABLED=true`. Cada ejecución imprime un enlace
  a su traza.
- **Unsplash API:** para descargar el conjunto de datos. Hay que llamar al endpoint de descarga de
  cada foto, guardar la atribución (autor e id) y respetar el límite de peticiones.

## Git

- Repositorio en GitHub (`origin`), rama principal `main`. Cada tarea (una fase o una tarea dentro
  de una fase) se hace en su propia rama, `tipo/descripcion-corta`, creada y subida por el usuario
  antes de empezar (decisión del usuario, 2026-11-27).
- **Sí se versionan** el memory bank y los pesos de la CNN con sus JSON (decisión del usuario,
  2026-11-26).
- No se versionan: `CLAUDE.md`, `AGENTS.md`, `docs/`, `.env`, `.venv/`, `data/`, `outputs/` y los
  pesos de YOLO y SAM.
