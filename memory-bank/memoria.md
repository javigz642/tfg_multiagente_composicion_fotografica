# Memoria del TFG (fase 4)

> Fichero de contexto adicional: la **estructura de la memoria**, aprobada por el usuario el
> 2026-12-26, qué se aprovecha de la memoria de la v1 y cómo se escribe. Los datos no se copian
> aquí: cada apartado dice de qué fichero salen.

## Decisión

La memoria se escribe **en un Word nuevo**, y a él se trasplanta lo que sirve de la memoria de la
v1 (`TFG-Aux.pdf`, 105 páginas; el Word es `TFG-EdisonJavierTayanGualoto_Aux.docx`, en la raíz de
la v1, solo de lectura). No se edita la antigua: su esqueleto (tres niveles, seis agentes, doble
autoría) ya no existe. Contando palabras, cerca de una cuarta parte se reutiliza casi igual, otra
cuarta parte se adapta y la mitad se elimina.

La v1 aparece solo en 3.1 y 3.2, como **primera iteración** del trabajo. No hay comparación formal
entre las dos (fuera del alcance).

## Requisitos de la EPS

Normativa de TFG de la EPS, revisada en Junta de Escuela el 2026-06-05 (consultada el 2026-12-26):
https://escuelapolitecnica.uah.es/export/sites/politecnica/es/.galleries/escuela/NormativaEspecificaTFGEPS_5jun26.pdf

- **Anexo II (estructura recomendada):** índice; resumen en español y en inglés, 100 palabras cada
  uno como máximo; resumen extendido, 4 páginas como máximo; glosario; introducción con los
  objetivos; base teórica; descripción experimental, diseño y resultados; conclusiones y trabajo
  futuro; anexos (planos y diagramas, pliego de condiciones en su caso, presupuesto, manual).
  Las palabras clave son obligatorias. A4, preparado para doble cara. No fija extensión máxima.
- **Anexo I:** modelo de cubierta y tapa trasera.
- **Rúbricas:** valoran la planificación y la justificación de las desviaciones (CE9: apartado
  3.6), el manejo de reglamentos y normativa (CE3: anexo B), que la memoria coincida con el trabajo
  hecho (CE16) y que las fuentes estén bien referenciadas (CE15).
- La plantilla del anteproyecto (Anexo IV) prefiere el estilo de citas del IEEE: se usa también en
  la memoria.

## Índice aprobado

**[R]** reutilizar de la v1, **[A]** adaptar, **[N]** nuevo.

**Preliminares:** índice, resumen y *abstract*, palabras clave y resumen extendido [N]; glosario [A].

