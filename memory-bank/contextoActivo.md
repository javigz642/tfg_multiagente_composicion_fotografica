# Contexto activo

> Es el fichero que más cambia: se actualiza al final de cada sesión de trabajo.

**Última actualización:** 2026-12-04 (anotación de calibración, terminada)

## Foco actual

**Tarea 8 de la fase 1, anotación de calibración: terminada** en la rama
`feat/anotacion-calibracion`, pendiente de commit y PR. Lo siguiente es la **tarea 9,
recalibración**, en una rama nueva; antes de mirar ningún dato hay que fijar con el usuario el
método de cada umbral (decisión aplazada de `progreso.md`).

`importar` ejecutado: `data/anotacion_calibracion.json` con 100 fotos (28 ninguno, 44 unico, 9
grupo, 10 varios, 9 patron), 76 sujetos (12 sin caja), perspectiva sí en 22 y **56 de 64
máscaras correctas**. Incorrectas: f022, f027 (grupo de 7), f071 (pareja), f073 (los dos
barcos), f111, f120 y f189. No se han cruzado todavía con el score ni el relleno de SAM: eso es
la recalibración. Las notas de f017, f068 y f145 siguen diciendo «dudoso» (son libres y solo
descriptivas).

Historia de la anotación: el usuario ha anotado organización y perspectiva de las 100 fotos (28 ninguno, 44 unico, 8
grupo, 11 varios, 9 patron; perspectiva sí en 22). Luego ha propuesto los sujetos de las 63
fotos con sujeto, escritos en la hoja (validada sin errores; copia de la propuesta en
`data/propuesta_sujetos.json`). El usuario los ha revisado: **acepta 62 de 63 sin cambios** y
cambia f188 de «varios» (dos ovejas) a «grupo» sin caja («el rebaño»), que es lo que la guía
ponía como ejemplo de grupo parcial. Hay que declararlo en la memoria al hablar del sesgo de
anclaje. `segmentar` ejecutado: hoja de máscaras `data/anotacion_mascaras.xlsx` con **64
sujetos con caja** en 55 fotos.

Después, la segunda pasada del usuario («máscara correcta») e `importar`.

**Anotación del test (fase 3):** se decide en ese momento (decisión del usuario, 2026-12-04).
El usuario pedirá hojas de cálculo para la anotación de referencia, como las de calibración.
Recomendación pendiente para entonces: sin preanotación del LLM, porque esa anotación es la
referencia con la que se mide la elección de sujetos del VLM.

## Cambios recientes (2026-12-04, anotación de calibración)

- **Guía de anotación fijada** (aprobada por el usuario; decisión aplazada de los criterios de
  organización) en `conjuntoDatos.md`: protagonista, las cinco organizaciones, «caja que
  contiene al sujeto entero o casi», grupo parcial → sin caja, perspectiva con la definición de
  la v1 (la del κ 0,77), máscara correcta, sin «dudoso». El mismo texto irá al prompt del
  triaje.
- **Anotación en hojas de cálculo** (el usuario la prefirió a la terminal, y quiere solo
  anotar: las imágenes van dentro de las filas y los scripts los ejecuta el asistente):
  `experimentos/anotar_calibracion.py` con `preparar`, `segmentar` e `importar`. Dos hojas: la
  de sujetos (foto limpia y foto con cajas) y la de máscaras (una fila por sujeto con caja),
  para no escribir nunca en la primera. La imagen de máscara es propia (cajas y contorno, sin
  score ni fiabilidad) para no condicionar «máscara correcta».
- `preparar` ejecutado: `data/cajas_calibracion.json` (detección congelada: 100 fotos, 24 sin
  cajas, máximo 20, igual que en el experimento del umbral) y la hoja de sujetos vacía (20 MB).
- openpyxl viene con CrewAI y no se declara (decisión del usuario).
  `tests/test_anotar_calibracion.py`: 60 rápidos. En total, 373 rápidos en verde; ruff sin
  avisos.
- Visto: ultralytics instala `pi-heif` por su cuenta al ejecutar los tests (ver
  `contextoTecnico.md`). No se actúa (decisión del usuario): no cambia ningún resultado.

## Cambios recientes (2026-12-03 y 2026-12-04, SAM y sujetos)

