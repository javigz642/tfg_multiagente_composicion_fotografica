# Herramientas de visión

> Fichero de contexto adicional: cómo calcula cada herramienta, lo que hereda de la v1 y lo que
> cambia en la v2. **Qué publica** cada una (métricas, evidencia y contrato) está en
> `metricas.md`. El código de la v1 está en
> `../tfg_multiagente_fotografia_UAH/src/tfg_multiagente_fotografia/tools/`.

Todas trabajan sobre la imagen reescalada de forma **uniforme** a un lado mayor fijo
(`LADO_MAYOR_TRABAJO`), publican sus métricas con el contrato común y su evidencia, y guardan una
imagen de verificación.

## Detección de cajas (`tools/deteccion.py`) — portada (2026-12-03)

- **v1** (`shared_perception_tool.py`): YOLO11m elige la caja de **más confianza** si supera
  0,75; si no, el blob mayor del mapa de saliencia espectral (Otsu). Publicaba `bbox`, `fuente`
  (yolo, saliencia o sin_sujeto_claro) y el mapa de saliencia.
- **v2:** YOLO publica **todas** las cajas con confianza ≥ `CONFIANZA_MIN` = **0,20**,
  numeradas y dibujadas sobre la foto para el triaje. El sujeto lo elige el VLM entre esas
  cajas; si no tiene caja, no se mide (límite declarado, ver `patronesSistema.md`). La
  saliencia queda solo para el equilibrio visual: deja de ser la alternativa para el sujeto.
- **YOLO es un proponedor de regiones** (2026-12-03): importa dónde pone la caja, no cómo la
  llama. La clase no se usa para medir (SAM solo recibe las coordenadas) y **no se dibuja en la
  imagen del triaje**: una clase equivocada («cow» sobre un caballo) podría confundir al VLM.
  Clase y confianza quedan en la evidencia. Al sujeto lo nombra el VLM (`descripcion`).
- **Decisiones de cálculo** (aprobadas por el usuario):
  1. Sobre la imagen de trabajo (1024 px); la v1 pasaba la original. Las cajas quedan en el
     mismo espacio que SAM, sin la conversión `rect_desde_bbox` de la v1.
  2. En **CPU**. El motivo inicial (las cajas van a SAM y entre CPU y GPU cambian decimales) ya
     no vale con el criterio de reproducibilidad del 2026-12-04; el que vale es el medido ese
     día: en MPS da las mismas cajas en las 100 fotos de calibración y no es más rápido (9,2 s
     frente a 8,3 s).
  3. **Supresión de solapes sin mirar la clase** (`agnostic_nms=True`). Por defecto ultralytics
     solo suprime solapes entre cajas de la misma clase. Medido en calibración con 0,20: sin
     ella, 5 de las 100 fotos tendrían el mismo objeto dos veces con otra clase (f021 cow/horse,
     f057 bird/dog, f072 toothbrush/cup/scissors, f116 banana/orange, f167 bottle/vase).
  4. `IOU_NMS` = 0,5 y `LADO_ENTRADA_YOLO` = 640 fijados en el código (son los valores por
     defecto de ultralytics 8.4.219), para que no cambien en silencio con otra versión.
  5. Numeradas **de izquierda a derecha** (borde izquierdo y, si coincide, el superior), no por
     confianza: el número no le dice al VLM cuál es la caja más segura.
  6. Sin filtro por tamaño de caja: un sujeto pequeño en un encuadre grande es justo el caso de
     mucho espacio negativo.
- **Umbral** (`experimentos/umbral_yolo.py`, 2026-12-03). Criterio fijado antes de ejecutarlo:
  el umbral más bajo de {0,10; 0,15; 0,20; 0,25} con el P90 de cajas por foto ≤ 10 en las 100
  fotos de calibración. El 10 es una estimación de lo que se lee bien a 1024 px, no viene de
  la literatura.

  | Umbral | Mediana | P90 | Máximo | Fotos sin cajas | Cumple |
  |---|---|---|---|---|---|
  | 0,10 | 1 | 12,1 | 62 | 22 | No |
  | 0,15 | 1 | 10,1 | 34 | 24 | No |
  | **0,20** | 1 | 9,0 | 20 | 24 | **Sí** |
  | 0,25 | 1 | 7,1 | 19 | 27 | Sí |

  Con 0,15 el P90 queda en 10,1 y el criterio no se relaja. Con 0,20, 7 fotos pasan de 10
  cajas (f007, f019, f040, f104, f144, f175 y f188, un rebaño con 20); en la imagen del triaje
  los números se siguen leyendo.
