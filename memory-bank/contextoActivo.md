# Contexto activo

> Es el fichero que más cambia: se actualiza al final de cada sesión de trabajo.

**Última actualización:** 2026-12-26 (estructura de la memoria)

## Foco actual

**Fase 4 (memoria)**, rama `docs/estructura-memoria`. El usuario aprueba el índice el
2026-12-26: está en `memoria.md`, con lo que se aprovecha de la memoria de la v1, los requisitos
de la EPS, lo que hay que declarar y el orden de escritura. Todavía no hay nada escrito.

- **Siguiente paso:** el usuario crea el Word nuevo y trasplanta los apartados [R]; después, el
  capítulo 4.
- **Pendiente del usuario:** quién propuso los sujetos de calibración (el memory bank se
  contradice; bloquea el apartado 3.5) y dos consultas a la tutora (interfaz y uso de IA
  generativa). Detalle en `memoria.md`, «Pendiente».

## Fase 3 (hecha): resumen de las tareas

- **7 (2026-12-21; detalle en `evaluacion.md`, «Tablas para la memoria»):** el usuario
  aclara que las tablas son las de resultados que van en la memoria, que escribe en **Word**
  (como en la v1). `experimentos/tablas_memoria.py` las genera rellenas a partir de los
  resultados ya guardados (sin coste): 15 tablas, un CSV por tabla y `tablas.md` para
  revisarlas y copiarlas a Word. Comprobadas una a una con `evaluacion.md`: coinciden. Dos
  defectos encontrados al compararlas, corregidos antes de entregarlas: el redondeo de Python
  dejaba 7,55 en 7,5 (ahora la mitad hacia arriba) y en D9 los aciertos de sujeto salían «9 de
  20». `tests/test_tablas_memoria.py` (21); 728 rápidos en verde; ruff sin avisos.

- **6 (2026-12-21; resultados en `evaluacion.md`, «Test: descriptivos»):** con el permiso
  del usuario (D6 y D9 cuestan dinero).
  - D7 (`sensibilidad_pesos.py`): con ±0,05 cambia el orden en 66 de 99 fotos (retrato 0,
    arquitectura 18 de 18); con pesos iguales en 83 de 83, por construcción.
  - D8 (`contexto_fila.py`): CNN = fila en 79 de 100; «otro» 16; sin «otro», 79 de 84.
  - D6 (`estabilidad_triaje.py`, 0,078 USD): 4 respuestas idénticas en organización 19 de
    20, cajas 18 y perspectiva 19 (17 en todo); las inestables son casos frontera.
  - D9 (`modelo_superior.py ejecutar`, 0,40 USD): 20 de 20 completas. El sistema congelado no
    se toca: el script cambia el modelo y la tarifa solo en su proceso (*monkeypatching*,
    aprobado por el usuario). Juicio del usuario y comparación: **no es «mejor»** (0
    mejoras, 0 empeoramientos). Lo más cerca es C3 (1 de 56 observaciones tocan una regla
    medida frente a 5 de 45; +0,09, por debajo de 0,10). C2 falla igual que con flash-lite
    (nombra el tipo de escena). 5,4 veces más caro y 3 veces más lento.
  - `ejecutar_lote.py` admite `solo` (algunas fotos del conjunto). Tests nuevos:
    `test_descriptivos.py` (11), `test_estabilidad_superior.py` (14) y 2 del lote; 707
    rápidos en verde; ruff sin avisos. La comparación de D9 encontró en su test un fallo de
    coma flotante (0,9 − 0,8 < 0,10), corregido redondeando la diferencia.

- **5 (hecha, 2026-12-21):** el usuario juzgó los 275 párrafos y las 225 observaciones de
  `data/juicio_test.xlsx`; `hoja_juicio.py leer test` escribe `data/juicio_test.json`.
  E5 0,99, E6 0,97 y E8 0,94 cumplen; **E7 = 0,20 no cumple** (≤ 0,15): 22 de las 44
  observaciones que tocan una regla medida son del aspecto «luz» (sombras marcadas,
  siluetas sobre el fondo); también horizonte → «estabilidad» y planos → fondo difuminado. Es
  un resultado: no se corrige nada (sistema congelado). Detalle en `evaluacion.md`.

