# Resumen del proyecto

> Documento base del memory bank: define el alcance y los requisitos. Los demás ficheros
> se apoyan en este. Si algo de otro fichero lo contradice, manda este.

## Identificación

- **Título oficial:** Sistema multiagente para el análisis de la composición fotográfica.
- **Trabajo de Fin de Grado** — Grado en Ingeniería en Computadores, Universidad de Alcalá.
- **Autor:** Edison Javier Tayan Gualoto. **Tutora:** Sira Elena Palazuelos Cagigas.
- **Versión:** v2 del sistema. Sustituye a la v1 (`../tfg_multiagente_fotografia_UAH`) en la
  memoria; la tutora conoce y aprueba el rediseño (2026-11-26).

## Objetivo

Construir un sistema multiagente con CrewAI que produzca una **crítica compositiva de una
fotografía basada en métricas medibles**. Herramientas de visión artificial clásica miden la
composición; agentes LLM deciden qué reglas tienen sentido en cada foto y redactan la crítica
apoyándose solo en esas medidas. Lo que no se puede medir se informa aparte, marcado como tal.

El trabajo pesa algo más en **visión artificial** que en **ingeniería de IA**.

## Dimensiones que se miden

1. **Composición espacial:** colocación del sujeto respecto a los tercios y al centro (máscara de
   SAM) y equilibrio visual (mapa de saliencia).
2. **Líneas y dirección:** convergencia hacia un punto de fuga (Canny + Hough).
3. **Espacio y aislamiento:** espacio negativo y separación sujeto-fondo (SAM y varianza del
   Laplaciano).
4. **Luz y tono:** exposición, es decir, clave tonal, contraste y recortes en sombras y luces
   (histograma de L*), y color: esquema cromático y sus colores dominantes (k-means).

El catálogo completo (11 métricas) y su contrato están en `metricas.md`.

## Requisitos núcleo

| ID | Requisito |
|---|---|
| R1 | Toda afirmación sobre lo medido cita su métrica: `afirmación [métrica = valor]`. |
| R2 | Lo que no se puede medir va en una sección aparte, marcado como no medido. |
| R3 | La aplicabilidad de cada regla se decide **antes de ver ninguna métrica** (triaje ciego). |
| R4 | La parte de visión es determinista: la misma foto da las mismas cifras. |
| R5 | Admite de 0 a 3 sujetos, según la organización de la escena (ninguno, único, grupo, varios, patrón). |
| R6 | Todo se ejecuta en local (Mac) salvo las llamadas al LLM (Gemini). |
| R7 | Se lanza desde la terminal con la ruta de una foto. |

## Alcance

**Dentro:**
- Las cuatro dimensiones de arriba, con las herramientas de la v1 portadas y el ajuste de
  convergencia (ver `herramientas.md`).
- Varios sujetos en su **nivel imprescindible**: organización de la escena, unión de máscaras
  y un ancla por sujeto (máximo 3).
- Flow de CrewAI con dos agentes (visual y técnico) y tres llamadas al LLM.
- Evaluación propia del sistema v2 con un conjunto de fotos de Unsplash.
- Visor web de solo lectura de las ejecuciones ya hechas (`web/`, 2026-12-08): muestra el mismo
  informe que `informe.md`, sin analizar fotos ni llamar a Gemini.

**Fuera (trabajo futuro, salvo que corrija un defecto):**
- Medir el horizonte: fue el componente que más fallaba en la v1 (decisión del 2026-11-26).
- Métricas de relación entre sujetos (jerarquía de tamaños, reparto del peso).
- Sujetos para los que YOLO no propone una caja que los contenga enteros, sea cual sea la clase
  que les asigne (en la práctica, los que no se parecen a ninguna de las 80 clases de COCO): es
  un **límite declarado** (2026-11-28; formulación precisada el 2026-12-03). La clase de YOLO no
  se usa, así que una clase equivocada (un burro como «horse») no es un fallo. El sistema lo
  informa como no medido y nunca mide otro objeto en su lugar.
- Comparación formal con la v1.
- Cambiar el modelo LLM del sistema. En la fase 3 solo se hace una comparación pequeña con un
  modelo superior (2026-12-10); si da mejores resultados, el cambio queda como trabajo futuro.
- Anclar los tercios a los ojos o la cara (pose).
- Reentrenar la CNN de contexto.
- Analizar fotos desde la web (una API que reciba la foto y lance el Flow): descartado por el
  usuario (2026-12-08). El sistema se lanza desde la terminal (R7) y la web solo visualiza.

## Restricciones

- **Plazo:** entre 2 y 3 meses desde 2026-11-26, **sin estirar el trabajo para ocupar ese
  tiempo**. Cada fase termina cuando cumple su criterio, no cuando pasa el tiempo.
- **Modelo LLM:** `gemini/gemini-3.5-flash-lite` para todo.
- **Máquina:** el Mac produce todos los resultados; el equipo Windows solo sirve para comparar.
