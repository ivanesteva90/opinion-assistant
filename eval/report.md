# Reporte de evaluación

Fecha: 2026-12-29. Se repite con los comandos de la sección Evaluation del README.

## Resultado

| Detector | Sin patrones de escritura | Con patrones (actual) |
|---|---|---|
| F1 en textos largos reservados, **sin modelo local** (meta 0.85) | 0.75 | **0.87** |
| F1 en textos largos reservados, con modelo local | 0.86 | **0.89** |
| F1 en textos largos del golden, sin / con modelo local | 0.93 / 0.95 | **0.97 / 0.98** |
| Humanos acusados: reservados, sin / con modelo local | 3 / 5 de 80 | 4 / 4 de 80 |
| Humanos acusados: golden | 0 / 1 de 60 | **0 / 0 de 60** |
| Médico-legales de Claude detectados (reservados), con modelo local | 4 de 10 | **7 de 10** |

El modelo local ya casi no aporta. El detector cumple la meta sin él, con unos 83 MB de memoria y 9 ms por texto.

**El humanizer vuelve a quedar por detrás del detector:** ver su sección.

## Datos

- `eval/train`: 278 textos humanos y 224 de IA (184 de cuatro modelos de OpenAI, 20 de Sonnet 5.6 y 20 de Haiku 5.5).
- `eval/golden`: 60 humanos y 60 de IA (GPT-4o, Gemini y Claude, 20 de cada uno). Nunca se usó para entrenar, pero sus fallos motivaron este cambio.
- `eval/holdout`: 80 humanos y 40 de IA (20 de GPT-4o, 10 de Sonnet, 10 de Haiku), todos largos y de fuentes que no están en los otros dos.
- Los textos de Claude los escribieron subagentes de Claude Code, no la API, lo que puede influir en el estilo.

## Qué cambió en el detector

1. 40 textos de Claude en el entrenamiento, 24 de ellos médico-legales.
2. Frecuencia de 62 palabras comunes ("the", "in", "not"...), comas, punto y coma y terminaciones.
3. 94 textos humanos más, para acusar a menos personas.
4. **Patrones de escritura** (`backend/detection/patterns.py`): 1.320 secuencias de una a tres piezas entre palabras comunes, puntuación y terminaciones. Las palabras del tema se reducen a su terminación, así que mide cómo se escribe y no de qué se habla. En validación cruzada, la detección de textos médico-legales de Claude pasó de 0.58 a 0.79.

Las decisiones del punto 4 se tomaron solo con validación cruzada del entrenamiento. El holdout ya se había medido con versiones anteriores del detector, así que no es del todo independiente.

### Textos nuevos (`eval/holdout`)

#### Textos largos

| Sistema | AUC | Precision | Recall | F1 | Humanos acusados |
|---|---|---|---|---|---|
| Ensemble | 0.98 | 0.90 | 0.88 | 0.89 | 4/80 |
| Ensemble sin modelo local | 0.97 | 0.89 | 0.85 | 0.87 | 4/80 |
| Detector anterior | 0.81 | 0.67 | 0.05 | 0.09 | 1/80 |
| solo patrones de escritura | 0.97 | 0.87 | 0.85 | 0.86 | 5/80 |
| solo word_len | 0.84 | 0.65 | 0.78 | 0.70 | 17/80 |
| solo bigram_repeat | 0.87 | 0.57 | 0.80 | 0.67 | 24/80 |
| solo ing_rate | 0.81 | 0.62 | 0.72 | 0.67 | 18/80 |
| solo lexical_variety | 0.81 | 0.55 | 0.75 | 0.63 | 25/80 |
| solo sentence_cv | 0.79 | 0.59 | 0.68 | 0.63 | 19/80 |
| solo participle_tail | 0.71 | 0.50 | 0.70 | 0.58 | 28/80 |
| solo passive_density | 0.67 | 0.40 | 0.85 | 0.55 | 50/80 |
| solo sentence_len | 0.56 | 0.37 | 1.00 | 0.54 | 67/80 |
| solo comma_rate | 0.64 | 0.37 | 0.95 | 0.54 | 64/80 |
| solo sentence_surprise_std | 0.55 | 0.36 | 0.97 | 0.53 | 68/80 |
| solo semicolon_rate | 0.62 | 0.36 | 0.95 | 0.52 | 68/80 |
| solo surprise_std | 0.66 | 0.35 | 1.00 | 0.52 | 74/80 |
| solo triad_density | 0.64 | 0.36 | 0.85 | 0.51 | 60/80 |
| solo abstract_noun_rate | 0.75 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo surprise | 0.56 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo entropy | 0.52 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo discrepancy | 0.41 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo top1 | 0.56 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo top5 | 0.58 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo top20 | 0.57 | 0.33 | 1.00 | 0.50 | 80/80 |
| solo ly_rate | 0.56 | 0.36 | 0.70 | 0.48 | 49/80 |
| solo marker_density | 0.54 | 0.52 | 0.30 | 0.38 | 11/80 |

#### Textos de IA detectados, por modelo

