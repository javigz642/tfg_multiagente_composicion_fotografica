# Métricas

> Fichero de contexto adicional: el **contrato común** de las herramientas y el **catálogo de
> métricas** (aprobados el 2026-11-26). Cómo calcula cada herramienta sus valores está en
> `herramientas.md`; aquí está qué publica y cómo se lee.

## Regla de la ficha

Una métrica solo se publica y se cita si tiene **ficha**: qué mide, cuándo aplica, cuándo es
válida y cómo se lee. Lo que no tiene ficha es **evidencia**: va al informe y a la imagen de
verificación para rehacer la cuenta, pero no se cita. La regla la impone el código (un único
registro de fichas, validadores y un test), no la disciplina de nadie.

Por qué, con los problemas comprobados en el código de la v1:

| v1 | v2 |
|---|---|
| El LLM redondeaba las cifras al citar (`agents.yaml` dedica un párrafo entero a cómo redondear) | La cita la escribe el código; el verificador la compara carácter a carácter |
| Los adverbios de grado salían de rangos escritos en el prompt (`d_equilibrio`: < 0,02 equilibrada, > 0,14 descompensada) | `etiqueta`, calculada en código con escalas calibradas |
| El LLM deducía posiciones y direcciones a partir de coordenadas (`tasks.yaml`) | `detalle`, calculado en código |
| Las métricas no fiables se publicaban con su valor, y el LLM explicaba el motivo "con sus palabras" | Una métrica no válida no lleva cifra; el motivo lo escribe el código |
| `confianza` (solo valía 0 o 1) y `valor_norm` (cotas teóricas que no reflejan el rango real) | `valida` + `motivo`; `valor_norm` desaparece |
| Cada métrica se definía en cuatro sitios (Pydantic, descripción de la tool, `agents.yaml`, `tasks.yaml`) | Un único registro de fichas |
| Unos 25 campos citables; un solo sujeto | 11 métricas citables; métricas por sujeto con identificador propio |

## Contrato

```python
Dimension = Literal["composicion_espacial", "lineas_direccion",
                    "espacio_aislamiento", "luz_tono"]            # = columnas de W

class Ficha(BaseModel):
    """Definición de una métrica. Sin ficha no se puede publicar."""
    nombre: str           # "fuerza_convergencia"
    dimension: Dimension  # para ordenar los hechos por W
    regla: str            # regla fotográfica que mide ("perspectiva")
    aplica_si: Literal["siempre", "hay_sujeto", "hay_perspectiva", "color_suficiente"]
    por_sujeto: bool      # True → una métrica por cada sujeto
    tipo: Literal["continua", "categorica"]
    que_mide: str         # una frase en lenguaje llano; la lee el agente técnico
    unidad: str
    decimales: int        # con cuántos decimales se escribe la cita
    etiquetas: list[str]  # de menor a mayor valor; en las categóricas, los valores admitidos
    detalle: str | None   # cómo se calcula el detalle, si la métrica lo tiene

class Metrica(BaseModel):
    """Lo que mide una herramienta en una foto concreta."""
    ficha: str                  # nombre de su ficha
    sujeto: int | None          # 1–3 si la ficha es por sujeto; None si es global
    valida: bool
    valor: float | str | None   # None si no es válida: no hay cifra que citar
    etiqueta: str | None        # una de las etiquetas de la ficha; None si no es válida
    detalle: str | None
    motivo: str | None          # solo si no es válida, en lenguaje llano
    # Los calcula el código, nunca el LLM:
    #   id   → "fuerza_convergencia" (global) o "d_tercios_s2" (por sujeto)
    #   cita → "[fuerza_convergencia = 2,3]": decimales de la ficha y coma decimal

class InformeHerramienta(BaseModel):
    metricas: list[Metrica]
    evidencia: BaseModel        # modelo propio de cada herramienta (EvidenciaLineas…)
    verificacion_path: str
```

- Un validador impide construir una métrica incoherente: válida sin valor o sin etiqueta, no
  válida sin motivo, etiqueta que no está en la ficha, sujeto en una métrica global o al revés.
