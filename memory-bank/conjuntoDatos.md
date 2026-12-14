# Conjunto de datos

> Fichero de contexto adicional: cómo se construye el conjunto de calibración y test (decidido el
> 2026-12-01). La matriz de filas está en `data/matriz_seleccion.csv` y el script en
> `experimentos/conjunto_datos.py`.

## Tamaño: 200 fotos, 100 de calibración y 100 de test

- **Test (100).** El tamaño lo decide la precisión de κ en la fase 3. Para un κ ≈ 0,75, el
  intervalo del 95 % es de ± 0,20 con 40 fotos (como en la v1), ± 0,16 con 60 y ± 0,13 con 100.
  Con 100, el extremo inferior sigue siendo «sustancial» (≈ 0,62); más fotos estrechan poco el
  intervalo a cambio de mucha más anotación.
- **Calibración (100).** El tamaño lo deciden los subconjuntos, no el total: cada escala se fija
  con percentiles sobre las fotos en las que la métrica se calcula. Con menos de ~30 valores un
  percentil se mueve mucho al quitar o poner una foto.
- **Coste:** anotar calibración (organización, sujetos y perspectiva) ≈ 4–5 h; anotar el test en
  la fase 3 ≈ 8 h. La API de Gemini no limita (3 llamadas por foto con flash-lite).

## Diseño: 50 filas × 4 fotos, estratificado por fila

- La **matriz de selección** tiene 10 filas por contexto (animal, arquitectura, paisaje,
  producto, retrato). Cada fila describe un tipo de foto y lo que pone a prueba: las cinco
  organizaciones, con y sin perspectiva, clave baja y alta, recortes, blanco y negro, esquema
  complementario, colocación, espacio negativo, separación y casos trampa (sujeto que YOLO no
  detecta, objeto detectado que no es el protagonista).
- **Estratificar:** dentro de cada fila, un sorteo con semilla fija manda 2 fotos a calibración y
  2 a test. Los dos conjuntos tienen así la misma variedad. El contexto de cada foto es el de su
  fila (cómo se buscó), no el de la CNN: la CNN se aplica después y, si discrepa, es un resultado.
- **Recuento por filas** (en cada conjunto hay el doble de fotos): perspectiva 12, sujeto sin
  caja 4 (≈ 13 % de las fotos con sujeto; en la v1, 11 %), blanco y negro 4; organización
  ninguno 14, único 23, grupo 4, varios 4, patrón 5. Lo que pone a prueba cada fila es la
  **intención** de la búsqueda, no la anotación.
- **Límites que hay que declarar en la memoria:**
  - El conjunto está **diseñado para cubrir casos**, no para representar las fotos del mundo
    real. Los porcentajes globales no estiman la población y los resultados se dan también por
    tipo de caso.
  - Perspectiva (24 fotos de calibración) es el subconjunto más pequeño con escala.
  - Grupo y varios (8 cada uno) sirven para ver si la validez en grupo funciona, no para dar
    porcentajes precisos.
  - No hay filas de contexto «otro»: aparece cuando la CNN duda.

## Criterios de selección (todas las filas)

1. Fotografía real: nada de ilustraciones, renders ni montajes; sin texto superpuesto, marcas de
   agua ni marcos; sin efectos fuertes (doble exposición, tilt-shift).
2. Cumple la descripción de su fila de forma clara. Ante la duda, se descarta.
3. Se toma la **primera candidata que cumple**, en el orden de la API, y cada descarte se anota
   con su motivo. No se busca «la mejor foto»: así no se eligen las que favorecen al sistema.
4. Ninguna candidata pasa por las herramientas ni por el sistema para decidir.
5. Como mucho una foto por autor en cada fila y tres en total (dos fotos de una misma sesión en
   calibración y test serían casi la misma foto a los dos lados).
6. Excluidas las fotos de la v1 (`data/ids_excluidos.txt`): con ellas se ajustaron umbrales que
   se heredan (`RATIO_CROMATICO_MIN`; `VAR_LAPLACIANO_MIN` se recalibró después, el
   2026-12-04).
7. Sin fotos de pago (Unsplash+) y con lado mayor ≥ 2048 px en el original.
8. Licencia de Unsplash: descarga por el endpoint oficial y atribución guardada.
9. Las filas que no piden blanco y negro van **en color** (ni blanco y negro ni sepia): si no, la
   cantidad de fotos en las que el color no aplica dejaría de ser la que fija la matriz. Una foto
   gris en la que no se distingue si es color se descarta como dudosa, salvo en las filas que
   piden un sujeto sin color (PR02, blanco sobre blanco). Añadido al revisar la primera hoja
   (AN01), antes de elegir ninguna foto.
10. Cuando la fila pide una colocación («fuera del centro», «centrado»), se mira el sujeto en la
    miniatura; si la colocación es dudosa, se descarta.
11. En una fila, nunca dos fotos del mismo lugar (el mismo edificio desde otro ángulo), aunque
    sean de autores distintos: por la misma razón que el criterio 5. Añadido en AR07.

