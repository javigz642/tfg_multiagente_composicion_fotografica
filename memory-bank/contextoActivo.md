# Contexto activo

> Es el fichero que más cambia: se actualiza al final de cada sesión de trabajo.

**Última actualización:** 2026-11-26

## Foco actual

**Fase 0 cerrada** (5 commits subidos a GitHub el 2026-11-26). Lo siguiente es la
**fase 1 (herramientas)**.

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

## Próximos pasos

1. **Fase 1 — herramientas:** portar las de la v1 con sus tests; ajuste de convergencia; varios
   sujetos (nivel imprescindible). Ver `herramientas.md`.
2. **Fase 2 — Flow y agentes.**

## Decisiones activas y consideraciones

- La v1 (`../tfg_multiagente_fotografia_UAH`) es **solo referencia de lectura**: no se modifica.
- Al portar la CNN hay que decidir si se conserva Grad-CAM (dependencia `grad-cam`).

## Aprendizajes de la v1 que conviene tener presentes

- Un umbral geométrico no responde bien a preguntas semánticas (perspectiva, horizonte).
- La definición "horizonte amplio" (natural o estructural) no era estable entre modelos: Gemini
  abría 69 fotos y Claude 31. Al escribir el prompt del triaje hay que concretarla (por ejemplo,
  "una horizontal que cruza más de la mitad del ancho").
- Los criterios de éxito se fijaron antes de mirar los resultados y no se relajaron después: se
  mantiene esa disciplina.