- Decisiones aprobadas por el usuario (detalle en `herramientas.md`): un solo módulo
  `tools/sujetos.py`; entrada independiente del triaje (`SujetoAMedir` con cajas como fracción
  y descripción; la organización no entra); fiabilidad por caja y sujeto fiable si lo son todas
  sus máscaras; ancla = centroide de la máscara; espacio negativo solo con todos los sujetos
  fiables; separación frente al fondo común; cajas ya en el espacio de trabajo; fallo ruidoso
  si faltan los pesos.
- SAM se llama caja a caja con el embedding calculado una vez (la alternativa prevista; en
  lote, el score solo cambiaba en el séptimo decimal).
- **Criterio de reproducibilidad** (decisión del usuario, 2026-12-04): el objetivo es un
  sistema funcional, no reproducible bit a bit. Basta R4 (misma foto y misma elección de
  sujetos → mismas cifras), que comprueba el test de determinismo. Una diferencia numérica solo
  se persigue si cambia alguna etiqueta o alguna validez en calibración. Por eso se quitó el
  test de integración del lote.
- Decisión menor: el punto fuerte va en el detalle de `d_tercios` solo si no sale «lejos».
- `tools/verificacion.py`: primitiva `contorno`.
- `tools/sujetos.py` completo (detalle en `herramientas.md`).
- `tests/test_sujetos.py`: 67 rápidos (núcleo con máscaras sintéticas y la herramienta con un
  SAM falso que devuelve la elipse inscrita en cada caja) y 200 de integración (varios y grupo
  en las fotos de calibración; el de grupo se salta en las 60 fotos con menos de 2 cajas).
  17 implementaciones equivocadas del núcleo las detecta algún test. En total, 313 rápidos y
  700 de integración, en verde; ruff sin avisos.
- Dispositivo de cada modelo revisado con datos (ver `contextoTecnico.md`): sin cambios.

## Cambios recientes (2026-12-03, detección con YOLO)

- Decisiones (detalle en `herramientas.md`): YOLO es un proponedor de regiones (la clase no se
  usa ni la ve el triaje; queda en la evidencia), supresión de solapes sin mirar la clase,
  imagen de trabajo, CPU y numeración de izquierda a derecha. El límite declarado se precisa en
  `resumenProyecto.md` y `contextoProducto.md`: lo que limita es la caja, no la clase.
- `experimentos/umbral_yolo.py`: umbral de YOLO = **0,20**, con el criterio fijado antes de
  ejecutarlo (el más bajo con P90 ≤ 10 cajas por foto). 24 de 100 fotos sin ninguna caja.
- `tools/deteccion.py`: `cargar_detector` con su guarda, `predecir`, `numerar`, `Caja`,
  `Deteccion` y `detectar_cajas`, que guarda la imagen del triaje y la de verificación.
- `tools/verificacion.py`: primitiva `etiqueta` y colores NEGRO, AMARILLO, VERDE y NARANJA.
- `tests/test_deteccion.py`: 10 rápidos y 100 de integración (orden, rangos, umbral, sin
  solapes por encima de `IOU_NMS`, tamaño de las imágenes y determinismo). En total, 246
  rápidos y 500 de integración, en verde; ruff sin avisos.

## Cambios recientes (2026-12-03, CNN de contexto)

- Decisiones (detalle en `herramientas.md`): sin Grad-CAM; la CNN lee con `cargar_imagen` y
  conserva el preprocesado del entrenamiento; la fila de paisaje de W no se toca.
- `main.py`: `comprobar_tamano`, límite de 80 MP a la entrada del Flow (también rechaza un
  fichero que no es una imagen). `tests/test_main.py`: 8 tests.
- `parametros/pesos_contextuales.json`: W con `espacio_aislamiento` y la justificación de la
  fila de paisaje.
- `tools/contexto.py` completo: carga de la red, de las clases y del umbral con sus guardas,
  `cargar_pesos` con la guarda de W, `preparar_imagen` (transformaciones de torchvision; una
  versión a mano cambiaba 6 etiquetas de 100), `calcular_probabilidades`, `decidir_etiqueta`,
  `Contexto` y `clasificar_contexto`.
- `tests/test_contexto.py`: 37 rápidos y 100 de integración (determinista en MPS); 10
  implementaciones equivocadas del núcleo las detecta algún test. `tests/test_imagen.py`: un
  test de la orientación EXIF. En total, 236 rápidos y 400 de integración; ruff sin avisos.
- Con la lectura de PIL y con `cargar_imagen`, la CNN da probabilidades idénticas en las 100
  fotos de calibración.