- Las categóricas se citan con su valor: `[esquema_cromatico = complementario]`; su etiqueta es
  el propio valor.
- `que_mide`, `unidad`, `decimales` y la regla del `detalle` están escritos para las 11 fichas
  (2026-11-28) y se revisan al portar cada herramienta.
- **Implementado** (2026-11-28) en `src/tfg_multiagente_composicion_fotografica/metricas.py`; las
  escalas en `parametros/escalas_lectura.json`. Convenciones fijadas al implementarlo:
  - Las herramientas no construyen `Metrica` a mano: usan `medida()` (la etiqueta sale de la
    escala) y `no_medida()` (sin cifra, con motivo).
  - El `valor` se guarda en la unidad de la cita (`espacio_negativo` en %, no como fracción).
  - Un valor **igual a un umbral** lleva la etiqueta superior. Con esta regla, la restricción de
    colocación (≤ 1/6) es exacta.
  - La cita nunca escribe `-0,00`: se escribe `0,00`.
  - `evidencia` se declara `SerializeAsAny[BaseModel]`: sin ello, Pydantic la guarda vacía.
  - Un informe no puede repetir el `id` de una métrica.

## Escalas de lectura

Los umbrales **no** van en la ficha: van en `parametros/escalas_lectura.json`, que produce la
recalibración. Así, recalibrar solo toca ese fichero.

```json
{"version": "2026-12-04-recalibracion", "provisional": false,
 "escalas": {"d_equilibrio": {"umbrales": [0.037, 0.076],
                              "origen": "terciles (P33 y P67) de las fotos de calibración, n = 100"}}}
```

- Una métrica continua con n etiquetas tiene n − 1 umbrales crecientes. Se anota el origen de
  cada escala: percentiles del conjunto de calibración o "por definición" (por ejemplo, los
  recortes).
- **Guarda al cargar** (fallo ruidoso, como la del modelo nulo): cada ficha continua tiene su
  escala, no sobra ninguna, el número de umbrales cuadra y van en orden.
- **Restricción de colocación:** el umbral de "cerca" de `d_tercios` y el de "centrado" de
  `d_centro` suman como mucho 1/6 de la diagonal, que es la distancia entre el centro y
  cualquier punto fuerte. Así no puede salir "cerca de un punto fuerte" y "centrado" a la vez.
  La comprueban la guarda al cargar y un test.
- **Escalas recalibradas** (2026-12-04, `"provisional": false`; método y resultados abajo):
  `d_tercios` [0,042; 0,083] · `d_centro` [0,083] · `d_equilibrio` [0,037; 0,076] ·
  `fuerza_convergencia` [2,3; 3,0] · `espacio_negativo` [73,5; 93,2] % · `separacion_detalle`
  [−0,33; 0,33] · `luminosidad_media` [36,0; 66,5] · `contraste` [18,6; 24,3] · recortes [1] %.
- Las provisionales (2026-11-28) eran `d_tercios` [0,03; 0,08] · `d_centro` [0,08] ·
  `d_equilibrio` [0,02; 0,14] · `fuerza_convergencia` [1,5; 3,0] · `espacio_negativo` [50; 80] ·
  `separacion_detalle` [−0,2; 0,2] · `luminosidad_media` [35; 65] · `contraste` [15; 25].
  Ningún resultado de la memoria se produce con ellas.
- **La etiqueta se lee del valor redondeado como en la cita** (`medida()`, 2026-12-04): sin
  ello, 0,0826 se citaría «0,083» con la etiqueta inferior a un umbral de 0,083.

## Recalibración: método (fijado el 2026-12-04, antes de cruzar ningún dato)

Aprobado por el usuario antes de ejecutar nada. Solo con las 100 fotos de calibración y los
sujetos anotados (`data/anotacion_calibracion.json`). Script: `experimentos/recalibrar.py`. Se
hace en este orden, porque cada paso decide qué valores entran en el siguiente.

