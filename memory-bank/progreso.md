# Progreso

## Estado por fase

| Fase | Qué incluye | Termina cuando… | Estado |
|---|---|---|---|
| 0 | Preparación: esqueleto, entorno, modelos, documentación | El esqueleto instala, el Flow arranca, los tests pasan y la documentación está escrita | **Hecha** (2026-11-26) |
| 1 | Herramientas: portar las de la v1, ajuste de convergencia, varios sujetos (imprescindible); conjuntos de calibración y test; recalibración | Tests en verde con imágenes sintéticas y reales | **Hecha** (2026-12-04) |
| 2 | Flow y agentes: triaje con cajas numeradas, agentes técnico y visual, verificador de citas | `crewai run` analiza una foto de principio a fin y pasa `crewai eval` | **Hecha** (2026-12-10). `crewai run` analiza una foto de principio a fin; `crewai eval` se ejecutó con criterios fijados antes: pasan C1, C2, C4 y las comprobaciones, **C3 no** en f175 (límite declarado, decisión del usuario; ver «Evolución de las decisiones») |
| 3 | Evaluación: criterios, anotación del conjunto de test (creado en la fase 1), ejecuciones | Criterios medidos y resultados guardados | **Hecha** (2026-12-26): protocolo aprobado (2026-12-11, `evaluacion.md`); ensayo en calibración ejecutado (2026-12-13); anotación del test terminada (2026-12-14); hoja de juicio probada (2026-12-15); congelación y test ejecutado y analizado (2026-12-15): todos los criterios automáticos se cumplen; juicio de los textos (2026-12-21): E5, E6 y E8 cumplen, E7 no; descriptivos D6–D9 (2026-12-21): `gemini-3.8-flash` no es «mejor» por la regla fijada; tablas para la memoria (2026-12-21, `data/tablas_memoria/`; PR #28) |
| 4 | Memoria | — | **En curso**: estructura aprobada (2026-12-26, `memoria.md`) |

## Qué funciona

- `uv sync` crea el entorno; todas las dependencias importan (OpenCV contrib con saliencia, MPS
  disponible).
- `uv run kickoff <foto>` ejecuta el Flow de principio a fin (validar la entrada; detección y
  medidas globales en paralelo; triaje y observaciones en paralelo; SAM si hay sujeto;
  consolidar; crítica; ensamblar), imprime el informe, deja la carpeta de la ejecución en
  `outputs/ejecuciones/` y una traza en CrewAI AMP.
- **`crewai run` y `crewai eval`** (fase 2, tarea 6): `uv run crewai run --inputs '{"ruta_imagen": …}'`
  lanza el Flow trazado en AMP y `uv run crewai eval --run <id> --no-open` lo evalúa con los
  criterios de `eval.jsonc` (C1–C4 y comprobaciones; el resultado del Flow es el informe).
  Con los prompts del 2026-12-10, en 10 fotos de calibración y f175: C1, C2 y C4 pasan; C3
  falla en 5 de 9 (límite declarado). Unos 0,0042 USD y 25–50 s por foto.
- **Informe y registro** (fase 2, tarea 5): `informe.py` escribe `informe.md`,
  `registro.json` y la copia de las imágenes de verificación de cada ejecución, con la
  duración de cada paso, los tokens y el coste (tarifa en `parametros/tarifa_llm.json`).
  Probado de principio a fin con las herramientas reales en f175 y los agentes repitiendo
  respuestas de Gemini ya guardadas (sin coste), y con una ejecución real en f123
  (2026-12-08): 3 llamadas al primer intento, 6,2 s y 0,0036 USD por foto.
- **Interfaz web** (2026-12-08): `web/` visualiza las ejecuciones ya hechas (sin API ni
  Gemini), con lo mismo que `informe.md`; `indice.py` escribe `outputs/ejecuciones/indice.json`
  al final de cada ejecución y cada carpeta lleva `foto.png`. Se abre con Live Server desde la
  raíz del proyecto. Comprobada con una prueba de humo en Node (ejecuciones reales de f123 y
  f066 y sintéticas sin sujeto, «otro» y «varios»); falta que el usuario la revise en el
  navegador.
- **Observaciones visuales no medidas** (fase 2, tarea 4): `observaciones.py` con el agente
  visual (sección `observaciones` de `prompts/agente_visual.yaml`, versión 2026-12-05), una
  lista cerrada de 10 aspectos, de 0 a 3 observaciones y su verificador (sin cifras ni
  corchetes). Textos y guardas del agente visual en `agente_visual.py`. Probado con Gemini
  en 3 fotos de calibración (2026-12-05): las 3 pasan el verificador al primer intento,
  unos 2.100 tokens por llamada (≈ 3,5 s).
- **Consolidar** (fase 2, tarea 2): `consolidar.py` reparte cada métrica en hecho citable
  (ordenado por W), «no se pudo medir» (agrupado por regla, sujeto y motivo), discrepancia o
  nada, con guardas de coherencia. Probado con las herramientas reales y la anotación como
  triaje en 5 fotos de calibración; sin discrepancias en las 100.
- **Crítica medida** (fase 2, tarea 3): `critica.py` con el agente técnico (prompt en
  `prompts/agente_tecnico.yaml`), el verificador de citas (`errores_critica`) y los
  reintentos; paso `critica` del Flow. Piezas comunes de los agentes en `agentes.py`.
  Probada con Gemini en 2 fotos de calibración (2026-12-05), con 3 versiones del prompt:
  todas las respuestas pasan el verificador al primer intento, con unos 1.300–2.000 tokens
  por llamada (≈ 2 s). Versión vigente: 2026-12-05.3.
- **Triaje** (fase 2, tarea 1): `triaje.py` con el esquema, la coherencia (`errores_triaje`),
  hasta 2 reintentos con los errores y la conversión de cajas a `SujetoAMedir`; prompts en
  `prompts/agente_visual.yaml` con su versión y su guarda de huecos. Probado con Gemini en 3
  fotos de calibración (2026-12-04): respuestas coherentes, unos 3.100 tokens por llamada
  (≈ 3.000 de entrada con las dos imágenes, ≈ 150 de salida).
- **Contrato de métricas** (fase 1, tarea 1): `metricas.py` con el registro de las 11 fichas,
  `Metrica` con su validador, `id` y `cita` calculados, `InformeHerramienta`, y carga y guarda de
  `parametros/escalas_lectura.json` (recalibrada; la etiqueta se lee del valor redondeado como
  en la cita).
- **Conjunto de datos** (fase 1, tarea 8, adelantada; fusionado en `main` con el PR #2): 200
  fotos, 100 en `data/calibracion/` y 100 en `data/test/` (cerrado hasta la fase 3), con
  `experimentos/conjunto_datos.py` y su `comprobar` correcto.
- **Luz y tono** (fase 1, tarea 2): `tools/luz_tono.py` publica las 5 métricas con el contrato
  y su evidencia, y guarda la imagen de verificación en `outputs/verificacion/luz_tono/`.
  Determinista en las 100 fotos de calibración.
- **Líneas y convergencia** (fase 1, tarea 3): `tools/lineas.py` publica `fuerza_convergencia`
  con el modelo nulo como validez, su evidencia y la imagen de verificación en
  `outputs/verificacion/lineas/`. Da lo mismo que el estimador de la v1 en las 100 fotos de
  calibración y es determinista.
- **Saliencia y equilibrio** (fase 1, tarea 4): `tools/saliencia.py` publica `d_equilibrio`
  con la dirección del desplazamiento en el detalle, su evidencia y la imagen de verificación
  en `outputs/verificacion/saliencia/`. Determinista en las 100 fotos de calibración.
- **CNN de contexto y W** (fase 1, tarea 5): `tools/contexto.py` devuelve `Contexto` (etiqueta,
  confianza, fila de W y, como evidencia, las probabilidades y el umbral). La entrada del Flow
  rechaza fotos de más de 80 MP. Determinista en las 100 fotos de calibración.
- **Detección de cajas** (fase 1, tarea 6): `tools/deteccion.py` devuelve `Deteccion`, con
  todas las cajas de YOLO con confianza ≥ 0,20 numeradas de izquierda a derecha, la imagen del
  triaje (solo números) y la de verificación (con clase y confianza), en
  `outputs/verificacion/deteccion/`. Determinista en las 100 fotos de calibración.
- **Sujetos** (fase 1, tarea 7): `tools/sujetos.py` mide de 1 a 3 sujetos (cada uno, la unión
  de sus cajas) con SAM: `d_tercios`, `d_centro` y `separacion_detalle` por sujeto y
  `espacio_negativo`, con los motivos de lo no medido, su evidencia y la imagen de verificación
  en `outputs/verificacion/sujetos/`. Determinista en las fotos de calibración.
- **Hojas de anotación de calibración** (fase 1, tarea 8): `experimentos/anotar.py` (antes `anotar_calibracion.py`)
  (`preparar`, `segmentar`, `importar`), con la guía fijada en `conjuntoDatos.md`. Anotación
  terminada en `data/anotacion_calibracion.json`: 100 fotos, 76 sujetos (12 sin caja),
  perspectiva sí en 22 y 56 de 64 máscaras correctas; detección congelada en
  `data/cajas_calibracion.json`.
- **Recalibración** (fase 1, tarea 9): `experimentos/recalibrar.py` fija la fiabilidad de las
  máscaras, la textura mínima y las escalas de lectura con el método aprobado antes de mirar
  los datos (`metricas.md`). Escribe `parametros/escalas_lectura.json` (ya no provisional) y
  `data/recalibracion.json` (medidas y decisiones).
- `uv run pytest`: 728 tests rápidos en verde (10 del Flow y la entrada, 67 del contrato, 8
  del conjunto de datos, 4 de la imagen, 23 de luz y tono, 59 de líneas, 35 de saliencia, 37
  de contexto, 10 de detección, 72 de sujetos, 63 de la anotación, 27 de la recalibración,
  59 del triaje, 34 de consolidar, 10 de las piezas comunes de los agentes, 39 de la
  crítica, 29 de las observaciones, 31 del informe, 12 del índice de la web, 20 del lote, 24 del análisis, 11 de la hoja de juicio y el determinismo, 25 de los descriptivos y 21 de las tablas de la memoria). `uv run pytest -m api`: 5 del triaje, 2 de la crítica
  y 3 de las observaciones con Gemini (cuestan dinero).
  `uv run pytest -m integracion`: 640 en verde y 60 saltados (el de grupo en las fotos con
  menos de 2 cajas), en luz y tono, líneas, saliencia, contexto, detección y sujetos sobre las
  fotos de calibración, con las escalas y los umbrales recalibrados. `uv run ruff check`: sin
  avisos.

## Qué falta

Queda la **fase 4 (memoria)**: estructura aprobada el 2026-12-26 (`memoria.md`), sin nada escrito
todavía. El siguiente paso es crear el Word y trasplantar los apartados que se reutilizan.

Fase 2 hecha (2026-12-10). Fase 3 hecha (2026-12-26): protocolo aprobado el 2026-12-11
(`evaluacion.md`). El 2026-12-13, scripts del ensayo escritos y el ensayo ejecutado: los criterios automáticos
cumplen (`evaluacion.md`). El 2026-12-14, anotación del test terminada
(`data/anotacion_test.json`) y decidido no hacer la ronda de ajuste. El 2026-12-15, hoja de
juicio probada en 5 fotos: la tarea 2 está hecha. El mismo día, congelación (tarea 3) y
el test, ejecutado una sola vez y analizado (tarea 4): E1–E4 y E9 cumplen (`evaluacion.md`,
«Resultados»). El 2026-12-21, juicio de los textos (tarea 5): E5 0,99, E6 0,97 y E8 0,94
cumplen; E7 0,20 no (≤ 0,15). El mismo día, los descriptivos D6–D9 (tarea 6, `evaluacion.md`):
`gemini-3.8-flash` no es «mejor» por la regla fijada antes. También el 2026-12-21, las
tablas para la memoria (tarea 7, `experimentos/tablas_memoria.py`), fusionadas en `main` con el
PR #28.

## Decisiones aplazadas (no olvidar)

Se definen más adelante, pero **en el momento indicado**:

| Qué | Cuándo | Notas |
|---|---|---|
| Criterios de éxito de los experimentos | **Hecho** (2026-12-11): protocolo en `evaluacion.md`, aprobado antes de ver ningún resultado | Notas que llevaron al protocolo. Como en la v1: no se relajan después. A tener en cuenta: medir con fotos de prueba que no se hayan usado para calibrar y dar intervalos de confianza de κ; anotar cada foto **antes** de ver la salida del sistema; `crewai eval` (un LLM como juez) sirve de comprobación, no de evaluación principal; para la elección del sujeto, el IoU entre la máscara unida del sistema y la de la anotación, no la coincidencia exacta de cajas; y la frecuencia de «sin caja» por contexto, que mide el límite declarado (2026-11-28). **Observaciones (5b), anotado el 2026-12-05:** tasa de solape con las reglas medidas (también con `crewai eval`), número de observaciones por foto y reparto de aspectos; en la primera prueba siempre dio 3, «planos» salió en las 3 fotos y en f175 comentó la perspectiva como «líneas guía». **Tarea 6 (2026-12-10):** el solape de 5b (C3) lo juzga el usuario, no `crewai eval` (su juez lee como medidos aspectos que no lo son); C1–C4 de `eval.jsonc` sirven de comprobación; comparación pequeña con un modelo superior (mismos prompts y criterios fijados antes), que mire también C1 y C3; `crewai eval` deja ≈ 40 % de evaluaciones sin veredicto y algunas ejecuciones sin traza: contarlas aparte |
| Prompts del triaje | **Hecho** (2026-12-04): `prompts/agente_visual.yaml`, con la guía de anotación, las dos imágenes y sin el contexto de la CNN (ver `patronesSistema.md`) | Notas que llevaron al prompt: definición concreta de perspectiva (qué cuenta como líneas que convergen). **Apunte (2026-11-27): pasar dos imágenes al VLM**, la original limpia y la misma con las cajas numeradas. Motivos: el κ 0,77 de perspectiva de la v1 se midió con la original sin cajas (`aplicabilidad_vlm.py`), y las cajas tapan contenido y añaden bordes rectos que meten ruido al juzgar la perspectiva. En el prompt, nombrar cada imagen («1: original; 2: con cajas, solo para elegir sujetos por su número»); mismo tamaño en las dos, para que cada caja señale el mismo contenido en la original; cajas de trazo fino. En 5b, solo la original. **Sujeto sin caja (2026-11-28):** una caja solo vale si contiene al sujeto entero; si el sujeto no tiene caja propia, su lista va vacía, y nunca se elige una caja solo porque exista. Es el caso trampa: en la calibración de la v1, YOLO daba caja de otro objeto en 1 foto con sujeto (el jarrón de una vela cuyo protagonista es el humo) y en 2 de arquitectura sin sujeto (un coche y una bicicleta delante del edificio). **Imágenes (2026-12-03):** la de cajas (`<foto>_cajas.png`) es la imagen de trabajo de 1024 px, así que la limpia debe ser también la de trabajo. Con el umbral de 0,20, 7 fotos de calibración tienen más de 10 cajas (máximo 20): conviene mirar en ellas si el VLM elige bien |
| Recalibración de umbrales | **Hecha** (2026-12-04) | Método fijado antes de cruzar ningún dato y resultados en `metricas.md` (secciones «Recalibración»); script `experimentos/recalibrar.py`. Se hizo solo con el conjunto de calibración y los sujetos anotados por el usuario, para que las escalas que dependen del sujeto no arrastren los errores del VLM |
| Conjunto de datos (Unsplash) | Descarga y separación: **hechas** (2026-12-01; diseño en `conjuntoDatos.md`). Anotación de calibración: fase 1, después de portar YOLO. Anotación del test: fase 3 | Selección nueva de 200 fotos (decidido el 2026-12-01). **Variantes degradadas:** no se guardan; se deciden con los criterios de la fase 3. **Calibración y test se crean a la vez (2026-11-28):** mismo criterio de selección, separación aleatoria con semilla fija y estratificada por contexto, y lista de ids de cada conjunto guardada. El test queda **cerrado**: no se mira ni se pasa por el sistema hasta la fase 3, donde se fijan los criterios, se anota y solo después se ejecuta. **Anotación del test (2026-12-04):** en hojas de cálculo como las de calibración, que el asistente genera cuando el usuario las pida; si se preanota con un LLM se decide entonces (recomendación: no, porque es la referencia con la que se mide el VLM). **Decidido el 2026-12-11** (`evaluacion.md`): el usuario anota todo, sin propuesta del LLM; las variantes degradadas quedan fuera (trabajo futuro) |
| Registro de cada ejecución | **Construido** (2026-12-08, `informe.py`; ver `patronesSistema.md`); se analiza en la fase 3 | Aprobado por el usuario (2026-12-04). Un fichero por ejecución con la salida estructurada de cada llamada al LLM, tokens de entrada y salida, latencia de cada paso (también de las herramientas de visión), modelo y fecha. El coste se calcula con los tokens y la tarifa del modelo, anotada con su fecha porque las tarifas cambian. Comprobar en la versión instalada de CrewAI cómo da los tokens. Las respuestas guardadas son la única forma de reproducir un informe (el modelo ignora la temperatura). En la fase 3: latencia, tokens y coste por foto, y estabilidad del triaje repitiéndolo sobre una muestra, con los criterios fijados antes de ver resultados |
| Estructura de la memoria | **Hecha** (2026-12-26): índice aprobado por el usuario, en `memoria.md` | La memoria se escribe en Word, como en la v1 (2026-12-21); las tablas de resultados de la fase 3 ya están en `data/tablas_memoria/` |
| Interfaz gráfica | **Hecha** como visor de solo lectura (2026-12-08, `web/`; ver `patronesSistema.md`). El paso (3), la API de FastAPI, lo descarta el usuario | Historia: **maqueta web en `../WEB-TFG`** (2026-12-05, fuera de este repositorio): HTML, CSS y JS sin dependencias; los datos solo se piden en `js/api.js`, hoy con datos simulados (`js/mock-data.js`). **Plan aprobado (2026-12-05):** (1) ahora no se toca: la tarea 5 diseña el informe para la terminal y como un JSON por ejecución, y es la web la que se adapta a ese contrato, no al revés; (2) al cerrar la fase 2, si se quiere para la defensa, la web lee los JSON de informes ya generados (servidor estático, sin FastAPI y sin coste de Gemini); (3) API de FastAPI con subida de fotos, solo al final y si sobra tiempo (cada foto son 3 llamadas a Gemini). **Desajustes de la maqueta que hay que corregir al conectarla:** falta el paso `observaciones` (5b) en `PASOS_FLOW` y en el informe (R2); contextos imposibles con el umbral de 0,85 (f175 0,81, f123 0,74 y f017 0,66 serían «otro»); el triaje de f017 dice «varios» y la ejecución real dio «ninguno»; críticas, probabilidades y tokens redactados a mano. **Los datos simulados nunca van a la memoria ni a la defensa como resultados del sistema** |

## Trabajo futuro (fuera de alcance)

Métricas de relación entre sujetos · comparación formal con la v1 · comparar con más fotos un modelo superior para la lista de lo que no comentan las
observaciones (en D9, `gemini-3.8-flash` solapó en 1 de 56 frente a 5 de 45, sin llegar a la
diferencia fijada; 2026-12-21) ·
anclar los tercios a ojos o cara, y medir la colocación respecto a las **líneas** de tercios, no
solo a los puntos fuertes (límites de lectura en `metricas.md`) · equilibrio dinámico medido
(dirección de la mirada o del movimiento; hoy solo como observación 5b) · reentrenar la CNN · subgrupos dentro de «varios» (una pareja
y su perro) · sujetos que YOLO no detecta (un detector de vocabulario abierto mantendría la
elección discreta entre cajas) · nombrar marrones y tonos de piel usando también la
luminosidad y la saturación de cada matiz dominante (hoy salen «naranja») · traducir el punto
de fuga a composición (en qué tercio cae, dentro o fuera del encuadre, líneas guía hacia el
sujeto) · robustez con fotos degradadas (ruido, desenfoque, compresión) · estudio de percepción:
si la lectura de cada medida coincide con lo que percibe una persona · estudio con fotógrafos
aficionados (¿entienden la crítica?) · segundo anotador del conjunto de test (2026-12-11).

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
| 2026-11-28 | Un sujeto es la unión de una o más cajas de YOLO («grupo» = varias). Solo se miden los sujetos que detecta YOLO (límite declarado): el VLM elige cajas y nunca da coordenadas; un sujeto sin caja va a «Aplicable, pero no se pudo medir». Revisado con la calibración de la v1: afecta a 7 de 66 fotos con sujeto |
| 2026-11-28 | Contrato en código: las 11 fichas se registran de una vez; un valor igual a un umbral lleva la etiqueta superior; escalas provisionales aprobadas (`metricas.md`) |
| 2026-12-01 | Se adelanta el conjunto de datos a luz y tono. Selección nueva de 200 fotos (100 calibración, 100 test) con una matriz de 50 filas × 4, estratificada por fila; nombres neutros; fotos de la v1 excluidas (`conjuntoDatos.md`) |
| 2026-12-01 | El usuario y el LLM elige las fotos aplicando los criterios (el usuario lo delega); descartes registrados en `data/seleccion.json` |
| 2026-12-01 | En calibración se anota también «hay perspectiva: sí/no», para calibrar `fuerza_convergencia` donde aplica. Las variantes degradadas no se guardan |
| 2026-12-01 | Líneas: el punto de fuga no se traduce a composición (trabajo futuro) |
| 2026-12-01 | Líneas: se corrige un defecto heredado. La tabla del modelo nulo guarda 4 decimales y un score igual al azar la superaba por el redondeo (4/7 = 0,571429 > 0,5714); ahora el score se compara redondeado a 4 decimales. Afectaba a 3 fotos de calibración |
| 2026-12-02 | Entorno: se excluye `opencv-python` (`exclude-dependencies` de uv) para que solo quede contrib; con las dos, el binario de la básica sobrescribía al de contrib y desaparecía `cv2.saliency` |
| 2026-12-02 | Saliencia: se calcula a 1024 px y en coma flotante (la v1, sobre la original y en 8 bits); una imagen uniforme lanza error; la dirección del desplazamiento va en el detalle |
| 2026-12-03 | CNN de contexto: sin Grad-CAM (el análisis de las confusiones ya está hecho en el entrenamiento); lee la foto con `cargar_imagen`, como el resto de herramientas (corrige la orientación EXIF; en calibración da probabilidades idénticas); la fila de paisaje de W no se toca (W solo ordena y líneas ya es su menor peso) |
| 2026-12-03 | Entrada del Flow: límite de 80 MP, comprobado en la cabecera; sustituye a la decodificación reducida y al límite de 400 MP de la CNN |
| 2026-12-03 | YOLO es un proponedor de regiones: su clase no se usa para medir ni se dibuja en la imagen del triaje (solo números, de izquierda a derecha); queda en la evidencia. El límite declarado se precisa: lo que limita es la caja, no la clase. Supresión de solapes sin mirar la clase (sin ella, 5 de 100 fotos de calibración tenían un objeto duplicado con otra clase); YOLO sobre la imagen de trabajo y en CPU |
| 2026-12-03 | Umbral de YOLO: 0,20. Criterio fijado antes de ejecutar el experimento: el más bajo de {0,10; 0,15; 0,20; 0,25} con P90 ≤ 10 cajas por foto en calibración (0,15 dio 10,1 y no se relaja). Con 0,20, 24 de 100 fotos no tienen ninguna caja |
| 2026-12-03 | SAM y sujetos: un solo módulo (`tools/sujetos.py`) con entrada independiente del triaje (cajas como fracción y descripción; la organización no entra); separación frente al fondo común; espacio negativo solo con todos los sujetos fiables |
| 2026-12-03 | SAM caja a caja con el embedding calculado una vez: lo que sale de una caja no depende de las demás y cuesta lo mismo que en lote |
| 2026-12-04 | La anotación de calibración incluye «máscara correcta: sí/no» por sujeto con caja, para calibrar la fiabilidad de SAM. Las imágenes de verificación de los tests se conservan en `outputs/` (el usuario quiere ver la salida de cada herramienta) |
| 2026-12-04 | Cada modelo se queda donde está, ahora por lo medido y no por reproducibilidad: la CNN en la GPU; YOLO en CPU (en MPS, mismas cajas y no más rápido); SAM en CPU (no funciona en MPS con PyTorch 2.6) |
| 2026-12-04 | Reproducibilidad proporcionada: el objetivo es un sistema funcional, no idéntico bit a bit. Basta R4 (misma foto y misma elección → mismas cifras, con el test de determinismo); una diferencia numérica solo se persigue si cambia alguna etiqueta o validez en calibración. Se quita el test de integración del lote de SAM |
| 2026-12-04 | Guía de anotación de calibración fijada antes de anotar (`conjuntoDatos.md`): criterios de organización (decisión aplazada), caja «entera o casi», grupo parcial → sin caja, perspectiva con la definición de la v1 (la del κ 0,77), sin «dudoso». El mismo texto irá al prompt del triaje |
| 2026-12-04 | La anotación se hace en dos hojas de cálculo con las imágenes dentro (sujetos; máscaras): el usuario solo anota y avisa, y el asistente ejecuta los scripts (validar, segmentar, importar). La imagen de «máscara correcta» no muestra el score ni la fiabilidad del sistema. Se versionan las hojas y los dos JSON. openpyxl no se declara: viene con CrewAI |
| 2026-12-04 | Cuatro aclaraciones a la guía antes de anotar (carretera curva → sin perspectiva; de dos cajas del mismo sujeto, la más ajustada que lo contenga; descripción sin posiciones ni valoraciones; dos sujetos igual de importantes → los dos principales) |
| 2026-12-04 | Calibración: el usuario anota organización y perspectiva asi como proponer los sujetos (63 fotos, 77 sujetos, 11 sin caja) y el usuario los revisa. Propuesta guardada en `data/propuesta_sujetos.json`; el sesgo de anclaje se declara como límite |
| 2026-12-04 | Anotación del test: se decide en la fase 3, con hojas de cálculo como las de calibración. `pi-heif`: no se desactiva la autoinstalación de ultralytics (no cambia ningún resultado). Registro de cada ejecución (respuestas del LLM, latencia, tokens y coste): se construye en la fase 2 y se analiza en la fase 3 |
| 2026-12-04 | Revisión de los sujetos propuestos: el usuario revisa cada cambio y pasa f188 de «varios» (dos ovejas) a «grupo» sin caja (el detector no ve las ovejas del fondo), como en el ejemplo de la guía. Hoja de máscaras regenerada: 64 sujetos con caja |
| 2026-12-04 | Método de la recalibración fijado antes de cruzar ningún dato (`metricas.md`): fiabilidad de la máscara con la precisión ≥ 95 % frente a «máscara correcta»; grupos con «todas fiables» y una única alternativa (≤ 10 % de la unión aportado por máscaras no fiables); textura mínima = P10 (suelo de ruido); `RATIO_CROMATICO_MIN` se mantiene; escalas por definición donde hay teoría (clave tonal ±1 EV, recortes 1 %, colocación por geometría, separación con cociente 2) y terciles donde no; umbrales redondeados a los decimales de la cita y etiqueta leída del valor redondeado |
| 2026-12-04 | Resultados de la recalibración, con el método sin tocar: máscara fiable con score ≥ 0,92 y relleno ≥ 0,20 sin tope (precisión 0,943: ninguna candidata llegaba al 95 %, límite declarado); grupos con «todas fiables» (la tolerancia solo recuperaba f027, marcado incorrecto); `VAR_LAPLACIANO_MIN` = 101 (antes 2594); escalas de lectura definitivas (`"provisional": false`). Se quita una definición duplicada de `PUNTOS_FUERTES` en `sujetos.py` |
| 2026-12-04 | Fase 2 en 6 tareas, una rama cada una: triaje, consolidar, crítica, observaciones, informe y registro, y `crewai run` y `crewai eval` |
| 2026-12-04 | El contexto de la CNN **no llega al triaje** (sustituye a la decisión del 2026-11-26): no ayuda a decidir sujetos ni perspectiva, puede anclar la respuesta y la anotación de calibración se hizo sin él. La CNN decide el orden de la crítica (W), el contexto del informe y el que encuadra la crítica del agente técnico. Sin campos de discrepancia |
| 2026-12-04 | Triaje: la coherencia va en una función (`errores_triaje`), no en un validador de Pydantic (CrewAI haría otra llamada oculta para «convertir» la respuesta); hasta 2 reintentos con los errores y después fallo ruidoso; el motivo va antes de la decisión en el esquema (razonar antes de responder) |
| 2026-12-04 | Prompts fuera del código, en YAML (`prompts/agente_visual.yaml`; uno por agente) con `version`, que se guarda con cada resultado. PyYAML viene con CrewAI y no se declara. El texto se movió sin cambiar ni un carácter (comprobado) |
| 2026-12-05 | El usuario revisa el prompt del triaje y lo aprueba como primera versión; se cierra la tarea 1 de la fase 2. Siguiente: consolidar (`feat/consolidar`) |
| 2026-12-05 | Crítica medida (aprobada por el usuario): el agente técnico recibe los hechos por dimensión en el orden de W, sin los pesos ni lo no medido, y devuelve un párrafo por dimensión con hechos; el verificador exige citas exactas en el párrafo de su dimensión, todos los hechos citados y ninguna cifra fuera de las citas; no comprueba que el texto respete la lectura (límite declarado, lo juzga `crewai eval`). Piezas comunes de los agentes en `agentes.py` (reorganización del triaje sin cambiar su comportamiento) |
| 2026-12-05 | Tras la primera prueba de la crítica con Gemini, el usuario aprueba dos cambios y cerrar la tarea con el resultado que salga: el `que_mide` de `esquema_cromatico` explica cada esquema (no bastó por sí solo) y una regla del prompt prohíbe «lectura» y «detalle» y pide explicar las categorías (prompt 2026-12-05.3). Lo que queda (copiar «qué mide», intensificar alguna lectura, efectos no medidos) va a los criterios de la fase 3 y a `crewai eval` |
| 2026-12-05 | Observaciones visuales no medidas (aprobado por el usuario): el agente visual solo ve la foto limpia (sin cifras, contexto ni sujetos), recibe las 9 reglas medidas generadas del registro y elige de 0 a 3 aspectos de una lista cerrada de 10; verificador sin cifras ni corchetes; en el Flow, en paralelo con el triaje (cuelga de `detectar`). Los textos del agente visual pasan a `agente_visual.py` y su `goal` se generaliza a las dos tareas (prompt 2026-12-05) |
| 2026-12-05 | Tras la prueba de las observaciones con Gemini (3 fotos, todas al primer intento), el usuario decide cerrar la tarea sin tocar el prompt: no se ajusta por casos sueltos. El solape con reglas medidas (f175), el relleno hasta el máximo y el comodín «planos» se miden con los criterios de la fase 3 |
| 2026-12-05 | Consolidar (aprobado por el usuario): módulo propio; aplicabilidad por `aplica_si` (color desde la evidencia de luz y tono); orden por W con desempate por `Dimension`; lo no medido agrupado por regla, sujeto y motivo; discrepancias solo en las reglas del triaje; guardas de coherencia; en el Flow, `and_(medir_globales, or_(medir_sujetos, SIN_SUJETO))` |
| 2026-12-08 | Informe y registro (aprobado por el usuario): una carpeta por ejecución en `outputs/ejecuciones/` con `informe.md` (también en la terminal), `registro.json` (estado completo del Flow, segundos de cada paso, tokens y coste por tarea) y copia de las imágenes de verificación; tabla de medidas citadas con la imagen de su herramienta; las discrepancias solo en el registro; tarifa en `parametros/tarifa_llm.json` (0,30 USD por millón de tokens de entrada y 2,50 de salida, nivel estándar, consultada el 2026-12-08 y confirmada por el usuario), con guarda de modelo; una ejecución que falla no deja registro (límite declarado) |
| 2026-12-05 | Interfaz web: el usuario ha hecho una maqueta en `../WEB-TFG` y quería conectarla con una API de FastAPI. Se aplaza: la interfaz sigue fuera del alcance hasta el final. Plan en tres pasos (decisiones aplazadas): el informe de la tarea 5 es el contrato y la web se adapta a él; al cerrar la fase 2, la web puede leer los JSON de informes ya generados (sin API ni coste); FastAPI con subida de fotos, solo si sobra tiempo. Los datos simulados de la maqueta no se usan como resultados |
| 2026-12-08 | Interfaz web (decisión del usuario, antes de la tarea 6): la maqueta se porta a `web/` como **visor de solo lectura** de las ejecuciones ya hechas; se quitan la carga de fotos, la simulación del Flow y los datos simulados, y se descarta la API de FastAPI (el sistema se lanza desde la terminal). Se sirve con Live Server, sin servidor propio: el sistema escribe `outputs/ejecuciones/indice.json` (ejecuciones, catálogo y nombres del informe) al final de cada ejecución, y cada carpeta lleva `foto.png`. Muestra lo mismo que `informe.md`: observaciones no medidas, cada medida con la imagen de su herramienta y el coste; sin discrepancias |
| 2026-12-08 | Límites de lectura de las métricas declarados (geometría frente a intención del fotógrafo, `metricas.md`): centro de la máscara frente a centro compositivo (f071), puntos frente a líneas de tercios, equilibrio dinámico, y vacío, recortes o fondo con detalle buscados. No se cambia ningún cálculo; el sistema no juzga el gusto |
| 2026-12-10 | Tarea 6, `crewai eval` (aprobado por el usuario, **antes de ejecutar nada**): una foto, **f175** (la más completa: 11 hechos, las 4 dimensiones, perspectiva y sujeto con caja; no se cambia aunque sea la foto en la que 5b comentó la perspectiva). `ensamblar` devuelve el informe, que es el resultado del Flow que juzga el evaluador. Se lanza `crewai run --inputs` y se evalúa esa ejecución con `crewai eval --run <id>` (sin `--run`, si el proyecto cambió, CrewAI relanza el Flow sin `ruta_imagen` y falla). La primera evaluación solo sirve para que AMP escriba el formato de `eval.jsonc`; su veredicto no cuenta. **Criterios de la puerta** (se pasan a `eval.jsonc` sin relajarlos): C1, la crítica respeta la lectura de cada hecho, sin intensificarla; C2, la crítica no describe nada de la imagen que no esté en los hechos; C3, ninguna observación comenta una de las 9 reglas medidas; C4, el motivo del triaje es coherente con su decisión (organización y perspectiva). **Comprobaciones** sobre el informe: contiene «## Crítica medida» y «## Observaciones visuales no medidas», y al menos una cita `[métrica = valor]`. Si no pasa: cada fallo se comprueba en la traza y solo se corrige si es un defecto (como mucho 3 rondas); lo demás va a la fase 3. `eval.jsonc` se versiona |
| 2026-12-10 | Resultado de la evaluación de f175 con esos criterios (ejecución `4a985f7b`): **la puerta no pasa**. Fallan C1 (la crítica intensifica «fuerte»: «muy superior», «con mucha decisión») y C3 («líneas guía» comenta la perspectiva; el juez también señala el espacio frente al rostro, del aspecto «dirección»); pasan C2, C4 y las comprobaciones. AMP guarda una evaluación por ejecución: para aplicar otros criterios hace falta otra ejecución. El juez no ve las imágenes (marca como «sin respaldo» todo lo del agente visual) y cuenta mal los tokens de entrada |
| 2026-12-10 | **Diagnóstico antes de corregir** (aprobado por el usuario, fijado antes de ejecutar): no se corrige el prompt a partir de una sola foto. 10 fotos de calibración sorteadas con `random.Random(2026).sample` entre las 99 que no son f175 (ordenadas por nombre): f030, f032, f054, f076, f125, f129, f140, f148, f164 y f167. Cada una, `crewai run` y `crewai eval --run` con los mismos criterios. **Patrón** si C1 o C3 fallan en 3 o más de las 10: se corrige con una regla general en el prompt (la crítica no añade grados que la lectura no tenga; las líneas que se estrechan hacia el fondo son perspectiva y no líneas guía) y se repiten las mismas 10. Si fallan en 2 o menos: se anota como límite y no se toca. La fase 2 se cierra cuando f175 pase la puerta; como mucho 3 rondas |
| 2026-12-10 | **Modelo superior** (decisión del usuario): `gemini-3.5-flash-lite` sigue siendo el modelo del sistema (restricción). En la fase 3 se hace una comparación pequeña con un modelo superior, con los mismos prompts y criterios fijados antes; si da mejores resultados, el cambio de modelo va a «Trabajo futuro», no al sistema. Las mejoras de prompt que vayan surgiendo se apuntan y se deciden en la fase 3, salvo que impidan cerrar la fase 2 |
| 2026-12-10 | **Resultado del diagnóstico** (prompts 2026-12-05 y 2026-12-05.3): con veredicto, C3 falla en 3 de 10 (f129, f148, f164) y C1 en 2 (f032, f164); C2, C4 y las comprobaciones pasan siempre; f030 y f125 pasan la puerta. 4 evaluaciones (f054, f076, f140, f167) quedan sin veredicto porque AMP descarta el juicio si no encuentra literal la frase que cita el juez (fallo del evaluador; la evaluación se guarda y no se puede repetir sin otra ejecución); lo que el juez escribió en ellas apunta igual. C3 llega al umbral: es un patrón. El patrón no era el previsto: no solo «líneas guía», sino **efectos** que rozan reglas medidas (horizonte → «estabilidad», luz → «sombras muy marcadas», separación del fondo), y en C1 adjetivos que refuerzan la lectura («marcada», «perfectamente equilibrado»). La causa común está en los prompts, que piden explicar el efecto. Un `eval.jsonc` con un caso por foto no vale (AMP exige un caso por ejecución o uno solo para todas): se queda con uno |
| 2026-12-10 | **Ronda 1** (aprobada por el usuario; generaliza la corrección prevista): crítica, prompt 2026-12-10, «di qué significa cada lectura» sin grados ni adjetivos que no tenga, y efectos solo condicionales; observaciones, prompt 2026-12-10, lista explícita de lo que no se comenta ni al explicar un efecto (posición y espacio, salvo el espacio hacia donde mira el sujeto, que es «dirección»; equilibrio y estabilidad; líneas que convergen aunque lleven al sujeto; destacar o fundirse con el fondo y nitidez frente a él; claridad, sombras marcadas, contraste y recortes; colores dominantes y su combinación) y el aspecto «luz» sin «lo marcadas que son las sombras». Se repiten las mismas 10 fotos y f175 |
| 2026-12-10 | **Resultado de la ronda 1** (mismas 10 fotos y f175; f129 sin traza dos veces, f140 sin veredicto): C1 falla en 0 de 9 con veredicto (antes 2 de 6): **corregido**. C3 falla en 5 de 9 (f175, f076, f148, f164, f167; antes 3 de 6). Pasan la puerta 4 fotos (f030, f032, f054, f125; antes 2). En C3 el modelo ya obedece casi siempre: solo f148 incumple una regla explícita («separación entre […] la persona y el fondo») y f167 usa la palabra «perspectiva» (deformación del objetivo). El resto es el juez leyendo como reglas medidas aspectos que no lo son: «planos» como separación sujeto-fondo (f175, f076), el espacio hacia donde mira como espacio negativo (f148) y la luz dura como contraste (f164) |
| 2026-12-10 | **Cierre de la fase 2** (decisión del usuario): sin ronda 2, porque quitar o redefinir «planos», «luz» y «dirección» sería ajustar 5b a la interpretación del juez, no corregir un defecto. Se quedan los prompts de la ronda 1. **C3 es un límite declarado**, con dos causas: el juez LLM lee como reglas medidas aspectos no medidos, y flash-lite incumple a veces una regla explícita. El criterio de la fase («pasa `crewai eval`») no se cumple al pie de la letra en f175, y así se dice en la memoria. En la fase 3, el solape de 5b lo juzga el usuario (no el juez LLM), y la comparación con un modelo superior mira también si respeta mejor las reglas de 5b |
| 2026-12-11 | Web, ejecuciones repetidas de una foto: el usuario propuso que la más reciente sustituyera a las anteriores; se decide **no borrar** (el registro es la única forma de reproducir un informe y las repeticiones son datos) y que la web muestre una fila por foto (agrupada por MD5) con su ejecución más reciente y enlaces a las anteriores |
| 2026-12-11 | **Protocolo de la fase 3** (aprobado por el usuario antes de ver ningún resultado; `evaluacion.md`). Orden: protocolo, ensayo en calibración (con la anotación del test en paralelo), congelar, test una sola vez, análisis y juicio de los textos. Nueve experimentos con criterio: perspectiva κ ≥ 0,61; hay sujeto κ ≥ 0,41; sujeto correcto (IoU ≥ 0,5) en ≥ 70 %; precisión de máscara fiable ≥ 0,85; C1 y C2 ≥ 90 % de los párrafos; C3 ≤ 15 % de las observaciones; observaciones que se ven en la foto ≥ 80 %; ≥ 95 % de ejecuciones completas y 100 % deterministas. El usuario pidió umbrales realistas para un TFG: se apoyan en Landis y Koch, PASCAL VOC o lo medido en calibración. C1, C2, C3 y E8 los juzga el usuario en las **100 fotos** con una guía fijada antes; `crewai eval` sale de la evaluación |
| 2026-12-11 | Intervalos: Wilson para las proporciones y el error típico aproximado de Cohen (1960) para κ. Se propuso el bootstrap y el usuario lo vio excesivo para el TFG; se descarta |
| 2026-12-11 | **Ensayo en calibración** antes del test: mismos scripts y análisis en las 100 fotos de calibración; el prompt solo se toca si el mismo tipo de error se repite en 3 o más fotos, como mucho una ronda, y después se congela. No se tocan umbrales, escalas, modelo, guía ni criterios |
| 2026-12-11 | Modelo superior para la comparación pequeña: `gemini-3.8-flash` (el Flash más capaz y estable; los Gemini 4 cuestan de 5 a 13 veces más en la entrada y el Pro está en preview). 20 fotos de test sorteadas, mismos prompts; «mejor» definido antes (mejora en 2 de 5 medidas sin empeorar ninguna). Si es mejor, va a trabajo futuro. Su tarifa sube el 2027-01-01 |
| 2026-12-11 | Fuera de la evaluación: fotos degradadas, segundo anotador, estudio de percepción de las lecturas, estudio con fotógrafos aficionados y pruebas de significación entre modelos (trabajo futuro o límite declarado). La anotación del test la hace el usuario entera, sin propuesta del LLM |
| 2026-12-13 | Anotación del test: `anotar_calibracion.py` pasa a `anotar.py` con el conjunto como argumento; a petición del usuario, las columnas de cajas llevan un desplegable con «sin caja» y las cajas de cada foto (otro valor solo avisa, por los grupos). Scripts de la tarea 2: `ejecutar_lote.py`, `analizar_lote.py`, `determinismo.py` y `hoja_juicio.py` (detalle en `evaluacion.md`, «Ficheros») |
| 2026-12-14 | Ensayo en calibración: **sin ronda de ajuste** (decisión del usuario). Los errores que se repiten en 3 o más fotos (textura leída como patrón, el conjunto leído como grupo sin caja) caen en fronteras que deja abiertas la guía de anotación, y corregirlos en el prompt sería cambiarla. Se congelan los prompts del 2026-12-10. Anotación del test terminada; las notas de la hoja de máscaras (motivo de cada «no») quedan solo en la hoja, no pasan al JSON |
| 2026-12-15 | **Congelación** (tarea 3, aprobada por el usuario): modelo `gemini-3.5-flash-lite`, prompts del 2026-12-10, escalas `2026-12-04-recalibracion` y código del sistema en el commit `e766974` (`evaluacion.md`, «Congelación»). `analizar_lote.py` falla en el lote `test` si las ejecuciones no usan esas versiones (corrige un defecto: solo comprobaba que fueran las mismas entre sí). El usuario aprueba que la hoja de juicio añada el «qué mide» de cada cita (anotado en «Cambios al protocolo»). Congelar no impide ejecutar el sistema ni probar otros modelos: impide cambiar algo y repetir el test |
| 2026-12-15 | **Test ejecutado una sola vez** (tarea 4, con el permiso del usuario; 0,37 USD): 99 de 100 ejecuciones completas (falla f087, «grupo» con una caja) y 100 de 100 deterministas; E1 κ 0,90, E2 κ 0,96, E3 0,95 y E4 0,91: se cumplen todos los criterios automáticos. Los desacuerdos se describen y no se corrigen (sistema congelado) |
| 2026-12-21 | **Juicio de los textos del test** (tarea 5, el usuario juzga 275 párrafos y 225 observaciones): E5 0,99, E6 0,97 y E8 0,94 cumplen; **E7 0,20 no cumple** (≤ 0,15), sobre todo por el aspecto «luz» (22 de 44). El criterio no se relaja ni se toca el prompt: es un resultado de la memoria, y D9 dirá si un modelo superior lo respeta mejor |
| 2026-12-21 | **Descriptivos de la tarea 6** (con el permiso del usuario para el gasto, 0,48 USD en total): D7 y D8 solo con código; D6 con 3 triajes más en 20 fotos; D9 con `gemini-3.8-flash` en las mismas 20, cambiando el modelo y la tarifa solo en el proceso del script (aprobado por el usuario: el sistema congelado no se toca) |
| 2026-12-21 | Tablas para la memoria (tarea 7): la memoria se escribe en Word, como en la v1. Un script genera las tablas de resultados ya rellenas a partir de los JSON de `data/` (un CSV por tabla y `tablas.md`), para no copiar cifras a mano; se regeneran, no se editan |
| 2026-12-21 | **D9:** el usuario juzga los 20 informes de `gemini-3.8-flash`. Con la regla fijada antes no es «mejor» (0 mejoras, 0 empeoramientos; C3 +0,09, por debajo de 0,10, y no se relaja): el sistema sigue con flash-lite y el cambio de modelo no va a trabajo futuro por este criterio |
| 2026-12-26 | **Estructura de la memoria** (aprobada por el usuario; `memoria.md`): Word nuevo de 9 capítulos y 6 anexos, al que se trasplanta lo que sirve de la memoria de la v1 (cerca de una cuarta parte casi igual y otra adaptada; la mitad se elimina). La v1 aparece solo como primera iteración (3.1 y 3.2). La hipótesis de la v1 (varios agentes mejor que uno), que nunca se comprobó, se cambia por preguntas que E1 a E9 responden. Con esto se cierra la fase 3 y empieza la 4 |
| 2026-12-01 | Luz y tono: sin color suficiente, `esquema_cromatico` no se publica (no aplica; no es «no medida»); nombres de los colores en 12 sectores de 30° (marrones y pieles salen «naranja»: límite declarado); `que_mide` del esquema aclara que solo cuenta las zonas con color; CIELAB en coma flotante. El cálculo del color se porta sin tocar |
