# Asistente de revisión de seguridad de API — PaaS (Caso 11)

Taller de Seguridad en la Nube. Todo el contenido es **sintético y de laboratorio** (usuarios, claves y datos falsos).

## Qué hace
Revisa un endpoint de una API a partir de su **especificación, su código y el resultado de pruebas autorizadas**, y
entrega hallazgos con seis campos (id, evidencia, interpretación, prioridad, recomendación, limitación). Hay tres versiones:
`rules` (reglas, sin IA), `ai` (modelo de lenguaje) e `hybrid` (IA + reglas; si discrepan, lo decide una persona).
La IA **propone**; nada se corrige solo.

## Estructura
- `lab_api/` API de laboratorio: `app_vulnerable.py` (9 fallos `[VULN-01..09]`) y `app_fixed.py` (corregida).
- `security_checks/runner.py` pruebas autorizadas T01–T09 (en proceso, sin red).
- `data/cases/inputs/` los 20 casos (C01–C20): **lo único que ve el asistente**.
- `data/expected/expected.json` respuestas esperadas y división dev/final: **nunca se envía al modelo**.
- `data/revision_etiquetas.csv` revisión humana de las 20 etiquetas (el taller la exige; **la completa el equipo**).
- `assistant/` `rules.py`, `ai_review.py` (capa de IA), `providers.py` (Ollama, Gemini, OpenAI-compatible),
  `outbound_check.py` (verificación previa al envío), `freeze.py` (etiquetas/congelamiento/final una vez),
  `evaluate.py`, `injection_test.py`, `schema.py`.
- `tools/` `freeze.py`, `consistency.py`, `review_metrics.py`, `replay_hybrid.py`, `build_cases.py`.
- `docs/PAUTA_REVISION.md` pauta para "recomendaciones útiles" y "tiempo de revisión humana".
- `resultados_previos/` corrida real de desarrollo (IA con qwen3:8b, semilla 0): resultados y bitácora.
- `tests/` 75 pruebas automáticas, con modelo simulado (no necesitan IA).
- `HANDOFF.md` guía detallada y estado; `LEEME_EQUIPO.md` versión corta.

## Prueba rápida (sin IA, menos de un minuto)
```
pip install -r requirements.txt
python -m pytest -q                                   # 75 passed
python -m security_checks.runner vulnerable           # 9 FAIL (esperado)
python -m security_checks.runner fixed                # 9 PASS (esperado)
python -m assistant.evaluate --system rules --split dev      # 8/10
python tools/replay_hybrid.py                         # híbrido recalculado con respuestas reales guardadas: 9/10
```

## Controles alrededor de la IA
Evidencia verificable (si la cita no existe en el material, se descarta) · el veredicto lo calcula el código a partir de
la lista de verificación (si / no / no_se) · el material va delimitado como datos y la inyección se detecta y se trata como
dato · **verificación previa al envío**: si el material contiene algo con aspecto de dato real (claves de nube, JWT,
llaves privadas, tarjetas, correos de dominio real, la clave de API del equipo) no se envía y se usan las reglas ·
respaldo a reglas si el modelo no está disponible · bitácora de cada llamada (`logs/ai_calls.jsonl`) · la IA nunca ejecuta cambios.

## Proceso de evaluación (orden obligatorio)
1. **Revisar etiquetas** (dos personas): completar `revisado_por`, `fecha_revision`, `decision` en `data/revision_etiquetas.csv`.
2. **Desarrollo con el modelo elegido** (dev): `rules`, `ai`, `hybrid`, prueba de inyección, consistencia (ver `HANDOFF.md` §5).
3. **Congelar**: `python tools/freeze.py` (guarda huellas del código, instrucciones, casos y etiquetas).
4. **Evaluación final, una sola vez** por sistema y modelo: `--split final --confirm-final`. Exige etiquetas revisadas y
   prototipo congelado, y queda en `reports/final_runs.jsonl`. Repetirla exige `--repeat-final "motivo"` y debe declararse en el informe.
5. **Métricas con personas**: `tools/review_metrics.py` (recomendaciones útiles y tiempo de revisión).

## Estado
- [x] API de laboratorio, pruebas autorizadas y verificación antes/después
- [x] 20 casos (8 con falla, 8 correctos, 4 ambiguos; 10 desarrollo / 10 final)
- [x] Reglas, capa de IA, híbrido, evaluador, prueba de inyección con modelo real (qwen3:8b, desarrollo)
- [x] Verificación previa al envío, congelamiento, registro de evaluación final, consistencia, plantillas de revisión humana
- [ ] **Equipo:** revisión humana de etiquetas · corrida con el modelo definitivo · consistencia · evaluación final · métricas con personas · documentos y sustentación
