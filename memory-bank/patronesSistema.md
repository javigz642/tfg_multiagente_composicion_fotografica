# Patrones del sistema

## Principio rector

> **El código mide y ejecuta. Los agentes juzgan y redactan.**

Ningún agente llama a herramientas de visión. Los agentes deciden mediante **salidas
estructuradas** (Pydantic) y el código ejecuta lo que han decidido. La agencia está en el
juicio: el triaje decide qué sujeto segmenta SAM y qué métricas llegan a la crítica.

## Arquitectura: un Flow con 2 agentes y 3 llamadas al LLM

```
foto
 │
 ▼
[1 preparar]        CÓDIGO, en paralelo
                    CNN → contexto → pesos W
                    YOLO → todas las cajas, numeradas y dibujadas sobre la foto
                    saliencia · luz y tono · líneas (Hough, punto de fuga, horizonte)
 │
 ▼
[2 triaje]          AGENTE VISUAL (VLM)
                    ve: foto con cajas numeradas + contexto de la CNN
                    decide: aplicabilidad semántica + organización y sujetos
                    NO ve ninguna métrica → triaje ciego por construcción (R3)
 │
 ▼
[3 medir_sujeto]    CÓDIGO: SAM con las cajas elegidas · tercios · espacio negativo · Laplaciano
[4 consolidar]      CÓDIGO: aplicable y medible    → hechos citables, ordenados por W
                            aplicable y no medible → lista "no se pudo medir"
 │
 ├──────────────────────────────┐   en paralelo
 ▼                              ▼
[5a crítica medida]          [5b observaciones]
AGENTE TÉCNICO               AGENTE VISUAL
texto, SIN imagen            VLM, SIN cifras
solo hechos, citados         solo reglas que no cubren las herramientas
 └──────────────┬───────────────┘
                ▼
[6 ensamblar]       CÓDIGO: verificador de citas (reintenta 5a si falla) → informe final
```

## Los agentes

| Agente | Modelo | Tareas | Ve la imagen | Ve las cifras |
|---|---|---|---|---|
| Visual | `gemini-3.5-flash-lite` (VLM) | 2 triaje · 5b observaciones | Sí | **No** |
| Técnico | `gemini-3.5-flash-lite` (solo texto) | 5a crítica medida | **No** | Sí |

**Separación de responsabilidades por acceso a la información:** quien escribe sobre métricas no
ve la imagen (no puede inventar contenido visual) y quien ve la imagen no recibe cifras (no puede
contradecirlas). La garantía de "no solapar" la da la construcción, no el prompt.

## Quién decide qué

| Decisión | Quién | Por qué |
|---|---|---|
| Contexto y pesos W | CNN, en código | Determinista, medida en EVA, aportación propia de visión |
| Organización y sujetos | VLM, eligiendo entre cajas numeradas | Corrige los fallos de sujeto de la v1 |
| Aplicabilidad de perspectiva y horizonte | VLM | κ 0,77 / 0,74 frente a 0,34 / 0,31 |
| Aplicabilidad del color | Umbral cromático, en código | El umbral gana: κ 0,91 frente a 0,74 |
| Aplicabilidad de espacio, nitidez y composición | VLM (hay sujeto) + validez de SAM | Empate en los datos; decide la elección del sujeto |
| Validez de cada medida | Código (modelo nulo, score de SAM, longitudes mínimas) | Es estadística, no semántica |
| Orden de prioridad | W según contexto, en código | Reproducible; permite análisis de sensibilidad |
| Comprobación de citas | Código (verificador) | No se pide a un LLM que se autocorrija |

El contexto de la CNN llega al VLM como dato: puede discrepar justificándolo, y la discrepancia se
registra (es un resultado experimental), pero W lo fija siempre la CNN.

## Aplicable frente a medible

Son dos preguntas distintas y nunca se mezclan:

- **¿Es aplicable?** ¿Tiene sentido la regla en esta foto? → semántica → VLM (salvo el color).
- **¿Es medible?** ¿La herramienta consiguió una medida fiable? → estadística → código.

| Aplicable | Medible | Destino en el informe |
|---|---|---|
| Sí | Sí | Crítica medida, con cita |
| Sí | No | "Aplicable, pero no se pudo medir", con el motivo |
| No | — | No aparece (se registra si la herramienta midió algo fuerte: discrepancia) |
| Fuera del catálogo | — | Observaciones visuales no medidas (5b) |

## Varios sujetos (nivel imprescindible)

El VLM clasifica la **organización** de la escena y el código mide según ella:

| Organización | Tercios | Espacio negativo | Nitidez sujeto/fondo |
|---|---|---|---|
| ninguno | No aplica | No aplica | No aplica |
| único | Ancla del sujeto | 1 − máscara | Máscara frente al resto |
| grupo | Ancla de la unión | 1 − unión | Unión frente al resto |
| varios (2–3) | Un ancla por sujeto | 1 − unión | Cada sujeto frente al fondo común |
| patrón | No aplica | No aplica | No aplica (ritmo → observaciones 5b) |

Esquema de salida del triaje (borrador, se concreta en la fase 2):

```python
class SujetoElegido(BaseModel):
    caja: int | None                 # nº de caja YOLO, o None si no está entre las detectadas
    caja_aprox: list[float] | None   # solo si caja es None (sujeto fuera de COCO)
    descripcion: str
    papel: Literal["principal", "secundario"]

class Sujetos(BaseModel):
    organizacion: Literal["ninguno", "unico", "grupo", "varios", "patron"]
    sujetos: list[SujetoElegido]     # vacío en "ninguno" y "patron"; máximo 3
    motivo: str
```

La coherencia (`unico` → 1 sujeto, `varios` → 2–3 con al menos un principal, `patron` → lista
vacía) la comprueba un validador de Pydantic, no el LLM.

## Patrones de diseño

- **Cajas numeradas (Set-of-Mark prompting, Yang et al., 2023):** el VLM elige sujetos por número
  sobre la foto con las cajas dibujadas.
- **Salidas estructuradas** en cada llamada al LLM; el Flow ramifica sobre campos, no sobre texto.
- **Informe recomputable:** cada herramienta publica valores con los que un tercero puede rehacer
  la cuenta, y una imagen de verificación.
- **Fallo ruidoso:** ante un parámetro ausente o desincronizado se lanza una excepción; nunca se
  cae en silencio a un valor por defecto (patrón heredado de la v1).

## Alternativas descartadas

| Alternativa | Por qué no |
|---|---|
| Crew secuencial de 3 agentes con `@before_kickoff` | Las medidas del sujeto dependen del triaje: hace falta código entre agentes, y eso es un Flow |
| Agente que ejecuta las herramientas | Un LLM no las ejecuta en paralelo, puede saltarse alguna y rompe la reproducibilidad |
| Dos agentes con delegación ("pregunta al compañero") | Rompe el triaje ciego (R3) y la reproducibilidad |
| Un solo VLM para todo | Se pierde la garantía de que lo medido y lo visto no se mezclan |
| Umbral geométrico de apertura para la perspectiva | AUC 0,64; la aplicabilidad semántica pasa al VLM (ver `herramientas.md`) |