## Cambios recientes (2026-12-02, saliencia)

- **Arreglado el entorno de OpenCV:** `cv2.saliency` estaba vacío porque el binario de
  `opencv-python` había sobrescrito al de contrib. `exclude-dependencies` en el
  `pyproject.toml` (ver `contextoTecnico.md`). Luz y tono y líneas dan informes idénticos con
  los dos binarios.
- `tools/saliencia.py` completo: `d_equilibrio` con su dirección en el detalle, la guarda de
  imagen uniforme, la evidencia y la verificación. Cambios de cálculo frente a la v1 y
  diferencia medida en `herramientas.md`.
- `tests/test_saliencia.py`: 35 rápidos (círculos sintéticos, las 8 direcciones y sus límites,
  centro de masa, distancia, imagen uniforme) e integración con las 100 fotos de calibración,
  analizadas dos veces. En total, 194 rápidos y 300 de integración, en verde; ruff sin avisos.
- Forma de trabajo nueva (anotada en `CLAUDE.md`): esqueleto con TODO en el núcleo del
  cálculo, tests validados con una implementación de referencia fuera del repositorio.

## Cambios recientes (2026-12-02, líneas)

- `tools/lineas.py` completo: detección (gris → desenfoque → Canny → Hough probabilístico),
  banda de fuga, geometría en coordenadas homogéneas y consenso (hipótesis, votación y
  ganadora), además de las constantes portadas sin cambiar, `cargar_modelo_nulo` con su guarda,
  `score_nulo`, `medir_convergencia`, `EvidenciaLineas`, `analizar_lineas` y la verificación.
  Detalles en `herramientas.md`.
- Da exactamente lo mismo que el estimador de la v1 en las 100 fotos de calibración (líneas,
  inliers, score y punto de fuga): el modelo nulo sigue valiendo. 44 medidas válidas y 56 no
  medidas.
- `parametros/modelo_nulo_fuga.json`: mismas cifras y parámetros; justificación reescrita.
- `tools/verificacion.py`: `linea`, `punto` y los colores CIAN, MAGENTA y ROJO.
- `tests/test_lineas.py`: 59 rápidos + integración con las 100 fotos de calibración, analizadas
  dos veces (determinismo). En total, 159 rápidos y 200 de integración, en verde; ruff sin
  avisos.
- **Corregido el defecto del redondeo del modelo nulo** (aprobado por el usuario): el score se
  redondea a `DECIMALES_NULO` = 4 antes de compararlo con la tabla, y la guarda comprueba que
  la tabla no tiene más decimales. En calibración, f129, f166 y f198 pasan a «no medida» (de 47
  válidas a 44).

