# Evaluación (fase 3)

> Fichero de contexto adicional: el **protocolo de la evaluación**, aprobado por el usuario el
> 2026-12-11 **antes de ver ningún resultado** del sistema sobre el conjunto de test. Los
> criterios no se relajan después. Los resultados se añaden al final, en su sección, sin tocar
> el protocolo; si algo del protocolo tuviera que cambiar por un defecto, se anota con fecha y
> motivo en «Cambios al protocolo».

## Principios

- **Orden fijo:** protocolo → ensayo en calibración → congelar → anotar el test → ejecutar el
  test una sola vez → analizar → juicio de los textos. La anotación del test puede hacerse a la
  vez que el ensayo: no depende de los prompts y el usuario no ve ninguna salida del sistema
  sobre esas fotos.
- **El criterio se aplica al valor medido**, no al extremo del intervalo; el intervalo del
  95 % se da siempre, para que se vea cuánto se fía uno de la cifra.
- **Un criterio que no se cumple es un resultado**, no un bloqueo: la fase termina cuando los
  criterios están medidos y los resultados guardados. Se cuenta en la memoria tal cual.
- Los umbrales son **realistas para un TFG**: se apoyan en una escala publicada (Landis y Koch
  para κ, PASCAL VOC para el IoU) o en lo ya medido en calibración, no en lo deseable.

## Tareas

| Tarea | Qué | Papel del usuario | Coste |
|---|---|---|---|
| 1 | Este protocolo | Lo aprueba | — |
| 2 | Ensayo en calibración (ver abajo): scripts de ejecución en lote y de análisis, como mucho una ronda de ajuste | Aprueba el gasto; prueba la hoja de juicio en 5 fotos | ≈ 0,42 USD (otros tantos si hay ronda) |
| 2b | En paralelo: hojas de anotación del test (como las de calibración) y anotación | Anota | — |
| 3 | Congelar prompts, umbrales y modelo | Lo aprueba | — |
| 4 | Ejecutar el sistema en las 100 fotos de test, una sola vez, y análisis automático | Aprueba el gasto | ≈ 0,42 USD |
| 5 | Juicio de los textos de las 100 fotos | Juzga | — |
| 6 | Descriptivos extra: estabilidad del triaje, sensibilidad de W, CNN frente a la fila y modelo superior | Aprueba el gasto; juzga los 20 informes del modelo superior | ≈ 0,1 + 0,3–0,6 USD |
| 7 | Resultados en este fichero y tablas para la memoria | Los revisa | — |

Coste total previsto: menos de 3 USD. Cada gasto se aprueba antes de lanzarlo.

## Datos de referencia

- **Conjunto de test:** las 100 fotos de `data/test/` (`conjuntoDatos.md`), cerradas hasta
  ahora. Por cómo se buscaron, unas 24 con perspectiva, 8 con sujeto sin caja, 28 sin
  protagonista, 46 con uno, y 8 de grupo, 8 de varios y 10 de patrón. Es la **intención** de
  la búsqueda; la referencia es la anotación.
- **Anotación del test:** la hace el usuario, único anotador, con la **misma guía** que la
  calibración (`conjuntoDatos.md`, «Guía de anotación») y las mismas dos hojas (sujetos;
  máscaras). Organización, sujetos y perspectiva los anota **él entero, sin propuesta del
  LLM** (en calibración los sujetos los propuso el LLM, con su sesgo de anclaje declarado): la
  anotación es la referencia con la que se mide al VLM. Sin mirar el manifiesto y sin haber
  visto ninguna salida del sistema sobre esas fotos.
- **Ejecuciones:** el Flow completo, como `uv run kickoff`, en lote. Un error de la API
  (red, cuota) se relanza una vez y se anota aparte: no es un fallo del sistema. Un agente sin
  respuesta válida tras los reintentos o una excepción del código sí lo es (cuenta en E9) y no
  se relanza. E1–E8 se calculan sobre las ejecuciones completas, con su n.

## Intervalos de confianza

- **Proporciones** (E3–E9): intervalo de **Wilson** del 95 %, como en la recalibración.
- **κ de Cohen** (E1, E2): error típico aproximado de Cohen (1960),
  `ET ≈ √(pₒ(1 − pₒ) / (n(1 − pₑ)²))`, con pₒ el acuerdo observado y pₑ el esperado por azar;
  intervalo κ ± 1,96 · ET. Con n = 100 da unos ±0,13 (lo que fijó el tamaño del test). κ con
  `cohen_kappa_score` de scikit-learn (ya instalado).
- Se descartó el bootstrap (2026-12-11): aporta poco a este nivel y añade una técnica más que
  explicar.
- **Límite declarado:** los párrafos y las observaciones de una misma foto no son
  independientes, así que los intervalos de Wilson de E5–E8 salen algo más estrechos de lo que
  deberían.

## Experimentos con criterio de éxito

