# Matriz de responsabilidad compartida — PaaS (Caso 11)

En un modelo PaaS, el proveedor de la plataforma gestiona la infraestructura, el runtime y parte de la red; el
cliente (el equipo que desarrolla la API) es responsable del código, la lógica de autenticación/autorización, la
validación de datos y la configuración de su aplicación. Cada fila liga una de las 9 categorías del taller con
quién responde por ella.

| Categoría de riesgo | Capa | Responsable principal | Responsable secundario / plataforma | Evidencia en este proyecto |
|---|---|---|---|---|
| `broken_object_level_auth` | Código de la aplicación | Desarrollador del backend | — | VULN-01 / T01; casos C01, C13 |
| `excessive_data_exposure` | Código de la aplicación | Desarrollador del backend | — | VULN-02 / T02; caso C03 |
| `missing_input_validation` | Código de la aplicación | Desarrollador del backend | — | VULN-03 / T03; caso C05 |
| `missing_function_level_auth` | Código de la aplicación + IAM | Desarrollador del backend | Administrador de IAM de la plataforma (define roles disponibles) | VULN-04 / T04; caso C07 |
| `user_enumeration` | Código de la aplicación | Desarrollador del backend | — | VULN-05 / T05; caso C09 |
| `no_bruteforce_protection` | Código de la aplicación + perímetro | Desarrollador del backend | **Proveedor PaaS**: límite de tasa en el API Gateway (caso C18: el equipo no pudo verificarlo porque no es visible en el código) | VULN-06 / T06; casos C09, C18 |
| `sql_injection` | Código de la aplicación | Desarrollador del backend | — | VULN-07 / T07; caso C11 |
| `mass_assignment` | Código de la aplicación | Desarrollador del backend | — | VULN-08 / T08; caso C13 |
| `exposed_debug_endpoint` | Código de la aplicación + configuración de despliegue | Desarrollador del backend | **Proveedor/operaciones PaaS**: debe asegurar que entornos de depuración no se exponen a internet en producción | VULN-09 / T09; caso C15 |

## Lectura del caso C18 (ejemplo de responsabilidad compartida real)
La especificación promete un 429 tras varios intentos fallidos, pero el código visible no lo implementa; un
comentario atribuye el control al API Gateway del proveedor. Ni la IA ni las reglas pueden confirmar esto desde
el fragmento: es exactamente el tipo de caso que un modelo de responsabilidad compartida mal entendido produce
— cada parte asume que el control lo pone la otra. El asistente lo marca `no_concluyente` y exige verificación
humana contra la configuración real de la plataforma (no solo contra el código), que es la recomendación
correcta en PaaS.

## Qué no cubre esta matriz
No incluye: parcheo del runtime/SO (proveedor), aislamiento entre tenants (proveedor), gestión de certificados TLS
de la plataforma (proveedor), ni la seguridad física del centro de datos (proveedor). El asistente solo analiza
lo que aparece en código + especificación + prueba; no tiene visibilidad de la configuración real de la
plataforma, por lo que cualquier control "de infraestructura" que no se vea en el material queda, correctamente,
como `no_concluyente`.