**A1. Fiabilidad de una máscara (score y relleno).** Verdad de referencia: «máscara correcta»
de los sujetos de **una sola caja** (único y varios); los grupos van en A2.
- Candidatas: score mínimo en {0,80; 0,85; 0,88; 0,90; 0,92} × relleno en [0,20; 0,95] (con
  tope) o [0,20; ∞) (sin tope). El mínimo de 0,20 queda por definición.
- Precisión = máscaras correctas / máscaras aceptadas. Se elige, entre las candidatas con
  precisión ≥ 95 %, la que acepta más máscaras correctas. Si empatan, la heredada (0,90 con
  tope) si está entre ellas; si no, la de score más alto, y con tope antes que sin tope.
- Si ninguna llega al 95 %: la de mayor precisión (empate: la que acepta más correctas), y se
  declara como límite. Una candidata que no acepta ninguna máscara no se considera.

**A2. Fiabilidad de un grupo.** Con los umbrales de A1, primero la regla actual: el grupo es
fiable si lo son **todas** sus máscaras. Única alternativa: es fiable si como mucho el **10 %**
del área de la unión lo aportan solo máscaras no fiables (|unión − unión de las fiables| /
|unión| ≤ 0,10). Se adopta solo si no acepta ningún grupo marcado incorrecto que «todas»
rechazara **y** recupera al menos un grupo marcado correcto. Pocos grupos: es una comprobación,
no una estimación.

**A3. Textura mínima de la separación.** Pasa a ser un suelo de ruido: el **P10** de
max(var_figura, var_fondo) en los sujetos anotados con máscara fiable (reglas de A1 y A2) y
con fondo, redondeado a un entero. Se descarta así el 10 % de casos más planos. Comprobación
descriptiva, que no decide nada: mirar las fotos rechazadas.

**A4. `RATIO_CROMATICO_MIN`** = 0,17 se mantiene (κ 0,91 en la v1; no se anota el color en
calibración).

**B. Escalas de lectura.** Por definición donde hay base teórica; terciles (P33 y P67,
interpolación lineal de numpy) donde no. Todos los umbrales se redondean a los `decimales` de
su ficha, y la etiqueta se lee del valor **redondeado como en la cita**: así una cita igual a
un umbral lleva siempre la etiqueta superior.

| Métrica | Método | Umbrales |
|---|---|---|
| `luminosidad_media` | Definición: L* de las reflectancias 9 % y 36 %, un paso (1 EV) por debajo y por encima del gris medio del 18 % (zonas IV y VI) | L*(0,09), L*(0,36) |
| `recorte_sombras`, `recorte_luces` | Definición: más del 1 % del encuadre ya es una zona visible | 1 |
| `d_tercios` | Definición: la mitad del camino entre el centro y un punto fuerte (1/6 de la diagonal) es del punto fuerte; «sobre» es la mitad de «cerca» | 1/24, 1/12 |
| `d_centro` | Definición: la otra mitad del camino | 1/12 |
| `separacion_detalle` | Definición: una zona con el doble de varianza que la otra, (2 − 1) / (2 + 1) | −1/3, 1/3 |
| `d_equilibrio` | Terciles, las 100 fotos | P33, P67 |
| `contraste` | Terciles, las 100 fotos | P33, P67 |
| `espacio_negativo` | Terciles, fotos con sujeto y medida válida (A1–A2) | P33, P67 |
| `fuerza_convergencia` | Terciles, fotos con perspectiva «sí» y medida válida (< 30 valores: escala menos estable, se declara) | P33, P67 |

## Recalibración: resultados (2026-12-04)

`uv run python experimentos/recalibrar.py`, en el Mac. Escribe
`parametros/escalas_lectura.json` y `data/recalibracion.json` (todas las medidas y cada
decisión, para la memoria). Los umbrales de A1–A3 se copiaron a `tools/sujetos.py`.

