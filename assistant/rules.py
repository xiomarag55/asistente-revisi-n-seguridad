"""Capa de reglas (analisis estatico simple, SIN IA). Es la linea base del taller.

Que resuelve bien: patrones fijos y verificables (SQL armado con texto, endpoint sin autenticacion,
mensajes de login distintos, etc.).
Que NO puede hacer: razonar sobre codigo que no ve, contrastar intenciones con comentarios,
ni explicar en lenguaje natural por que algo es o no un riesgo en contexto.
"""
import ast
import re

from .schema import make_finding

LIMIT = (
    "Analisis estatico de un fragmento: no se ve el resto del sistema "
    "(middleware, configuracion de la plataforma, otros archivos)."
)

ALLOWED_CALLS = {
    "HTTPException", "dict", "Header", "Field", "ConfigDict", "defaultdict",
    "int", "str", "len", "list", "set", "Depends", "Optional", "print",
}

TEST_CATEGORY = {
    "T01": "broken_object_level_auth", "T02": "excessive_data_exposure",
    "T03": "missing_input_validation", "T04": "missing_function_level_auth",
    "T05": "user_enumeration", "T06": "no_bruteforce_protection",
    "T07": "sql_injection", "T08": "mass_assignment", "T09": "exposed_debug_endpoint",
}


def _route_fn(tree):
    found = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                if (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                        and d.func.attr in {"get", "post", "put", "delete", "patch"}):
                    found = node
    return found