| Modelo | Con modelo local | Sin modelo local |
|---|---|---|
| claude-haiku-5-5 | 8/10 | 8/10 |
| claude-sonnet-5-6 | 7/10 | 6/10 |
| gpt-4o | 20/20 | 20/20 |

### Golden (`eval/golden`)

#### Textos largos

| Sistema | AUC | Precision | Recall | F1 | Humanos acusados |
|---|---|---|---|---|---|
| Ensemble | 1.00 | 1.00 | 0.97 | 0.98 | 0/30 |
| Ensemble sin modelo local | 1.00 | 1.00 | 0.93 | 0.97 | 0/30 |
| Detector anterior | 0.86 | 0.00 | 0.00 | 0.00 | 0/30 |
| solo patrones de escritura | 0.99 | 0.97 | 0.93 | 0.95 | 1/30 |
| solo word_len | 0.92 | 0.78 | 0.83 | 0.81 | 7/30 |
| solo ly_rate | 0.88 | 0.71 | 0.90 | 0.79 | 11/30 |
| solo lexical_variety | 0.82 | 0.69 | 0.83 | 0.76 | 11/30 |
| solo bigram_repeat | 0.81 | 0.69 | 0.80 | 0.74 | 11/30 |
| solo participle_tail | 0.79 | 0.73 | 0.73 | 0.73 | 8/30 |
| solo comma_rate | 0.63 | 0.57 | 1.00 | 0.72 | 23/30 |
| solo sentence_cv | 0.77 | 0.71 | 0.73 | 0.72 | 9/30 |
| solo ing_rate | 0.79 | 0.72 | 0.70 | 0.71 | 8/30 |
| solo passive_density | 0.77 | 0.58 | 0.87 | 0.69 | 19/30 |
| solo semicolon_rate | 0.63 | 0.53 | 0.97 | 0.68 | 26/30 |
| solo triad_density | 0.73 | 0.53 | 0.93 | 0.67 | 25/30 |
| solo marker_density | 0.80 | 0.89 | 0.53 | 0.67 | 2/30 |
| solo abstract_noun_rate | 0.76 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo surprise | 0.46 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo discrepancy | 0.62 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo top1 | 0.41 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo top5 | 0.44 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo top20 | 0.42 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo sentence_surprise_std | 0.69 | 0.51 | 0.97 | 0.67 | 28/30 |
| solo entropy | 0.47 | 0.49 | 0.97 | 0.65 | 30/30 |
| solo surprise_std | 0.54 | 0.49 | 0.93 | 0.64 | 29/30 |
| solo sentence_len | 0.48 | 0.50 | 0.77 | 0.61 | 23/30 |

#### Textos cortos

| Sistema | AUC | Precision | Recall | F1 | Humanos acusados |
|---|---|---|---|---|---|
| Ensemble | 0.99 | 1.00 | 0.93 | 0.97 | 0/30 |
| Ensemble sin modelo local | 0.99 | 1.00 | 0.93 | 0.97 | 0/30 |
| Detector anterior | 0.83 | 0.83 | 0.33 | 0.48 | 2/30 |
| solo patrones de escritura | 0.98 | 0.96 | 0.83 | 0.89 | 1/30 |
| solo word_len | 0.91 | 0.76 | 0.93 | 0.84 | 9/30 |
| solo bigram_repeat | 0.90 | 0.77 | 0.80 | 0.79 | 7/30 |
| solo lexical_variety | 0.87 | 0.75 | 0.80 | 0.77 | 8/30 |
| solo sentence_cv | 0.77 | 0.67 | 0.87 | 0.75 | 13/30 |
| solo marker_density | 0.77 | 0.86 | 0.63 | 0.73 | 3/30 |
| solo ing_rate | 0.76 | 0.64 | 0.77 | 0.70 | 13/30 |
| solo passive_density | 0.68 | 0.58 | 0.87 | 0.69 | 19/30 |
| solo sentence_len | 0.60 | 0.55 | 0.93 | 0.69 | 23/30 |
| solo participle_tail | 0.73 | 0.76 | 0.63 | 0.69 | 6/30 |
| solo triad_density | 0.70 | 0.60 | 0.80 | 0.69 | 16/30 |
| solo comma_rate | 0.59 | 0.55 | 0.90 | 0.68 | 22/30 |
| solo semicolon_rate | 0.54 | 0.52 | 0.97 | 0.67 | 27/30 |
| solo abstract_noun_rate | 0.72 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo discrepancy | 0.56 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo top5 | 0.45 | 0.50 | 1.00 | 0.67 | 30/30 |
| solo top1 | 0.43 | 0.50 | 0.97 | 0.66 | 29/30 |
| solo surprise | 0.48 | 0.50 | 0.90 | 0.64 | 27/30 |
| solo entropy | 0.52 | 0.50 | 0.90 | 0.64 | 27/30 |
| solo ly_rate | 0.69 | 0.59 | 0.67 | 0.62 | 14/30 |
| solo surprise_std | 0.62 | 0.54 | 0.70 | 0.61 | 18/30 |
| solo top20 | 0.52 | 0.47 | 0.83 | 0.60 | 28/30 |
| solo sentence_surprise_std | 0.50 | 0.48 | 0.73 | 0.58 | 24/30 |