**A1.** 57 sujetos de una caja (51 correctas, 6 incorrectas; sin filtro, precisión 0,895).
**Ninguna candidata llega al 95 %** (límite declarado): la de mayor precisión es **score ≥
0,92 sin tope de relleno** (53 aceptadas, 50 correctas, precisión 0,943). Rechaza 1 correcta
y 3 incorrectas; acepta 3 incorrectas. El score de SAM no separa bien las máscaras malas: las
otras candidatas quedan entre 0,909 y 0,943. Quitar el tope de relleno solo recupera una
máscara correcta (un primer plano que llena su caja), en todos los scores.

| Score mínimo | Con tope 0,95 (acept. / correctas / precisión) | Sin tope |
|---|---|---|
| 0,80 | 55 / 50 / 0,909 | 56 / 51 / 0,911 |
| 0,85 | 54 / 50 / 0,926 | 55 / 51 / 0,927 |
| 0,88 | 54 / 50 / 0,926 | 55 / 51 / 0,927 |
| 0,90 (heredado) | 53 / 49 / 0,925 | 54 / 50 / 0,926 |
| **0,92** | 52 / 49 / 0,942 | **53 / 50 / 0,943** |

Por qué no se llega al 95 % (análisis descriptivo del 2026-12-04, hecho después de la
recalibración; no cambia nada):
- Las 6 máscaras incorrectas y su score: f120 0,797, f073 s2 0,835 y f022 0,901 (las rechaza
  la regla elegida); f073 s1 0,952, f189 0,956 y f111 0,981 (las acepta). **El score de SAM no
  detecta 3 de las 6 máscaras incorrectas**: tienen más score que la mayoría de las correctas.
  Sirve como filtro grueso, no como garantía. La única correcta rechazada es f037 s2 (0,890).
- La diferencia con el objetivo es menor que una máscara: con 53 aceptadas, cada una mueve la
  precisión casi 2 puntos. IC 95 % (Wilson): 50/53 → [0,85; 0,98], que incluye el 95 %; sin
  filtro, 51/57 → [0,79; 0,95].
- Con un objetivo del 90 % saldría score ≥ 0,88 sin tope (55 aceptadas, 51 correctas, 0,927):
  una correcta y una incorrecta más que la elegida. Un score de 0,953 (fuera de la rejilla)
  llegaría al 95,7 %, pero con 44 correctas en vez de 50; con 0,982, al 100 % con solo 22. Subir
  el umbral cambiaría muchos «medido» correctos por «no se pudo medir» para evitar un error.
- Para la memoria: «objetivo del 95 %, alcanzado 94,3 % (IC 95 % [0,85; 0,98]); el score de
  SAM no detecta 3 de las 6 máscaras incorrectas, con score ≥ 0,95».

**A2.** 7 grupos con caja. La tolerancia del 10 % solo recupera f027 (6 de 7 máscaras
fiables, 5,8 % de la unión no fiable), que está marcado como incorrecto: **se queda «todas
fiables»**. Con ella, 5 grupos fiables (f032, f033, f038, f044 y f071) y 2 no (f027 y f198).
f071 (la pareja) pasa como fiable con la máscara marcada incorrecta, y f198 (marcado
correcto) no pasa: 1 de sus 2 máscaras no es fiable (42,8 % de la unión).

**A3.** `VAR_LAPLACIANO_MIN` = **101** (P10 de 58 sujetos; antes 2594, que solo dejaba pasar
el 9 %). Rechaza 5 sujetos: f080, f115 y f182 (retratos en clave baja sobre fondo oscuro),
f167 (frasco sobre fondo liso) y f145 s2 (portátil en una foto muy desenfocada). Al mirarlos,
los cuatro primeros son lisos de verdad; f145 es dudoso.

**B. Recuento con las escalas nuevas** (descriptivo; en los terciles es casi un tercio por
construcción):