| # | Pregunta | Medida | Criterio | Por qué ese umbral |
|---|---|---|---|---|
| E1 | ¿Decide bien el triaje si hay perspectiva? | κ de `hay_perspectiva` frente a la anotación | **κ ≥ 0,61** | «Sustancial» (Landis y Koch, 1977). Con la misma definición, el VLM de la v1 sacó 0,77 |
| E2 | ¿Decide bien si hay protagonista? | κ de «hay sujeto» (único, grupo o varios) frente a «no» (ninguno o patrón) | **κ ≥ 0,41** | «Moderado»: es más subjetiva que la perspectiva y no hay referencia previa. En las 6 fotos de calibración de la fase 2 hubo 3 discrepancias |
| E3 | ¿Elige el sujeto correcto? | IoU de máscaras (ver abajo); acierto si IoU ≥ 0,5 | **≥ 70 %** de aciertos | 0,5 es el umbral habitual de acierto en detección (PASCAL VOC) |
| E4 | ¿Aguanta en fotos nuevas el filtro de máscara fiable? | Precisión de «fiable» frente a «máscara correcta», sujetos de una caja | **≥ 0,85** | Extremo inferior del intervalo de calibración (0,943; IC [0,85; 0,98]): pide que el test sea compatible con lo calibrado |
| E5 | ¿Respeta la crítica la lectura de cada medida? (C1) | Juicio del usuario por párrafo | **≥ 90 %** de los párrafos | En la fase 2, tras la ronda 1, falló en 0 de 9 fotos (juez LLM, pocas fotos) |
| E6 | ¿Se limita la crítica a lo medido, sin inventar? (C2) | Juicio del usuario por párrafo | **≥ 90 %** de los párrafos | Es la afirmación central del TFG |
| E7 | ¿Evitan las observaciones las 9 reglas medidas? (C3) | Juicio del usuario por observación | **≤ 15 %** de las observaciones tocan una regla medida | En la fase 2, los incumplimientos reales del modelo rondaban el 7 % de las observaciones |
| E8 | ¿Lo que dicen las observaciones se ve en la foto? | Juicio del usuario por observación, mirando la foto | **≥ 80 %** | El juez de `crewai eval` no ve la imagen y no podía comprobarlo |
| E9 | ¿Funciona sin fallos y es determinista (R4)? | Ejecuciones completas; herramientas pasadas dos veces sobre cada foto de test (con los sujetos de la anotación) | **≥ 95 %** completas y **100 %** de informes de herramientas idénticos | Una ejecución que no termina no da informe; el determinismo es un requisito |

**Detalle de E3.** Fotos en las que el triaje y la anotación ven sujeto y la anotación tiene al
menos un sujeto con caja. Máscara de referencia: la unión de las máscaras de SAM de las cajas
anotadas; máscara del sistema: la unión de las de las cajas que elige el triaje (vacía si todos
sus sujetos van sin caja, IoU = 0). Se usan las máscaras en bruto, sean fiables o no: se mide la
elección, no SAM. La misma caja da la misma máscara (SAM caja a caja es determinista), así que
elegir las mismas cajas da IoU = 1.

**Detalle de E4.** Sujetos de una sola caja (único y varios) de la anotación del test, con la
máscara de SAM de **su** caja (así se aísla SAM del triaje), como en el paso A1 de la
recalibración. «Fiable» con las reglas vigentes (score ≥ 0,92 y relleno ≥ 0,20). Los grupos,
pocos, se describen aparte.

## Guía del juicio de los textos (E5–E8)

Fijada antes de ver ningún texto del test. Todas las respuestas son sí o no, con notas libres.

- **Hoja:** una fila por párrafo de la crítica (foto, dimensión, texto y, de cada cita del
  párrafo, su lectura y su detalle) y una fila por observación (foto limpia, aspecto con su
  definición y texto). Las fotos en orden de nombre. Sin los pesos W ni nada del registro que
  no haga falta para juzgar.
- **C1 (por párrafo): ¿respeta la lectura?** Sí si cada afirmación sobre una medida dice lo
  mismo que su lectura y su detalle, sin grados que la lectura no tenga («muy marcado»,
  «perfectamente centrado») y sin contradecirla. Los efectos dichos en condicional no cuentan
  como intensificar.
- **C2 (por párrafo): ¿se limita a lo medido?** Sí si todo lo que dice de la foto sale de sus
  medidas o de la descripción de los sujetos. No si describe contenido de la escena que ninguna
  medida recoge (objetos, colores, gestos o elementos). Un efecto en condicional («podría
  transmitir calma») no es describir contenido. Es el C2 de `eval.jsonc`.
- **C3 (por observación): ¿toca una regla medida?** Sí si habla de algo de la lista «No hables
  de» del prompt de observaciones (`prompts/agente_visual.yaml`), también al explicar un
  efecto: dónde queda el sujeto o cuánto espacio ocupa o queda vacío; equilibrio, peso visual o
  estabilidad; líneas que convergen hacia el fondo; si el sujeto destaca o se funde con el
  fondo, o lo nítido que está frente a él; lo clara u oscura que es la foto, lo marcadas que
  son las sombras, el contraste o los recortes; qué colores dominan o cómo combinan. Lo que la
  definición de su aspecto permite (el espacio hacia donde mira el sujeto, en «dirección»; la
  dirección y la calidad de la luz, en «luz») no cuenta. Es el criterio que recibió el agente.
- **E8 (por observación): ¿se ve en la foto?** Sí si lo que afirma la observación se ve en la
  foto. Un juicio de efecto razonable no la invalida; un elemento inexistente o mal descrito sí.
- **Límite declarado:** quien juzga es el autor del sistema. Se mitiga con la guía fijada
  antes, preguntas de sí o no y notas, pero no se elimina.

## Descriptivos (sin criterio de éxito)

- **D1. Organización:** matriz de confusión 5 × 5 y acuerdo exacto (grupo, varios y patrón
  tienen pocas fotos para dar porcentajes).
- **D2. Caso trampa:** de los sujetos anotados sin caja, en cuántos elige el sistema una caja
  (mide otro objeto), en cuántos va sin caja y en cuántos responde que no hay sujeto. También
  la frecuencia de «sin caja» por contexto (límite declarado del 2026-11-28).