| Apartado | Origen | De dónde sale |
|---|---|---|
| **1. Introducción** | | |
| 1.1 Contexto y motivación | R | v1 1.1 |
| 1.2 El problema: críticas que no se pueden comprobar | R | v1 1.2 |
| 1.3 Propuesta y preguntas de trabajo | N | `contextoProducto.md` |
| 1.4 Objetivos | A | v1 1.4, anteproyecto y `resumenProyecto.md` |
| 1.5 Alcance y límites | A | `resumenProyecto.md` |
| 1.6 Estructura de la memoria | N | Este índice |
| **2. Fundamentos teóricos y estado del arte** | | |
| 2.1 Composición fotográfica | R | v1 2.1.1 |
| 2.2 De la imagen a descriptores: bordes, rectas, punto de fuga y saliencia | R | v1 2.1.2 (sin GrabCut) |
| 2.3 Luz y color | R | v1 2.1.3 |
| 2.4 Modelos aprendidos: clasificación, detección y segmentación | A | v1 2.1.4; añadir YOLO y SAM |
| 2.5 Modelos de visión y lenguaje, y sistemas multiagente | A | v1 2.3.2 y 2.3.3; añadir VLM, salidas estructuradas y cajas numeradas (Set-of-Mark) |
| 2.6 Evaluación estética computacional | R | v1 2.2 y 2.3.1 |
| 2.7 Posicionamiento | A | v1 2.3.4 |
| **3. Metodología y desarrollo del proyecto** | | |
| 3.1 Desarrollo en dos iteraciones | N | Historial de los dos repositorios |
| 3.2 Qué enseñó el primer prototipo | N | `contextoProducto.md` (tabla de κ) y la nota del capítulo 10 de la v1 |
| 3.3 Principios de diseño | A | v1 3.2 y `patronesSistema.md` |
| 3.4 Conjuntos de calibración y test | N | `conjuntoDatos.md` |
| 3.5 Anotación de referencia | N | `conjuntoDatos.md` y `evaluacion.md` |
| 3.6 Planificación y desviaciones respecto al anteproyecto | N | Anteproyecto y `progreso.md` |
| **4. Arquitectura del sistema** | | |
| 4.1 Visión general: el Flow | N | `patronesSistema.md`; figura `docs/diagramas/arquitectura.svg` |
| 4.2 Quién decide qué: código, CNN y VLM | N | `patronesSistema.md` |
| 4.3 Aplicable frente a medible | N | `patronesSistema.md` |
| 4.4 Contrato y catálogo de las 11 métricas | N | `metricas.md` |
| 4.5 Pesos contextuales W | R | v1 4.6 |
| 4.6 Tecnologías y reproducibilidad | A | `contextoTecnico.md` |
| **5. Herramientas de visión artificial** | | |
| 5.1 Clasificador de contexto, con sus resultados en EVA | R | v1 5.1 y 9.1; integración, `herramientas.md` |
| 5.2 Detección de candidatos a sujeto (YOLO) | N | `herramientas.md` |
| 5.3 Segmentación y medidas del sujeto (SAM) | A | `herramientas.md`; v1 6.2 y 6.4 |
| 5.4 Equilibrio visual | A | `herramientas.md`; v1 6.2 |
| 5.5 Líneas y convergencia | A | `herramientas.md`; v1 6.3 |
| 5.6 Luz y tono | A | `herramientas.md`; v1 6.5 |
| 5.7 Calibración de umbrales y escalas | N | `metricas.md` (método y resultados) |
| 5.8 Límites de lectura de las métricas | N | `metricas.md` |
| **6. Agentes y generación de la crítica** | | |
| 6.1 Triaje ciego del agente visual | N | `patronesSistema.md` |
| 6.2 Consolidación de las medidas | N | `patronesSistema.md` |
| 6.3 Crítica medida y verificador de citas | N | `patronesSistema.md` |
| 6.4 Observaciones visuales no medidas | N | `patronesSistema.md` |
| 6.5 Diseño e iteración de los prompts | N | `prompts/` y `progreso.md` (2026-12-05 y 2026-12-10) |
| 6.6 Informe, registro y visor web | N | `patronesSistema.md` |
| **7. Diseño de la evaluación** | | |
| 7.1 Qué se evalúa y qué no | A | v1 8.1 y `evaluacion.md` |
| 7.2 Experimentos y criterios de éxito (E1 a E9) | N | `evaluacion.md` |
| 7.3 Juicio de los textos | N | `evaluacion.md` |
| 7.4 Ensayo en calibración y congelación | N | `evaluacion.md` |
| **8. Resultados y discusión** | | |
| 8.1 Resumen de los criterios | N | `data/tablas_memoria/`, tabla 1 |
| 8.2 Triaje y elección del sujeto | N | Tablas 2, 3 y 4 |
| 8.3 Fiabilidad y determinismo de las medidas | N | Tabla 1 (E4 y E9) |
| 8.4 Calidad de los textos | N | Tablas 6, 7 y 8 |
| 8.5 Aportación de la CNN y de los pesos W | N | Tablas 11 a 14 |
| 8.6 Coste, tiempo y estabilidad | N | Tablas 5, 9 y 10 |
| 8.7 Comparación con un modelo superior | N | Tabla 15 |
| 8.8 Casos ilustrativos | N | Ejecuciones del lote `test` (`outputs/ejecuciones/`) |
| 8.9 Discusión y limitaciones | N | `evaluacion.md` y `metricas.md` |
| **9. Conclusiones y trabajo futuro** | N | `progreso.md` (trabajo futuro) |

**Bibliografía** en estilo IEEE. **Anexos:** A. Presupuesto; B. Pliego de condiciones y
licencias; C. Manual de instalación y uso; D. Prompts; E. Guías de anotación y de juicio;
F. Tablas complementarias.

## Qué se hace con cada apartado de la v1

| Apartado v1 | Qué hacer | Motivo |
|---|---|---|
| 1.1, 1.2 | Reutilizar | El problema de la caja negra es el mismo |
| 1.3, 1.4, 1.5 | Reescribir | Cambian la propuesta, los objetivos y el alcance |
| 2 | Reutilizar y ampliar | GrabCut se cambia por SAM; se añaden YOLO, VLM y cajas numeradas |
| 3.1, 3.2 | Adaptar | Siguen los principios; cambian la salida y los modelos |
| 3.3 | Eliminar | La calibración sigue ahora un método fijado antes de ver los datos |
| 4.1 a 4.5 | Eliminar | Niveles, `MetricaConfianza`, `context=[]` y doble autoría ya no existen |
| 4.6 (pesos W) | Reutilizar | Mismos valores (comprobado). Las tablas de los tres LLM van a un anexo |
| 4.7, 4.8 | Reescribir | Otros modelos y otra máquina |
| 5.1 (CNN) y 9.1 | Reutilizar juntos | Mismos pesos de la red (mismo MD5) |
| 5.2, 5.3 | Eliminar | El sujeto ya no se elige así |
| 6.2 a 6.5 | Adaptar | Sirve la explicación de cada regla; no los cálculos, umbrales ni condiciones |
| Horizonte, 6.1 y 6.6 | Eliminar | Fuera del sistema |
| 7 | Eliminar | No hay arbitraje, tensiones ni crítico |
| 8, 9.2 a 9.7 | Eliminar | Evalúan otro sistema, y esa campaña quedó archivada como no definitiva (`experimentos/primera_campana/LEEME.md` de la v1). De 8.1 se adapta la idea para 7.1 |
| 10 | Escribir de cero | Estaba vacío. Su nota sobre usar un VLM para decidir la aplicabilidad motiva la v2: va en 3.2 |