| Métrica | n | Recuento |
|---|---|---|
| `luminosidad_media` | 100 | 38 clave baja · 43 media · 19 alta |
| `recorte_sombras` | 100 | 46 sin recorte · 54 apreciable |
| `recorte_luces` | 100 | 76 sin recorte · 24 apreciable |
| `d_tercios` | 58 | 5 sobre un punto fuerte · 11 cerca · 42 lejos |
| `d_centro` | 58 | 24 centrado · 34 no centrado |
| `separacion_detalle` | 53 | 12 fondo con más detalle · 7 parecido · 34 sujeto con más detalle |
| `d_equilibrio` | 100 | 32 · 34 · 34 |
| `contraste` | 100 | 32 · 34 · 34 |
| `espacio_negativo` | 45 | 15 poco · 14 moderado · 16 mucho |
| `fuerza_convergencia` | 18 | 5 débil · 5 clara · 8 fuerte (empates en 3,0 al redondear) |

Para la memoria: el recorte de sombras sale «apreciable» en más de la mitad de las fotos (hay
muchos fondos negros en el conjunto, que está diseñado para cubrir casos, como la clave baja).
Es un dato descriptivo: el umbral se fijó por definición y no se cambia.

## Quién usa qué

| Pieza del Flow | Qué toma del contrato |
|---|---|
| Triaje (2) | Las reglas que decide el VLM, generadas del registro: hay sujeto (organización) y hay perspectiva |
| Consolidar (4) | Cruza `aplica_si` con `valida` (ver `patronesSistema.md`); `dimension` da el orden por W y `regla` agrupa lo no medido |
| Agente técnico (5a) | Solo hechos: regla, qué mide, etiqueta, detalle y cita, agrupados por dimensión en el orden de W (sin los pesos). Las métricas por sujeto llevan la `descripcion` del triaje ("el perro"), así que puede nombrar al sujeto sin ver la imagen |
| Agente visual (5b) | Solo los nombres de las 9 reglas que cubren las herramientas (los `regla` del registro, sin repetir), para no comentarlas |
| Verificador (5a) | Cada cita del texto debe ser, carácter a carácter, una de las citas de los hechos, en el párrafo de su dimensión; todos los hechos citados; ninguna cifra fuera de las citas (ver `patronesSistema.md`) |
| Informe | El texto de "no se pudo medir" (sale de `motivo`), la evidencia y la imagen de verificación |

El agente técnico no redondea, no compara con umbrales, no deduce direcciones ni explica por qué
algo no se midió: solo redacta.

**Discrepancia:** si una regla que decide el triaje no aplica, pero su métrica salió válida y con
la etiqueta más alta de su escala, consolidar lo registra. Es un dato experimental y no va al
informe.

## Catálogo: 11 métricas

| Métrica | Dimensión | Regla | Qué mide (unidad) | Etiquetas · detalle | Aplica si | Válida si |
|---|---|---|---|---|---|---|
| `d_tercios` (por sujeto) | Composición espacial | Colocación del sujeto | Distancia del ancla (centroide de la máscara) al punto fuerte más cercano (fracción de la diagonal) | sobre un punto fuerte / cerca / lejos · cuál de los cuatro | hay sujeto | Máscara fiable |
| `d_centro` (por sujeto) | Composición espacial | Colocación del sujeto | Distancia del ancla al centro (fracción de la diagonal) | centrado / no centrado | hay sujeto | Máscara fiable |
| `d_equilibrio` | Composición espacial | Equilibrio visual | Distancia del centro de masa de la saliencia al centro (fracción de la diagonal) | equilibrado / algo desplazado / desplazado · hacia dónde | siempre | Siempre |
| `fuerza_convergencia` | Líneas y dirección | Perspectiva | score / score_nulo: cuánto más apuntan las líneas a un punto que por azar (veces) | débil / clara / fuerte | hay perspectiva | ≥ 2 líneas en la banda 15–75° y score > score_nulo (score redondeado a los 4 decimales de la tabla) |
| `espacio_negativo` | Espacio y aislamiento | Espacio negativo | 1 − cobertura de la unión de máscaras (% del encuadre) | poco / moderado / mucho | hay sujeto | Todas las máscaras fiables |
| `separacion_detalle` (por sujeto) | Espacio y aislamiento | Separación sujeto-fondo | (var_figura − var_fondo) / (var_figura + var_fondo) de la varianza del Laplaciano (índice en [−1, 1]) | fondo con más detalle / parecido / sujeto con más detalle | hay sujeto | Máscara fiable y textura mínima |
| `luminosidad_media` | Luz y tono | Clave tonal | Media de L* (0 negro, 100 blanco) | clave baja / media / alta | siempre | Siempre |
| `contraste` | Luz y tono | Contraste tonal | Desviación típica de L* | bajo / medio / alto | siempre | Siempre |
| `recorte_sombras` | Luz y tono | Recortes de exposición | Píxeles con L* < 5 (% del encuadre) | sin recorte / apreciable | siempre | Siempre |
| `recorte_luces` | Luz y tono | Recortes de exposición | Píxeles con L* > 95 (% del encuadre) | sin recorte / apreciable | siempre | Siempre |
| `esquema_cromatico` | Luz y tono | Armonía de color | Relación entre los matices dominantes de k-means (categórica) | monocromático / análogo / complementario / otro · nombres de los colores | color suficiente | Siempre que aplique |