- **Coordenadas** como fracción del ancho y del alto (`x1, y1, x2, y2`): valen igual para la
  original y para la de trabajo, y son lo que se guarda al anotar la calibración.
- **Estructura:** `cargar_detector` (fallo ruidoso si faltan los pesos: ultralytics los
  descargaría) y `detector()`, `predecir(img, confianza_min) -> list[CajaYolo]` (en píxeles),
  `numerar` y `detectar_cajas(ruta) -> Deteccion` (cajas, `confianza_min`, dimensiones de la
  original y las tres rutas). No publica métricas.
- **Tres imágenes** en `outputs/verificacion/deteccion/`, todas a 1024 px:
  `<foto>_limpia.png`, la imagen de trabajo sin marcas (primera imagen del triaje; añadida el
  2026-12-04, idéntica a la de trabajo en las 100 fotos de calibración); `<foto>_cajas.png`,
  la segunda del triaje (trazo fino y número sobre un recuadro del color de la caja, sin
  ningún texto más), y `<foto>_deteccion.png`, la de verificación (con clase y confianza; con
  muchas cajas las etiquetas se solapan). Colores por turnos (cian, magenta, amarillo, verde,
  naranja).

## Saliencia y equilibrio (`tools/saliencia.py`) — portada (2026-12-02)

- Cálculo de la v1 (repartido entre `shared_perception_tool.py` y
  `composicion_espacial_tool.py`): residuo espectral de OpenCV (`cv2.saliency`, Hou y Zhang,
  2007), centro de masa por momentos y `d_equilibrio` = distancia al centro / diagonal.
- **Cambios de la v2** (aprobados por el usuario):
  1. Se calcula sobre la imagen de trabajo (1024 px), no sobre la original.
  2. El mapa queda en coma flotante en memoria; la v1 lo guardaba como PNG de 8 bits y lo
     volvía a leer.
  3. Desaparecen el blob de Otsu, el centroide de saliencia y la caja de emergencia: la
     saliencia ya no busca el sujeto.
  4. `detalle`: la dirección del desplazamiento en 8 sectores de 45° («hacia arriba a la
     derecha»), solo si no sale «equilibrado». Un ángulo en el límite va al sector siguiente.
  5. Guarda nueva: una imagen uniforme lanza error. El mapa se normaliza a [0, 1] y sin
     variación es ruido (gris → 0,0007; negro → 0,477). La guarda de la v1 (`m00 == 0`) ya no
     salta nunca con un mapa normalizado; se conserva en `centro_de_masa`.
- **Diferencia con el cálculo de la v1** en las 100 fotos de calibración (medida antes de
  portar): media 0,004 y máxima 0,014; la cuantización a 8 bits explica 0,0013 de media y el
  resto, la resolución. Con la escala provisional, 5 fotos cambian de etiqueta, todas cerca de
  un umbral. La escala se recalibra con el cálculo nuevo. Valores v2: P10 0,012, mediana 0,053,
  P90 0,114, máximo 0,163.
- **Estructura:** `comprobar_variacion` (guarda), `mapa_saliencia`, `centro_de_masa`,
  `distancia_al_centro`, `direccion` (ángulo con la y invertida y sector de 45°),
  `medir_equilibrio` y `analizar_saliencia(ruta) -> InformeHerramienta`.
- Evidencia: `EvidenciaSaliencia` (dimensiones de la original y centro de masa como fracción).
  Verificación (`outputs/verificacion/saliencia/`): mapa de calor sobre la foto, centro del
  encuadre, centro de masa y la línea entre los dos.
- **Primeros datos en calibración** (100 fotos, escala provisional): 17 equilibrado, 81 algo
  desplazado y 2 desplazado. Las direcciones más frecuentes son «hacia abajo» (25) y «hacia
  arriba» (21). Es solo una descripción: no se ha tocado nada a partir de ella.

