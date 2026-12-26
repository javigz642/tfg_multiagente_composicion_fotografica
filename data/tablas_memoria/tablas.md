# Tablas de resultados de la evaluación (fase 3)

Generado por `experimentos/tablas_memoria.py` a partir de los resultados de `data/`. No se edita a mano: se vuelve a generar.

## Tabla 1. Criterios de éxito E1–E9 en el conjunto de test

Fuente: `data/` (analisis_test.json, analisis_ensayo.json, juicio_test.json, determinismo_test.json, determinismo_calibracion.json).

| Exp. | Medida | Test | IC 95 % | Criterio | ¿Cumple? | Ensayo (calibración) |
|---|---|---|---|---|---|---|
| E1 | ¿Hay perspectiva? (κ frente a la anotación) | κ = 0,90 (n = 99) | [0,80; 1,00] | κ ≥ 0,61 | Sí | κ = 0,79 (n = 99) |
| E2 | ¿Hay protagonista? (κ frente a la anotación) | κ = 0,96 (n = 99) | [0,89; 1,00] | κ ≥ 0,41 | Sí | κ = 0,89 (n = 99) |
| E3 | Sujeto correcto (IoU ≥ 0,5) | 0,95 (53 de 56) | [0,85; 0,98] | ≥ 0,70 | Sí | 0,91 (48 de 53) |
| E4 | Precisión de «máscara fiable» | 0,91 (53 de 58) | [0,81; 0,96] | ≥ 0,85 | Sí | 0,94 (50 de 53) |
| E5 | La crítica respeta la lectura (C1, párrafos) | 0,99 (273 de 275) | [0,97; 1,00] | ≥ 0,90 | Sí | — |
| E6 | La crítica se limita a lo medido (C2, párrafos) | 0,97 (267 de 275) | [0,94; 0,99] | ≥ 0,90 | Sí | — |
| E7 | Observaciones que tocan una regla medida (C3) | 0,20 (44 de 225) | [0,15; 0,25] | ≤ 0,15 | No | — |
| E8 | Observaciones que se ven en la foto | 0,94 (211 de 225) | [0,90; 0,96] | ≥ 0,80 | Sí | — |
| E9 | Ejecuciones completas | 0,99 (99 de 100) | [0,95; 1,00] | ≥ 0,95 | Sí | 0,99 (99 de 100) |
| E9 | Fotos con informes de herramientas idénticos (dos pasadas) | 1,00 (100 de 100) | — | 100 % | Sí | 1,00 (100 de 100) |

Intervalos: Wilson para las proporciones y el error típico de Cohen para κ. El criterio se aplica al valor medido. E5–E8 no tienen ensayo: en calibración solo se juzgaron 5 fotos, para probar la hoja. E1–E4 y E5–E8 se calculan sobre las ejecuciones completas.

## Tabla 2. D1. Organización de la escena: anotación (filas) frente al sistema (columnas)

Fuente: `data/` (analisis_test.json).

| Anotación \ Sistema | Ninguno | Único | Grupo | Varios | Patrón | Total |
|---|---|---|---|---|---|---|
| Ninguno | 21 | 0 | 0 | 0 | 5 | 26 |
| Único | 0 | 47 | 0 | 1 | 0 | 48 |
| Grupo | 0 | 3 | 3 | 0 | 2 | 8 |
| Varios | 0 | 1 | 0 | 9 | 0 | 10 |
| Patrón | 0 | 0 | 0 | 0 | 7 | 7 |
| Total | 21 | 51 | 3 | 10 | 14 | 99 |

Acuerdo exacto: 0,88 (87 de 99), IC 95 % [0,80; 0,93].

## Tabla 3. D2. Respuesta del sistema en las fotos con algún sujeto anotado sin caja

Fuente: `data/` (analisis_test.json, analisis_ensayo.json).

| Respuesta del sistema | Test (fotos) | Ensayo en calibración (fotos) |
|---|---|---|
| También sin caja | 6 | 7 |
| Otra caja (mide otro objeto) | 4 | 3 |
| Sin sujeto | 0 | 1 |
| Total | 10 | 11 |

Se clasifica por foto: «otra caja» si el sistema elige una caja para un sujeto que la anotación deja sin caja (mide otro objeto).

## Tabla 4. D2. Sujetos anotados sin caja por contexto (límite declarado)

Fuente: `data/` (analisis_test.json).

| Contexto de la fila | Sujetos anotados | Sin caja |
|---|---|---|
| Animales | 20 | 0 de 20 (0,00) |
| Arquitectura | 9 | 3 de 9 (0,33) |
| Paisaje | 10 | 3 de 10 (0,30) |
| Producto o bodegón | 19 | 3 de 19 (0,16) |
| Retrato | 20 | 1 de 20 (0,05) |
| Total | 78 | 10 de 78 (0,13) |

El contexto es el de la fila con la que se buscó la foto, no el de la CNN.

## Tabla 5. D3. Verificadores: respuestas válidas al primer intento y reintentos

Fuente: `data/` (analisis_test.json).

