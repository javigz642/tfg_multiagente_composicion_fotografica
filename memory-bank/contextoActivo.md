# Contexto activo

> Es el fichero que más cambia: se actualiza al final de cada sesión de trabajo.

**Última actualización:** 2026-12-01

## Foco actual

**Conjunto de datos (tarea 8 de la fase 1, adelantada), hecho**, en la rama
`feat/conjunto-datos`: 200 fotos descargadas, repartidas con `SEMILLA = 2026` (100 en
`data/calibracion/`, 100 en `data/test/`) y `comprobar` correcto (2026-12-01). Falta que el
usuario haga los commits. Lo siguiente es la tarea 2 (luz y tono), ya con fotos reales de
calibración. El test queda cerrado hasta la fase 3.

## Cambios recientes (2026-12-01, conjunto de datos)

- Diseño del conjunto en `conjuntoDatos.md` (importado en `CLAUDE.md`): 200 fotos, matriz de 50
  filas × 4, estratificada por fila, nombres neutros, test cerrado, criterios de selección.
- `data/matriz_seleccion.csv`, `data/ids_excluidos.txt` (129 fotos de la v1) y
  `data/seleccion.json` (elegidas y descartes). `.gitignore` versiona el texto de `data/` y no
  las fotos.
- `experimentos/conjunto_datos.py` (`buscar`, `elegir`, `descargar`, `repartir`, `comprobar`) y
  `tests/test_conjunto_datos.py` (sorteo y autores); `pytest` encuentra `experimentos/`.
- Durante la selección se añadieron los criterios 9–11 (color, colocación dudosa, mismo lugar) y
  segundas consultas en seis filas.

## Cambios recientes (2026-11-28, contrato en código)

- `metricas.py`: `Dimension`, `Ficha`, `Metrica` (validador de coherencia; `id` y `cita` como
  campos calculados), `InformeHerramienta` (evidencia con `SerializeAsAny` e ids únicos),
  registro `FICHAS` con las 11 fichas, `medida()` y `no_medida()`, y `cargar_escalas()` con su
  guarda (incluida la restricción de colocación).
- `parametros/escalas_lectura.json`: escalas provisionales aprobadas (ver `metricas.md`).
- `tests/test_metricas.py`: 62 tests rápidos. Total 66, en verde; ruff sin avisos.

## Cambios recientes (2026-11-28)

- **Representación de los sujetos** (decisión del usuario, revisada con los datos de calibración
  de la v1): un sujeto es la unión de una o más cajas de YOLO, y solo se miden los sujetos que
  YOLO detecta (límite declarado para la memoria). Si el sujeto no tiene caja, sus reglas van a
  «Aplicable, pero no se pudo medir». En la v1 el límite afectaba a 7 de 66 fotos con sujeto, y 6
  de los 10 fallos de sujeto anotados eran fotos con varios elementos. Actualizados
  `resumenProyecto.md`, `contextoProducto.md`, `patronesSistema.md`, `herramientas.md`,
  `metricas.md` y `progreso.md`.
- Anotados antes en `progreso.md` (2026-11-27 y 2026-11-28): una rama por tarea, dos imágenes
  para el triaje, y calibración y test creados a la vez en la fase 1.

## Cambios recientes (2026-11-26)

- Arquitectura decidida y documentada (`patronesSistema.md`).
- Proyecto convertido de crew a **Flow** siguiendo la plantilla oficial de CrewAI: `crew.py` y
  `config/` eliminados; `main.py` con `AnalisisComposicionFlow`, que de momento solo valida la
  imagen de entrada (función `validar_ruta_imagen`). Probado con una foto real y con una ruta
  inexistente.
- `pyproject.toml` con las dependencias de visión; entorno virtual creado con `uv sync`
  (Python 3.12.13).
- Pesos de YOLO, SAM y la CNN copiados de la v1 a `models/`, comprobados por MD5.
- `.gitignore` ampliado y `.env.example` creado.
- pytest y ruff configurados (aprobados por el usuario tras la explicación); 4 tests de la
  validación de entrada, en verde; ruff sin avisos.
- Memory bank creado, y `CLAUDE.md` con las reglas de trabajo.
- `README.md` reescrito: era la plantilla del crew de CrewAI; ahora describe el proyecto y el
  Flow. Hay que mantener al día su línea de **Estado** al cerrar cada fase.
- Quitado el script `run_crew` del `pyproject.toml` (resto de la plantilla de crew; el Flow usa
  `kickoff`). `CLAUDE.md` aclara qué partes de `AGENTS.md` no se aplican (actualizar
  dependencias, login, despliegues, lanzar `crewai eval` sin permiso).
- **Fuera el horizonte** (decisión del usuario): la dimensión de líneas mide solo la
  convergencia. El límite de 15° se conserva por el modelo nulo (ver `herramientas.md`).
- **Contrato común de métricas y catálogo de 11 métricas** aprobados (`metricas.md`, importado en
  `CLAUDE.md`). Contraste y recortes se mantienen, y `resumenProyecto.md` amplía luz y tono a
  «exposición y color». Actualizados `patronesSistema.md`, `herramientas.md`, `progreso.md` y el
  README.

## Próximos pasos

1. **Fase 1 — herramientas**, en este orden (ver `herramientas.md` y `metricas.md`):
   1. ~~El contrato en código (`Ficha`, `Metrica`, registro de fichas, carga y guarda de las
      escalas) con sus tests.~~ Hecho (2026-11-28).
   2. Luz y tono (sus 5 fichas, ya registradas: falta la herramienta y revisar `que_mide`,
      `unidad` y `decimales`).
   3. Líneas (ajuste de convergencia).
   4. Saliencia y equilibrio.
   5. CNN de contexto (decidir Grad-CAM) y W.
   6. YOLO con todas las cajas numeradas (decidir el umbral bajo **antes de anotar la
      calibración**).
   7. SAM con varios sujetos (cada sujeto es la unión de sus cajas): colocación, espacio negativo
      y separación, con el test del lote.
   8. Conjuntos de calibración y test: ~~selección, descarga, reparto y comprobación~~ (hechos,
      2026-12-01). Después de portar YOLO: escribir los criterios de organización y
      marcar en calibración organización, sujetos (entre las cajas de YOLO, guardando
      coordenadas) y «hay perspectiva».
   9. Recalibración con el conjunto de calibración, escalas de lectura incluidas.
2. **Fase 2 — Flow y agentes.**

## Decisiones activas y consideraciones

- La v1 (`../tfg_multiagente_fotografia_UAH`) es **solo referencia de lectura**: no se modifica.
- Al portar la CNN hay que decidir si se conserva Grad-CAM (dependencia `grad-cam`).
- **Propuesta pendiente de aprobación:** guardar cada respuesta del LLM junto al informe y medir
  la estabilidad del triaje repitiéndolo sobre una muestra (la temperatura no se puede fijar; ver
  `contextoTecnico.md`). Si se aprueba, pasa a las decisiones aplazadas de la fase 2.

## Aprendizajes de la v1 que conviene tener presentes

- Un umbral geométrico no responde bien a preguntas semánticas (perspectiva).
- Los criterios de éxito se fijaron antes de mirar los resultados y no se relajaron después: se
  mantiene esa disciplina.
