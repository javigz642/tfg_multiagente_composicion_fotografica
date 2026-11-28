# Herramientas de visión

> Fichero de contexto adicional: cómo calcula cada herramienta, lo que hereda de la v1 y lo que
> cambia en la v2. **Qué publica** cada una (métricas, evidencia y contrato) está en
> `metricas.md`. El código de la v1 está en
> `../tfg_multiagente_fotografia_UAH/src/tfg_multiagente_fotografia/tools/`.

Todas trabajan sobre la imagen reescalada de forma **uniforme** a un lado mayor fijo
(`LADO_MAYOR_TRABAJO`), publican sus métricas con el contrato común y su evidencia, y guardan una
imagen de verificación.

## Percepción compartida (`shared_perception_tool.py`)

- **v1:** YOLO11m elige la caja de **más confianza** si supera 0,75; si no, el blob mayor del mapa
  de saliencia espectral (Otsu). Publica `bbox`, `fuente` (yolo, saliencia o sin_sujeto_claro) y
  el mapa de saliencia.
- **v2:** YOLO publica **todas** las cajas por encima de un umbral bajo (a fijar antes de anotar
  la calibración), numeradas y dibujadas sobre la foto para el triaje. El sujeto lo elige el VLM
  entre esas cajas; si no tiene caja, no se mide (límite declarado, ver `patronesSistema.md`). La
  saliencia queda solo para el equilibrio visual: deja de ser la alternativa para el sujeto.

## Clasificador de contexto (`cnn_context.py`)

- ResNet18 ajustada con *fine-tuning* sobre EVA. Clases: `animal`, `arquitectura`, `paisaje`,
  `producto-still_life`, `retrato-humano`; **"otro"** si la confianza es menor que 0,85
  (`umbral.json`). F1 mínima 0,77 en EVA.
- La v1 generaba mapas Grad-CAM (dependencia `grad-cam`): decidir al portarla si se conservan.
- Su etiqueta selecciona la fila de pesos W (`pesos_contextuales.json` de la v1; "otro" → pesos
  uniformes). Los pesos son una hipótesis de diseño (Freeman, Präkel): defenderlos con análisis de
  sensibilidad.
- Al portar W, la columna `espacio_aislamiento_sujeto` se renombra a `espacio_aislamiento` para
  que coincida con las dimensiones del contrato (una guarda lo comprueba). Sin horizonte, hay que
  revisar la fila de paisaje (líneas = 0,19): ahí la perspectiva casi nunca aplica.

## Composición espacial (`composicion_espacial_tool.py`)

- `d_tercios`: distancia normalizada del ancla al punto fuerte más cercano. `d_centro`: al centro.
  La v1 tenía además `patron_dominante` (tercios o centrada) y `margen_patron`: **desaparecen**,
  porque `patron_dominante` nunca podía decir "ninguno". Lo cubren las etiquetas de `d_tercios` y
  `d_centro`.
- `d_equilibrio`: distancia del centro de masa del mapa de saliencia al centro del encuadre
  (métrica global, no depende del sujeto).
- **v1:** ancla = centro de la caja. **v2:** ancla = **centroide de la máscara** de SAM; un ancla
  por sujeto en "varios"; ancla de la unión en "grupo". Hay que recalibrar las escalas de lectura.

## Líneas y dirección (`lineas_direccion_tool.py`) — la que necesita el ajuste

Pipeline: gris → desenfoque gaussiano (σ = 2) → Canny (40/70) → Hough probabilístico → reparto en
franjas angulares excluyentes (≤ 15° descartadas, 15–75° fuga, ≥ 75° descartadas).

- **Punto de fuga:** votación exhaustiva y determinista entre todos los pares de líneas; `score` =
  fracción de líneas que apuntan al punto ganador. Un **modelo nulo** (`modelo_nulo_fuga.json`)
  da el score esperable por azar con n líneas.

Filtro de convergencia en la v1, y qué pasa con cada condición en la v2:

| Condición v1 | Pregunta | v2 |
|---|---|---|
| ≥ 2 líneas | ¿Hay material? | Se mantiene como **validez** |
| `score > score_nulo` | ¿Converge más que el azar? | Se mantiene como **validez** |
| Apertura del haz ≥ 89° | ¿Es una perspectiva? (semántica) | **Se elimina**: AUC 0,64, sensibilidad 29 %. Lo decide el VLM |

Cambios de la v2:
1. La aplicabilidad (hay perspectiva) la decide el triaje, con definiciones
   concretas en el prompt.
2. Se publica `score / score_nulo` como **fuerza de la convergencia** (`fuerza_convergencia`;
   AUC 0,91 en la v1).
3. No se toca ninguna constante del núcleo de consenso, así que `modelo_nulo_fuga.json` sigue
   valiendo (la guarda de `cargar_modelo_nulo()` lo comprueba).
4. Sin horizonte, el límite inferior de 15° se **conserva**: forma parte de la banda 15–75° con
   la que se simuló el modelo nulo (`banda_angular_grados`). En la v1 se llamaba
   `UMBRAL_HORIZONTE_GRADOS`; al portarlo se renombra (por ejemplo `ANGULO_MIN_FUGA_GRADOS`).
   Las líneas por debajo de 15° se descartan.
5. *Opcional, decidir en la fase 1:* traducir el punto de fuga a composición (en qué tercio cae,
   dentro o fuera del encuadre, distancia al sujeto = líneas guía).

## Espacio y aislamiento (`espacio_aislamiento_tool.py`)

- Máscara del sujeto con SAM 2.1 base en CPU, a partir de la caja. Validez: `score ≥ 0,90` y
  relleno de la caja entre 0,20 y 0,95.
- `espacio_negativo` (en la v1, `ratio_espacio_negativo`) = 1 − cobertura de la máscara.
- `separacion_detalle` (en la v1, `ratio_nitidez`; se renombra porque mide densidad de detalle,
  no enfoque) = (var_figura − var_fondo) / (var_figura + var_fondo) de la varianza del
  Laplaciano, con un margen erosionado en la frontera. Exige textura mínima
  (`VAR_LAPLACIANO_MIN` = 2594, sensibilidad 20 % en la v1: punto débil).
- **v2:** SAM recibe todas las cajas elegidas en una sola llamada (ultralytics 8.4.219 acepta N
  cajas y calcula el embedding de la imagen una vez). Cada sujeto es la unión de las máscaras de
  sus cajas; el espacio negativo usa la unión de todos y la separación mide cada sujeto frente al
  fondo común. La condición "la caja viene de YOLO" se sustituye por la elección del sujeto que
  hace el VLM.
- **Validez de un grupo:** todas sus máscaras deben ser fiables. Castiga a los grupos grandes, y
  además el relleno de la v1 es *área de la máscara / área de la caja* y cuenta lo que se sale de
  la caja: una máscara que invade al vecino puede pasar de 0,95 aunque a la unión no le afecte. Se
  empieza así y la tolerancia se decide con datos en la recalibración (ver `progreso.md`).
- **Test al portarla:** la máscara de una caja debe ser idéntica sola y dentro de un lote. Si no
  lo es, se llama a SAM caja a caja reutilizando el embedding (`set_image`).

## Luz y tono (`luz_tono_tool.py`)

- **Exposición:** `luminosidad_media` y `contraste` (en la v1, `media_L` y `std_L`) del canal L
  de CIELAB en [0, 100]; `recorte_sombras` (L < 5) y `recorte_luces` (L > 95).
- **Color:** k-means (k = 5) sobre píxeles con saturación y valor ≥ 0,15; fusión de matices
  cercanos; `esquema_cromatico` monocromático, análogo o complementario según la dispersión de
  matices. En la v2 se añade como detalle el nombre de los colores dominantes (nombres fijos en
  código, a definir al portar).
- **Aplicabilidad del color:** `RATIO_CROMATICO_MIN` = 0,17 (fracción de píxeles cromáticos). Se
  queda en código en la v2 (κ 0,91).
- La clave, que en la v1 solo se leía de `media_L` (< 50 baja, > 50 alta), pasa a tener tres
  etiquetas (**baja / media / alta**) con umbrales de la recalibración (ver `metricas.md`).