## Clasificador de contexto y pesos W (`tools/contexto.py`) — portado (2026-12-03)

- ResNet18 ajustada con *fine-tuning* sobre EVA. Clases: `animal`, `arquitectura`, `paisaje`,
  `producto-still_life`, `retrato-humano`; **"otro"** si la confianza es menor que 0,85
  (`umbral.json`; una confianza igual se acepta). F1 mínima 0,77 en EVA.
- **Sin Grad-CAM** (2026-12-03): en la v2 nadie consume el mapa (el agente visual ve la foto y
  el técnico no ve imágenes), y la dependencia `grad-cam` arrastra `opencv-python`. El análisis
  de las confusiones con Grad-CAM ya está hecho en el entrenamiento y sigue describiendo esta
  red, porque los pesos son los mismos.
- **Lectura con `cargar_imagen`** (2026-12-03), como el resto de herramientas, y después el
  preprocesado del entrenamiento sin tocar: lado corto a 256, recorte central de 224 y
  normalización de ImageNet. Motivo: PIL no aplica la orientación EXIF y OpenCV sí, así que con
  PIL una foto vertical de móvil llegaba tumbada a la CNN. En las 100 fotos de calibración, PIL
  y OpenCV leen píxeles idénticos, y la CNN da **probabilidades idénticas** con las dos
  lecturas. Desaparecen la decodificación reducida (> 40 MP) y el límite de 400 MP de la v1: los
  sustituye el límite de la entrada. El preprocesado usa las transformaciones de torchvision y
  no se reimplementa a mano: una versión a mano (con `Image.resize`, que interpola en bicúbico,
  y redondeo propio) cambiaba la etiqueta de 6 de las 100 fotos de calibración y movía una
  probabilidad hasta 0,20.
- **Límite de 80 MP a la entrada del Flow** (`comprobar_tamano` en `main.py`, 2026-12-03):
  cubre las cámaras habituales (hasta 61 MP) y queda por debajo del aviso de PIL (89 MP). Solo
  lee la cabecera. Por encima de unos 179 MP PIL no abre ni la cabecera
  (`DecompressionBombError`) y se da el mismo mensaje. También rechaza un fichero que no es una
  imagen.
- No publica métricas ni guarda imagen de verificación: devuelve `Contexto` (etiqueta,
  confianza, fila de W y, como evidencia, las 5 probabilidades y el umbral).
- **Estructura:** `cargar_clases` (los índices de `class_to_idx.json` deben ser 0…n − 1 y
  ninguna clase puede llamarse "otro") y `cargar_umbral` (entre 0 y 1), `construir_red`,
  `clasificador()` (se carga una vez, la primera vez que se usa), `cargar_pesos` y
  `pesos_vigentes()`, `preparar_imagen`, `calcular_probabilidades`, `decidir_etiqueta` y
  `clasificar_contexto(ruta) -> Contexto`.
- **W** (`parametros/pesos_contextuales.json`): mismas cifras, con la columna
  `espacio_aislamiento_sujeto` renombrada a `espacio_aislamiento`. La guarda de `cargar_pesos`
  comprueba que las columnas son `Dimension` en el mismo orden, que las filas son las clases de
  la red más "otro" y que cada fila tiene 4 pesos en [0, 1] que suman 1. Los pesos son una
  hipótesis de diseño (Freeman, Präkel): defenderlos con análisis de sensibilidad.
- **Fila de paisaje sin tocar** (2026-12-03): W solo ordena las dimensiones, y líneas (0,19) ya
  es el menor peso de la fila. Bajarlo no cambia ningún orden, y sin perspectiva la dimensión no
  tiene hechos y no aparece.
- La fila "otro" es uniforme: al ordenar por W en consolidar (fase 2) hará falta un desempate
  fijo, por el orden de `Dimension`.
- **Primeros datos en calibración** (100 fotos): 23 otro, 18 arquitectura, 17 retrato-humano,
  16 paisaje, 14 animal y 12 producto. Dos fotos quedan a menos de 0,02 del umbral (f085 y
  f123). Es solo una descripción: no se ha tocado nada a partir de ella.

## Sujetos (`tools/sujetos.py`) — portada (2026-12-04)

