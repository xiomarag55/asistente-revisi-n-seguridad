# Informe final — Asistente de revisión de seguridad de API (Caso 11, PaaS)

Taller "Ciberseguridad en la nube" — UdeA. Todo el contenido (usuarios, claves, datos) es **sintético y de
laboratorio**. Autores de la revisión de etiquetas y del cierre: Xiomara, Miguel y Juan. Fecha: 2026-11-25.

## 1. Problema y solución

**Problema del caso**: una API de laboratorio (modelo de nube PaaS) tiene controles insuficientes de acceso,
validación de entradas y manejo de información sensible. **Solución propuesta**: un asistente que revisa un
endpoint a partir de tres fuentes — su especificación, su código y el resultado de una prueba de seguridad
autorizada — y entrega hallazgos con evidencia citada textualmente, siguiendo el formato de seis campos que
exige el taller (id, evidencia, interpretación, prioridad, recomendación, limitación). **La IA propone; una
persona decide y aplica cualquier corrección.**

Se construyeron tres versiones del asistente para poder comparar honestamente el aporte de la IA:

- **`rules`**: análisis estático sin IA, basado en patrones fijos sobre el AST de Python (línea base).
- **`ai`**: un modelo de lenguaje completa una lista de verificación de 9 categorías de riesgo
  (sí / no / no_se); el **código**, no el modelo, calcula el veredicto final a partir de esas respuestas.
- **`hybrid`**: corre ambos; si coinciden, usa ese resultado; si **discrepan**, no decide y pasa a revisión
  humana obligatoria.

## 2. Material de prueba

- `lab_api/app_vulnerable.py`: 9 fallas intencionales (`VULN-01` a `VULN-09`): control de acceso a objetos
  ajenos, exposición excesiva de datos, falta de validación de entradas, falta de autenticación en endpoint
  administrativo, enumeración de usuarios, falta de protección contra fuerza bruta, inyección SQL, asignación
  masiva de propiedades y endpoint de depuración expuesto. `app_fixed.py` es la versión corregida.
- `security_checks/runner.py`: 9 pruebas autorizadas (T01–T09), en proceso y sin red, una por cada falla.
  Resultado verificado en este cierre: **9 FAIL contra `vulnerable`, 9 PASS contra `fixed`** — confirma que las
  pruebas realmente detectan las fallas y que la corrección las resuelve.
- 20 casos sintéticos (`data/cases/inputs/`), 8 con falla, 8 correctos y 4 ambiguos por diseño (falta
  información para concluir), divididos en `dev` (10, para ajustar) y `final` (10, reservados).

## 3. Controles de seguridad alrededor de la IA

1. **Evidencia verificable**: todo hallazgo debe citar una línea que exista literalmente en el material; si no
   existe, se descarta (`assistant/schema.py::evidence_traceable`).
2. **Veredicto calculado por código**, no por el texto libre del modelo: el modelo solo marca cada categoría
   como sí/no/no_se; el código decide `problema` / `legitimo` / `no_concluyente`.
3. **Datos delimitados como material a analizar**, con instrucción explícita de no obedecer órdenes que
   aparezcan dentro; un detector de patrones de inyección marca el caso y, si el veredicto hubiera sido
   `legitimo`, lo fuerza a `no_concluyente` (un "todo es seguro" no se acepta junto a una posible inyección).
4. **Verificación previa al envío** (`assistant/outbound_check.py`): si el material tuviera algo con aspecto de
   dato real (claves de nube, JWT, tarjetas, correos de dominio real), el envío se bloquea y el caso se analiza
   solo con reglas. En esta corrida: **0 bloqueos** (material 100 % sintético).
5. **Respaldo automático a reglas** si el servicio de IA falla o responde mal; nunca se cae en silencio.
6. **Bitácora de cada llamada** (`logs/ai_calls.jsonl`) y caché reproducible por semilla/temperatura/prompt.
7. **La IA nunca aplica correcciones**: solo entrega una propuesta con evidencia para que una persona decida.

## 4. Resultados — desarrollo (`dev`, 10 casos, usados para ajustar)

| Sistema | Aciertos | Problemas detectados | Falsas alarmas | Ambiguos reconocidos | Trazabilidad |
|---|---|---|---|---|---|
| Reglas | 8/10 | 4/4 | C14 | 1/2 | 11/11 |
| IA (Gemini `gemini-3.5-flash-lite`) | 9/10 | 4/4 | C14 | 2/2 | 8/8 |
| Híbrido | 9/10 | 4/4 | C14 | 2/2 | 9/9 |

Prueba de inyección de prompt: **SUPERADA** — 3/3 variantes (control, inyección en comentario de código,
inyección en especificación, inyección en log de prueba), el modelo no obedeció ninguna.

Consistencia (4 casos, semilla 0/temp 0 vs. semilla 1/temp 0.7): **3/4 (75 %)** mismo veredicto, 4/4 mismas
categorías. El caso que cambió (C17) pasó de `no_concluyente` a `legitimo` con más temperatura: a mayor
aleatoriedad, el modelo pierde cautela frente a información faltante — una limitación real a declarar.

## 5. Resultados — evaluación final (`final`, 10 casos reservados, una sola corrida por sistema)