#### Textos de IA detectados, por modelo

| Modelo | Con modelo local | Sin modelo local |
|---|---|---|
| claude-haiku-5-5 | 9/10 | 9/10 |
| claude-sonnet-5-6 | 8/10 | 7/10 |
| gemini-2.5-flash | 10/10 | 10/10 |
| gemini-3.5-flash-lite | 10/10 | 10/10 |
| gpt-4o | 20/20 | 20/20 |

### Control externo

40 abstracts de PubMed (2003-2015) y 24 textos libres de GPT-4o fuera del entrenamiento: F1 0.94, 24 de 24 de IA detectados y 3 de 40 humanos acusados, con y sin modelo local.

## Humanizer

**Los resultados de esta sección se midieron con el detector sin patrones de escritura.** Los mismos textos ya reescritos, puntuados con el detector actual:

| Textos | Media: detector previo -> actual | Bajo 50: previo -> actual |
|---|---|---|
| Golden, GPT-4o | 64 -> 81 | 7 -> 1 de 20 |
| Golden, Gemini | 66 -> 71 | 3 -> 4 de 20 |
| Golden, Claude | 37 -> 64 | 14 -> 6 de 20 |
| Reservados, GPT-4o | 56 -> 85 | 8 -> 0 de 20 |
| Reservados, Claude | 30 -> 59 | 14 -> 6 de 20 |

El detector reconoce como IA 83 de 100 textos humanizados. Falta volver a medir el humanizer completo, que ahora elige versiones con el detector actual.

### Qué cambió

1. **Estilo.** Antes pedía frases cortas y palabras sencillas. Los médicos y juristas escriben frases largas, con muchos "of" e "in", y repiten los términos. Natural y Academic imitan ahora esa forma de escribir. Es el cambio que más ayudó (media de 73 a 42 en 12 textos de prueba).
2. **Tres versiones por bloque.** Se queda la que menos suena a IA entre las que conservan los datos.
3. **Palabras que no se pueden perder ni añadir:** "honorably", lado del cuerpo, gravedad, "significant", "preponderance", "more nearly approximate", "at least as likely as not" y otras. Una versión previa había quitado "honorably" y "preponderance of the evidence".

Si ninguna versión conserva los datos, el bloque original se queda como estaba.

### Resultados (Natural)

| Textos | Método anterior: media | Método nuevo: media | Bajan | Bajo 50 |
|---|---|---|---|---|
| Golden, GPT-4o | 97 -> 84 | 97 -> 64 | 19 de 20 | 7 de 20 |
| Golden, Gemini | 94 -> 76 | 94 -> 66 | 19 de 20 | 3 de 20 |
| Golden, Claude | 70 -> 68 | 70 -> 37 | 16 de 20 | 14 de 20 |
| Reservados, GPT-4o | no medido | 93 -> 56 | 20 de 20 | 8 de 20 |
| Reservados, Claude | no medido | 60 -> 30 | 17 de 20 | 14 de 20 |

- Proteger también los matices y las normas legales tiene un costo: antes de añadirlos quedaban bajo 50 33 de 59 textos del golden, frente a 24 de 60. Se eligió conservar el significado.
- El detector anterior, que no interviene en la elección de versiones, también baja: de 56 a 30 en los reservados y de 71 a 45 en el golden.
- Otros estilos (5 textos cada uno, todos bajan): Casual 99 -> 67, Academic 99 -> 59, Simple 99 -> 69, Marketing 99 -> 45.
- Tiempo mediano: 8 a 15 s (antes 6 a 8). Usa más llamadas a OpenAI: tres por bloque más las revisiones.

### Significado

- Números intactos en los 100 textos.
- `check_meaning_eval.py`: 12 de 12.
- Revisión aparte con GPT-4.1, que no participa en el proceso: señala alguna diferencia en 3 de 40 textos reservados y en 9 de 60 del golden. La mayoría son matices ("drives" por "is associated with", una palabra como "adequately"), pero **hay que leer el resultado antes de usarlo en una opinión médica**.

## Límites

- **Un score bajo no prueba que lo escribió una persona**, ni uno alto que lo escribió una IA. Se escapan 6 de 20 textos reservados de Claude (sin modelo local) y se acusa a 4 de 80 personas.
- Los modelos Gemini más nuevos estaban saturados, así que se usaron dos más ligeros.
- El holdout tiene 40 textos de IA: cada acierto o fallo mueve el recall 2.5 puntos.
- El humanizer se midió con nuestro propio detector, no con detectores externos.
- Solo inglés. Dominio médico y médico-legal, más algo de noticias.
- Los textos golden se cortaron de forma automática y falta revisarlos a mano.

## Servidor

| Modo | Memoria |
|---|---|
| Sin modelo local (`DETECTOR_LM=0` o sin descargarlo). Recomendado | unos 100 MB |
| Con modelo local | 770 MB, hasta 1 GB con 19.000 caracteres |

El plan gratis de Render (512 MB) admite el primero, que cumple la meta.