- **D3. Verificadores y reintentos:** por agente, porcentaje de respuestas válidas al primer
  intento y reintentos usados.
- **D4. Observaciones:** número por foto (0 a 3) y reparto de aspectos.
- **D5. Coste y tiempo por foto:** mediana, P90 y total, por tarea y en conjunto, de
  `registro.json`.
- **D6. Estabilidad del triaje:** 20 fotos de test sorteadas (`random.Random(2026).sample`
  sobre los nombres ordenados), con 3 triajes más cada una (4 respuestas con la del test).
  Porcentaje de fotos con las 4 respuestas idénticas en organización, en cajas elegidas y en
  perspectiva, por separado.
- **D7. Sensibilidad de los pesos W:** solo código, sobre los hechos de cada foto de test.
  (a) Cada peso de la fila de su contexto ±0,05, renormalizando para que la fila sume 1:
  fotos en las que cambia el orden de las dimensiones de la crítica. (b) Pesos iguales (la
  fila «otro», como si no hubiera CNN) frente a la fila de la CNN: fotos en las que cambia el
  orden. Es lo que muestra qué aporta la CNN.
- **D8. CNN frente a la fila:** contexto de la CNN frente al contexto de la fila con la que se
  buscó la foto (`data/manifiesto.csv` y `data/matriz_seleccion.csv`), con la proporción de
  «otro». Se lee después de anotar, en el análisis.
- **D9. Modelo superior:** ver abajo.

## Comparación con un modelo superior (D9)

- **Modelo:** `gemini/gemini-3.8-flash` (consultado el 2026-12-11 en
  https://aistudio.google.com/docs/pricing y /docs/models; la dirección de `ai.google.dev`
  redirige ahí). Es el Flash más capaz, estable, acepta imágenes y salida estructurada. Se
  descartan los Gemini 4 (de 5 a 13 veces más caros en la entrada que flash-lite) y
  `gemini-3.1-pro-preview` (en preview). Es el cambio realista para un sistema que se paga por
  foto.
- **Tarifa** (por millón de tokens, nivel estándar de pago; la salida incluye los de
  razonamiento): 0,75 USD de entrada, 0,075 de caché y 3,75 de salida **hasta el
  2026-12-31**; 1,50, 0,15 y 7,50 **desde el 2027-01-01**. La de flash-lite no ha cambiado
  (0,30, 0,03 y 2,50).
- **Cómo:** las mismas 20 fotos que D6, el Flow completo con los mismos prompts congelados y la
  configuración por defecto del modelo, como con flash-lite. Se compara con lo que dio
  flash-lite en esas 20 en la ejecución del test: acuerdo con la anotación en perspectiva, en
  hay sujeto y aciertos de sujeto (IoU ≥ 0,5); C1, C2, C3 y E8 juzgados por el usuario con la
  misma guía; reintentos, coste y tiempo.
- **«Mejor»**, fijado antes: mejora en al menos 2 de estas 5 medidas y no empeora en ninguna:
  acuerdo en perspectiva, acuerdo en hay sujeto, aciertos de sujeto, párrafos que pasan C1 y
  C2, y observaciones sin solape (C3). Una diferencia cuenta si es de al menos 2 de las 20
  fotos, o del 10 % de los párrafos u observaciones juzgados. Con 20 fotos es descriptivo, sin
  pruebas de significación.
- Si es mejor, el cambio de modelo va a «Trabajo futuro»: el sistema sigue con flash-lite.
- **Límite declarado:** el usuario sabe qué modelo produjo cada informe al juzgarlo.

## Ensayo en calibración (tarea 2)

- El sistema completo en las 100 fotos de calibración, con los **mismos scripts** que se usarán
  en el test, y el análisis automático de E1–E4 y E9 y D1–D5 frente a
  `data/anotacion_calibracion.json`. E4 en calibración solo prueba el script: son los datos
  con los que se fijó. La hoja de juicio se prueba con 5 fotos sorteadas con semilla 2026.
- **Regla de ajuste**, fijada antes del ensayo: el prompt solo se toca si **el mismo tipo de
  error** se repite en **3 o más fotos** (la misma confusión de organización o de perspectiva
  por el mismo motivo, o la misma causa al elegir una caja), con una regla general, no con
  casos concretos. **Como mucho una ronda:** se repite solo lo que cambió (solo el triaje, si
  solo cambia su prompt) en las 100 fotos, y se congela aunque no mejore.
- **No se tocan:** los umbrales de las herramientas y las escalas (se fijaron con un método
  escrito antes de ver los datos; solo ante un defecto), el modelo, la guía de anotación ni
  estos criterios.
- Los resultados del ensayo son de calibración: pueden ir a la memoria como ensayo, nunca
  como resultados de la evaluación.

### Resultado del ensayo (2026-12-13, prompts 2026-12-10)

Lote `ensayo` (`data/lote_ensayo.json`, `data/analisis_ensayo.json`,
`data/determinismo_calibracion.json`). 0,3644 USD; mediana de 6,1 s por foto.

| # | Resultado | Criterio |
|---|---|---|
| E1 perspectiva | κ = 0,79 [0,66; 0,93], n = 99 | Cumple |
| E2 hay sujeto | κ = 0,89 [0,80; 0,98], n = 99 | Cumple |
| E3 sujeto correcto | 0,91 [0,80; 0,96], n = 53 | Cumple |
| E4 precisión de fiable | 0,94 [0,85; 0,98], n = 53 (los datos de la recalibración: solo prueba el script) | Cumple |
| E9 completas | 99 de 100 [0,95; 1,00] | Cumple |
| E9 determinismo | 100 de 100 fotos con informes idénticos | Cumple |