Tareas 1, 2, 2b, 3 y 4 hechas
(`feat/ensayo-calibracion` y `docs/congelar-evaluacion`, fusionadas en `main` con los PR #22 y
#23):
- **2b (hecha, 2026-12-14):** anotación del test en `data/anotacion_test.json`, con las dos
  hojas (`data/anotacion_test.xlsx`, `data/anotacion_mascaras_test.xlsx`) y la guía del
  2026-12-04, sin propuesta del LLM, como fija el protocolo. 100 fotos: 48 único, 26 ninguno,
  10 varios, 9 grupo y 7 patrón; perspectiva sí en 24; 78 sujetos (10 sin caja); 61 de 68
  máscaras correctas. La hoja de máscaras lleva una columna `notas` añadida a mano con el
  motivo de cada «no» (contorno que incluye zona de la caja o reflejos, partes del sujeto
  que faltan); `importar` no la lee: queda solo en la hoja (decisión del usuario).
- **2:** ensayo ejecutado (con permiso del usuario) y analizado: todos los criterios
  automáticos cumplen (resultado en `evaluacion.md`, «Resultado del ensayo»). **Sin ronda de
  ajuste** (decisión del usuario, 2026-12-14). Hoja de juicio probada (2026-12-15; resultado
  en `evaluacion.md`): la tarea 2 está hecha.
- **3 (hecha, 2026-12-15):** congelados el modelo, los dos prompts (2026-12-10), las escalas
  (2026-12-04-recalibracion) y el código del sistema (commit `e766974`); tabla en
  `evaluacion.md` («Congelación»).
- **4 (hecha, 2026-12-15):** test ejecutado una sola vez, con el permiso del usuario, y
  analizado. Se cumplen todos los criterios automáticos: E1 κ 0,90, E2 κ 0,96, E3 0,95,
  E4 0,91, E9 99 de 100 completas y 100 de 100 deterministas. Coste: 0,37 USD. Detalle en
  `evaluacion.md` («Resultados»). Siguen los commits del usuario y la **tarea 5**: la hoja de
  juicio de los textos de las 99 fotos completas (`hoja_juicio.py crear test`), que juzga el
  usuario.

## Cambios recientes (2026-12-15, memory bank)

- Rama `docs/memory-bank-autoria`: el memory bank deja de decir quién escribió cada parte del
  código, como pide `CLAUDE.md`. Se conserva lo que es metodología (quién anota, juzga o
  selecciona los datos) y las aprobaciones del usuario.

## Cambios recientes (2026-12-15, test)

- Antes de lanzarlo: `git diff e766974 -- src pyproject.toml uv.lock` sale vacío; la rama está
  en `main` con los PR #22 y #23.
- `ejecutar_lote.py test test`: 100 fotos, 99 completas, sin relanzamientos por la API. Falla
  f087, con el triaje en «grupo» y una sola caja en los 3 intentos, como f188 en el ensayo.
- `determinismo.py test` (100 de 100 idénticas) y `analizar_lote.py test`, lanzados **después**
  del lote: escriben en la misma `outputs/verificacion/` de la que el Flow copia las imágenes de
  cada ejecución, y lanzados a la vez podrían cruzar una imagen.
- Solo se han mirado las cifras del análisis, ni las fotos ni los textos del test.

## Cambios recientes (2026-12-15, congelación)

- El usuario preguntó para qué sirve congelar: se le explicó que es un compromiso escrito,
  no un bloqueo (el sistema se sigue ejecutando y D9 prueba otro modelo); lo que no se hace
  es cambiar algo y repetir el test.
- `analizar_lote.py`: `VERSIONES_CONGELADAS` y `LOTE_CONGELADO`; `comprobar_versiones` acepta
  las congeladas y, en el lote `test`, falla si las ejecuciones usaron otras. Corrige un
  defecto: antes solo comprobaba que todas usaran las mismas. Dos tests nuevos (uno compara
  la tabla con el modelo, los prompts y las escalas del código). 682 rápidos en verde; ruff
  sin avisos.
- Confirmado por el usuario: la hoja de juicio añade a cada cita su «qué mide». Anotado, con
  el defecto anterior, en «Cambios al protocolo» de `evaluacion.md`.
- MD5 de los pesos de YOLO, SAM y la CNN comprobados: iguales a los de `contextoTecnico.md`.

## Cambios recientes (2026-12-13, hojas del test y scripts del ensayo)

- `experimentos/anotar_calibracion.py` pasa a `anotar.py`, con el conjunto como argumento
  (`Conjunto`, `CALIBRACION`, `TEST`); `CajasCalibracion` → `CajasDetectadas`,
  `AnotacionCalibracion` → `Anotacion`, y `leer_anotacion(conjunto)`, que usa también
  `recalibrar.py`. El JSON de calibración se sigue leyendo igual (test).
- Petición del usuario: desplegables en las celdas. Las columnas de cajas ofrecen «sin caja»
  y los números de las cajas **de esa foto**; otro valor solo avisa (un grupo se escribe
  «2,5»). Organización, perspectiva y papel ya tenían el suyo.
- `preparar test` ejecutado: `data/cajas_test.json` y `data/anotacion_test.xlsx` (100 fotos;
  25 sin cajas, máximo 32, 8 con más de 10). Sin propuesta del LLM; el asistente no ha mirado
  las fotos del test.
- Scripts de la tarea 2: `ejecutar_lote.py`, `analizar_lote.py`, `determinismo.py` y
  `hoja_juicio.py`. Probados sin coste con las 15 ejecuciones de calibración que ya había
  (prompts 2026-12-10) y la anotación de esas fotos: el análisis y la hoja de juicio salen
  bien (se corrigió un tipo de numpy que no pasaba a JSON y se recortó el intervalo de κ a
  [−1, 1]). Esas cifras no son el ensayo: no se anotan como resultado.
- Tests: `test_anotar.py` (antes `test_anotar_calibracion.py`, 3 nuevos),
  `test_ejecutar_lote.py` (18), `test_analizar_lote.py` (22) y `test_hoja_juicio.py` (11,
  con el determinismo). 680 rápidos en verde; ruff sin avisos.
- Ensayo de E9 (determinismo), sin coste: `determinismo.py calibracion` da **100 de 100 fotos
  con informes idénticos** en las seis herramientas, con los sujetos de la anotación
  (`data/determinismo_calibracion.json`).

## Cambios recientes (2026-12-11, protocolo de la fase 3)

- Decisión aplazada de los criterios de éxito, resuelta antes de ver ningún resultado. El
  usuario preguntó si aún podía ajustar con calibración: el sistema completo nunca se había
  ejecutado en las 100 fotos de calibración (el triaje solo se había comparado con la
  anotación en 6), así que se añadió un **ensayo en calibración** con una regla de ajuste
  fijada antes (3 o más fotos con el mismo error, una ronda) y después se congela todo.
- El usuario pidió umbrales realistas para un TFG y juzgar los textos en las 100 fotos; vio
  excesivo el bootstrap y se sustituyó por Wilson y el error típico de Cohen. Se añadieron C2
  (la crítica no inventa) y E8 (lo que dicen las observaciones se ve en la foto).
- Modelo superior: `gemini-3.8-flash`, con precios consultados el 2026-12-11 (la página de
  precios de `ai.google.dev` redirige a `aistudio.google.com/docs/pricing`). Su tarifa se
  duplica el 2027-01-01. Flash-lite no ha cambiado de precio.
- `evaluacion.md` nuevo, importado en `CLAUDE.md`; decisiones en `progreso.md`. Sin cambios de
  código.

## Cambios recientes (2026-12-11, ejecuciones repetidas en la web)

Fusionado en `main` (PR #20).

- El usuario vio que la web listaba todas las ejecuciones, también las repetidas de una foto,
  y propuso que la nueva sustituyera a la antigua. Le recomendé no borrar (el registro es la
  única forma de reproducir un informe y las repeticiones son datos de la memoria y de la
  fase 3) y quitar los duplicados solo en la web; lo aceptó. Detalle en `patronesSistema.md`
  («Interfaz web»).
- `indice.py`: `md5` en cada fila. Web: `datos.ultimaDeCadaFoto` y `datos.ejecucionesDeLaFoto`
  (`datos.js`), una fila por foto con chip «N ejecuciones» (`inicio.js`), enlaces a las
  ejecuciones de la misma foto en la cabecera del informe (`otrasEjecuciones` en `informe.js`)
  y su CSS.
- Comprobación: un test nuevo en `test_indice.py` (12); 626 rápidos en verde; ruff sin avisos;
  `node --check` y una prueba de humo en Node fuera del repositorio con el índice real (32
  ejecuciones → 16 fotos; f175 con 3).

Los prompts vigentes son los del 2026-12-10 (agente visual y técnico). Solo se tocan en el
ensayo en calibración, con su regla (`evaluacion.md`), y después se congelan.

## Cambios recientes (2026-12-10, `crewai run` y `crewai eval`)

- Enfoque aprobado por el usuario (detalle y resultados en `progreso.md`, filas del
  2026-12-10; uso de la herramienta en `contextoTecnico.md`; criterios en `patronesSistema.md`):
  - `ensamblar` devuelve el informe, que es el resultado del Flow que juzga `crewai eval`
    (test en `test_main.py`).
  - `eval.jsonc` (versionado) con los criterios fijados antes de ejecutar: C1 (la crítica
    respeta la lectura), C2 (no describe nada fuera de las medidas), C3 (las observaciones no
    comentan reglas medidas), C4 (motivo del triaje coherente) y tres comprobaciones.
  - Se lanza `uv run crewai run --inputs …` y se evalúa con `uv run crewai eval --run <id>`.
- **Lo que se aprendió de `crewai eval`:** el juez no ve las imágenes; AMP guarda una evaluación
  por ejecución; un solo caso en `eval.jsonc`; ≈ 40 % sin veredicto; algunas trazas no llegan.
- **f175** (la foto de cierre) falla C1 y C3. **Diagnóstico** con 10 fotos de calibración
  sorteadas (semilla 2026), con el umbral fijado antes (patrón si fallan en 3 o más): C3 en
  3, C1 en 2, con 4 sin veredicto. La causa común estaba en los prompts, que pedían explicar
  el efecto.
- **Ronda 1** (prompts 2026-12-10, aprobada por el usuario): C1 pasa a fallar en 0 de 9; C3
  en 5 de 9, sobre todo porque el juez lee como medidos aspectos no medidos (planos, espacio
  hacia donde mira, luz dura). Pasan la puerta 4 fotos (antes 2).
- **Cierre** (decisión del usuario): sin ronda 2 (sería ajustar 5b al juez), C3 como límite
  declarado y la fase 2 cerrada sin que f175 pase la puerta al pie de la letra. El usuario
  decide que `gemini-3.5-flash-lite` sigue siendo el modelo y que en la fase 3 se compara con un
  modelo superior; si da mejores resultados, va a trabajo futuro. `resumenProyecto.md`
  actualizado.
- Gasto: unas 26 ejecuciones, ≈ 0,11 USD. 625 tests rápidos en verde; ruff sin avisos.
- Las ejecuciones quedan en `outputs/ejecuciones/` y las evaluaciones en
  `.crewai/evaluations/` (ninguna de las dos se versiona).

## Cambios recientes (2026-12-08, límites de lectura)

- Al revisar f071 (la pareja, «no centrado» aunque a la vista está centrada), el usuario
  propone declarar los límites que dependen de la intención del fotógrafo. Anotados en
  `metricas.md` («Límites de lectura: geometría frente a intención») y en «Trabajo futuro».
  El código es correcto: el ancla está centrada en horizontal y el torso la baja un 19 % del
  alto. No se cambia ningún cálculo.

## Cambios recientes (2026-12-08, interfaz web)

- **Decisión del usuario:** la maqueta de `../WEB-TFG` pasa al proyecto solo para visualizar
  las ejecuciones ya hechas, en lugar de leer el Markdown o el JSON; se descarta la API para
  analizar fotos. Se propuso un servidor propio (`uv run visor`); el usuario preguntó si bastaba
  Live Server y sí: basta con que el sistema escriba un índice. Detalle en
  `patronesSistema.md` («Interfaz web»).
- `indice.py` (nuevo): `catalogo`, `nombres`, `leer_autores` (MD5 → autor en el
  manifiesto), `resumen` y `escribir_indice`; se lanza también con `python -m`. `main.py`:
  `ensamblar` rehace el índice. `informe.py`: copia la foto limpia como `foto.png`.
- `web/`: portada de la maqueta. Fuera: `api.js`, `mock-data.js`, `assets/`, la carga de fotos
  y la simulación del Flow (`analizar.js`), las filas de error y su CSS, y (tras la primera
  revisión del usuario) las casillas de tercios y cajas de YOLO del visor, porque ya se ven en
  las imágenes de sujetos y de detección; la fecha y la hora de la lista y de la cabecera del
  informe (quedan en la tarjeta de la ejecución); y el modo claro con su botón (solo oscuro).
  También se corrigió el recorte de los nombres en la barra de pesos W. Dentro, además de lo
  que tenía: observaciones reales, botón de cada medida a la imagen de su herramienta, tarjetas
  de observaciones y de ejecución (pasos, tokens y coste), contexto «otro» con su umbral, aviso
  si la ejecución usó otras escalas y el autor de Unsplash solo si la foto es del conjunto. Los
  nombres largos vienen del índice (los de `informe.md`).
- Las dos ejecuciones que ya había (f123 y f066) se completaron a mano con su `foto.png`
  (la limpia de `outputs/verificacion/deteccion/`, que no depende del triaje) y el índice.
- Comprobación: `tests/test_indice.py` (11) y uno más en `test_informe.py`; 625 rápidos en
  verde y ruff sin avisos. La web: `node --check` y una prueba de humo con Node fuera del
  repositorio sobre las ejecuciones reales y otras sintéticas (sin sujeto y «otro»; «varios»
  con un sujeto sin caja), que encontró un `NaN` (los tokens del pie de cada agente salían de
  `total_tokens`, que `informe.py` no exige; ahora de `prompt_tokens` + `completion_tokens`).
  El navegador sin ventana no arranca en el entorno aislado: **falta la revisión visual del
  usuario**.
- Visto: `critica.py` tiene un cambio del usuario en un comentario, ajeno a esta tarea, y Live
  Server creó `.vscode/settings.json` (puerto 5501), sin decidir si se versiona.

## Cambios recientes (2026-12-08, informe y registro)

- Enfoque aprobado por el usuario; la tarifa la confirma el usuario. Detalle en `patronesSistema.md` («Informe y registro de
  cada ejecución (6)»).
- `informe.py` (nuevo): `Tarifa` y `cargar_tarifa` (guarda de modelo), `cronometrar`,
  `UsoLLM`, `coste`, `uso_de_intentos` (falla si faltan los tokens), `usos_llm`, `Registro`,
  la copia de las imágenes de verificación, las secciones del informe y `guardar_ejecucion`.
- `parametros/tarifa_llm.json` (nuevo): 0,30 USD por millón de tokens de entrada, 0,03 de
  caché y 2,50 de salida (con los de razonamiento), nivel estándar de pago, consultada el
  2026-12-08 en https://ai.google.dev/gemini-api/docs/pricing. **Confirmada por el usuario**
  con una captura de la misma página.
- Comprobado en el código de CrewAI 1.15.45 (proveedor de Gemini): `completion_tokens` ya
  suma los de razonamiento y `prompt_tokens` incluye los de caché.
- `main.py`: `inicio` y `segundos` en el estado; cada paso cronometrado (y cada herramienta de
  `medir_globales`); paso `ensamblar` con `and_(critica, observaciones)`; diagrama del
  docstring redibujado en vertical para que quepa en 100 columnas.
- Tests: `test_informe.py` (30 rápidos) y los dos recorridos del Flow de `test_main.py`
  llegan a la carpeta de la ejecución (una sola, aunque `ensamblar` espere a dos pasos). 10
  implementaciones equivocadas de `informe.py` las detecta algún test (plugin fuera del
  repositorio). En total, 613 rápidos en verde; ruff sin avisos.
- **Prueba sin coste:** Flow completo en f175 con las herramientas reales y los agentes
  repitiendo las respuestas de Gemini guardadas en `outputs/*_api/`. El informe sale entero,
  con las 11 citas enlazadas a su herramienta; la carpeta ocupa unos 5 MB (casi todo, las
  imágenes de verificación); 6.181 tokens de entrada y 948 de salida = 0,0042 USD. Herramientas
  (con carga de modelos): CNN 0,66 s, YOLO 0,72 s, SAM 1,66 s, el resto menos de 0,3 s.
- **Primera ejecución real** (con permiso del usuario): `uv run kickoff
  data/calibracion/f123.jpg` → `outputs/ejecuciones/20261208-102903_f123/`. Las 3 llamadas
  al primer intento; 6,2 s en total (triaje 2,6 s y observaciones 1,8 s en paralelo; crítica
  1,5 s; herramientas menos de 0,6 s cada una); 5.817 tokens de entrada y 734 de salida =
  **0,0036 USD**. Contexto «paisaje» (0,87), único sin caja («el faro»): el informe lleva sus
  tres reglas en «no se pudo medir» y la crítica solo luz y tono y equilibrio. Observaciones:
  horizonte, planos y luz (otra vez 3 y otra vez «planos»). La crítica cita
  `[d_equilibrio = 0,076]` dos veces seguidas (el verificador lo admite; para `crewai eval`).
- Sale en cada llamada el aviso de CrewAI «approximate input token count»: es una estimación
  previa de la ventana de contexto y no afecta al coste (ver `contextoTecnico.md`).

## Cambios recientes (2026-12-05, observaciones)

- Enfoque aprobado por el usuario. Detalle en
  `patronesSistema.md` («Observaciones visuales no medidas (5b)»):
  - solo la foto limpia, sin cifras, sin contexto de la CNN y sin los sujetos del triaje;
  - las 9 reglas medidas en el prompt, generadas del registro de fichas;
  - lista cerrada de 10 aspectos (horizonte, líneas guía, encuadre natural, simetría,
    ritmo, planos, dirección, distracciones, luz y punto de vista); de 0 a 3 observaciones;
  - verificador: máximo 3, sin aspecto repetido, sin texto vacío, sin cifras ni corchetes;
  - en el Flow cuelga de `detectar`, a la vez que el triaje (antes estaba previsto después
    de consolidar).
- `agente_visual.py` (nuevo): carga de `prompts/agente_visual.yaml` con sus guardas (también
  una definición por aspecto), `ASPECTOS` y `crear_agente_visual`, que salen de `triaje.py`
  (sin cambiar su comportamiento). Hacía falta porque el YAML tiene ya dos tareas y su
  modelo prohíbe campos desconocidos.
- `observaciones.py` (nuevo): esquema (`Observacion`, `Observaciones`,
  `ResultadoObservaciones`), `reglas_medidas`, `prompt_observaciones`,
  `errores_observaciones` y `observar`. `PATRON_CIFRA` pasa de `critica.py` a `agentes.py`.
- `prompts/agente_visual.yaml`, versión **2026-12-05**: sección `observaciones` y `goal`
  generalizado a las dos tareas («Analizar fotografías: decidir qué hay que medir en ellas y
  comentar lo que las medidas no cubren»). El cambio del `goal` también llega al triaje.
- `main.py`: paso `observaciones` (escucha a `detectar`) y `state.observaciones`.
- Tests: `test_observaciones.py` (29 rápidos; 9 implementaciones equivocadas del verificador
  las detecta algún test, probado con un plugin fuera del repositorio), los recorridos del
  Flow de `test_main.py` comprueban también las observaciones (el agente falso responde
  según el esquema que se le pide) y `test_observaciones_api.py` (3, `-m api`, sin lanzar).
  En total, 583 rápidos en verde; ruff sin avisos.
- **Prueba con Gemini** (con permiso del usuario; resultados en
  `outputs/observaciones_api/`): f175, f123 y f188 pasan el verificador **al primer
  intento**. Unos 1.850 tokens de entrada y 190–260 de salida por llamada (≈ 2.100 en
  total), unos 3,5 s cada una. Observaciones al leerlas (3 fotos, no es una evaluación):
  - Siempre da **3 observaciones**, el máximo: nunca calla, aunque el prompt lo permite.
  - **«planos» sale en las 3 fotos**; los demás: líneas guía, dirección, horizonte, luz (2)
    y ritmo (en f188, el caso que se buscaba).
  - **Solape con una regla medida en f175:** en «líneas guía» comenta que las líneas de la
    calle llevan la mirada hacia el fondo, que es la perspectiva (medida con
    `fuerza_convergencia`), aunque el prompt lo excluye. Roces más leves: «luz dramática y
    apagada» (f123, cerca de la clave tonal) y «atmósfera dorada» (f188, cerca del color).
  - Respeta el resto: sin cifras ni posiciones respecto a los tercios; en f123, la altura del
    horizonte («por debajo de la mitad»), que es del aspecto horizonte y no se mide.
- **Cierre** (decisión del usuario): sin tocar el prompt, porque no se ajusta por casos
  sueltos. Anotados en los criterios de la fase 3 (`progreso.md`): tasa de solape con las
  reglas medidas, número de observaciones por foto y reparto de aspectos.

## Cambios recientes (2026-12-05, crítica medida)

- Enfoque aprobado por el usuario. Detalle en
  `patronesSistema.md` («Crítica medida (5a) y verificador de citas»).
- `agentes.py` (nuevo): piezas comunes de los agentes (modelo, `MAX_REINTENTOS`, `Intento`,
  `TextosAgente`, `leer_yaml`, `comprobar_huecos`, `crear_agente`, `rellenar_correccion` y
  `pedir_con_reintentos`). `triaje.py` las usa: `IntentoTriaje` pasa a `Intento` y el mensaje
  del fallo pasa a decir «respuesta válida». Los 59 tests del triaje siguen en verde.
- `critica.py` (nuevo): esquema (`Parrafo`, `Critica`, `ResultadoCritica`), carga del YAML con
  la guarda de huecos y de una frase por contexto, prompt (`texto_hechos`, `prompt_critica`),
  verificador (`errores_critica`, `cifras_sin_cita`) y `redactar_critica`.
  `prompts/agente_tecnico.yaml` (nuevo, versión 2026-12-05).
- `metricas.py`: `NOMBRES_DIMENSIONES`, para el prompt y, en la tarea 5, el informe.
- `main.py`: paso `critica`, que escucha a `consolidar`; `state.critica`.
- Tests: `test_agentes.py` (10), `test_critica.py` (39), recorrido del Flow hasta la crítica
  en `test_main.py` y `test_critica_api.py` (2, `-m api`). 7 implementaciones equivocadas
  del verificador las detecta algún test. En total, 554 rápidos en verde; ruff sin avisos.
- **Prueba con Gemini** (con permiso del usuario; resultados en `outputs/critica_api/`):
  f175 (11 hechos, las 4 dimensiones) y f123 (6 hechos; el faro, sin hechos del sujeto).
  Las dos pasan el verificador **al primer intento**. Tokens: 1.285 + 578 = 1.863 (f175) y
  914 + 349 = 1.263 (f123); unos 2 s por llamada. Respetan la lectura en todos los hechos.
  Observaciones al leerlas (2 fotos, no es una evaluación):
  - «otro» de `esquema_cromatico` sale como «responde a otro esquema cromático»: el agente
    no sabe qué significa cada esquema, porque la ficha no lo dice.
  - El vocabulario del prompt se cuela a veces («la lectura es de parecido», «con un detalle
    hacia la izquierda»).
  - Añade efectos no medidos al interpretar («guía la mirada hacia el punto de fuga»,
    «enriquecen la paleta»): es lo que pide el prompt («explica qué efecto tiene»), pero
    el verificador no los puede comprobar.
- **Dos cambios aprobados por el usuario** después de leerlas, con el acuerdo de cerrar la
  tarea con el resultado que saliera (las fotos de calibración son el conjunto de ajuste,
  pero no se itera por casos sueltos):
  1. `que_mide` de `esquema_cromatico` explica cada esquema (monocromático, análogo,
     complementario y otro, con los cortes de `clasificar_esquema`). Prompt versión
     2026-12-05.2. f123 repetida: **no bastó** («responde a la lectura de otro», y llama
     «contraste cromático» al par cian-naranja).
  2. Regla nueva en el prompt: no usar «lectura» ni «detalle» y explicar las categorías según
     «qué mide». Versión **2026-12-05.3** (la vigente). f175 y f123 repetidas: pasan al
     primer intento (1.375 + 609 y 1.004 + 352 tokens); «otro» se explica bien («no sigue
     esquemas monocromáticos, análogos ni complementarios») y no se cuela el vocabulario.
- **Queda para los criterios de la fase 3 y `crewai eval`** (el verificador no lo puede
  comprobar): copia a veces «qué mide» casi literal («el porcentaje del encuadre que no
  ocupan los sujetos es mucho»); intensifica y malinterpreta alguna lectura («perfectamente
  centrado respecto a la diagonal de la imagen» para `d_centro` «centrado»); añade efectos
  no medidos. Las respuestas de las versiones 1 y 2 se conservan fuera del repositorio (el
  test sobrescribe `outputs/critica_api/`).

## Cambios recientes (2026-12-05, consolidar)

- Enfoque aprobado por el usuario. Detalle en `patronesSistema.md` («Consolidar»).
- `consolidar.py` (nuevo): `Hecho`, `NoMedida`, `Discrepancia`, `Consolidacion`;
  `color_suficiente`, `condiciones`, `orden_dimensiones`, `es_discrepancia`,
  `comprobar_entrada` (guardas), `clave_orden` y `consolidar_medidas`.
- `main.py`: paso `consolidar`, que espera a las dos ramas con
  `and_(medir_globales, or_(medir_sujetos, SIN_SUJETO))` (comprobado antes con un Flow de
  juguete); `state.consolidacion`.
- Tests: `test_consolidar.py` (34 rápidos) y los dos recorridos del Flow de `test_main.py`
  llegan a consolidar. 9 implementaciones equivocadas probadas con un plugin fuera del
  repositorio: 8 las detecta algún test; la novena (quitar `valida` en `es_discrepancia`) es
  equivalente, porque una métrica no válida no tiene etiqueta. En total, 506 rápidos en verde;
  ruff sin avisos.
- Prueba con las herramientas reales y la anotación como triaje (sin Gemini) en f123 (faro
  sin caja), f175, f188 (rebaño sin caja), f037 (varios, con la lancha no fiable) y f003
  (arquitectura: la perspectiva encabeza). Ninguna discrepancia de perspectiva en las 100
  fotos de calibración.

El **registro de cada ejecución** (decisión aplazada de la fase 2) está construido desde el
2026-12-08 (`informe.py`).

**Anotación del test (fase 3):** se decide en ese momento (decisión del usuario, 2026-12-04).
El usuario pedirá hojas de cálculo para la anotación de referencia, como las de calibración.
Recomendación pendiente para entonces: sin preanotación del LLM, porque esa anotación es la
referencia con la que se mide la elección de sujetos del VLM.

## Cambios recientes (2026-12-04, triaje)

- **Decisiones** (aprobadas por el usuario; detalle en `patronesSistema.md` y `progreso.md`):
  - Fase 2 en 6 tareas con su rama: triaje, consolidar, crítica, observaciones, informe y
    registro, y `crewai run` y `crewai eval`.
  - **El contexto de la CNN no llega al triaje.** El usuario quería que la CNN tuviera un papel
    que justificara su existencia sin ser el núcleo; se le explicó que decide el orden de la
    crítica (W), el contexto del informe y el encuadre del agente técnico, y lo aceptó.
  - Coherencia en `errores_triaje` (no en un validador), 2 reintentos y fallo ruidoso; el
    motivo antes de la decisión en el esquema.
  - Prompts en YAML (`prompts/agente_visual.yaml`) con versión; el usuario pidió separarlos
    del código para poder iterarlos y versionarlos.
- `tools/deteccion.py`: guarda también `<foto>_limpia.png` (`Deteccion.limpia_path`).
- `triaje.py` (nuevo): esquema, carga y guarda de los prompts (huecos exactos de cada texto),
  `errores_triaje`, `decidir_triaje` con un agente que se puede sustituir en los tests,
  `sujetos_a_medir`.
- `main.py`: el Flow va hasta las medidas de los sujetos: `detectar` y `medir_globales` en
  paralelo, `triaje` como router y `medir_sujetos` si hay sujeto. El estado guarda todo lo
  que necesitarán consolidar y el registro.
- Tests: `test_triaje.py` (60), dos de recorrido del Flow con piezas falsas en `test_main.py`
  y `test_triaje_api.py` (3, `-m api`). En total, 472 rápidos en verde; detección con las 100
  fotos de calibración en verde; ruff sin avisos.
- **Primera prueba con Gemini** (3 fotos de calibración, a petición del usuario). Todas
  coherentes. f123 (el faro sin caja, el caso trampa): igual que la anotación (único, sin
  caja, sin perspectiva). f017: perspectiva igual, pero responde «ninguno» (interior de una
  tienda) donde la anotación dice «varios» (dos personas): un caso límite de la guía («una
  persona pequeña que no es el tema no cuenta»). **No se toca el prompt por una foto**: la
  concordancia se mide en la fase 3. Unos 3.100 tokens por llamada.
- **Segunda prueba** (con permiso del usuario): f175 repetida (su salida se perdió la primera
  vez) y dos fotos más, f188 y f068, añadidas al test. Resultados en `outputs/triaje_api/`:
  - f175 (19 cajas): igual que la anotación, la misma caja (8), único y con perspectiva.
  - f188 (rebaño, 20 cajas): «patron» frente a «grupo» sin caja. Su motivo dice que las
    ovejas «se leen como una sola unidad compacta» (la definición de grupo) y aun así decide
    patrón: la frontera grupo/patrón del prompt es ambigua para un rebaño.
  - f068 (bodegón de peras): «patron» frente a «varios».
  - En las 6 fotos: perspectiva igual en las 6; organización igual en 3. Las 3 diferencias
    van hacia «sin sujeto» (ninguno o patrón). Es una muestra de 6 fotos, no una evaluación.
- **Tokens** (medidos con `count_tokens`, que no genera respuesta): cada imagen ≈ 1.100,
  el prompt 716, lo que añade CrewAI ≈ 80; respuesta 120–200. Latencia ≈ 2 s por llamada.
  Las imágenes son el 72 % de la entrada y las dos están justificadas: no se optimiza.

## Cambios recientes (2026-12-04, recalibración)

- **Método fijado con el usuario antes de cruzar ningún dato** y anotado antes de ejecutar
  nada (`metricas.md`, «Recalibración: método»). Al concretarlo se precisaron dos puntos de la
  propuesta: la tolerancia de grupo se adopta si no acepta ningún grupo incorrecto **que
  «todas» rechazara**, y la etiqueta se lee del valor redondeado (redondear solo los umbrales
  no evitaba que una cita igual al umbral saliera con la etiqueta inferior).
- `experimentos/recalibrar.py` ejecutado en el Mac: escribe `parametros/escalas_lectura.json`
  (`"provisional": false`) y `data/recalibracion.json`. Resultados en `metricas.md`
  («Recalibración: resultados»):
  - Máscara fiable: score ≥ 0,92 y relleno ≥ 0,20, **sin tope**. Precisión 0,943: ninguna
    candidata llegaba al 95 % fijado, y no se relaja (límite declarado; el score de SAM separa
    mal las máscaras malas).
  - Grupos: se queda «todas fiables» (la tolerancia solo recuperaba f027, marcado incorrecto).
  - `VAR_LAPLACIANO_MIN` = 101 (antes 2594). Los 5 rechazados se miraron: 4 lisos y f145 dudoso.
  - Escalas: por definición `luminosidad_media` [36,0; 66,5], recortes [1], `d_tercios`
    [0,042; 0,083], `d_centro` [0,083] y `separacion_detalle` [−0,33; 0,33]; terciles
    `d_equilibrio` [0,037; 0,076], `contraste` [18,6; 24,3], `espacio_negativo` [73,5; 93,2]
    y `fuerza_convergencia` [2,3; 3,0] (n = 18).
- `tools/sujetos.py`: nuevos `SCORE_MIN` y `VAR_LAPLACIANO_MIN`, sin `RELLENO_MAX`; quitada una
  definición duplicada de `PUNTOS_FUERTES`. `metricas.py`: `medida()` lee la etiqueta del valor
  redondeado a los decimales de la cita.
- Tests: `tests/test_recalibrar.py` (27 rápidos, reglas de decisión con datos sintéticos); en
  `test_metricas.py`, la lectura redondeada y los decimales de los umbrales reales; en
  `test_sujetos.py`, `mascara_fiable` y la máscara que llena su caja (ahora fiable). En total,
  410 rápidos en verde; integración, 640 en verde y 60 saltados; ruff sin avisos.
- Para la memoria: el recorte de sombras sale «apreciable» en 54 de 100 fotos (umbral por
  definición, no se cambia), y `fuerza_convergencia` se fija con solo 18 valores.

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
   8. ~~Conjuntos de calibración y test y anotación de calibración.~~ Hecha y fusionada
      (2026-12-04, PR #10).
   9. ~~Recalibración con el conjunto de calibración, escalas de lectura incluidas.~~ Hecha
      y fusionada (2026-12-04, PR #11 y #12).
2. **Fase 2 — Flow y agentes**, en este orden (una rama por tarea):
   1. ~~Triaje (`feat/triaje`): preparar en paralelo, triaje con dos imágenes, router y SAM.~~
      Hecho y fusionado (2026-12-05, PR #13).
   2. ~~Consolidar: aplicable × medible, hechos ordenados por W, «no se pudo medir» y
      discrepancias. Solo código.~~ Hecho y fusionado (2026-12-05, PR #14).
   3. ~~Crítica medida (agente técnico) y verificador de citas, con reintento.~~ Hecha y
      fusionada (2026-12-05, PR #15).
   4. ~~Observaciones visuales no medidas (5b, agente visual).~~ Hecha y fusionada
      (2026-12-05, PR #16).
   5. ~~Ensamblar el informe y registro de cada ejecución.~~ Hecha y fusionada (2026-12-08,
      PR #17).
   - ~~Interfaz web: visor de los informes (`feat/interfaz-web`), pedida antes de la 6.~~
     Hecha y fusionada (2026-12-08, PR #18).
   6. ~~`crewai run` y `crewai eval`.~~ Hecha (2026-12-10); C3 queda como límite declarado.
3. **Fase 3 — evaluación** (`feat/evaluacion`; tareas en `evaluacion.md`):
   1. ~~Protocolo y criterios, antes de ver ningún resultado.~~ Hecho (2026-12-11).
   2. ~~Ensayo en calibración (como mucho una ronda de ajuste) y, en paralelo, anotación del
      test (hojas de cálculo; el usuario anota todo, sin propuesta del LLM).~~ Hechos
      (2026-12-13 a 2026-12-15, PR #22); sin ronda de ajuste.
   3. ~~Congelar prompts, umbrales y modelo.~~ Hecho (2026-12-15).
   4. ~~Test, una sola vez, y análisis automático.~~ Hecho (2026-12-15).
   5. ~~Juicio de los textos de las 100 fotos (usuario).~~ Hecho (2026-12-21): E7 no cumple.
   6. ~~Descriptivos: estabilidad del triaje, sensibilidad de W, CNN frente a la fila y
      `gemini-3.8-flash` en 20 fotos.~~ Hechos (2026-12-21, PR #27).
   7. ~~Resultados y tablas para la memoria.~~ Hechas y fusionadas (2026-12-21, PR #28).
4. **Fase 4 — memoria** (en Word; orden de escritura en `memoria.md`):
   1. ~~Estructura.~~ Aprobada (2026-12-26).
   2. Word nuevo y apartados que se reutilizan de la v1.
   3. Capítulos 4, 5 y 6.
   4. Capítulos 7 y 8.
   5. Capítulo 3; después el 1 y el 9; al final, resúmenes, glosario y anexos.

## Decisiones activas y consideraciones

- La v1 (`../tfg_multiagente_fotografia_UAH`) es **solo referencia de lectura**: no se modifica.
- **Datos previos a la recalibración** (revisión visual del 2026-12-04, con cada caja de YOLO
  como sujeto): ya resueltos por la recalibración, con el resultado en `metricas.md`. Se
  conserva lo que sirve para la memoria: 21 de 100 fotos sin color suficiente
  (`RATIO_CROMATICO_MIN` se mantiene); las cajas de menos del 1 % del encuadre solo daban
  máscara fiable en el 48 %; y en f007 (estorninos) y f188 (rebaño) el detector solo ve una
  parte del grupo, que por eso va sin caja.
- Las imágenes de `outputs/verificacion/sujetos/` que dejan los tests de integración no son
  sujetos reales (cajas de YOLO elegidas por posición, y el test de grupo sobrescribe el de
  varios): sirven para ver cómo es la salida, no para juzgar qué se mide. Se conservan
  (decisión del usuario).
- **Registro de cada ejecución** (aprobado por el usuario, 2026-12-04): guardar las respuestas
  del LLM, la latencia, los tokens y el coste de cada ejecución. Construido el 2026-12-08
  (`informe.py`, `registro.json` en cada carpeta de `outputs/ejecuciones/`); se analiza en la
  fase 3 (ver decisiones aplazadas en `progreso.md`).

## Aprendizajes de la v1 que conviene tener presentes

- Un umbral geométrico no responde bien a preguntas semánticas (perspectiva).
- Los criterios de éxito se fijaron antes de mirar los resultados y no se relajaron después: se
  mantiene esa disciplina.