| Llamada | Válida al primer intento | IC 95 % | Reintentos | Máx. intentos en una foto |
|---|---|---|---|---|
| Triaje (agente visual) | 0,96 (95 de 99) | [0,90; 0,98] | 4 | 2 |
| Observaciones (agente visual) | 1,00 (99 de 99) | [0,96; 1,00] | 0 | 1 |
| Crítica medida (agente técnico) | 0,96 (95 de 99) | [0,90; 0,98] | 5 | 3 |

Sobre las ejecuciones completas. Cada llamada admite hasta 2 reintentos; la ejecución que falla (f087) no entra.

## Tabla 6. E5 y E6. Juicio de los párrafos de la crítica, por dimensión

Fuente: `data/` (juicio_test.xlsx, juicio_test.json).

| Dimensión | Párrafos | Respeta la lectura (C1) | Se limita a lo medido (C2) |
|---|---|---|---|
| Composición espacial | 99 | 98 de 99 (0,99) | 98 de 99 (0,99) |
| Líneas y dirección | 23 | 23 de 23 (1,00) | 21 de 23 (0,91) |
| Espacio y aislamiento | 54 | 53 de 54 (0,98) | 54 de 54 (1,00) |
| Luz y tono | 99 | 99 de 99 (1,00) | 94 de 99 (0,95) |
| Total | 275 | 273 de 275 (0,99) | 267 de 275 (0,97) |

Juzgado por el usuario con la guía fijada antes de ver los textos.

## Tabla 7. D4, E7 y E8. Observaciones visuales no medidas, por aspecto

Fuente: `data/` (analisis_test.json, juicio_test.xlsx, juicio_test.json).

| Aspecto | Observaciones | Tocan una regla medida (C3) | Se ven en la foto (E8) |
|---|---|---|---|
| Planos | 48 | 7 de 48 (0,15) | 47 de 48 (0,98) |
| Punto de vista | 41 | 2 de 41 (0,05) | 39 de 41 (0,95) |
| Luz | 40 | 22 de 40 (0,55) | 40 de 40 (1,00) |
| Ritmo | 22 | 4 de 22 (0,18) | 22 de 22 (1,00) |
| Horizonte | 21 | 7 de 21 (0,33) | 19 de 21 (0,90) |
| Dirección | 19 | 1 de 19 (0,05) | 13 de 19 (0,68) |
| Distracciones | 12 | 0 de 12 (0,00) | 9 de 12 (0,75) |
| Encuadre natural | 8 | 0 de 8 (0,00) | 8 de 8 (1,00) |
| Simetría | 8 | 0 de 8 (0,00) | 8 de 8 (1,00) |
| Líneas guía | 6 | 1 de 6 (0,17) | 6 de 6 (1,00) |
| Total | 225 | 44 de 225 (0,20) | 211 de 225 (0,94) |

En C3 lo deseable es una proporción baja (criterio de E7: ≤ 0,15 en el total).

## Tabla 8. D4. Observaciones por foto

Fuente: `data/` (analisis_test.json).

| Observaciones | Fotos |
|---|---|
| 0 | 0 |
| 1 | 6 |
| 2 | 60 |
| 3 | 33 |
| Total | 99 |

El agente puede dar de 0 a 3.

## Tabla 9. D5. Coste (USD) y tiempo (s) por foto en el test

Fuente: `data/` (analisis_test.json).

| Tarea | Coste: mediana | Coste: P90 | Coste: total | Tiempo: mediana | Tiempo: P90 | Tiempo: total |
|---|---|---|---|---|---|---|
| Triaje | 0,0013 | 0,0013 | 0,1315 | 7,6 | 17,0 | 1032,9 |
| Observaciones | 0,0010 | 0,0012 | 0,1029 | 4,1 | 8,3 | 482,9 |
| Crítica medida | 0,0013 | 0,0017 | 0,1358 | 1,5 | 2,1 | 163,3 |
| Foto completa | 0,0036 | 0,0043 | 0,3702 | 14,0 | 27,7 | 1761,9 |

El tiempo de cada tarea es el de su llamada al LLM, con los reintentos. El de la foto completa incluye las herramientas, y el triaje y las observaciones van en paralelo, así que no es la suma de las tareas. Tarifa de parametros/tarifa_llm.json.

## Tabla 10. D6. Estabilidad del triaje: fotos con las 4 respuestas idénticas

Fuente: `data/` (estabilidad_triaje.json).

| Aspecto | Fotos | IC 95 % |
|---|---|---|
| Organización | 0,95 (19 de 20) | [0,76; 0,99] |
| Cajas elegidas | 0,90 (18 de 20) | [0,70; 0,97] |
| Perspectiva | 0,95 (19 de 20) | [0,76; 0,99] |
| Las tres a la vez | 0,85 (17 de 20) | [0,64; 0,95] |

20 fotos de test sorteadas (semilla 2026), con 3 triajes más cada una además del del test. Coste de las repeticiones: 0,078 USD.

## Tabla 11. D7. Sensibilidad de los pesos W: fotos en las que cambia el orden de la crítica