**Quién selecciona:** El usuario mira las candidatas de cada fila y el LLM
aplica estos criterios; el autor delega la elección. Cada
elegida y el motivo de cada descarte quedan en `data/seleccion.json`.

## Procedimiento (`experimentos/conjunto_datos.py`)

1. `buscar`: una búsqueda por consulta de la fila (30 resultados), guardada en disco; miniaturas
   del CDN (sin cuota) y hojas de contacto numeradas, con avisos automáticos (pago, excluida,
   tamaño). Si una consulta no da 4 fotos válidas, se añade otra a la fila de la matriz.
2. `elegir FILA "c1#3,c1#7,…" "descartes"`: anota en `data/seleccion.json` las elegidas (por su
   posición en la hoja) y el motivo de cada descarte anterior. En seis filas (AR05, PR02, PR06,
   PR08, RE02 y RE09) la primera consulta no daba 4 fotos válidas y se añadieron otras; quedan en
   la matriz, en orden.
3. `descargar`: dispara `download_location` (lo exige Unsplash) y baja la foto del CDN reducida a
   un lado mayor de 2048 px (el sistema trabaja a 1024).
4. `repartir` (una sola vez, con las 200 descargadas): sorteo dentro de cada fila con
   `SEMILLA = 2026`, nombres neutros `f001.jpg`…`f200.jpg` asignados barajando todas las fotos,
   copia a `data/calibracion/` o `data/test/` y `data/manifiesto.csv`.
5. `comprobar`: 200 fotos, 2 y 2 por fila, MD5, autores y exclusiones.

## Carpetas y nombres

```
data/
  matriz_seleccion.csv   # versionado: filas, qué pone a prueba, consultas
  seleccion.json         # versionado: elegidas y descartes de cada fila
  ids_excluidos.txt      # versionado: fotos que no pueden entrar
  manifiesto.csv         # versionado: una línea por foto (atribución, conjunto, fila, MD5)
  cajas_calibracion.json      # versionado: cajas de YOLO de cada foto de calibración
  anotacion_calibracion.xlsx  # versionado: hoja de sujetos (anotación en bruto)
  anotacion_mascaras.xlsx     # versionado: hoja de máscaras (anotación en bruto)
  propuesta_sujetos.json      # versionado: sujetos propuestos por el usuario antes de la revisión
  anotacion_calibracion.json  # versionado: anotación validada, la que lee la recalibración
  recalibracion.json          # versionado: medidas de calibración y cada decisión de la recalibración
  calibracion/fNNN.jpg   # no versionado
  test/fNNN.jpg          # no versionado; cerrado hasta la fase 3
  _seleccion/            # no versionado: búsquedas, miniaturas, hojas y descargas
```

Los nombres son **neutros**: ni el contexto ni la fila aparecen en el nombre, para que la
anotación sea ciega (el anotador no sabe qué se buscó) y para que nunca llegue esa información al
VLM. Al anotar no se mira el manifiesto.

## Test cerrado

Hasta la fase 3, las fotos de `data/test/` no se anotan, no se pasan por ninguna herramienta ni
por el sistema y no se usan en tests. Los tests de integración usan solo fotos de calibración.

## Anotación de calibración (en la fase 1, después de portar YOLO)

Por cada foto de calibración, el usuario marca:
- la **organización** (con los criterios escritos antes de anotar);
- los **sujetos**, eligiendo entre las cajas de YOLO o «sin caja», y guardando sus coordenadas.
  Las cajas son las de `tools/deteccion.py` (confianza ≥ 0,20), sobre la misma imagen numerada
  que verá el triaje, y las coordenadas van como fracción del ancho y del alto;
- **hay perspectiva: sí/no**, para calibrar `fuerza_convergencia` solo donde aplica
  (2026-12-01);
- **máscara correcta: sí/no** de cada sujeto con caja, mirando su máscara de SAM (2026-12-04):
  con esa marca se fijan los umbrales de fiabilidad (score y relleno) y la tolerancia de los
  grupos en la recalibración.

**Anotador:** el usuario, único anotador (decisión del 2026-11-26, aprobada por la tutora).

### Guía de anotación (fijada el 2026-12-04)

Fijada antes de anotar ninguna foto; no se cambia después de ver resultados. El mismo texto
pasará al prompt del triaje (fase 2), para que el sistema y la anotación usen las mismas
definiciones.

**Protagonista:** el elemento que la foto convierte en tema (por tamaño, foco, posición o
contraste) y que se podría recortar de su fondo.

**Organización** (se decide mirando la foto limpia, sin las cajas):

| Valor | Cuándo |
|---|---|
| ninguno | No hay protagonista recortable: paisaje abierto, fachada o interior entero, textura. Una persona pequeña que no es el tema no cuenta |
| unico | Un solo protagonista |
| grupo | Varios elementos que se leen como una unidad (una pareja, una familia posando, un rebaño compacto): se describiría dónde están «ellos» |
| varios | 2 o 3 protagonistas separados: se describiría dónde está cada uno |
| patron | El tema es la repetición, o hay más de 3 protagonistas separados sin unidad |

