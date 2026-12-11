# Patrones del sistema

## Principio rector

> **El código mide y ejecuta. Los agentes juzgan y redactan.**

Ningún agente llama a herramientas de visión. Los agentes deciden mediante **salidas
estructuradas** (Pydantic) y el código ejecuta lo que han decidido. La agencia está en el
juicio: el triaje decide qué sujeto segmenta SAM y qué métricas llegan a la crítica.

## Arquitectura: un Flow con 2 agentes y 3 llamadas al LLM

```
foto
 │
 ▼
[1 preparar]        CÓDIGO, en paralelo (pasos `detectar` y `medir_globales` del Flow)
                    CNN → contexto → pesos W
                    YOLO → todas las cajas, numeradas y dibujadas sobre la foto
                    saliencia · luz y tono · líneas (Hough, punto de fuga)
 │
 ├──────────────────────────────┐   en paralelo, en cuanto está la detección
 ▼                              ▼
[2 triaje]                   [5b observaciones]
AGENTE VISUAL (VLM)          AGENTE VISUAL (VLM)
ve: foto limpia + la misma   ve: solo la foto limpia, SIN cifras
con cajas numeradas (sin     comenta de 0 a 3 aspectos de una lista
el contexto de la CNN)       cerrada que no cubren las herramientas
decide: aplicabilidad
semántica + organización
y sujetos
NO ve ninguna métrica → triaje ciego por construcción (R3)
router: sin sujeto (ninguno, patrón) → no se llama a SAM
 │                              │
 ▼                              │
[3 medir_sujeto]    CÓDIGO: SAM con las cajas elegidas · tercios · espacio negativo · Laplaciano
[4 consolidar]      CÓDIGO: aplicable y medible    → hechos citables, ordenados por W
                            aplicable y no medible → lista "no se pudo medir"
 │                              │
 ▼                              │
[5a crítica medida]             │
AGENTE TÉCNICO                  │
texto, SIN imagen               │
solo hechos, citados            │
 └──────────────┬───────────────┘
                ▼
[6 ensamblar]       CÓDIGO: informe (terminal y Markdown) y registro de la ejecución
```

## Los agentes

| Agente | Modelo | Tareas | Ve la imagen | Ve las cifras |
|---|---|---|---|---|
| Visual | `gemini-3.5-flash-lite` (VLM) | 2 triaje · 5b observaciones | Sí | **No** |
| Técnico | `gemini-3.5-flash-lite` (solo texto) | 5a crítica medida | **No** | Sí |

**Separación de responsabilidades por acceso a la información:** quien escribe sobre métricas no
ve la imagen (no puede inventar contenido visual) y quien ve la imagen no recibe cifras (no puede
contradecirlas). La garantía de "no solapar" la da la construcción, no el prompt.

## Quién decide qué

| Decisión | Quién | Por qué |
|---|---|---|
| Contexto y pesos W | CNN, en código | Determinista, medida en EVA, aportación propia de visión |
| Organización y sujetos | VLM, eligiendo entre cajas numeradas | Corrige la elección del sujeto de la v1; solo elige entre lo que detecta YOLO (límite declarado) |
| Aplicabilidad de perspectiva | VLM | κ 0,77 frente a 0,34 |
| Aplicabilidad del color | Umbral cromático, en código | El umbral gana: κ 0,91 frente a 0,74 |
| Aplicabilidad de colocación, espacio negativo y separación | VLM (hay sujeto) | Empate en los datos; decide la elección del sujeto |
| Validez de cada medida | Código (modelo nulo, número mínimo de líneas, score de SAM, textura mínima) | Es estadística, no semántica |
| Lectura de cada cifra (etiqueta y detalle) | Código, con escalas calibradas (`metricas.md`) | En la v1 el LLM interpretaba las cifras con rangos escritos en el prompt |
| Orden de prioridad | W según contexto, en código | Reproducible; permite análisis de sensibilidad |
| Cita y comprobación | Código: escribe cada cita y el verificador la compara carácter a carácter | En la v1 el LLM redondeaba al citar; no se pide a un LLM que se autocorrija |
| Texto de "no se pudo medir" | Código, con el `motivo` de cada métrica | El LLM no explica por qué algo no se midió |

