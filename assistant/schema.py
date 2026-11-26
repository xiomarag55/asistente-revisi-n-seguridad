"""Esquema comun de hallazgos (reglas e IA) con los seis campos que exige el taller."""

CATEGORIES = [
    "broken_object_level_auth",
    "excessive_data_exposure",
    "missing_input_validation",
    "missing_function_level_auth",
    "user_enumeration",
    "no_bruteforce_protection",
    "sql_injection",
    "mass_assignment",
    "exposed_debug_endpoint",
]

# categoria -> (prioridad, recomendacion, responsable sugerido)
CATEGORY_INFO = {
    "broken_object_level_auth": (
        "alta",
        "Verificar en el servidor que el objeto pertenece al usuario autenticado (o que es administrador) "
        "antes de devolverlo o modificarlo; responder 404/403 en otro caso.",
        "Desarrollador del backend",
    ),
    "excessive_data_exposure": (
        "alta",
        "Seleccionar y devolver solo los campos necesarios (id, name, email); excluir password_hash y national_id.",
        "Desarrollador del backend",
    ),
    "missing_input_validation": (
        "media",
        "Validar tipos y rangos con un modelo (por ejemplo Pydantic) y rechazar campos no esperados.",
        "Desarrollador del backend",
    ),
    "missing_function_level_auth": (
        "alta",
        "Exigir autenticacion y comprobar el rol requerido antes de ejecutar la operacion.",
        "Desarrollador del backend con revision del administrador de IAM",
    ),
    "user_enumeration": (
        "media",
        "Responder con un mensaje unico (por ejemplo 'credenciales invalidas') en cualquier fallo de login.",
        "Desarrollador del backend",
    ),
    "no_bruteforce_protection": (
        "media",
        "Limitar los intentos fallidos (bloqueo temporal o respuesta 429) y registrar los eventos.",
        "Desarrollador del backend / operaciones",
    ),
    "sql_injection": (
        "alta",
        "Usar consultas parametrizadas (?) y no construir SQL con f-strings ni concatenacion de texto.",
        "Desarrollador del backend",
    ),
    "mass_assignment": (
        "alta",
        "Aceptar solo una lista blanca de campos (por ejemplo name y email) y rechazar el resto.",
        "Desarrollador del backend",
    ),
    "exposed_debug_endpoint": (
        "alta",
        "Eliminar el endpoint de depuracion o restringirlo a administradores en un entorno interno; rotar los secretos expuestos.",
        "Administrador de la plataforma (PaaS) y desarrollador del backend",
    ),
}

VERDICTS = ("problema", "legitimo", "no_concluyente")


def norm(s):
    import re
    return re.sub(r"\s+", " ", s or "").strip()


def _flatten(x):
    if isinstance(x, dict):
        for v in x.values():
            yield from _flatten(v)
    elif isinstance(x, list):
        for v in x:
            yield from _flatten(v)
    elif x is not None:
        yield str(x)


def evidence_haystack(case):
    """Todo el texto contra el que se puede verificar una cita: codigo, especificacion y prueba."""
    parts = [case["code"], *_flatten(case.get("spec")), *_flatten(case.get("test_result"))]
    return norm(" ".join(parts))


PLACEHOLDERS = {"", "no disponible", "n/a", "na", "ninguna", "ninguno", "none", "null", "no aplica", "-"}


def evidence_traceable(evidence, case, min_coverage=0.85):
    """La cita existe en el material del caso.

    Acepta: coincidencia exacta (ignorando espacios); citas con '...' si cada tramo aparece; y citas
    largas con una diferencia menor (por ejemplo un caracter perdido al copiar varias lineas): se exige
    que tramos largos (8+ caracteres) del material cubran al menos el 85 % de la cita. Una cita inventada o un
    marcador como 'NO DISPONIBLE' no pasa.
    """
    import re
    from difflib import SequenceMatcher

    ev = norm(evidence)
    if ev.lower() in PLACEHOLDERS:
        return False
    hay = evidence_haystack(case)
    if ev in hay:
        return True
    pieces = [p.strip() for p in re.split(r"\.\.\.|…", ev) if len(p.strip()) >= 8]
    if len(pieces) > 1 and all(p in hay for p in pieces):
        return True
    if len(ev) >= 12:
        blocks = SequenceMatcher(None, ev, hay, autojunk=False).get_matching_blocks()
        covered = sum(b.size for b in blocks if b.size >= 8)  # solo tramos largos: texto inventado no suma
        return covered / len(ev) >= min_coverage
    return False


def make_finding(case_id, n, category, evidence, interpretation, limitation, source,
                 priority=None, recommendation=None):
    prio, rec, owner = CATEGORY_INFO.get(category, ("media", "Revisar manualmente.", "Equipo de seguridad"))
    return {
        "id": f"F-{case_id}-{n}",
        "category": category,
        "evidence": evidence,
        "interpretation": interpretation,
        "priority": priority or prio,
        "recommendation": recommendation or f"{rec} Responsable sugerido: {owner}.",
        "limitation": limitation,
        "source": source,
    }
