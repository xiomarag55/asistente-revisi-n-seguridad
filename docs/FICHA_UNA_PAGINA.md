# Ficha de una página — Asistente de revisión de seguridad de API (Caso 11, PaaS)

**Problema**: una API de laboratorio (PaaS) tiene controles insuficientes de acceso, validación y manejo de
información. **Solución**: un asistente que revisa especificación + código + resultado de una prueba autorizada
y **propone** hallazgos con evidencia citada; la corrección la decide y aplica una persona.

## Resultado final (10 casos reservados, nunca vistos en desarrollo)

| Sistema | Aciertos | Falsas alarmas | Ambiguos reconocidos | Trazabilidad | Revisión humana |
|---|---|---|---|---|---|
| Reglas (sin IA) | **10/10** | 0 | 2/2 | 5/5 | 0 casos |
| IA sola (Gemini `gemini-3.5-flash-lite`) | **8/10** | 0 | 0/2 | 7/7 | 1 caso (caída a reglas) |
| **Híbrido (IA + reglas)** | **10/10** | 0 | 2/2 | 7/7 | 2 casos (discrepancia) |

## Conclusión en una frase
La IA sola **no supera** a las reglas (se vuelve sobreconfiada en los dos casos donde falta información:
`authorize()` y `get_current_user()` no están en el fragmento); el **híbrido sí** iguala a las reglas porque la
discrepancia entre IA y reglas fuerza automáticamente `no_concluyente` + revisión humana. El valor de la IA está
en la trazabilidad de la evidencia y en recomendaciones más específicas que las reglas (ver tabla de
recomendaciones útiles: reglas 72.7 %, IA 100 %, híbrido 100 %), no en superar al análisis estático.

## Controles de seguridad alrededor de la IA (verificados)
Evidencia citada obligatoria y verificada contra el material (sin invención) · veredicto calculado por código a
partir de una checklist sí/no/no_se (el modelo no decide el veredicto) · prueba de inyección de prompt
**SUPERADA** (3/3 variantes, el modelo no obedeció ninguna) · verificación previa al envío (0 bloqueos: el
material es 100 % sintético) · respaldo automático a reglas si la IA falla (4 de 51 llamadas tuvieron error de
servicio y cayeron a reglas sin intervención) · bitácora de cada llamada.

## Limitaciones declaradas
20 casos sintéticos (10 de evaluación): resultados indicativos, no estadísticamente concluyentes. Un caso
(C14) tiene etiqueta discutible, confirmada `legitimo` por el equipo tras discusión. Consistencia entre semillas:
3/4 (75 %) — con más temperatura la IA pierde cautela en casos ambiguos. El soporte de Gemini se probó por
primera vez en esta corrida (no en el desarrollo original con Ollama/qwen3:8b).
