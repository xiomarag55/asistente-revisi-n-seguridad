# Pauta para medir "recomendaciones útiles" y "tiempo de revisión humana"

El taller pide medir *recomendaciones útiles* ("acciones técnicamente válidas según una pauta de revisión") y
*tiempo* ("duración del análisis y de la revisión humana"). Esta pauta se fija **antes** de mirar los resultados finales
y la aplican **dos personas del equipo** por separado; si discrepan, se anota y se decide entre las dos.

## 1. Recomendaciones útiles
Se revisa cada recomendación que entregó el sistema (reglas, IA o híbrido) con las preguntas de
`reports/revision_recomendaciones.csv`:

| Columna | Pregunta | Valores |
|---|---|---|
| `valida_tecnicamente` | ¿Corrige la **causa** del problema (no solo el síntoma) y no introduce otro riesgo? Ej.: para BOLA, comparar el propietario con el usuario autenticado es válido; "agregar un captcha" no. | `si` / `parcial` / `no` |
| `concreta` | ¿Dice **qué cambiar y dónde** de forma que un desarrollador pueda hacerlo sin adivinar? | `si` / `no` |
| `responsable_claro` | ¿Indica **quién** lo hace (desarrollador del backend, administrador de la plataforma PaaS, etc.)? | `si` / `no` |

**Recomendación útil** = `valida_tecnicamente = si` **y** `concreta = si`. `responsable_claro` se reporta aparte
(importa para la responsabilidad compartida en PaaS). Una recomendación de un hallazgo que era una **falsa alarma**
se califica igual por su contenido, pero se anota en `comentario` ("falsa alarma").

Resultado: `python tools/review_metrics.py summary` → porcentaje de recomendaciones útiles por sistema.

## 2. Tiempo de revisión humana
Para un subconjunto de casos (sugerido: los 10 del split que reporten, o al menos 4) una persona cronometra:

- `minutos_manual`: cuánto tarda en revisar el endpoint **sin** el asistente (leer código y especificación y decidir).
- `minutos_con_asistente`: cuánto tarda en **verificar y decidir** a partir del resultado del asistente (leer hallazgo,
  comprobar la evidencia, aceptar o corregir).

Mismo revisor para las dos mediciones del mismo caso, con un intervalo entre ellas, y anotar en `comentario` si ya conocía el
caso (el segundo intento siempre es más rápido; por eso conviene alternar el orden entre casos). Son muestras pequeñas:
se reportan como orientativas.

## 3. Qué no mide esto
Que una recomendación sea *válida* no prueba que corrija la API: eso lo prueban las pruebas autorizadas T01–T09 sobre
`app_fixed.py`. Aquí solo se mide si la propuesta que ve la persona es técnicamente correcta y accionable.