- **Aplica si:** `hay_sujeto` = organización único, grupo o varios (triaje); `hay_perspectiva` =
  respuesta del triaje; `color_suficiente` = ratio de píxeles cromáticos ≥ 0,17 (código, κ 0,91).
- **Máscara fiable** (recalibrada el 2026-12-04): score de SAM ≥ 0,92 y relleno de la caja
  ≥ 0,20, sin tope. En un sujeto
  de varias cajas («grupo»), lo tienen que ser todas sus máscaras. Un sujeto **sin caja** no tiene
  máscara: sus métricas no son válidas, y el motivo lo dice («El detector no reconoce este tipo de
  sujeto (el faro), así que no se pudo medir su colocación»). Si algún sujeto no tiene caja,
  `espacio_negativo` tampoco es válido, porque faltaría su área. **Textura mínima:**
  `VAR_LAPLACIANO_MIN` = 101, un suelo de ruido (P10 de calibración, 2026-12-04; el 2594
  heredado de la v1 solo dejaba pasar el 9 %).
- **Detalle:** nombres de los colores, 12 sectores de 30° fijos en código (ver
  `herramientas.md`); la dirección del equilibrio, en 8 sectores de 45° y solo si no está
  "equilibrado".
- **Color insuficiente:** si no se cumple `color_suficiente`, la herramienta no publica
  `esquema_cromatico` y lo indica en su evidencia (`color_suficiente = False`). No es una
  métrica «no medida»: la regla no aplica y no aparece en el informe (2026-12-01).
- **Fichas de luz y tono revisadas al portar** (2026-12-01): solo cambia el `que_mide` de
  `esquema_cromatico`, que aclara que cuenta las zonas con color, sin blancos, grises ni negros
  (en la v1, «monocromático» se confundía con blanco y negro), y su `detalle`. Las otras cuatro
  quedan como estaban.
- **`que_mide` de `esquema_cromatico` ampliado** (2026-12-05): explica cada esquema
  (monocromático si son un mismo color o casi, análogo si son vecinos, complementario si al
  menos dos son casi opuestos, otro si no hay ninguna de esas relaciones). Motivo: el agente
  técnico escribía «otro esquema cromático» sin poder explicarlo. El `que_mide` llega al
  agente, así que su cambio sube la versión de `prompts/agente_tecnico.yaml`.
- **Ficha de `d_equilibrio` revisada al portar** (2026-12-02): sin cambios. «Válida siempre»
  se mantiene: una imagen uniforme no es una foto, así que la herramienta lanza un error en vez
  de publicar una métrica no medida.
- **Por sujeto:** identificador `_s1` … `_s3`; en «grupo», la unión cuenta como un único sujeto.

Recuento: 8 globales y 3 por sujeto. Son máximos, porque la perspectiva y el color pueden no
aplicar:

| Organización | Métricas |
|---|---|
| único, grupo | 11 |
| varios | 14 (2 sujetos) o 17 (3) |
| ninguno, patrón | 7 |