**Figuras de la v1 que valen** (`docs/diagramas/` y `docs/evidencia/` de la v1): las del
clasificador (arquitectura de ResNet18, pipeline, imágenes por categoría, matriz de confusión y
Grad-CAM) y las de los espacios de color. Los pipelines de las herramientas y los esquemas de los
niveles no valen. Los diagramas nuevos siguen `docs/diagramas/estilo_diagramas.md`.

## Qué hay que declarar

- **κ de 3.2** (perspectiva 0,34 con umbral y 0,77 con VLM): medido con `gemini-2.5-flash` sobre
  las mismas fotos con las que se calibraron los umbrales de la v1 (98 o 99 según la condición).
- **Clasificador de contexto (5.1):** las cifras de EVA (exactitud 0,851; F1 mínima 0,769) se
  midieron en Windows el 2026-09-28, no en el Mac. El umbral de 0,85 se eligió mirando la partición
  de prueba y la categoría *other*; por eso se da también la partición de validación.
- **Pesos W (4.5 y 8.5):** son una hipótesis de diseño. Con ±0,05 en un peso, el orden de la
  crítica cambia en 66 de 99 fotos: no se presentan como valores precisos.
- **E7 no cumple** (0,20 frente a ≤ 0,15) y `crewai eval` no pasó C3 en f175: se cuentan tal cual.
- **Selección de fotos (3.4):** quién miró las candidatas y quién aplicó los criterios
  (`conjuntoDatos.md`). Las fotos de la v1 las propuso el autor, y sus fallos llevaron a los cambios
  de la v2; están excluidas de los conjuntos de la v2.
- **Límites:** un solo anotador, que también juzga los textos, y los de `metricas.md`.

## Errores de la v1 que no se copian

- **Hipótesis (1.3):** decía que varios agentes son mejores que uno, y nunca se comprobó. Se cambia
  por preguntas que E1 a E9 respondan: si el VLM decide bien qué medir y si la crítica se limita a
  lo medido.
- **Entrenamiento (p. 52):** en la primera etapa los parámetros del *backbone* se **congelan**, no
  se «descongelan»; en la segunda siguen congeladas las capas iniciales, no las «más profundas».
- **Recorte de luces (p. 69):** es L > 95, no L < 95.
- **RANSAC:** la p. 63 dice que se usa y la p. 66 que se descarta. Es una votación exhaustiva.
- **Referencias:** hay 20 citas como «[X]» y falta la bibliografía. Los datos bibliográficos de
  `metricas.md` marcados «sin comprobar» se comprueban antes de citarlos.
- **Portada:** pone «Ingeniería de Computadores» y el anteproyecto, «en Computadores». Comprobar el
  nombre oficial.

## Orden de escritura

1. Word nuevo con estilos, índice automático y gestor de referencias (por ejemplo, Zotero).
2. Trasplantar los apartados [R] y marcar en amarillo lo que haya que retocar.
3. Capítulos 4, 5 y 6.
4. Capítulos 7 y 8, con las tablas de `data/tablas_memoria/`.
5. Capítulo 3; después el 1 y el 9 juntos (cada objetivo tiene su conclusión); al final, resúmenes,
   glosario y anexos.

Forma de trabajo propuesta para cada apartado: el asistente prepara un guion con los datos y las
figuras, el usuario redacta y el asistente revisa que coincida con el código y los resultados.

## Pendiente

- **Quién propuso los sujetos de calibración** (apartado 3.5), sin resolver el 2026-12-26. El
  memory bank se contradice: `evaluacion.md` («Datos de referencia») dice que los propuso el LLM;
  `conjuntoDatos.md` («Carpetas y nombres») y `progreso.md` (2026-12-04), que el usuario. No se
  escribe 3.5 ni se corrige ninguno de los tres hasta que el usuario lo confirme.
- **Consultar con la tutora:**
  - La **interfaz**: el anteproyecto promete una aplicación Windows con interfaz gráfica para
    interactuar con el sistema; hay terminal y un visor de solo lectura. Aprobó el rediseño el
    2026-11-26, antes de que se decidiera el visor (2026-12-08).
  - El **uso de IA generativa**: la normativa de la EPS no lo menciona. Si hay que declararlo y cómo.