Une lo que en la v1 hacían `composicion_espacial_tool.py` (tercios y centro, anclados al centro
de la caja) y `espacio_aislamiento_tool.py` (SAM con una caja, espacio negativo y
`ratio_nitidez`). `d_equilibrio` ya está en `saliencia.py`.

- **Un solo módulo:** las 4 métricas (`d_tercios`, `d_centro`, `separacion_detalle` por sujeto;
  `espacio_negativo` global) salen de las mismas máscaras y de una sola pasada de SAM.
- **Entrada independiente del triaje:** `analizar_sujetos(ruta, sujetos: list[SujetoAMedir])`,
  de 1 a 3 sujetos; cada uno con `cajas: list[CajaFraccion]` (esquinas como fracción; `[]` si no
  tiene caja) y `descripcion`. Sirve igual con la anotación de calibración (que guarda
  coordenadas) que con el triaje. **La organización no entra:** único, grupo y varios se miden
  con el mismo código; en ninguno y patrón la herramienta no se llama.
- **SAM caja a caja con el embedding calculado una vez** (`SAM2Predictor.set_image` y una
  petición por caja): lo que sale de una caja no depende de qué otras se elijan, y cuesta lo
  mismo que pasarlas todas juntas. (En lote, el score solo cambiaba en el séptimo decimal: sin
  efecto práctico.) El predictor necesita los parámetros que pone el envoltorio `SAM`
  (`imgsz=1024`, `retina_masks=True`); sin ellos las máscaras salen muy distintas.
- `conf=0.0` (por defecto ultralytics descarta en silencio las máscaras con score < 0,25) y CPU:
  con PyTorch 2.6, SAM no funciona en MPS (`grid_sample` con borde "border", que ultralytics
  usa al reescalar la máscara según las proporciones de la foto; el respaldo a CPU de PyTorch
  no lo evita). El embedding tarda 0,9 s por foto en CPU (2026-12-04).
  `cargar_segmentador` falla de forma ruidosa si faltan los pesos (la v1 los descargaba sola).
- **Fiabilidad de una máscara** (recalibrada el 2026-12-04; ver `metricas.md`): score ≥ 0,92
  y relleno (área de la máscara / área de su caja, contando lo que se sale) ≥ 0,20, **sin
  tope**: el de 0,95 heredado rechazaba primeros planos que llenan su caja. Un sujeto es
  fiable si tiene caja y lo son **todas** sus máscaras: la tolerancia del 10 % de la unión no
  se adoptó en la recalibración (solo recuperaba un grupo marcado incorrecto).
- **Colocación:** ancla = **centroide de la máscara** del sujeto (de la unión, en un grupo). Desaparecen
  `patron_dominante` y `margen_patron` (`patron_dominante` nunca podía decir "ninguno"). El
  detalle de `d_tercios` («punto fuerte superior izquierdo»…) solo si no sale «lejos»: con un
  sujeto centrado, los cuatro puntos están casi a la misma distancia y nombrar uno sería ruido
  (mismo criterio que la dirección en saliencia). `d_centro` reutiliza `distancia_al_centro`
  de `saliencia.py`.
- **Espacio negativo:** 100 · (1 − cobertura de la unión de todos los sujetos); válido solo si
  todos los sujetos son fiables.
- **Separación frente al fondo común:** el fondo es lo que no es ningún sujeto, así que en
  «varios» un sujeto no cuenta como fondo de otro. La zona de un sujeto sin caja sí cuenta como
  fondo (no hay máscara con que apartarla). Se conservan el margen erosionado (1 % del lado
  menor, núcleo cuadrado, sin margen si vacía una región), el Laplaciano con núcleo de 3 × 3 en
  coma flotante. `VAR_LAPLACIANO_MIN` pasa de 2594 (v1, sensibilidad del 20 %; solo dejaba
  pasar el 9 % de los sujetos) a **101**, un suelo de ruido recalibrado (P10 en calibración,
  2026-12-04). El caso de varianza total nula desaparece: queda por debajo de la textura
  mínima.
- **Motivos** (los escribe el código, con la descripción entre paréntesis): sin caja («El
  detector no reconoce este tipo de sujeto (el faro)…»), máscara no fiable («No se pudo recortar
  con fiabilidad la silueta del sujeto (…)»), sin textura y sin fondo.