**El contexto de la CNN no llega al triaje** (2026-12-04; sustituye a la decisión del
2026-11-26, por la que el VLM lo recibía y podía discrepar). Motivos: no ayuda a responder
ninguna de las dos preguntas del triaje (sujetos y perspectiva) y puede anclar la respuesta
(«paisaje» → «ninguno»); además, la anotación de calibración se hizo sin él, y la fase 3
compara el triaje con esa anotación en igualdad de condiciones. La CNN decide donde no
compite con el VLM: **el orden de la crítica** (W, en consolidar), el contexto que encabeza el
informe y el que recibe el agente técnico para encuadrar la crítica, y su análisis de
sensibilidad en la fase 3. Es una pieza necesaria (sin ella la crítica no tiene orden), pero
no el núcleo del TFG.

## Aplicable frente a medible

Son dos preguntas distintas y nunca se mezclan:

- **¿Es aplicable?** ¿Tiene sentido la regla en esta foto? → semántica → VLM (salvo el color, que
  decide un umbral en código, y las reglas que aplican siempre; ver `aplica_si` en `metricas.md`).
- **¿Es medible?** ¿La herramienta consiguió una medida fiable? → estadística → código.

| Aplicable | Medible | Destino en el informe |
|---|---|---|
| Sí | Sí | Crítica medida, con cita |
| Sí | No | "Aplicable, pero no se pudo medir", con el motivo (lo escribe el código) |
| No | — | No aparece. Si la métrica salió válida y con la etiqueta más alta de su escala, se registra como discrepancia |
| Fuera del catálogo | — | Observaciones visuales no medidas (5b) |

**Consolidar** (`consolidar.py`, 2026-12-05) aplica esta tabla y devuelve `Consolidacion`:
- **Aplicabilidad:** `aplica_si` de la ficha → «siempre», el triaje (`hay_sujeto`,
  `hay_perspectiva`) o `color_suficiente` de la evidencia de luz y tono.
- **Orden:** dimensiones de más a menos peso W; si empatan, en el orden de `Dimension` (la
  fila «otro» es uniforme). Dentro de una dimensión, orden del registro de fichas y después
  sujeto. Lo no medido va en el mismo orden.
- **Hecho:** id, dimensión, peso, regla, qué mide, descripción del sujeto (del triaje),
  etiqueta, detalle y cita: lo que recibirá el agente técnico.
- **No medido, agrupado** por (regla, sujeto, motivo): `d_tercios` y `d_centro` de un sujeto
  sin caja dan una sola línea con los dos ids.
- **Discrepancia:** solo en las reglas que decide el triaje. En la práctica, solo
  `fuerza_convergencia` «fuerte» sin perspectiva, porque sin sujeto no se llama a SAM. En las
  100 fotos de calibración, con la anotación como triaje, no sale ninguna.
- **Guardas (fallo ruidoso):** informe de sujetos sin sujeto en el triaje o al revés; métrica
  de un sujeto que el triaje no eligió; `esquema_cromatico` sin color suficiente; un id en dos
  informes.

## Crítica medida (5a) y verificador de citas

`critica.py` (2026-12-05). El agente técnico recibe el contexto de la CNN en una frase, las
dimensiones con hechos en el orden de W y, de cada hecho, regla, sujeto, qué mide, lectura,
detalle y cita. **No recibe los pesos W como números** (podría escribirlos sin cita) ni lo no
medido (lo escribe el código). Devuelve `Critica`: un `Parrafo` (dimensión y texto) por cada
dimensión con hechos.

El verificador (`errores_critica`) comprueba con código:
- todo lo que va entre corchetes es, carácter a carácter, una cita de los hechos;
- cada cita está en el párrafo de su dimensión, y **todos los hechos se citan** (ya están
  filtrados: ninguno sobra);
- **no hay cifras fuera de las citas** (sin contar los nombres de los sujetos, que pueden
  llevar un número);
- un párrafo por dimensión con hechos, en el orden de W.

**Límite declarado:** no comprueba que el texto respete la lectura (que no diga «fuerte» si es
«débil»); lo juzga `crewai eval` (C1). Reintentos y fallo ruidoso como en el triaje.

**Sin reforzar la lectura** (prompt 2026-12-10): el agente dice qué significa cada lectura sin
grados ni adjetivos que no tenga («perfectamente centrado», «muy marcado») y los efectos solo
en condicional. Antes el prompt pedía «explica qué efecto tiene cada lectura», y eso invitaba
a intensificar: C1 fallaba en 2 de 6 fotos con veredicto; después, en 0 de 9.

## Observaciones visuales no medidas (5b)