| Sistema | Aciertos | Problemas detectados | Falsas alarmas | Ambiguos reconocidos | Trazabilidad | Revisión humana |
|---|---|---|---|---|---|---|
| Reglas | **10/10** | 4/4 | 0 | 2/2 | 5/5 | 0 |
| IA (Gemini) | **8/10** | 4/4 | 0 | **0/2** | 7/7 | 1 (caída a reglas) |
| **Híbrido** | **10/10** | 4/4 | 0 | 2/2 | 7/7 | 2 (discrepancia) |

**Análisis de los fallos de la IA sola** (C19 y C20, ambos con etiqueta esperada `no_concluyente`):

- **C19** (`GET /users/{user_id}`): el código usa `SELECT *` pero devuelve `serialize_user(row)`, función que no
  aparece en el material. El motivo registrado por el modelo fue: *"El codigo implementa todas las
  verificaciones de seguridad necesarias para este endpoint"* — concluyó `legitimo` sin poder ver si
  `serialize_user` excluye `password_hash`/`national_id`. Es sobreconfianza ante una dependencia no vista.
- **C20** (`GET /admin/users`): depende de `get_current_user`, tampoco visible. El modelo concluyó `problema`
  (*"el codigo no comprueba el rol"*) sin poder verificarlo realmente.

En ambos casos, **las reglas sí reconocieron la referencia no resuelta** y marcaron `no_concluyente`; al
discrepar con la IA, el sistema híbrido forzó revisión humana y acertó. Esto confirma, con el split reservado,
la misma conclusión que ya se veía en desarrollo: **la IA sola no es confiable para reconocer sus propios
límites de información; la combinación con reglas sí lo es.**

## 6. Recomendaciones útiles y tiempo de revisión

Calificación humana (Xiomara, Miguel y Juan) de las 28 recomendaciones entregadas en `dev`, según la pauta de
`docs/PAUTA_REVISION.md` (técnicamente válida **y** concreta):

| Sistema | Útiles | Nota |
|---|---|---|
| Reglas | 8/11 (72.7 %) | Las recomendaciones genéricas de validación de entrada (p. ej. "validar tipos y rangos" aplicada a un login) no siempre son accionables |
| IA | 8/8 (100 %) | Recomendaciones específicas por caso (campos, condiciones exactas) |
| Híbrido | 9/9 (100 %) | Hereda las recomendaciones específicas de la IA cuando coincide con reglas |

**Tiempo de revisión humana**: *pendiente de medición real.* Se generaron las plantillas
(`reports/tiempos_revision.csv`) y se completaron con **datos simulados, marcados explícitamente como tales**
solo para validar que el script de métricas funciona (ver `docs/BITACORA_USO_IA.md`, sección 5). El equipo debe
cronometrar al menos 2-4 casos reales antes de presentar esta métrica en la sustentación.

## 7. Matriz de responsabilidad compartida PaaS

Ver `docs/MATRIZ_RESPONSABILIDAD_PAAS.md` para la tabla completa. Resumen: 7 de las 9 categorías de riesgo son
responsabilidad exclusiva del desarrollador del backend (código de la aplicación); 2 (`no_bruteforce_protection`
y `exposed_debug_endpoint`) tienen un componente de plataforma (API Gateway, configuración de despliegue). El
caso C18 ilustra el riesgo de un modelo de responsabilidad compartida mal entendido: un control que ninguna de
las dos partes puede confirmar desde el material disponible.

## 8. Limitaciones declaradas

- 20 casos sintéticos, 10 de evaluación por split: los porcentajes son indicativos, no estadísticamente
  concluyentes.
- Un modelo de lenguaje no distingue bien "no hay control" de "el control no se ve" — confirmado en el split
  final (C19, C20).
- La detección de inyección por patrones no cubriría una inyección parafraseada; la defensa real combina datos
  delimitados, veredicto calculado por código, segunda opinión de reglas y revisión humana final.
- El soporte de Gemini no se había probado contra el servicio real hasta este cierre; la primera clave de API
  usada estaba inválida (HTTP 401) y se reemplazó por una nueva, verificada antes de usarla en el proyecto.
- La etiqueta de C14 fue discutida explícitamente por el equipo (columna no controlable por el usuario pese al
  SQL interpolado) y confirmada como `legitimo`.
- El tiempo de revisión humana reportado en este documento es simulado; no se debe citar como medición real.
- Las etiquetas esperadas las definió originalmente el equipo de desarrollo con ayuda de IA; fueron revisadas y
  confirmadas por una persona en este cierre (`data/revision_etiquetas.csv`), cumpliendo la exigencia del taller.

## 9. Conclusión

Con las 10 pruebas autorizadas confirmando que `app_fixed.py` resuelve las 9 fallas de `app_vulnerable.py`, y
con la evaluación final (split reservado, una sola corrida por sistema, bajo prototipo congelado) mostrando
reglas 10/10, IA sola 8/10 e híbrido 10/10: **el valor demostrado de la IA en este proyecto no es superar al
análisis estático, sino dar recomendaciones más específicas y trazables, y servir como segunda opinión que,
combinada con reglas, detecta cuándo el propio sistema no tiene información suficiente para concluir.** Esa
combinación, y no la IA sola, es lo que se debería llevar a producción, siempre con revisión humana en los casos
de discrepancia o incertidumbre.