El conjunto de datos (tarea 8, adelantada) está terminado y fusionado en `main` (PR #2): 200
fotos repartidas con `SEMILLA = 2026`, 100 en `data/calibracion/` y 100 en `data/test/`. El test
queda cerrado hasta la fase 3.

## Cambios recientes (2026-12-01, luz y tono)

- `tools/luz_tono.py`: `analizar_luz_tono(ruta) -> InformeHerramienta` con las 5 métricas y
  `EvidenciaLuzTono`. Cálculo del color portado sin tocar; detalles y cambios en
  `herramientas.md`.
- Decisiones aprobadas por el usuario: (a) sin color suficiente, `esquema_cromatico` no se
  publica; (b) nombres de los colores en 12 sectores de 30°; (c) nuevo `que_mide` de
  `esquema_cromatico`; (d) CIELAB en coma flotante.
- Piezas comunes nuevas: `tools/imagen.py` y `tools/verificacion.py` (panel oscuro detrás del
  texto, para que se lea sobre fondos claros).
- Tests: `tests/test_luz_tono.py` (23 rápidos con lienzos sintéticos + integración con las 100
  fotos de calibración, analizadas dos veces para comprobar el determinismo),
  `tests/test_imagen.py` (3), `tests/ayudas.py` y `tests/conftest.py`. En total, 100 rápidos y
  100 de integración, en verde; ruff sin avisos.

## Cambios recientes (2026-12-01, conjunto de datos)

- Diseño del conjunto en `conjuntoDatos.md`: 200 fotos, matriz de 50
  filas × 4, estratificada por fila, nombres neutros, test cerrado, criterios de selección.
- `data/matriz_seleccion.csv`, `data/ids_excluidos.txt` (129 fotos de la v1) y
  `data/seleccion.json` (elegidas y descartes). `.gitignore` versiona el texto de `data/` y no
  las fotos.
- `experimentos/conjunto_datos.py` (`buscar`, `elegir`, `descargar`, `repartir`, `comprobar`) y
  `tests/test_conjunto_datos.py` (sorteo y autores); `pytest` encuentra `experimentos/`.
- Durante la selección se añadieron los criterios 9–11 (color, colocación dudosa, mismo lugar) y
  segundas consultas en seis filas.

## Cambios recientes (2026-11-28, contrato en código)

- `metricas.py`: `Dimension`, `Ficha`, `Metrica` (validador de coherencia; `id` y `cita` como
  campos calculados), `InformeHerramienta` (evidencia con `SerializeAsAny` e ids únicos),
  registro `FICHAS` con las 11 fichas, `medida()` y `no_medida()`, y `cargar_escalas()` con su
  guarda (incluida la restricción de colocación).
- `parametros/escalas_lectura.json`: escalas provisionales aprobadas (ver `metricas.md`).
- `tests/test_metricas.py`: 62 tests rápidos. Total 66, en verde; ruff sin avisos.

## Cambios recientes (2026-11-28)

- **Representación de los sujetos** (decisión del usuario, revisada con los datos de calibración
  de la v1): un sujeto es la unión de una o más cajas de YOLO, y solo se miden los sujetos que
  YOLO detecta (límite declarado para la memoria). Si el sujeto no tiene caja, sus reglas van a
  «Aplicable, pero no se pudo medir». En la v1 el límite afectaba a 7 de 66 fotos con sujeto, y 6
  de los 10 fallos de sujeto anotados eran fotos con varios elementos. Actualizados
  `resumenProyecto.md`, `contextoProducto.md`, `patronesSistema.md`, `herramientas.md`,
  `metricas.md` y `progreso.md`.
- Anotados antes en `progreso.md` (2026-11-27 y 2026-11-28): una rama por tarea, dos imágenes
  para el triaje, y calibración y test creados a la vez en la fase 1.

## Cambios recientes (2026-11-26)

- Arquitectura decidida y documentada (`patronesSistema.md`).
- Proyecto convertido de crew a **Flow** siguiendo la plantilla oficial de CrewAI: `crew.py` y
  `config/` eliminados; `main.py` con `AnalisisComposicionFlow`, que de momento solo valida la
  imagen de entrada (función `validar_ruta_imagen`). Probado con una foto real y con una ruta
  inexistente.
- `pyproject.toml` con las dependencias de visión; entorno virtual creado con `uv sync`
  (Python 3.12.13).
- Pesos de YOLO, SAM y la CNN copiados de la v1 a `models/`, comprobados por MD5.
- `.gitignore` ampliado y `.env.example` creado.
- pytest y ruff configurados (aprobados por el usuario tras la explicación); 4 tests de la
  validación de entrada, en verde; ruff sin avisos.
- Memory bank creado.
- `README.md` reescrito: era la plantilla del crew de CrewAI; ahora describe el proyecto y el
  Flow. Hay que mantener al día su línea de **Estado** al cerrar cada fase.
- Quitado el script `run_crew` del `pyproject.toml` (resto de la plantilla de crew; el Flow usa
  `kickoff`). `CLAUDE.md` aclara qué partes de `AGENTS.md` no se aplican (actualizar
  dependencias, login, despliegues, lanzar `crewai eval` sin permiso).
- **Fuera el horizonte** (decisión del usuario): la dimensión de líneas mide solo la
  convergencia. El límite de 15° se conserva por el modelo nulo (ver `herramientas.md`).
- **Contrato común de métricas y catálogo de 11 métricas** aprobados (`metricas.md`, importado en
  `CLAUDE.md`). Contraste y recortes se mantienen, y `resumenProyecto.md` amplía luz y tono a
  «exposición y color». Actualizados `patronesSistema.md`, `herramientas.md`, `progreso.md` y el
  README.

## Próximos pasos

1. **Fase 1 — herramientas**, en este orden (ver `herramientas.md` y `metricas.md`):
   1. ~~El contrato en código (`Ficha`, `Metrica`, registro de fichas, carga y guarda de las
      escalas) con sus tests.~~ Hecho (2026-11-28).
   2. ~~Luz y tono.~~ Hecha (2026-12-01).
   3. ~~Líneas (ajuste de convergencia).~~ Hecha y fusionada (2026-12-02, PR #5).
   4. ~~Saliencia y equilibrio.~~ Hecha y fusionada (2026-12-02, PR #6).
   5. ~~CNN de contexto y W.~~ Hecha y fusionada (2026-12-03, PR #7).
   6. ~~YOLO con todas las cajas numeradas.~~ Hecha y fusionada (2026-12-03, PR #8).
   7. ~~SAM con varios sujetos (cada sujeto es la unión de sus cajas): colocación, espacio
      negativo y separación.~~ Hecha y fusionada (2026-12-04, PR #9).
   8. ~~Conjuntos de calibración y test y anotación de calibración.~~ Hecha (2026-12-04),
      pendiente de PR.
   9. Recalibración con el conjunto de calibración, escalas de lectura incluidas.
2. **Fase 2 — Flow y agentes.**

## Decisiones activas y consideraciones

- La v1 (`../tfg_multiagente_fotografia_UAH`) es **solo referencia de lectura**: no se modifica.
- **Para la recalibración (tarea 9), sin tocar nada antes:** en calibración, 21 de 100 fotos
  quedan por debajo de `RATIO_CROMATICO_MIN` (heredado de la v1, κ 0,91), y «complementario» sale
  en 33 de las 79 con color. Son datos descriptivos; la aplicabilidad del color no se anota en
  calibración.
- **Para la recalibración (tarea 9): la textura mínima de la separación casi nunca se cumple.**
  Tomando cada caja de YOLO de calibración como sujeto único (no son los sujetos anotados), 207
  de 285 cajas dan máscara fiable, y de ellas solo 18 (9 %) pasan `VAR_LAPLACIANO_MIN` = 2594.
  max(var_figura, var_fondo): P10 100, mediana 557, P90 2462. Ejemplo: el fondo de estanterías de
  f020 da 652. El cálculo es el de la v1 (1024 px, Laplaciano 3 × 3 en coma flotante), donde ya
  constaba como punto débil (sensibilidad del 20 %). Es un dato descriptivo, medido con la
  implementación de referencia; no se ha tocado nada a partir de él.
- **Para la recalibración (tarea 9): la fiabilidad de las máscaras** (revisión visual del
  2026-12-04, cada caja de YOLO de calibración con su máscara; implementación de referencia).
  Las máscaras de SAM son buenas en general. De 285 cajas, 207 fiables; 74 de los 78 rechazos
  son por score. Las cajas de menos del 1 % del encuadre solo son fiables en el 48 %, y las de
  más del 5 %, en más del 90 %. Rechazos injustos: f021 (primer plano de un caballo; la caja es
  casi la foto y una máscara correcta da relleno 0,98) y f120 (retrato bien recortado con score
  0,80). Rechazo justo: f198 (la máscara de la mujer invade la pierna del hombre y el fondo,
  0,89). 40 cajas tienen el score entre 0,85 y 0,90, así que el score solo no separa bien las
  máscaras buenas de las malas. **Grupos:** exigir todas las máscaras fiables tumba grupos que
  la unión mide bien: f188 (rebaño, 19 de 20 fiables) y f027 (7 personas, 6 fiables; la que
  falla está tapada por otra). Lo que falla en un miembro suele caer dentro de otro miembro, y
  a la unión no le afecta. **Para los criterios de organización:** en f007 (estorninos) YOLO
  ve 13 de unos 200 pájaros y en f188 faltan las ovejas del fondo; un grupo del que el
  detector solo ve una parte no se puede medir como grupo.
- Las imágenes de `outputs/verificacion/sujetos/` que dejan los tests de integración no son
  sujetos reales (cajas de YOLO elegidas por posición, y el test de grupo sobrescribe el de
  varios): sirven para ver cómo es la salida, no para juzgar qué se mide. Se conservan
  (decisión del usuario).
- **Registro de cada ejecución** (aprobado por el usuario, 2026-12-04): guardar las respuestas
  del LLM, la latencia, los tokens y el coste de cada ejecución. Se construye en la fase 2, con
  el Flow, y se analiza en la fase 3 (ver decisiones aplazadas en `progreso.md`).

## Aprendizajes de la v1 que conviene tener presentes

- Un umbral geométrico no responde bien a preguntas semánticas (perspectiva).
- Los criterios de éxito se fijaron antes de mirar los resultados y no se relajaron después: se
  mantiene esa disciplina.