`observaciones.py` (2026-12-05). El agente visual recibe **solo la foto limpia**: ni cifras,
ni el contexto de la CNN, ni los sujetos del triaje. El prompt le da las 9 reglas que ya
miden las herramientas (generadas del registro de fichas, para no comentarlas) y una **lista
cerrada de aspectos** (`ASPECTOS` en `agente_visual.py`, definiciones en el YAML): horizonte,
líneas guía, encuadre natural, simetría, ritmo, planos, dirección, distracciones, luz
(dirección y calidad, no la exposición) y punto de vista. Devuelve `Observaciones`: de 0 a 3
`Observacion` (aspecto y texto). Se admite cero: mejor callar que inventar.

- **Lista cerrada** porque con temas libres comentaría una regla medida con otro nombre
  («el sujeto está a la izquierda» como equilibrio) y contradiría lo medido; además, en la
  fase 3 se pueden contar los aspectos. El coste: se pierde alguna observación imprevista.
- **En el Flow cuelga de `detectar`** y se ejecuta a la vez que el triaje (solo necesita la
  foto limpia); el diagrama anterior lo ponía después de consolidar.
- **Verificador** (`errores_observaciones`): como mucho 3, sin repetir aspecto, sin textos
  vacíos, **ninguna cifra** (no tiene medidas: sería inventada) y **ningún corchete** (no
  puede parecer una cita). Reintentos y fallo ruidoso como en el triaje.
- **Lo que no se comenta** (prompt 2026-12-10): las reglas medidas traducidas a lo que no se
  puede decir en ningún aspecto, tampoco al explicar un efecto: posición del sujeto y espacio
  que ocupa (el espacio hacia donde mira es de «dirección»), equilibrio o estabilidad, líneas
  que convergen aunque lleven al sujeto, destacar o fundirse con el fondo, claridad, sombras
  marcadas, contraste y recortes, y colores dominantes.
- **Límite declarado:** no comprueba que el texto no hable de una regla medida. Con
  `crewai eval` (C3), falla en 5 de 9 fotos aun con ese prompt: flash-lite incumple a veces
  una regla explícita, y sobre todo el juez lee como medidos aspectos que no lo son («planos»
  como separación sujeto-fondo, el espacio hacia donde mira como espacio negativo, la luz dura
  como contraste). No se rediseñan los aspectos para encajar con el juez (2026-12-10): en la
  fase 3 el solape lo juzga el usuario.
- El informe (tarea 5) las presenta aparte, marcadas como no medidas (R2).

**Piezas comunes de los agentes** (`agentes.py`, 2026-12-05): modelo, `MAX_REINTENTOS`,
`Intento`, `TextosAgente`, lectura del YAML y comprobación de sus huecos, y
`pedir_con_reintentos` (el bucle de llamadas con los errores) y `PATRON_CIFRA`. Las usan el
triaje, la crítica y las observaciones. **El agente visual** (`agente_visual.py`): carga
`prompts/agente_visual.yaml` (sus dos tareas) con sus guardas, `ASPECTOS` y
`crear_agente_visual`.

## Evaluación con `crewai eval` (tarea 6, 2026-12-10)

El resultado del Flow es el informe (`ensamblar` lo devuelve): es lo que juzga el evaluador de
CrewAI AMP. Los criterios están en `eval.jsonc` (versionado), fijados antes de ejecutar:
- **C1–C3** (`criteria`, sobre el informe): la crítica respeta la lectura de cada medida
  (comparándola con la tabla «Medidas citadas»); la crítica no describe nada que no esté en las
  medidas; las observaciones no comentan ninguna de las 9 reglas medidas.
- **C4** (`agent_criteria` del agente visual): el motivo del triaje es coherente con su decisión.
- **Comprobaciones** (`assertions`, con código): las secciones «Crítica medida» y
  «Observaciones visuales no medidas» y al menos una cita.

Es una **comprobación, no la evaluación principal**: el juez no ve las imágenes (todo lo que
dice el agente visual le parece «sin respaldo», por eso la nota de los agentes es 3/5) y
algunos juicios son discutibles. Resultados y decisiones en `progreso.md` (2026-12-10).

## Informe y registro de cada ejecución (6)

`informe.py` (2026-12-08). El paso `ensamblar` del Flow espera a la crítica y a las
observaciones (`and_(critica, observaciones)`), deja una carpeta por ejecución en
`outputs/ejecuciones/<AAAAMMDD-HHMMSS>_<foto>/` e imprime el informe. Nunca sobrescribe otra
ejecución (si la carpeta existe, falla).