- **Evidencia:** por caja, score, relleno y fiable; por sujeto, cobertura, ancla, punto fuerte
  más cercano y varianzas. Se calcula **aunque la máscara no sea fiable** (sus métricas no se
  publican): sirve para decidir la tolerancia de los grupos en la recalibración.
- **Verificación** (`outputs/verificacion/sujetos/`): rejilla de tercios y puntos fuertes en
  gris; por sujeto, en su color, sus cajas con la etiqueta `s1`…, el contorno de la máscara, el
  ancla y la línea al punto fuerte; línea blanca al centro; resumen de máscaras fiables y citas.
  Primitiva nueva `contorno` en `verificacion.py`.
- **Estructura:** carga y segmentación (`cargar_segmentador`, `segmentador`, `segmentar`,
  `a_pixeles`); núcleo del cálculo (`relleno_caja`, `mascara_fiable`, `union_mascaras`,
  `centroide`, `punto_fuerte_mas_cercano`, `porcentaje_espacio_negativo`,
  `varianzas_detalle` con `erosionar`, `indice_separacion`); métricas (`motivo_sujeto`,
  `medir_tercios`, `medir_separacion`, `evaluar_cajas`, `medir_sujeto`,
  `medir_espacio_negativo`); `analizar_sujetos` y la verificación.
- **Tests** (`tests/test_sujetos.py`): 67 rápidos (núcleo con máscaras sintéticas, y la
  herramienta con un SAM falso que devuelve la elipse inscrita en cada caja; 17
  implementaciones equivocadas del núcleo las detecta algún test) y 200 de integración (cada
  una de las 3 primeras cajas de YOLO como sujeto, dos veces para el determinismo, y todas las
  cajas como un grupo).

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
5. ~~*Opcional:* traducir el punto de fuga a composición~~ (en qué tercio cae, dentro o fuera
   del encuadre, distancia al sujeto = líneas guía). **No se hace** (2026-12-01): sería una
   métrica nueva con ficha y escala, y la distancia al sujeto depende de SAM. Va a trabajo
   futuro.

**Portada en `tools/lineas.py` (2026-12-02).** El pipeline se reparte en funciones pequeñas:
detección (`detectar_segmentos`, `angulos_grados`, `filtrar_fuga`), geometría (`dif_angular`,
`preparar_segmentos`) y consenso (`hipotesis_fuga`, `votar`, `elegir_ganadora`), que une
`estimar_punto_fuga`. Además: constantes, modelo nulo con su guarda, `medir_convergencia`,
`EvidenciaLineas`, `analizar_lineas` y la verificación.
- La votación de la v1 (una función) se parte en hipótesis, votación y elección de la ganadora.
  Comprobado que da **exactamente el mismo número de líneas, score, inliers y punto de fuga que
  el estimador de la v1 en las 100 fotos de calibración**: el modelo nulo sigue valiendo. En
  calibración salen 44 medidas válidas (17 débil, 22 clara, 5 fuerte; escalas provisionales) y
  56 no medidas.
- Las hipótesis se ordenan con `argsort(kind="stable")`. En la v1 no era estable, pero en
  calibración no cambia nada.
- `DISTANCIA_MIN_VOTO` (0,01 de la diagonal: una línea no vota por un punto encima de sí
  misma) era un número suelto en la v1. No está en los parámetros del JSON, pero también forma
  parte del estimador simulado.
- `modelo_nulo_fuga.json` copiado con las mismas cifras y parámetros; solo se reescribe el
  texto de `justificacion`.
- Evidencia: recuentos (`n_lineas`, `n_lineas_fuga`, `n_inliers`), `score`, `score_nulo` y
  `punto_fuga` como fracción del ancho y del alto. Se publica siempre que haya hipótesis:
  ningún agente cita la evidencia.