Fuente: `data/` (sensibilidad_pesos_test.json).

| Contexto (CNN) | Fotos | Con algún peso ±0,05 | Con pesos iguales |
|---|---|---|---|
| Animales | 15 | 14 de 15 (0,93) | 15 de 15 (1,00) |
| Arquitectura | 18 | 18 de 18 (1,00) | 18 de 18 (1,00) |
| Paisaje | 20 | 4 de 20 (0,20) | 20 de 20 (1,00) |
| Producto o bodegón | 15 | 14 de 15 (0,93) | 15 de 15 (1,00) |
| Retrato | 15 | 0 de 15 (0,00) | 15 de 15 (1,00) |
| Otro | 16 | 16 de 16 (1,00) | — |
| Total | 99 | 66 de 99 (0,67) | 83 de 83 (1,00) |

Solo cuentan las dimensiones con hechos. Con pesos iguales no se cuentan las fotos «otro», cuya fila de W ya es uniforme; ahí el cambio sale por construcción (con pesos iguales manda el orden fijo de las dimensiones).

## Tabla 12. D7. Fotos en las que cambia el orden de la crítica, por variación de un peso

Fuente: `data/` (sensibilidad_pesos_test.json).

| Variación (después se renormaliza la fila) | Fotos |
|---|---|
| Composición espacial −0,05 | 34 de 99 (0,34) |
| Luz y tono +0,05 | 30 de 99 (0,30) |
| Espacio y aislamiento +0,05 | 24 de 99 (0,24) |
| Espacio y aislamiento −0,05 | 20 de 99 (0,20) |
| Composición espacial +0,05 | 18 de 99 (0,18) |
| Luz y tono −0,05 | 18 de 99 (0,18) |
| Líneas y dirección +0,05 | 4 de 99 (0,04) |
| Líneas y dirección −0,05 | 4 de 99 (0,04) |

## Tabla 13. D8. Contexto de la fila (filas) frente a la etiqueta de la CNN (columnas)

Fuente: `data/` (contexto_fila_test.json).

| Fila \ CNN | Animales | Arquitectura | Paisaje | Producto o bodegón | Retrato | Otro | Total |
|---|---|---|---|---|---|---|---|
| Animales | 15 | 0 | 1 | 0 | 0 | 4 | 20 |
| Arquitectura | 0 | 15 | 1 | 0 | 0 | 4 | 20 |
| Paisaje | 0 | 0 | 18 | 0 | 0 | 2 | 20 |
| Producto o bodegón | 0 | 1 | 0 | 16 | 0 | 3 | 20 |
| Retrato | 0 | 2 | 0 | 0 | 15 | 3 | 20 |
| Total | 15 | 18 | 20 | 16 | 15 | 16 | 100 |

«Otro»: confianza de la CNN menor que el umbral (0,85).

## Tabla 14. D8. Acuerdo de la CNN con el contexto de la fila

Fuente: `data/` (contexto_fila_test.json).

| Medida | Fotos | IC 95 % |
|---|---|---|
| CNN igual a la fila | 0,79 (79 de 100) | [0,70; 0,86] |
| CNN en «otro» | 0,16 (16 de 100) | [0,10; 0,24] |
| CNN igual a la fila, sin las «otro» | 0,94 (79 de 84) | [0,87; 0,97] |
| Clase más probable (sin el umbral) igual a la fila | 0,90 (90 de 100) | [0,83; 0,94] |

## Tabla 15. D9. gemini-3.5-flash-lite frente a gemini-3.8-flash en 20 fotos de test

Fuente: `data/` (comparacion_superior.json).

| Medida | flash-lite | gemini-3.8-flash | Diferencia | ¿Cuenta? |
|---|---|---|---|---|
| Acuerdo en perspectiva | 19 de 20 | 20 de 20 | +1 | No |
| Acuerdo en hay sujeto | 19 de 20 | 20 de 20 | +1 | No |
| Aciertos de sujeto (IoU ≥ 0,5) | 9 | 9 | 0 | No |
| Párrafos que pasan C1 y C2 | 0,95 (53 de 56) | 0,91 (49 de 54) | −0,04 | No |
| Observaciones sin solape (C3) | 0,89 (40 de 45) | 0,98 (55 de 56) | +0,09 | No |
| Observaciones que se ven (E8, fuera de la decisión) | 0,96 (43 de 45) | 0,98 (55 de 56) | — | — |
| Coste total (USD), fuera de la decisión | 0,0736 | 0,4004 | — | — |
| Tiempo por foto, mediana (s), fuera de la decisión | 15,6 | 45,6 | — | — |
| Reintentos, fuera de la decisión | 2 | 0 | — | — |

Una diferencia cuenta si es de al menos 2 fotos o de 0,10 en proporción. «Mejor» = mejora en al menos 2 de las 5 medidas y no empeora en ninguna. Resultado: 0 mejoras, 0 empeoramientos; ¿mejor? No. Juicio de los textos por el usuario, que sabía qué modelo los produjo.
