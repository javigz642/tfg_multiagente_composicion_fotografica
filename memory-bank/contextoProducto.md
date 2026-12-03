# Contexto del producto

## Por qué existe

Un modelo de visión y lenguaje (VLM) que critica una foto "a ojo" suena convincente pero no es
verificable: puede inventar lo que no está en la imagen y no hay cifra con la que comprobarlo.
Este sistema obliga a que la crítica se apoye en **medidas reproducibles** y separa con claridad
lo medido de lo que solo se percibe.

## Qué problemas de la v1 resuelve (y cuál no)

La v1 ya medía con herramientas clásicas, pero dejó tres fallos documentados que motivan la v2:

1. **Decidía la aplicabilidad con umbrales geométricos**, que fallan en las preguntas semánticas.
   Concordancia con la anotación humana (κ de Cohen, conjunto de calibración):

   | Condición | κ umbral (v1) | κ VLM (Gemini) |
   |---|---|---|
   | Convergencia (perspectiva) | 0,34 | 0,77 |
   | Color | **0,91** | 0,74 |
   | Espacio / nitidez / composición | 0,65–0,74 | 0,56–0,70 (empate práctico) |

   Lectura: el VLM gana en lo semántico, el umbral gana en lo fotométrico (color) y en lo que
   depende del sujeto hay empate. De ahí sale el reparto de decisiones de `patronesSistema.md`.
   Fuente: `../tfg_multiagente_fotografia_UAH/experimentos/resultados/aplicabilidad_vlm/`.
2. **Elegía mal el sujeto:** tomaba la caja de YOLO con más confianza, y en 11 de 61 fotos no era
   el protagonista. De las 10 fotos que recoge la anotación A2, 6 tenían varios elementos. La v2
   lo corrige: el VLM elige entre todas las cajas y admite grupos y varios sujetos.
3. **No veía sujetos fuera de las 80 clases de COCO** (torres, faros, relojes, joyas). La v2 **no
   lo resuelve**: es un límite declarado (2026-11-28). En vez de medir otro objeto, informa de que
   el sujeto no se pudo medir. En la calibración de la v1 afectaba a 7 de las 66 fotos con sujeto:
   6 sin ninguna caja (YOLO11m con confianza ≥ 0,25; por ejemplo, un árbol aislado o una joya) y 1
   con caja, pero de otro objeto (el jarrón de una vela cuyo protagonista es el humo). Fuente:
   `experimentos/resultados/calibracion/medidas_calibracion.csv` y
   `experimentos/primera_campana/anotaciones/` de la v1.
   Lo que limita es la **caja**, no la clase (2026-12-03): la v2 no usa la clase de YOLO, así
   que un sujeto mal clasificado (un burro como «horse») se mide igual si su caja lo contiene
   entero.

## Cómo debe funcionar (visto desde fuera)

1. El usuario lanza el sistema con la ruta de una foto.
2. El sistema devuelve un informe con:
   - el contexto de la escena (animal, arquitectura, paisaje, producto, retrato u otro);
   - la **crítica medida**, ordenada por la importancia de cada dimensión en ese contexto, con
     cada cifra citada;
   - las reglas que aplican pero **no se pudieron medir**, con el motivo;
   - **observaciones visuales no medidas** (reglas que las herramientas no cubren), marcadas así;
   - imágenes de verificación de cada herramienta (líneas, máscaras, rejillas).

## Objetivos de experiencia

- Que un fotógrafo aficionado entienda la crítica sin saber qué es Hough o SAM.
- Que cualquier cifra del informe se pueda rastrear hasta la herramienta que la produjo.
- Que el sistema sea honesto sobre sus límites: callar o decir "no se pudo medir" antes que
  afirmar algo sin respaldo.

## Para quién

- **Usuario:** estudiante o aficionado a la fotografía que quiere una crítica razonada.
- **Evaluador:** el tribunal del TFG, que juzgará si la crítica es verificable y reproducible.