**Sujetos** (con la imagen de las cajas numeradas):
- Una caja vale si contiene al sujeto **entero o casi**: lo que se sale no cambiaría dónde está
  el sujeto ni cuánto ocupa. Si ninguna cumple, el sujeto va **sin caja**. Nunca se anota la
  caja de otro objeto ni la de una parte del sujeto.
- **Grupo:** una caja por miembro. Si el detector no ve miembros que cambiarían dónde está el
  grupo o cuánto ocupa (los estorninos de f007, las ovejas del fondo de f188), la organización
  sigue siendo «grupo», pero el sujeto va sin caja: un grupo parcial no se mide como si fuera
  el grupo.
- Si dos cajas cubren al mismo sujeto, se elige la que lo contiene entero con menos sobrante
  (aclaración del 2026-12-04).
- **Descripción:** corta y con artículo («el perro», «la pareja»); en «varios», que distinga a
  cada sujeto. Sin posiciones («a la izquierda») ni valoraciones («bien centrado»): la usa el
  agente técnico y la posición la calcula el código (aclaración del 2026-12-04).
- **Papel:** solo en «varios» (principal o secundario), con al menos un principal; si dos pesan
  lo mismo, los dos son principales (aclaración del 2026-12-04). En «unico» y «grupo» es
  principal.

**Hay perspectiva** (definición de la v1, con la que se midió el κ 0,77 del VLM): ¿la
profundidad se organiza con líneas que convergen hacia un punto, visible o no? **Sí:** calles,
pasillos, vías, fachadas en escorzo. **No:** escena plana, líneas paralelas al plano de la foto
o profundidad sugerida solo por tamaños o por la atmósfera. Se juzga la foto entera, no solo el
sujeto. Un camino o una carretera curvos son «no» aunque se estrechen al fondo: la regla habla
de líneas rectas (aclaración del 2026-12-04).

**Máscara correcta** (una por sujeto con caja; en un grupo se juzga la unión): **sí** si el
contorno rodea al sujeto y solo le falta o le sobra algo pequeño en los bordes (pelo, patas
finas, sombra); **no** si le falta o le sobra una parte importante. La imagen que se mira solo
lleva la caja y el contorno, sin el score ni la fiabilidad que calcula el sistema: es lo que se
calibra con esta marca.

**Sin «dudoso»:** todas las respuestas son sí o no, y cada foto tiene un campo de notas libres,
solo descriptivo. Así nadie decide después qué fotos se excluyen.

### Procedimiento (`experimentos/anotar.py`; antes `anotar_calibracion.py`)

El usuario solo anota, en dos hojas de cálculo con las imágenes **dentro** de cada fila y
listas desplegables; los scripts los ejecuta el asistente cuando el usuario avisa:

1. `preparar`: detecta las cajas de las 100 fotos, guarda la detección en
   `data/cajas_calibracion.json` (números, coordenadas, clase y confianza) y crea la hoja de
   sujetos (`data/anotacion_calibracion.xlsx`, unos 20 MB) con la foto limpia y la de las cajas
   de cada foto, a 1024 px para que los números se lean al ampliar.
2. **Primera pasada** (usuario): organización y perspectiva con la foto limpia; después, los
   sujetos con la imagen de las cajas. El orden de las columnas marca el de la anotación, pero
   en una hoja de cálculo depende de la disciplina del anotador (en la terminal lo habría
   impuesto el script).
3. `segmentar`: comprueba que todas las filas están anotadas y son coherentes (la tabla de
   `patronesSistema.md`); si no, lista lo que hay que corregir. Si todo está bien, ejecuta SAM
   con los sujetos anotados y crea la hoja de máscaras (`data/anotacion_mascaras.xlsx`): una fila
   por sujeto con caja, con la imagen de su máscara (copia en `outputs/verificacion/anotacion/`).
4. **Segunda pasada** (usuario): «máscara correcta» de cada fila de la hoja de máscaras.
5. `importar`: valida las dos hojas (y que la de máscaras corresponde a la de sujetos), pasa los
   números de caja a coordenadas con `cajas_calibracion.json` y escribe
   `data/anotacion_calibracion.json`, el que lee la recalibración.

Ningún script escribe en una hoja después de crearla ni sobrescribe una que ya existe. Se
versionan las dos hojas (anotación en bruto) y los dos JSON. openpyxl, con el que se crean y
leen las hojas, ya lo instala CrewAI: no se declara en el `pyproject.toml` (decisión del
usuario).

## Variantes degradadas

No se generan ni se guardan ahora (2026-12-01). Son transformaciones deterministas que se
rehacen desde el original; dentro de la calibración falsearían los percentiles. Los tests de
cada herramienta las generan al vuelo (por ejemplo, desaturar una foto de calibración), y su uso
como experimento se decide con los criterios de la fase 3.