- **Defecto heredado, corregido** (2026-12-01): el JSON guarda `score_nulo` con 4 decimales, así
  que en 9 nodos de la rejilla (n = 7, 11, 13, 14, 17, 18, 30, 160 y 240) un score igual al
  azar (4/7 = 0,571429 frente a 0,5714) pasaba la comparación estricta. Ahora
  `medir_convergencia` compara `round(score, DECIMALES_NULO) > score_nulo` (`DECIMALES_NULO` =
  4), y la guarda de la tabla comprueba que no tiene más decimales. En calibración afectaba a 3
  fotos (f129, f166 y f198, con fuerza ≈ 1,0001 «débil»), que pasan a «no medida».

## Luz y tono (`tools/luz_tono.py`) — portada (2026-12-01)

- **Exposición:** `luminosidad_media` y `contraste` (en la v1, `media_L` y `std_L`) del canal L
  de CIELAB en [0, 100]; `recorte_sombras` (L < 5) y `recorte_luces` (L > 95).
  **Cambio de la v2:** la conversión a CIELAB se hace en coma flotante (la v1 la hacía en 8 bits
  y reescalaba por 255): L* sale directamente en [0, 100], sin el escalón de 0,4. Aplica la gamma
  de sRGB (gris 128 → L* 53,6).
- **Color:** k-means (k = 5) sobre píxeles con saturación y valor ≥ 0,15; fusión de matices
  cercanos; `esquema_cromatico` monocromático, análogo o complementario según la dispersión de
  matices. **Todo el cálculo del color se porta sin tocar** (filtro, k-means sobre el círculo
  unidad ponderado por S × V, submuestreo de paso fijo, fusión a 15°, peso mínimo 0,05, redondeo
  del matiz a 1 decimal y cortes 30° / 60° / 180° ± 30°): con él se calibraron
  `RATIO_CROMATICO_MIN` y los cortes. El HSV sigue en 8 bits.
- **Nombres de los colores** (detalle de `esquema_cromatico`): 12 sectores de 30° centrados en
  0°, 30°, 60°… (rojo, naranja, amarillo, verde lima, verde, verde azulado, cian, azul celeste,
  azul, violeta, magenta, rosa). Un matiz en el límite va al sector siguiente. Se escriben de más
  a menos peso y sin repetir («naranja y azul»). **Límite declarado:** solo nombran el matiz, así
  que marrones y tonos de piel salen «naranja».
- **Aplicabilidad del color:** `RATIO_CROMATICO_MIN` = 0,17 (fracción de píxeles cromáticos). Se
  queda en código en la v2 (κ 0,91). Si no se alcanza, k-means no se ejecuta y
  `esquema_cromatico` **no se publica** (no es `no_medida()`: la regla no aplica). La evidencia
  lleva `color_suficiente`.
- La clave, que en la v1 solo se leía de `media_L` (< 50 baja, > 50 alta), pasa a tener tres
  etiquetas (**baja / media / alta**) con umbrales de la recalibración (ver `metricas.md`).
- **Estructura:** una función, `analizar_luz_tono(ruta) -> InformeHerramienta`; sin la clase
  `BaseTool` ni el *engine* de la v1, porque ningún agente llama a herramientas. Evidencia:
  `EvidenciaLuzTono` (dimensiones de la original, ratio cromático, `color_suficiente`, matices
  con sus pesos y spread). Desaparecen `valor_norm`, la adherencia, `confianza` y la etiqueta
  reservada `sin_color`.
- **Primeros datos en calibración** (100 fotos, escalas provisionales): 21 sin color suficiente;
  de las 79 con color, 33 complementario, 26 monocromático, 16 otro y 4 análogo; el color
  principal es «naranja» en 34. Es solo una descripción: no se ha tocado nada a partir de ella.

## Piezas comunes (`tools/imagen.py`, `tools/verificacion.py`)

- `imagen.py`: `LADO_MAYOR_TRABAJO` = 1024, `cargar_imagen` (BGR, falla si no se puede leer) y
  `reescalar` (uniforme, INTER_AREA, no amplía).
- `verificacion.py`: `CapaVerificacion` con rectángulo, texto sobre un panel oscuro y guardar
  (luz y tono), línea y punto (líneas) y etiqueta (detección: texto en negro sobre un recuadro
  de color, desplazado hacia dentro si no cabe). Las primitivas se añaden cuando las pide una
  herramienta. Guarda en `outputs/verificacion/<herramienta>/` y quita las tildes, porque la
  fuente de OpenCV solo dibuja ASCII.
