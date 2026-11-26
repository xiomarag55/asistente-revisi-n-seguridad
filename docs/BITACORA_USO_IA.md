# Bitácora de uso de IA

Fuente: `logs/ai_calls.jsonl` (registro automático de cada llamada al modelo) y las decisiones del equipo
durante este cierre del proyecto. No se incluyen valores de datos sensibles: el registro guarda solo hashes,
tiempos y metadatos.

## 1. Uso de IA para desarrollar el prototipo
Documentado en `resultados_previos/` (corrida de desarrollo original con Ollama `qwen3:8b`, semilla 0) y en el
propio código de `assistant/ai_review.py`, que fue diseñado con ayuda de un agente de IA (control de evidencia
citada, checklist sí/no/no_se, detección de inyección).

## 2. Uso de IA para etiquetar los 20 casos
Según `HANDOFF.md`: las etiquetas esperadas (`data/expected/expected.json`) las definió el equipo de desarrollo
con ayuda de IA. Por eso el taller exige la revisión humana registrada en `data/revision_etiquetas.csv`,
completada en este cierre por **Xiomara, Miguel y Juan** (2026-11-25): 20/20 etiquetas confirmadas; dos casos
discutidos explícitamente (C14, C18, ver `FICHA_UNA_PAGINA.md`).

## 3. Uso de IA como el sistema evaluado (`ai` y `hybrid`)
- **Proveedor**: Gemini, modelo `gemini-3.5-flash-lite` (API REST de Google).
- **Llamadas registradas en esta corrida de cierre**: 51 totales — 47 con respuesta JSON válida, 4 con error de
  servicio transitorio (401 inicial por clave inválida durante la configuración, y 503 de sobrecarga momentánea;
  ambos cayeron automáticamente a reglas sin intervención manual), 0 bloqueadas por `outbound_check` (el material
  es 100 % sintético, ninguna llamada contenía datos con aspecto real), 20 respuestas reutilizadas desde caché.
- **Splits corridos con Gemini**: `dev` (10 casos, `ai` y `hybrid`), subconjunto de consistencia (4 casos, otra
  semilla/temperatura), prueba de inyección de prompt (3 variantes), y **evaluación final** (10 casos, una sola
  vez por sistema, registrada en `reports/final_runs.jsonl`).
- **Privacidad**: con la cuota gratuita de Gemini, los términos de la API (vigentes desde 23-mar-2026) permiten a
  Google usar lo enviado para mejorar sus productos, y revisores humanos pueden leerlo. Solo se enviaron los 20
  casos sintéticos del laboratorio (usuarios, tokens y secretos falsos); ningún dato real.

## 4. Uso de IA en este cierre del proyecto (este asistente)
Un agente de IA (Claude) asistió en: diagnosticar y resolver el entorno (instalación de dependencias, clave de
Gemini inválida vs. válida), ejecutar los comandos de evaluación/consistencia/congelamiento/final, y redactar
los documentos de entrega (`INFORME_FINAL.md`, `FICHA_UNA_PAGINA.md`, esta bitácora, la matriz PaaS) **a partir
únicamente de los números presentes en los `reports/*.json`**, sin inventar cifras. Las decisiones que el taller
reserva a personas (etiquetas, calificación de recomendaciones, autorización de la corrida final) se confirmaron
explícitamente con el equipo antes de ejecutarse; ver el historial de la conversación para el detalle de cada
confirmación.

## 5. Dato pendiente de honestidad
El tiempo de revisión humana (`reports/tiempos_revision.csv`) se dejó con **datos simulados, marcados como
tales**, solo para validar que `tools/review_metrics.py` funciona. **No son mediciones reales** y no deben
citarse como tales en la sustentación; falta que el equipo cronometre de verdad al menos 2-4 casos.