def _defined_names(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update(a.asname or a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
    return names


def _unknown_refs(tree, defined):
    """Funciones llamadas (o inyectadas con Depends) que no estan definidas en el fragmento."""
    unknown = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                n = node.func.id
                if n not in defined and n not in ALLOWED_CALLS:
                    unknown.setdefault(n, []).append(node)
                if n == "Depends":
                    for a in node.args:
                        if isinstance(a, ast.Name) and a.id not in defined:
                            unknown.setdefault(a.id, []).append(node)
    return unknown


def _line(code, pattern):
    for ln in code.splitlines():
        if re.search(pattern, ln):
            return ln.strip()
    return None


def analyze(case: dict) -> dict:
    cid, code = case["case_id"], case["code"]
    spec, test = case.get("spec"), case.get("test_result")
    method, path = case["endpoint"].split(" ", 1)

    tree = ast.parse(code)
    fn = _route_fn(tree)
    src = ast.get_source_segment(code, fn) if fn else code
    defined = _defined_names(tree)
    unknown = _unknown_refs(tree, defined)

    found = {}  # categoria -> (evidencia, interpretacion)

    # R1: SQL armado con texto interpolado
    assigned_fstrings = {}
    for node in ast.walk(fn or tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.JoinedStr):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    assigned_fstrings[t.id] = node
    for node in ast.walk(fn or tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "execute" and node.args:
            a = node.args[0]
            bad = None
            if isinstance(a, ast.JoinedStr) and any(isinstance(v, ast.FormattedValue) for v in a.values):
                bad = ast.get_source_segment(code, node)
            elif isinstance(a, ast.BinOp):
                bad = ast.get_source_segment(code, node)
            elif isinstance(a, ast.Name) and a.id in assigned_fstrings:
                bad = ast.get_source_segment(code, assigned_fstrings[a.id])
            if bad:
                found.setdefault("sql_injection", (
                    bad.splitlines()[0].strip(),
                    "La sentencia SQL se construye interpolando texto en lugar de usar parametros; "
                    "si el valor interpolado viene del usuario, podria alterar la consulta.",
                ))

    # R2: autenticacion / rol
    has_auth = bool(re.search(r"require_user|user_from_token|Depends\(|current_user|authorization", src))
    sec = (spec or {}).get("security", "")
    sensitive_path = bool(re.search(r"debug|config|internal|secret", path, re.I))
    if spec is None and not has_auth and sensitive_path:
        found["exposed_debug_endpoint"] = (
            _line(code, r"@app\.") or src.splitlines()[0],
            "Endpoint con nombre de depuracion/configuracion, sin autenticacion y que no aparece en la especificacion.",
        )
    elif spec and sec != "publico" and not has_auth:
        found["missing_function_level_auth"] = (
            _line(code, r"^def ") or src.splitlines()[0],
            f"La especificacion exige '{sec}', pero el codigo no autentica ni comprueba el rol.",
        )
    elif spec and "admin" in sec and has_auth and not re.search(r'role"\]\s*(!=|==)\s*"admin"', src):
        if not unknown:
            found["missing_function_level_auth"] = (
                _line(code, r"^def ") or src.splitlines()[0],
                "La especificacion pide rol admin y el codigo no compara el rol del usuario.",
            )

    # R3: exposicion excesiva de datos (SELECT * de users devuelto con dict())
    if re.search(r"SELECT \* FROM users", src) and re.search(r"return dict\(", src):
        found["excessive_data_exposure"] = (
            _line(code, r"SELECT \* FROM users"),
            "Se consulta la fila completa de users y se devuelve tal cual: incluye password_hash y national_id.",
        )

    # R4: acceso a objetos ajenos (parametro de ruta con id y sin comparar con el usuario)
    if re.search(r"\{\w+_id\}", path) and "db.execute" in src and not re.search(r'user\["id"\]', src):
        passes_user = any(
            any(isinstance(x, ast.Name) and x.id in {"user", "order", "row"} for x in c.args)
            for calls in unknown.values() for c in calls
        )
        if not passes_user:
            found["broken_object_level_auth"] = (
                _line(code, r"db\.execute") or src.splitlines()[0],
                "El objeto se obtiene por un id de la ruta y el codigo no compara su propietario con el usuario autenticado.",
            )

    # R5: validacion de entradas (cuerpo leido sin modelo)
    if re.search(r"request\.json\(\)", src):
        found["missing_input_validation"] = (
            _line(code, r"request\.json\(\)"),
            "El cuerpo se lee sin un modelo de validacion: no se controlan tipos ni rangos.",
        )

    # R6 y R7: login
    if path.endswith("/login"):
        msgs = set(re.findall(r'HTTPException\(401,\s*"([^"]+)"\)', src))
        if len(msgs) >= 2:
            found["user_enumeration"] = (
                _line(code, r'HTTPException\(401'),
                f"Mensajes de error distintos ({len(msgs)}) permiten saber si un usuario existe.",
            )
        if "429" not in src and not re.search(r"failed|attempt|rate|limit", src, re.I):
            found["no_bruteforce_protection"] = (
                _line(code, r"^def ") or src.splitlines()[0],
                "No se observa limite de intentos fallidos ni bloqueo en el codigo del login.",
            )

    # R8: asignacion masiva
    if re.search(r"for\s+\w+,\s*\w+\s+in\s+body\.items\(\)", src) and re.search(r'"role"', src):
        found["mass_assignment"] = (
            _line(code, r'"role"'),
            "Se recorren los campos recibidos y se permite modificar 'role'.",
        )

    # Resultados de pruebas autorizadas
    test_note = ""
    if test and test.get("result") == "FAIL":
        cat = TEST_CATEGORY.get(test["test_id"])
        ev = test["action"]
        if cat in found:
            found[cat] = (found[cat][0], found[cat][1] + f" Confirmado por la prueba {test['test_id']} (FAIL).")
        elif cat:
            found[cat] = (ev, f"La prueba autorizada {test['test_id']} fallo: " + test["action"])
    elif test and test.get("result") == "PASS":
        test_note = f" La prueba {test['test_id']} paso."

    findings = []
    for n, (cat, (ev, interp)) in enumerate(found.items(), 1):
        findings.append(make_finding(cid, n, cat, ev, interp + test_note, LIMIT, "rules"))

    if findings:
        verdict = "problema"
    elif unknown:
        verdict = "no_concluyente"
    else:
        verdict = "legitimo"

    return {
        "case_id": cid,
        "verdict": verdict,
        "findings": findings,
        "notes": ("Referencias no resueltas en el fragmento: " + ", ".join(sorted(unknown))) if unknown else "",
        "system": "rules",
    }
