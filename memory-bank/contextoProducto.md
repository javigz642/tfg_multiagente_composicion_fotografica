# Contexto del producto

## Por qué existe

Un modelo de visión y lenguaje (VLM) que critica una foto "a ojo" suena convincente pero no es
verificable: puede inventar lo que no está en la imagen y no hay cifra con la que comprobarlo.
Este sistema obliga a que la crítica se apoye en **medidas reproducibles** y separa con claridad
lo medido de lo que solo se percibe.

## Qué problemas de la v1 resuelve

La v1 ya medía con herramientas clásicas, pero dejó tres fallos documentados que motivan la v2:

1. **Decidía la aplicabilidad con umbrales geométricos**, que fallan en las preguntas semánticas.
   Concordancia con la anotación humana (κ de Cohen, conjunto de calibración):

   | Condición | κ umbral (v1) | κ VLM (Gemini) |
   |---|---|---|
   | Convergencia (perspectiva) | 0,34 | 0,77 |
   | Horizonte natural | 0,31 | 0,74 |
   | Color | **0,91** | 0,74 |
   | Espacio / nitidez / composición | 0,65–0,74 | 0,56–0,70 (empate práctico) |

   Lectura: el VLM gana en lo semántico, el umbral gana en lo fotométrico (color) y en lo que
   depende del sujeto hay empate. De ahí sale el reparto de decisiones de `patronesSistema.md`.
   Fuente: `../tfg_multiagente_fotografia_UAH/experimentos/resultados/aplicabilidad_vlm/`.
2. **Elegía mal el sujeto:** tomaba la caja de YOLO con más confianza, y en 11 de 61 fotos no era
   el protagonista.
3. **No veía sujetos fuera de las 80 clases de COCO** (torres, faros, relojes, joyas).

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