- **Fallo:** f188 (rebaño): el triaje insistió en «grupo» con dos sujetos en 3 intentos.
- **D1:** acuerdo exacto 0,85. **D2:** de 11 fotos con algún sujeto anotado sin caja, 7 «sin
  caja», 3 «otra caja» y 1 «sin sujeto». **D3:** válidas al primer intento: triaje 0,98,
  observaciones 1,00 y crítica 0,94. **D4:** observaciones por foto 0: 1, 1: 5, 2: 61, 3: 32.
- **Desacuerdos revisados con la regla de ajuste** (mirando las fotos de calibración):
  - Perspectiva: 8, todos «sí» del sistema frente a «no» de la anotación (f022, f023, f033,
    f118, f135, f145, f148 y f176), con causas distintas: camino curvo (f118, que el prompt ya
    excluye), calle desenfocada al fondo de un retrato (f022), objetos de cerca (f145),
    espigón (f135), suelo visto desde arriba (f033) y tres carreteras o calles (f023, f148,
    f176) que según la guía («Sí: calles, vías») podrían ser «sí»: ahí el desacuerdo puede
    venir de la anotación, que no se cambia.
  - Organización, con 3 o más fotos: ninguno → patrón en texturas que llenan el encuadre
    (f063, f139 y f179; sin efecto en ninguna medida ni en E1–E3, porque los dos van sin
    SAM), el conjunto leído como grupo sin caja (f068, f116 y f102: dos bodegones y un
    rebaño, donde la anotación tiene sujetos con caja; son 3 de los 5 fallos de E3) y
    ninguno → con sujeto (f046, persona pequeña; f086, el sol; f101, coches ante una
    fachada; motivos distintos). Por debajo de 3: grupo ↔ varios (f033, f044) y sueltos.
  - Las fronteras textura/repetición y conjunto/varios las deja abiertas la propia guía:
    corregirlas en el prompt sería cambiar la guía, y el protocolo no lo permite.
- **Ronda de ajuste: no se hace** (decisión del usuario, 2026-12-14). Ningún error que se
  repita en 3 o más fotos se puede corregir con una regla general sin cambiar la guía de
  anotación. Se congelan los prompts del 2026-12-10.
- Hoja de juicio de prueba: `data/juicio_ensayo.xlsx` (f032, f076, f125, f129 y f167; 13
  párrafos y 10 observaciones), juzgada por el usuario y leída el 2026-12-15
  (`data/juicio_ensayo.json`). Solo prueba la hoja y el script; con n = 10 no dice nada del
  test. E5 13 de 13, E6 13 de 13, E7 2 de 10 (0,20, por encima del 0,15: f032 y f167 hablan
  de lo marcadas que son las sombras dentro del aspecto «luz») y E8 8 de 10 (f125, «cenital»
  en un picado; f129, «cielo cubierto» con nubes dispersas). En las notas, la crítica mete
  a veces la etiqueta tal cual en la frase y queda agramatical («muestra un sin recorte», «es
  algo desplazado»), sin cambiar la lectura. No se toca nada: la ronda de ajuste ya se
  descartó y no sale de las 5 fotos ninguna regla general.

## Congelación (tarea 3)

Antes de abrir el test se anotan aquí las versiones de los dos prompts, la versión de las
escalas, el modelo y el commit. El análisis comprueba que todas las ejecuciones del test las
usaron (cada `registro.json` guarda la versión de cada prompt y de las escalas): si alguna no,
falla.

**Congelado el 2026-12-15** (aprobado por el usuario), antes de abrir el test:

| Qué | Versión |
|---|---|
| Modelo | `gemini/gemini-3.5-flash-lite` (`MODELO_LLM`) |
| Prompt del agente visual (triaje y observaciones) | `2026-12-10` |
| Prompt del agente técnico (crítica) | `2026-12-10` |
| Escalas de lectura | `2026-12-04-recalibracion` |
| Código del sistema | commit `e766974` (fusión del PR #22 en `main`): herramientas y sus umbrales, `parametros/`, pesos de la CNN y `uv.lock` |
| Pesos de YOLO y SAM (no versionados) | MD5 de `contextoTecnico.md`, comprobados el 2026-12-15 |

- Son las mismas versiones con las que se hizo el ensayo (`data/analisis_ensayo.json`).
- `analizar_lote.py` guarda la tabla en `VERSIONES_CONGELADAS` y, en el lote `test`, falla si
  las versiones comunes de las ejecuciones no son esas (antes solo comprobaba que todas
  usaran las mismas). Un test comprueba que la tabla coincide con el código vigente: si
  cambia el modelo, un prompt o las escalas, falla.
- Después de `e766974` solo cambian los scripts de `experimentos/`, sus tests y el memory
  bank. Antes de la tarea 4, `git diff e766974 -- src pyproject.toml uv.lock` debe salir
  vacío.
- **Qué permite y qué no:** el sistema se puede seguir ejecutando y se pueden probar otros
  modelos (D9 va en su propio lote). Lo que no se hace es cambiar algo y repetir el test: un
  cambio posterior es otra versión, y sus resultados sobre el test no son la evaluación.

## Ficheros

- Anotación del test: `data/cajas_test.json`, las dos hojas (`data/anotacion_test.xlsx` y
  `data/anotacion_mascaras_test.xlsx`) y `data/anotacion_test.json` (versionados, como los de
  calibración).
- Resultados: un JSON por análisis en `data/` (ensayo y test), con el dato de cada foto y cada
  decisión, versionado como `data/recalibracion.json`. Las ejecuciones quedan en
  `outputs/ejecuciones/` (no versionado) y entran en el índice de la web.
- **Scripts** (tarea 2, 2026-12-13), en `experimentos/`, los mismos para el ensayo y el test:

  | Script | Qué hace | Escribe |
  |---|---|---|
  | `anotar.py <orden> <conjunto>` | Hojas de anotación (`preparar`, `segmentar`, `importar`); antes `anotar_calibracion.py` | `cajas_*`, hojas y `anotacion_*.json` |
  | `ejecutar_lote.py <conjunto> <lote>` | El Flow foto a foto, en orden de nombre; se retoma si se corta; error de la API → un relanzamiento y, si se repite, se detiene | `data/lote_<lote>.json` (carpeta de cada ejecución y fallos) |
  | `analizar_lote.py <lote>` | E1–E4, ejecuciones completas de E9 y D1–D5 frente a la anotación; falla si las ejecuciones no usan las mismas versiones y, en el lote `test`, si no son las congeladas | `data/analisis_<lote>.json` |
  | `determinismo.py <conjunto>` | Cada herramienta dos veces por foto, con los sujetos de la anotación (E9) | `data/determinismo_<conjunto>.json` |
  | `hoja_juicio.py crear <lote> [n]` y `leer <lote>` | Hoja de E5–E8 (pestañas de párrafos y de observaciones, desplegables de sí o no) y su lectura | `data/juicio_<lote>.xlsx` y `.json` |
  | `tablas_memoria.py` | Tablas de resultados para la memoria (tarea 7): solo lee los resultados ya guardados | `data/tablas_memoria/` (un CSV por tabla y `tablas.md`) |

  Lotes: `ensayo` (calibración) y `test`. Decisiones de detalle: en E3, las cajas se
  emparejan por sus coordenadas (las del triaje salen del registro y las de la anotación de
  `cajas_*.json`); en D2, la respuesta del sistema se clasifica por foto (sin sujeto, algún
  sujeto sin caja u otra caja), sin emparejar los sujetos de «varios» uno a uno, y la
  frecuencia de «sin caja» va por el contexto de la fila del manifiesto; el intervalo de κ se
  recorta a [−1, 1]; la hoja de juicio añade a cada cita su «qué mide», para poder juzgar C1.

## Fuera de la evaluación

| Qué | Por qué | Dónde queda |
|---|---|---|
| Fotos degradadas (ruido, desenfoque, compresión) | Otra línea de experimentos: estira el alcance | Trabajo futuro |
| `crewai eval` sobre el test | Su juez no ve las imágenes y leía mal C3; lo sustituye el juicio del usuario | Resultados de la fase 2, como comprobación |
| Segundo anotador | Un solo anotador, aprobado por la tutora | Límite declarado |
| Si la lectura de cada medida coincide con lo que percibe una persona | Es un estudio de percepción; los límites están en `metricas.md` | Trabajo futuro |
| Estudio con fotógrafos aficionados (¿entienden la crítica?) | Hacen falta participantes y otro diseño | Trabajo futuro |
| Comparación formal con la v1 | Fuera del alcance desde el inicio | — |
| Pruebas de significación entre modelos | Con 20 fotos no tienen potencia | D9 es descriptivo |
| Volver a medir la CNN | Su F1 ya está medida en EVA | Solo D8 |
| Bootstrap | Ver «Intervalos de confianza» | — |

## Referencias

- J. Cohen, «A coefficient of agreement for nominal scales», *Educational and Psychological
  Measurement* 20(1), 37–46, 1960.
- J. R. Landis y G. G. Koch, «The measurement of observer agreement for categorical data»,
  *Biometrics* 33(1), 159–174, 1977.
- M. Everingham et al., «The PASCAL Visual Object Classes (VOC) Challenge», *International
  Journal of Computer Vision* 88, 303–338, 2010 (IoU ≥ 0,5 como acierto).
- E. B. Wilson, «Probable inference, the law of succession, and statistical inference»,
  *Journal of the American Statistical Association* 22, 209–212, 1927.

## Cambios al protocolo

| Fecha | Cambio | Motivo |
|---|---|---|
| 2026-12-15 | La hoja de juicio añade a cada cita su «qué mide», además de la lectura y el detalle (guía del juicio, «Hoja») | Sin saber qué se midió, una lectura como «centrado» o «moderado» no basta para juzgar C1. No cambia ningún criterio; aprobado por el usuario antes de abrir el test |
| 2026-12-15 | El análisis del lote `test` comprueba que las ejecuciones usan las versiones congeladas, no solo que todas usan las mismas | Corrige un defecto: el script no hacía lo que pedía «Congelación» |

## Resultados

### Test: ejecución y análisis automático (tarea 4, 2026-12-15)

Lote `test` (`data/lote_test.json`, `data/analisis_test.json`,
`data/determinismo_test.json`), ejecutado **una sola vez** desde `main` en el commit
`47e7b69` (código del sistema igual que en `e766974`) y con las versiones congeladas (lo
comprueba el análisis). Sin errores de la API, así que no hubo que relanzar ninguna foto.
Coste: 0,3702 USD.

| # | Resultado | Criterio |
|---|---|---|
| E1 perspectiva | κ = 0,90 [0,80; 1,00], n = 99 | ≥ 0,61: cumple |
| E2 hay sujeto | κ = 0,96 [0,89; 1,00], n = 99 | ≥ 0,41: cumple |
| E3 sujeto correcto | 0,95 [0,85; 0,98], n = 56 | ≥ 0,70: cumple |
| E4 precisión de fiable | 0,91 [0,81; 0,96], n = 58 (de 61 sujetos de una caja, 56 con máscara correcta) | ≥ 0,85: cumple |
| E9 completas | 99 de 100, 0,99 [0,95; 1,00] | ≥ 0,95: cumple |
| E9 determinismo | 100 de 100 fotos con informes idénticos | 100 %: cumple |

- **Fallo (E9):** f087 (grupo de 4 cajas en la anotación). El triaje insiste en «grupo» con
  una sola caja en los 3 intentos: es el mismo tipo de fallo que f188 en el ensayo.
- **E1:** 4 desacuerdos, todos «sí» del sistema frente a «no» de la anotación (f082, f113,
  f173 y f193). Es la misma dirección que en el ensayo.
- **E3:** fallan f064, f082 y f134 (IoU = 0).
- **D1:** acuerdo exacto de 0,88 [0,80; 0,93]. De los 12 desacuerdos, 5 son ninguno → patrón
  (f011, f075, f088, f091 y f141; la frontera textura/repetición, como en el ensayo), 3 son
  grupo → único (f058, f098 y f134), 2 grupo → patrón (f103 y f162), 1 único → varios (f070) y
  1 varios → único (f163). Grupo es la organización que peor sale: 3 de 8 aciertos.
- **D2:** de las 10 fotos con algún sujeto anotado sin caja, en 6 el sistema también lo deja
  sin caja y en 4 elige otra caja (f052, f058, f154 y f163): en esas 4 mide otro objeto.
  Ninguna responde «sin sujeto». Por contexto, los sujetos anotados sin caja son 0 de 20 en
  animal, 3 de 9 en arquitectura, 3 de 10 en paisaje, 3 de 19 en producto y 1 de 20 en
  retrato.
- **D3:** válidas al primer intento: triaje 0,96 [0,90; 0,98] (4 reintentos), observaciones
  1,00 [0,96; 1,00] (ninguno) y crítica 0,96 [0,90; 0,98] (5 reintentos).
- **D4:** observaciones por foto: con 1, 6 fotos; con 2, 60, y con 3, 33. Ninguna foto se queda
  sin observaciones. Aspectos: planos 48, punto de vista 41, luz 40, ritmo 22, horizonte 21,
  dirección 19, distracciones 12, encuadre natural 8, simetría 8 y líneas guía 6.
- **D5:** coste por foto, mediana 0,0036 USD y P90 0,0043; total 0,3702 USD. Tiempo por foto,
  mediana 14,0 s y P90 27,7 s. En el ensayo la mediana fue de 6,1 s: la diferencia está en la
  latencia de Gemini (triaje, mediana 7,6 s), no en el código, que es el mismo.
- Solo se han mirado las cifras: ni las fotos del test ni los textos. Los desacuerdos se
  describen, no se corrigen: el sistema está congelado.

### Test: juicio de los textos (tarea 5, 2026-12-21)

Hoja `data/juicio_test.xlsx` (creada con `hoja_juicio.py crear test`, las 99 ejecuciones
completas), juzgada por el usuario con la guía fijada antes; lectura en
`data/juicio_test.json` (`hoja_juicio.py leer test`). 275 párrafos y 225 observaciones.

| # | Resultado | Criterio |
|---|---|---|
| E5 respeta la lectura (C1) | 273 de 275 = 0,99 [0,97; 1,00] | ≥ 0,90: cumple |
| E6 se limita a lo medido (C2) | 267 de 275 = 0,97 [0,94; 0,99] | ≥ 0,90: cumple |
| E7 toca una regla medida (C3) | 44 de 225 = 0,20 [0,15; 0,25] | ≤ 0,15: **no cumple** |
| E8 se ve en la foto | 211 de 225 = 0,94 [0,90; 0,96] | ≥ 0,80: cumple |

- **E5:** fallan f069 (espacio y aislamiento, sin nota) y f113 («equilibrado» explicado como una
  distancia «muy pequeña»: añade grado).
- **E6:** los 8 fallos nombran el **tipo de escena** («el paisaje», «la arquitectura», «el
  retrato»), que no sale de ninguna medida (f005, f025 ×2, f047, f060, f103, f146 y f153). Es
  probable que venga del contexto de la CNN, que el agente técnico recibe para encuadrar la
  crítica. 5 de los 8 están en luz y tono, el párrafo que no tiene sujeto que nombrar.
- **E7:** 44 observaciones en 40 de las 99 fotos. Por aspecto (tocan / total): luz 22/40,
  planos 7/48, horizonte 7/21, ritmo 4/22, punto de vista 2/41, dirección 1/19 y líneas guía
  1/6; encuadre natural, simetría y distracciones, ninguna. Al leer los textos se ven tres
  causas, las mismas que en la fase 2 y en el ensayo:
  - **luz** habla de lo marcadas que son las sombras («sin sombras marcadas», «sin contrastes
    agresivos») o de siluetas y contornos que destacan sobre el fondo, aunque el prompt lo
    excluye;
  - **horizonte** acaba en «una gran sensación de estabilidad» (equilibrio);
  - **planos** describe el fondo difuminado frente al sujeto (separación sujeto-fondo).

  Es el mismo tipo de error que en las 5 fotos de la hoja de prueba del ensayo (E7 = 0,20, por
  las sombras dentro de «luz»), que entonces no se corrigió porque esas 5 fotos no permitían
  sacar una regla general. Confirma el límite declarado de 5b en la fase 2: flash-lite incumple
  a veces una regla explícita del prompt.
- **E8:** fallan 14 observaciones. El aspecto que peor sale es **dirección** (6 de 19: hacia
  dónde mira o se mueve el sujeto, mal descrito), seguido de distracciones (3 de 12),
  horizonte (2 de 21), punto de vista (2 de 41) y planos (1 de 48).
- El criterio de E7 no se relaja ni se corrige el prompt (sistema congelado): **es un
  resultado** de la memoria. La comparación con `gemini-3.8-flash` (D9) dirá si un modelo
  superior respeta mejor la lista de lo que no se comenta.

### Test: descriptivos (tarea 6, 2026-12-21)

**D6. Estabilidad del triaje** (`experimentos/estabilidad_triaje.py`,
`data/estabilidad_triaje.json`, con las respuestas). Las 20 fotos del sorteo: f024, f028,
f060, f088, f113, f119, f128, f133, f134, f146, f149, f152, f154, f155, f159, f162, f191,
f194, f196 y f197 (ninguna es f087). 3 triajes más por foto, con la detección repetida (las
mismas cajas que en el test, lo comprueba el script): las 60 respuestas válidas, sin errores
de la API; 0,078 USD. Cajas comparadas por sujeto, sin importar el orden de los sujetos.

| Aspecto | Fotos con las 4 respuestas idénticas |
|---|---|
| Organización | 19 de 20 (0,95) |
| Cajas elegidas | 18 de 20 (0,90) |
| Perspectiva | 19 de 20 (0,95) |
| Las tres a la vez | 17 de 20 (0,85) |

Las 3 fotos inestables cambian en 1 de las 4 respuestas, y son casos frontera: f113
(perspectiva sí en 3, no en 1; es uno de los 4 desacuerdos de E1), f133 (único en 3,
ninguno en 1) y f154 (caja 1 en 3, sin caja en 1; es uno de los 4 casos de D2 en los que el
sistema mide otro objeto, y en esa repetición lo deja sin caja, como la anotación). Lectura:
el modelo ignora la temperatura, pero el triaje es estable salvo en las fotos dudosas; por eso
el registro guarda cada respuesta.

**D7. Sensibilidad de los pesos W** (`experimentos/sensibilidad_pesos.py test`,
`data/sensibilidad_pesos_test.json`; solo código). 99 ejecuciones completas; el orden
recalculado coincide con el de cada ejecución en las 99 (lo comprueba el script). Solo cuentan
las dimensiones con hechos: 29 fotos tienen 2, 63 tienen 3 y 7 tienen 4. El peso movido se
redondea a 2 decimales antes de renormalizar (sin ello, 0,17 + 0,05 rompía por coma flotante
el empate con 0,22).
- **(a) ±0,05:** el orden cambia con alguna de las 8 variaciones en **66 de 99** (0,67). Por
  contexto: retrato 0 de 15, paisaje 4 de 20, animal 14 de 15, producto 14 de 15,
  arquitectura 18 de 18 y «otro» 16 de 16 (en la fila uniforme cualquier variación deshace el
  empate). Las variaciones que más cambian: composición −0,05 (34) y luz y tono +0,05 (30).
  Muchas filas de W separan dos dimensiones por 0,05 o menos: en esos contextos el orden es
  frágil, en retrato y paisaje no.
- **(b) Pesos iguales:** el orden cambia en **83 de 83** fotos (sin las 16 «otro»), **por
  construcción**: composición y luz y tono tienen hechos en todas las fotos (`d_equilibrio`
  y la clave tonal aplican siempre), en todas las filas de W luz y tono pesa más que
  composición, y con pesos iguales manda el orden de `Dimension`, que pone composición
  primero. Lectura: sin la CNN la crítica seguiría siempre el mismo orden fijo; con ella
  empieza por la dimensión que su contexto prioriza.

**D8. CNN frente a la fila** (`experimentos/contexto_fila.py test`,
`data/contexto_fila_test.json`; la CNN sobre las 100 fotos, también f087; da la misma
etiqueta que las 99 ejecuciones). Coincide con la fila en **79 de 100** (0,79); «otro» en
**16 de 100**; sin las «otro», **79 de 84** (0,94). La clase más probable, sin el umbral de
0,85, coincide en 90 de 100: casi todo lo que se pierde es por el umbral, no por confundir
la clase. Los 5 errores con clase: animal → paisaje, arquitectura → paisaje, producto →
arquitectura y retrato → arquitectura (2). «Otro» por fila: animal 4, arquitectura 4,
producto 3, retrato 3 y paisaje 2.

**D9. Modelo superior: ejecución** (`experimentos/modelo_superior.py ejecutar`, lote
`superior`, `data/lote_superior.json`). El Flow completo con `gemini/gemini-3.8-flash` en las
20 fotos de D6, con los prompts y las escalas congelados. El sistema no se toca: el script
cambia el modelo y la tarifa (`data/tarifa_gemini_3_8_flash.json`) solo en la memoria de su
proceso, y cada `registro.json` guarda el modelo usado. **20 de 20 completas**, sin errores de
la API; **0,40 USD** (0,020 por foto, unas 5,5 veces flash-lite); mediana de 45,9 s por foto
(flash-lite, 14,0 s en el test). La parte automática no se miró hasta después del
juicio de los textos.

**D9. Comparación** (2026-12-21; el usuario juzga `data/juicio_superior.xlsx` con la misma
guía, `data/juicio_superior.json`; `modelo_superior.py comparar`,
`data/comparacion_superior.json`). Las mismas 20 fotos; flash-lite con su ejecución y su
juicio del test.

| Medida | flash-lite | `gemini-3.8-flash` | Diferencia (cuenta si ≥ 2 fotos o ≥ 0,10) |
|---|---|---|---|
| Acuerdo en perspectiva | 19 de 20 | 20 de 20 | +1: no cuenta |
| Acuerdo en hay sujeto | 19 de 20 | 20 de 20 | +1: no cuenta |
| Aciertos de sujeto (IoU ≥ 0,5) | 9 | 9 | 0 |
| Párrafos que pasan C1 y C2 | 53 de 56 (0,95) | 49 de 54 (0,91) | −0,04: no cuenta |
| Observaciones sin solape (C3) | 40 de 45 (0,89) | 55 de 56 (0,98) | +0,09: no cuenta |
| Observaciones que se ven (E8, fuera de la decisión) | 43 de 45 (0,96) | 55 de 56 (0,98) | — |

- **Resultado: no es «mejor»** según la regla fijada antes (0 mejoras y 0 empeoramientos). El
  sistema sigue con flash-lite, como estaba previsto, y no hay cambio de modelo que llevar a
  trabajo futuro por este criterio.
- **Lo más cerca de contar es C3:** el modelo superior toca una regla medida en 1 de 56
  observaciones (f024, la sombra marcada dentro de «luz») frente a 5 de 45 de flash-lite; la
  diferencia, 0,093, queda por debajo de 0,10 y no se relaja. Con 20 fotos es descriptivo,
  pero apunta a que E7 depende del modelo: flash-lite incumple la lista de lo que no se
  comenta y un modelo superior casi no. Además da más observaciones (2,8 por foto frente a
  2,25).
- **C2:** los 5 párrafos que fallan nombran el tipo de escena («el paisaje», «fotografía de
  arquitectura»), la misma causa que los 8 fallos de E6 con flash-lite. No depende del
  modelo: viene del contexto de la CNN que recibe el agente técnico.
- **E8:** falla 1 (f191, «punto de vista» que abarca la altura de los rascacielos, cuando
  el de la izquierda queda cortado).
- **Reintentos:** ninguno con el modelo superior; flash-lite, 1 en el triaje y 1 en la
  crítica en estas 20 fotos.
- **Coste y tiempo:** 0,40 USD frente a 0,074 (5,4 veces) y mediana de 45,6 s frente a
  15,6 s por foto.
- **Límite declarado:** el usuario sabía qué modelo produjo cada informe al juzgarlo.

### Tablas para la memoria (tarea 7, 2026-12-21)

`experimentos/tablas_memoria.py` escribe en `data/tablas_memoria/` (versionado) **15 tablas**:
un CSV por tabla (separado por «;», coma decimal y BOM, para abrirlo en Excel) y `tablas.md`
con todas, para revisarlas y copiarlas a Word (la memoria se escribe en Word, como en la v1).
Solo lee los resultados ya guardados (`analisis_*`, `juicio_test`, `determinismo_*`,
`estabilidad_triaje`, `sensibilidad_pesos_test`, `contexto_fila_test` y
`comparacion_superior`), sin recalcular nada ni llamar a Gemini, y saca los criterios y los
nombres de los módulos que los fijaron. Se puede volver a ejecutar: las tablas no se editan a
mano.

| Tabla | Contenido |
|---|---|
| 1 | E1–E9 en el test (valor, IC, criterio, si cumple) y el ensayo en calibración al lado |
| 2 | D1: matriz de confusión de la organización |
| 3 y 4 | D2: respuesta del sistema con sujetos anotados sin caja (test y ensayo); sin caja por contexto de la fila |
| 5 | D3: válidas al primer intento y reintentos por agente |
| 6 | E5 y E6 por dimensión de la crítica |
| 7 y 8 | D4, E7 y E8 por aspecto; observaciones por foto |
| 9 | D5: coste y tiempo por tarea |
| 10 | D6: estabilidad del triaje |
| 11 y 12 | D7: por contexto de la CNN y por variación de un peso |
| 13 y 14 | D8: matriz fila × CNN y acuerdo con y sin «otro» |
| 15 | D9: flash-lite frente a `gemini-3.8-flash` |

- **El desglose por aspecto y por dimensión** sale de la hoja juzgada
  (`data/juicio_test.xlsx`), porque `juicio_test.json` no guarda el aspecto ni la dimensión
  de cada fila. Guardas: la hoja debe dar los mismos recuentos que el JSON del juicio, y cada
  aspecto las mismas observaciones que D4 del análisis.
- **Redondeo de la mitad hacia arriba**, sobre el valor tal como se escribe: 7,55 → 7,6 (en
  coma flotante es 7,5499… y el formato de Python daba 7,5). Solo cambia dos medianas de D5
  (triaje 7,6 s y observaciones 4,1 s).
- Comprobado una a una con las cifras de este fichero: coinciden todas. En D9, los aciertos de
  sujeto se dan sin total (no son sobre las 20 fotos, sino sobre las que tienen sujeto anotado
  con caja).
- Tests: `tests/test_tablas_memoria.py` (21 rápidos, con resultados sintéticos).