- **`informe.md`**, en este orden: tipo de foto (la CNN; con «otro», la clase más probable y
  el umbral), escena (organización y sujetos con su identificador `s1`…, para entender las
  citas; el papel solo en «varios») y perspectiva; crítica medida, un apartado por dimensión
  en el orden de W y el texto del agente tal cual; «Aplicable, pero no se pudo medir» (regla,
  sujeto y motivo de cada `NoMedida`); observaciones visuales no medidas, avisando de que no
  tienen medida detrás (R2); **medidas citadas** (cada cita con su lectura, su detalle y el
  enlace a la imagen de verificación de la herramienta que la produjo: así cualquier cifra se
  rastrea hasta su herramienta); imágenes de verificación; y la ejecución (fecha, duración,
  llamadas y reintentos, tokens, coste estimado con la fecha de la tarifa, modelo y versión
  de cada prompt). Las **discrepancias no van** al informe (dato experimental).
- **`registro.json`** (`Registro`): fecha, ruta y MD5 de la foto, modelo, tarifa, versión de
  las escalas, duración total, uso del LLM por tarea (triaje, observaciones, crítica) y total
  (`UsoLLM`: llamadas, tokens de entrada, de caché y de salida, segundos y coste), y el
  **estado completo del Flow** (con la evidencia de cada herramienta, las discrepancias y
  todos los intentos de cada agente con su respuesta). Las respuestas guardadas son la única
  forma de reproducir un informe.
- **`verificacion/`**: copia de las imágenes de verificación (`<herramienta>.png`), porque la
  siguiente ejecución de la misma foto sobrescribe las de `outputs/verificacion/` (la de
  sujetos depende del triaje). El nombre de la herramienta sale de la carpeta en la que guarda
  su imagen. Unos 5 MB por ejecución.
- **`foto.png`** (2026-12-08): la imagen de trabajo sin marcas (`deteccion.limpia_path`, 1024
  px). La usa la interfaz web, que resalta encima las cajas de cada sujeto (en fracciones).
- **Tiempos:** `cronometrar(segundos, paso)` (un gestor de contexto) apunta en
  `estado.segundos` la duración de cada paso, y de cada herramienta de `medir_globales` (CNN,
  luz y tono, líneas, saliencia). La primera ejecución de cada modelo incluye cargar sus pesos.
- **Coste:** tarifa en `parametros/tarifa_llm.json` (modelo, precios por millón de tokens de
  entrada, de caché y de salida, fecha y fuente), con su guarda: falla si el modelo no es
  `MODELO_LLM`. Con Gemini, CrewAI 1.15.45 cuenta los tokens de caché dentro de
  `prompt_tokens` y los de razonamiento dentro de `completion_tokens` (comprobado en su
  código), y Google cobra la salida con los de razonamiento: coste = (entrada − caché) ×
  precio de entrada + caché × precio de caché + salida × precio de salida. Si a un intento le
  faltan los tokens, falla (contarlos como cero daría un coste menor sin avisar).
- **Límite declarado:** si un agente falla tras los reintentos, el Flow se detiene (fallo
  ruidoso) y esa ejecución no deja registro. Contar esos fallos en la fase 3 es tarea del
  script de evaluación.

## Interfaz web: visor de los informes (2026-12-08)

`web/` (HTML, CSS y JavaScript sin dependencias ni compilación) muestra las ejecuciones ya
hechas: **no analiza fotos ni llama a Gemini**. El usuario descartó la API de FastAPI con
subida de fotos: el sistema se lanza desde la terminal (R7).

- **Datos:** solo lee ficheros. `indice.py` escribe `outputs/ejecuciones/indice.json` (una
  fila por ejecución con su resumen y el autor de Unsplash, buscado por MD5 en
  `data/manifiesto.csv`; el catálogo de fichas con sus escalas vigentes; y los nombres de
  dimensiones, contextos, aspectos y herramientas de `informe.py`, para no copiarlos en la
  web). `ensamblar` lo rehace después de cada ejecución; a mano, con
  `uv run python -m tfg_multiagente_composicion_fotografica.indice`. De cada ejecución, la web
  lee `registro.json` (el estado del Flow), `foto.png` y `verificacion/`. Una carpeta sin
  `registro.json` no entra en el índice.
- **Servirla:** un servidor estático desde la raíz del proyecto (Live Server en VS Code o
  `python3 -m http.server --bind 127.0.0.1`) y abrir `web/index.html`. Con doble clic
  (`file://`) el navegador no deja leer los JSON. No se escribió un servidor propio: un
  servidor estático no sabe listar carpetas, y eso lo resuelve el índice.