Las **9 reglas** que cubren las herramientas, y que por tanto 5b no comenta, son: colocación del
sujeto, equilibrio visual, perspectiva, espacio negativo, separación sujeto-fondo, clave tonal,
contraste tonal, recortes de exposición y armonía de color. El horizonte, fuera del alcance,
puede aparecer en 5b como observación no medida.

**Dimensiones y W:** las columnas de `pesos_contextuales.json` deben coincidir con `Dimension`.
La v1 llamaba `espacio_aislamiento_sujeto` a la tercera; se renombró al portar W (2026-12-03), y
la guarda de `cargar_pesos` comprueba que coinciden, en el mismo orden.

## Límites de lectura: geometría frente a intención (2026-12-08)

Cada métrica mide una propiedad geométrica o fotométrica de la foto, no la intención del
fotógrafo. Cuando la composición depende de la intención o de la lectura de la escena, la cifra
es correcta pero puede no coincidir con lo que percibe quien mira. Son **límites declarados**
para la memoria (señalados por el usuario). El TFG no juzga el gusto: el sistema describe lo
medido, no decide si es un acierto. No se cambia ningún cálculo.

| Métrica | Qué mide | Qué no capta |
|---|---|---|
| `d_centro`, `d_tercios` | Posición del centroide de la máscara (centro de masa de los píxeles del sujeto) | El **centro compositivo**: centrar las caras, equilibrar el aire de arriba con el cuerpo de abajo. En retratos de medio cuerpo cortados por el borde, el torso arrastra el ancla hacia abajo. Ejemplo: **f071** (la pareja), ancla en (0,477; 0,690): centrada en horizontal, 19 % del alto por debajo del centro → `[d_centro_s1 = 0,159]` «no centrado», aunque a la vista está centrada |
| `d_tercios` | Distancia a los 4 **puntos** fuertes | Colocar el sujeto (ojos, cara, cuerpo) sobre una **línea** de tercios en vez de en un punto: un sujeto a lo largo de la vertical derecha puede salir «lejos» de todos los puntos |
| `d_equilibrio` | Centro de masa de la saliencia (contraste local), sin semántica | El **equilibrio dinámico**: hacia dónde mira o se mueve el sujeto (un caballo a la derecha que mira a la izquierda equilibra con el espacio hacia el que mira). Solo ve dónde se concentra la saliencia, no hacia dónde apunta |
| `espacio_negativo` | % del encuadre que no ocupan los sujetos | Si el vacío es buscado (minimalismo) o sobra |
| `luminosidad_media`, recortes | Clave tonal y % de píxeles recortados | Si la clave o el recorte son intencionados (clave alta buscada, silueta a contraluz): un recorte «apreciable» no es un error en sí |
| `separacion_detalle` | Diferencia de detalle entre sujeto y fondo | Si el fondo con detalle es buscado (retrato ambiental, en el que el entorno cuenta la historia) |

- El equilibrio dinámico lo puede comentar 5b como observación no medida: el aspecto
  **«dirección»** («hacia dónde mira o se mueve el sujeto, y si el encuadre le deja espacio en
  esa dirección») lo cubre.
- Las **líneas** de tercios no las cubre nada: 5b no comenta la colocación, porque es una regla
  medida. Va a «Trabajo futuro», con el ancla en la cara u ojos.

**Referencias** (datos bibliográficos comprobados en la web el 2026-12-08, salvo donde se dice):
- **Peso visual y centro percibido:** R. Arnheim, *Art and Visual Perception*, University of
  California Press, 1954; R. Arnheim, *The Power of the Center: A Study of Composition in the
  Visual Arts*, University of California Press, 1982 (tensión entre tendencias céntricas y
  excéntricas, vectores; reedición muy reescrita en 2009). El peso visual depende del contenido,
  no solo del área.
- **Las caras atraen la mirada:** M. Cerf, J. Harel, W. Einhäuser y C. Koch, «Predicting human
  gaze using low-level saliency combined with face detection», *Advances in Neural Information
  Processing Systems 20* (NIPS 2007), 2008. Más del 80 % de probabilidad de mirar una cara en
  las dos primeras fijaciones; saliencia más detector de caras predice mejor que la saliencia
  sola. Respalda el límite de `d_centro`/`d_tercios` y de `d_equilibrio`.
