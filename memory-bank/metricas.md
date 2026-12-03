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
{"version": "…", "provisional": true,
 "escalas": {"d_equilibrio": {"umbrales": [0.02, 0.14], "origen": "referencias de la v1"}}}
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
- **Escalas provisionales** (aprobadas el 2026-11-28; solo `d_equilibrio` viene de la v1):
  `d_tercios` [0,03; 0,08] · `d_centro` [0,08] · `d_equilibrio` [0,02; 0,14] ·
  `fuerza_convergencia` [1,5; 3,0] · `espacio_negativo` [50; 80] % · `separacion_detalle`
  [−0,2; 0,2] · `luminosidad_media` [35; 65] · `contraste` [15; 25] · recortes [1] %.
- Hasta la recalibración se usan umbrales **provisionales**, marcados como tales (de la v1 donde
  existen). Ningún resultado de la memoria se produce con ellos.

## Quién usa qué

| Pieza del Flow | Qué toma del contrato |
|---|---|
| Triaje (2) | Las reglas que decide el VLM, generadas del registro: hay sujeto (organización) y hay perspectiva |
| Consolidar (4) | Cruza `aplica_si` con `valida` (ver `patronesSistema.md`); `dimension` da el orden por W |
| Agente técnico (5a) | Solo hechos: qué mide, etiqueta, detalle y cita. Las métricas por sujeto llevan la `descripcion` del triaje ("el perro"), así que puede nombrar al sujeto sin ver la imagen |
| Agente visual (5b) | Solo los nombres de las reglas ya medidas, para no repetirlas |
| Verificador (6) | Cada cita del texto debe ser, carácter a carácter, una de las citas de los hechos |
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
- **Máscara fiable:** score de SAM ≥ 0,90 y relleno de la caja entre 0,20 y 0,95. En un sujeto
  de varias cajas («grupo»), lo tienen que ser todas sus máscaras. Un sujeto **sin caja** no tiene
  máscara: sus métricas no son válidas, y el motivo lo dice («El detector no reconoce este tipo de
  sujeto (el faro), así que no se pudo medir su colocación»). Si algún sujeto no tiene caja,
  `espacio_negativo` tampoco es válido, porque faltaría su área. **Textura mínima:**
  `VAR_LAPLACIANO_MIN` (punto débil heredado: sensibilidad del 20 % en la v1).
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