- **Ejecuciones repetidas** (2026-12-11, decisión del usuario): en disco y en el índice se
  conservan todas (el registro es la única forma de reproducir un informe, y las repeticiones
  son datos: rondas de prompts, estabilidad del triaje). La web las agrupa por el **MD5** de
  la foto (no por el nombre; `md5` en cada fila del índice): la lista muestra la más
  reciente de cada foto con un chip «N ejecuciones», y el informe lleva enlaces a todas las de
  esa foto, con la abierta marcada. El resumen de inicio cuenta fotos y ejecuciones; el coste
  suma todas (lo gastado).
- **Qué muestra:** lo mismo que `informe.md`. Inicio: lista de fotos, de la más
  reciente a la más antigua (foto, contexto, organización, hechos, no medidos, perspectiva,
  segundos y tokens; sin fecha ni hora, decisión del usuario). Informe: visor con la foto y
  las imágenes de verificación (sin capas de tercios ni de cajas que encender: ya las dibujan
  las imágenes de sujetos y de detección, decisión del usuario); al pasar por una cita, una
  medida o un sujeto se resaltan sobre la foto las cajas de su sujeto; pestaña crítica (pesos
  W, párrafos con las citas, «no se pudo medir» y observaciones no medidas, avisando de que no
  tienen medida detrás); pestaña medidas (cada hecho con su escala, su lectura y un botón a la
  imagen de su herramienta: la trazabilidad de la tabla «medidas citadas»); pestaña agentes
  (CNN, triaje, observaciones, crítica y la ejecución: fecha, tiempo de cada paso, tokens y
  coste). **Las discrepancias no se muestran**, como en `informe.md`.
- **Estructura:** `js/datos.js` (lo único que sabe de dónde salen los datos), `js/ui.js`
  (formato y componentes), `js/views/inicio.js`, `js/views/informe.js` y `js/app.js`
  (enrutado por hash).
- **Comprobación:** tests de `indice.py` con pytest; la web, con `node --check` y una prueba
  de humo con Node fuera del repositorio (las vistas reales sobre un DOM simulado, con las
  ejecuciones reales y otras sintéticas: sin sujeto, «otro», «varios»), y a ojo en el
  navegador. La web no tiene tests propios en el repositorio.

## Varios sujetos (nivel imprescindible)

El VLM clasifica la **organización** de la escena y el código mide según ella:

| Organización | Colocación (tercios y centro) | Espacio negativo | Separación sujeto-fondo |
|---|---|---|---|
| ninguno | No aplica | No aplica | No aplica |
| único | Ancla del sujeto | 1 − máscara | Máscara frente al resto |
| grupo | Ancla de la unión | 1 − unión | Unión frente al resto |
| varios (2–3) | Un ancla por sujeto | 1 − unión | Cada sujeto frente al fondo común |
| patrón | No aplica | No aplica | No aplica (ritmo → observaciones 5b) |

Las métricas por sujeto llevan identificador propio (`d_tercios_s1` … `_s3`); en «grupo» la
unión cuenta como un único sujeto (`_s1`).

Un **sujeto es la unión de una o más cajas de YOLO**: una en «único» y «varios», dos o más en
«grupo». Así las tres organizaciones con sujeto pasan por el mismo código: SAM recibe todas las
cajas en una llamada y cada sujeto es la unión de las máscaras de sus cajas. Un grupo se mide con
los miembros que YOLO detecta.

**Sujeto sin caja (límite declarado, 2026-11-28).** Solo se miden los sujetos que YOLO detecta.
Si el sujeto no tiene caja propia (un árbol aislado, una joya), su lista de cajas va vacía: sus
reglas aplican, pero no son medibles, y van a «Aplicable, pero no se pudo medir» con el motivo
que escribe el código. Nunca se mide otro objeto en su lugar, ni se responde «ninguno», que
significa que la escena no tiene protagonista. En la calibración de la v1 pasaba en 7 de las 66
fotos con sujeto (ver `contextoProducto.md`).

Esquema de salida del triaje (`triaje.py`, 2026-12-04):

```python
class SujetoElegido(BaseModel):
    cajas: list[int]                 # cajas YOLO cuya unión es el sujeto; [] si no tiene caja
    descripcion: str                 # también la recibe el agente técnico, para nombrar al sujeto
    papel: Literal["principal", "secundario"]

class Sujetos(BaseModel):
    motivo: str                      # antes de la decisión (ver abajo)
    organizacion: Literal["ninguno", "unico", "grupo", "varios", "patron"]
    sujetos: list[SujetoElegido]     # vacío en "ninguno" y "patron"; máximo 3

class Triaje(BaseModel):
    sujetos: Sujetos
    motivo_perspectiva: str
    hay_perspectiva: bool            # decide si aplica fuerza_convergencia (ver metricas.md)
```