- **Tercios en composición computacional:** L. Liu, R. Chen, L. Wolf y D. Cohen-Or,
  «Optimizing Photo Composition», *Computer Graphics Forum* 29(2), 469–478, 2010,
  doi:10.1111/j.1467-8659.2009.01616.x (regla de los tercios, dominancia diagonal y equilibrio
  visual). **Sin comprobar:** que combine puntos fuertes para regiones y líneas de tercios para
  las líneas dominantes; mirarlo en el texto completo antes de citarlo para eso.
- **La regla de los tercios es una convención:** S. A. Amirshahi, G. U. Hayn-Leichsenring,
  J. Denzler y C. Redies, «Evaluating the Rule of Thirds in Photographs and Paintings», *Art &
  Perception* 2, 163–182, 2014, doi:10.1163/22134913-00002024. En grandes conjuntos de fotos y
  pinturas de calidad la regla tiene un papel menor o nulo. Respalda que el sistema describa la
  colocación sin juzgarla.
- **Equilibrio dinámico y espacio hacia donde mira el sujeto:** M. Freeman, *The Photographer's
  Eye*, 2007 (**sin comprobar** la editorial y la edición).

## Qué pasa con los campos de la v1

- **Cambian de nombre:** `media_L` → `luminosidad_media`; `std_L` → `contraste`;
  `pct_clipping_sombras` y `pct_clipping_luces` → `recorte_sombras` y `recorte_luces`;
  `ratio_espacio_negativo` → `espacio_negativo`; `ratio_nitidez` → `separacion_detalle` (mide
  densidad de detalle, no enfoque); `score_convergencia` → `fuerza_convergencia`, que ahora es
  score / score_nulo.
- **Pasan a evidencia:** coordenadas (ancla, punto fuerte, centro de masa, punto de fuga), número
  de líneas, score y score_nulo, varianzas del Laplaciano, score y relleno de SAM, matices en
  grados, `spread_cromatico`, ratio de píxeles cromáticos y dimensiones de la imagen.
- **Desaparecen:** `valor_norm`, `confianza` y `fuente_confianza` (los sustituyen `valida` y
  `motivo`); `segmentacion_fiable` (pasa a ser la condición de validez); `patron_dominante` y
  `margen_patron` (`patron_dominante` nunca podía decir "ninguno"; lo cubren las etiquetas de
  `d_tercios` y `d_centro`); `apertura_haz` (filtro eliminado); el horizonte (fuera del alcance);
  `fuente` y `fuente_mascara` (el sujeto lo elige el triaje).

## Ejemplo: `fuerza_convergencia`

Los números son **inventados para ilustrar**; los umbrales reales salen de la recalibración.
Escala del ejemplo: umbrales [1,5; 3,0] → débil / clara / fuerte.

- **Aplica y es válida.** Hay 24 líneas en la banda y 10 apuntan al mismo punto: score = 0,417;
  el modelo nulo da 0,18 para 24 líneas; fuerza = 2,31 → "clara". Cita:
  `[fuerza_convergencia = 2,3]`. La evidencia (24, 10, 0,4167, 0,18 y el punto de fuga) permite
  rehacer la cuenta. El agente técnico recibe dimensión, peso, regla, qué mide, lectura y cita, y
  escribe: "Las líneas de la foto apuntan claramente a un mismo punto de fuga
  [fuerza_convergencia = 2,3]". Dice "de la foto" porque no ve la imagen. Si escribe `2,31` o
  `2.3`, el verificador lo rechaza y se repite 5a.
- **Aplica, pero no es válida.** Solo hay una línea: `valida=False`, sin valor, y motivo "Hay muy
  pocas líneas inclinadas para medir la convergencia." El código lo escribe en "Aplicable, pero
  no se pudo medir"; el agente nunca ve la métrica.
- **No aplica.** No aparece en el informe. Si salió válida y "fuerte", se registra la
  discrepancia.