**El motivo va antes de la decisión** (2026-12-04): Gemini rellena los campos en el orden del
esquema, así que primero describe lo que ve y después decide a partir de esa descripción
(razonar antes de responder). Con la decisión primero, el motivo sería una justificación
escrita después. Un test protege el orden.

La coherencia la comprueba el código, no el LLM:

| Organización | Sujetos | Cajas por sujeto |
|---|---|---|
| ninguno, patrón | 0 | — |
| único | 1 (principal) | 0 o 1 |
| grupo | 1 (principal) | 0, o 2 o más |
| varios | 2–3 (al menos un principal) | 0 o 1 |

Además, ninguna caja se repite y cada número existe en la foto. En «grupo» no vale una sola
caja: sería medir a un miembro como si fuera el grupo.

**Las reglas van en una función (`errores_triaje`), no en un validador de Pydantic**
(2026-12-04): si la respuesta no pasa la validación del esquema, CrewAI 1.15 hace por su
cuenta otra llamada al LLM para «convertirla» y, si falla, devuelve `pydantic=None` sin decir
por qué. La función devuelve los errores en lenguaje llano; el triaje repite la llamada con
ellos (hasta 2 reintentos) y después lanza un error (fallo ruidoso). Cada intento, también
los rechazados, queda guardado con su respuesta, tokens y latencia.

## Patrones de diseño

- **Cajas numeradas (Set-of-Mark prompting, Yang et al., 2023):** el VLM elige sujetos por número
  sobre la foto con las cajas dibujadas. Solo se dibujan las cajas y sus números, de izquierda a
  derecha, **sin la clase de YOLO** (2026-12-03): YOLO es un proponedor de regiones, la clase no
  se usa para medir y una clase equivocada confundiría al VLM. Queda en la evidencia.
- **El VLM solo toma decisiones discretas:** elige la organización y números de caja; nunca
  escribe coordenadas. Gemini ignora la temperatura, así que unas coordenadas suyas cambiarían
  entre ejecuciones y, con ellas, las máscaras y las cifras. Con la elección discreta, la misma
  elección da exactamente las mismas cifras (R4).
- **Salidas estructuradas** en cada llamada al LLM; el Flow ramifica sobre campos, no sobre texto.
- **Prompts fuera del código** (2026-12-04): un YAML por agente en `prompts/`, con su
  `version`, que se guarda con cada respuesta para saber con qué prompt se produjo. Cambiar
  un prompt no toca el código. Ver `contextoTecnico.md`.
- **Regla de la ficha:** ninguna métrica se publica ni se cita sin ficha (qué mide, cuándo aplica,
  cuándo es válida y cómo se lee). Hay un único registro de fichas en el código, del que salen
  los prompts, los hechos y el verificador. Contrato y catálogo en `metricas.md`.
- **El LLM no toca las cifras:** la etiqueta, el detalle, la cita y el motivo los calcula el
  código; el agente técnico solo redacta.
- **Informe recomputable:** cada herramienta publica, además de sus métricas, la evidencia con la
  que un tercero puede rehacer la cuenta, y una imagen de verificación.
- **Fallo ruidoso:** ante un parámetro ausente o desincronizado se lanza una excepción; nunca se
  cae en silencio a un valor por defecto (patrón heredado de la v1).

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Crew secuencial de 3 agentes con `@before_kickoff` | Las medidas del sujeto dependen del triaje: hace falta código entre agentes, y eso es un Flow |
| Agente que ejecuta las herramientas | Un LLM no las ejecuta en paralelo, puede saltarse alguna y rompe la reproducibilidad |
| Dos agentes con delegación ("pregunta al compañero") | Rompe el triaje ciego (R3) y la reproducibilidad |
| Un solo VLM para todo | Se pierde la garantía de que lo medido y lo visto no se mezclan |
| Umbral geométrico de apertura para la perspectiva | AUC 0,64; la aplicabilidad semántica pasa al VLM (ver `herramientas.md`) |
| Caja aproximada dibujada por el VLM para sujetos que YOLO no detecta | Coordenadas no reproducibles (R4) y SAM con cajas imprecisas, sin validar. Queda como límite declarado (2026-11-28) |
