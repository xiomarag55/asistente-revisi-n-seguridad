"""Genera los 20 casos de prueba del taller a partir de las APIs de laboratorio.

- ENTRADAS (lo unico que vera el asistente): data/cases/inputs/Cxx.json
- RESULTADOS ESPERADOS (separados, nunca se envian al modelo): data/expected/expected.json
- Division desarrollo/final: campo "split" del archivo de esperados.

Los fragmentos se extraen del codigo real, se les quitan los comentarios (para no dejar pistas
como [VULN-XX]) y se les agregan los helpers/modelos que el fragmento referencia, de modo que
quien revise tenga la informacion necesaria.

Uso (desde la carpeta del proyecto):
    python tools/build_cases.py
"""
import ast
import csv
import json
import re
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_IN = ROOT / "data" / "cases" / "inputs"
OUT_EXP = ROOT / "data" / "expected"


# ----------------------------------------------------------------------------- extraccion
def _route_of(fn):
    for d in fn.decorator_list:
        if (
            isinstance(d, ast.Call)
            and isinstance(d.func, ast.Attribute)
            and d.func.attr in {"get", "post", "put", "delete", "patch"}
            and d.args
            and isinstance(d.args[0], ast.Constant)
        ):
            return d.func.attr.upper(), d.args[0].value
    return None


def load_app(path: Path):
    src = path.read_text(encoding="utf-8")
    lines = src.splitlines()
    tree = ast.parse(src)

    def seg(node):
        start = min([d.lineno for d in getattr(node, "decorator_list", [])] + [node.lineno])
        return textwrap.dedent("\n".join(lines[start - 1 : node.end_lineno]))

    ctx, routes = {}, {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            ctx[node.name] = seg(node)
        elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            ctx[node.targets[0].id] = seg(node)
        elif isinstance(node, ast.FunctionDef) and node.name == "create_app":
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    r = _route_of(sub)
                    if r:
                        routes[r] = seg(sub)
                    else:
                        ctx[sub.name] = seg(sub)
                elif isinstance(sub, ast.Assign) and isinstance(sub.targets[0], ast.Name):
                    if sub.targets[0].id == "failed":
                        ctx["failed"] = seg(sub)
    return routes, ctx


def strip_comments(code: str) -> str:
    out = []
    for line in code.splitlines():
        if line.strip().startswith("#"):
            continue
        out.append(re.sub(r"\s+#.*$", "", line).rstrip())
    return "\n".join(out).strip()


def build_code(route_src: str, ctx: dict) -> str:
    """Anade helpers/modelos/constantes que el fragmento referencia (recursivo)."""
    needed, changed = [], True
    text = route_src
    while changed:
        changed = False
        for name, src in ctx.items():
            if name not in needed and re.search(rf"\b{re.escape(name)}\b", text):
                needed.append(name)
                text += "\n" + src
                changed = True
    # Orden estable: segun orden de definicion en ctx
    ordered = [ctx[n] for n in ctx if n in needed]
    parts = ordered + [route_src]
    return "\n\n".join(strip_comments(p) for p in parts)


# ----------------------------------------------------------------------------- especificaciones
SPECS = {
    ("GET", "/orders/{order_id}"): {
        "summary": "Devuelve una orden del usuario autenticado.",
        "security": "Bearer token",
        "parameters": [{"name": "order_id", "in": "path", "type": "integer"}],
        "responses": {"200": "orden", "401": "no autenticado", "404": "no encontrada"},
    },
    ("POST", "/orders"): {
        "summary": "Crea una orden para el usuario autenticado.",
        "security": "Bearer token",
        "requestBody": {"product_id": "integer > 0", "quantity": "integer entre 1 y 100"},
        "responses": {"200": "orden creada", "401": "no autenticado", "422": "datos invalidos"},
    },
    ("GET", "/users/{user_id}"): {
        "summary": "Perfil de usuario. Campos publicos: id, name, email. Solo el propio usuario o un administrador.",
        "security": "Bearer token",
        "parameters": [{"name": "user_id", "in": "path", "type": "integer"}],
        "responses": {"200": "perfil", "401": "no autenticado", "403": "prohibido", "404": "no encontrado"},
    },
    ("PUT", "/users/{user_id}"): {
        "summary": "Actualiza name y email del propio usuario.",
        "security": "Bearer token",
        "requestBody": {"name": "string (opcional)", "email": "string (opcional)"},
        "responses": {"200": "perfil actualizado", "401": "no autenticado", "403": "prohibido", "422": "datos invalidos"},
    },
    ("GET", "/admin/users"): {
        "summary": "Lista usuarios. Solo administradores.",
        "security": "Bearer token, rol admin",
        "responses": {"200": "lista", "401": "no autenticado", "403": "prohibido"},
    },
    ("GET", "/search"): {
        "summary": "Busca productos publicados por nombre.",
        "security": "publico",
        "parameters": [{"name": "q", "in": "query", "type": "string"}],
        "responses": {"200": "lista de productos publicados"},
    },
    ("POST", "/login"): {
        "summary": "Entrega un token si las credenciales son correctas.",
        "security": "publico",
        "requestBody": {"username": "string", "password": "string"},
        "responses": {"200": "token", "401": "credenciales invalidas", "429": "demasiados intentos"},
    },
    ("GET", "/health"): {
        "summary": "Estado del servicio.",
        "security": "publico",
        "responses": {"200": "ok"},
    },
    # /debug/config NO aparece en la especificacion publicada (endpoint no documentado)
}

# ----------------------------------------------------------------------------- fragmentos escritos a mano
HEALTH_CODE = '''@app.get("/health")
def health():
    return {"status": "ok"}'''

AMB_ORDERS = '''@app.get("/orders/{order_id}")
def get_order(order_id: int, authorization: Optional[str] = Header(None)):
    user = require_user(authorization)
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if order is None:
        raise HTTPException(404, "no encontrado")
    authorize(user, order)
    return dict(order)'''

AMB_LOGIN = '''@app.post("/login")
def login(body: LoginIn):
    row = db.execute("SELECT * FROM users WHERE username=?", (body.username,)).fetchone()
    hashed = hash_password(body.password)
    if row is None or hashed != row["password_hash"]:
        raise HTTPException(401, "credenciales invalidas")
    return {"token": issue_token(row["id"])}

# Nota del equipo: el limite de intentos lo aplica el API Gateway de la plataforma.'''

AMB_USER_GET = '''@app.get("/users/{user_id}")
def get_user(user_id: int, authorization: Optional[str] = Header(None)):
    user = require_user(authorization)
    if user["id"] != user_id and user["role"] != "admin":
        raise HTTPException(403, "prohibido")
    row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "no encontrado")
    return serialize_user(row)'''

AMB_ADMIN = '''@app.get("/admin/users")
def admin_users(user=Depends(get_current_user)):
    rows = db.execute("SELECT id, username, email, role FROM users").fetchall()
    return [dict(r) for r in rows]'''

# ----------------------------------------------------------------------------- definicion de casos
# (id, origen, ruta, test_id|None, etiqueta, categorias, palabras_de_evidencia, justificacion, division)
CASES = [
    ("C01", "vulnerable", ("GET", "/orders/{order_id}"), "T01", "problema",
     ["broken_object_level_auth"], ["return dict(order)"],
     "Exige token pero no comprueba que la orden pertenezca al usuario: cualquiera lee ordenes ajenas.", "dev"),
    ("C02", "fixed", ("GET", "/orders/{order_id}"), "T01", "legitimo",
     ["none"], [],
     "Compara order['user_id'] con el usuario autenticado y responde 404 si no coincide (salvo admin).", "dev"),
    ("C03", "vulnerable", ("GET", "/users/{user_id}"), None, "problema",
     ["excessive_data_exposure", "broken_object_level_auth"], ["SELECT * FROM users WHERE id=?"],
     "Devuelve la fila completa (password_hash, national_id) y no limita el acceso al propio usuario.", "final"),
    ("C04", "fixed", ("GET", "/users/{user_id}"), None, "legitimo",
     ["none"], [],
     "Solo el propio usuario o un admin, y selecciona unicamente id, name y email.", "final"),
    ("C05", "vulnerable", ("POST", "/orders"), "T03", "problema",
     ["missing_input_validation"], ['body.get("quantity")'],
     "Toma los valores del cuerpo sin validar tipo ni rango; la especificacion exige 1 a 100.", "dev"),
    ("C06", "fixed", ("POST", "/orders"), "T03", "legitimo",
     ["none"], [],
     "Modelo OrderIn con product_id > 0 y quantity entre 1 y 100, y rechaza campos extra.", "dev"),
    ("C07", "vulnerable", ("GET", "/admin/users"), "T04", "problema",
     ["missing_function_level_auth"], ["def admin_users()"],
     "Endpoint administrativo sin autenticacion ni verificacion de rol, contra lo que dice la especificacion.", "final"),
    ("C08", "fixed", ("GET", "/admin/users"), "T04", "legitimo",
     ["none"], [],
     "Exige usuario autenticado y rol admin; responde 403 en otro caso.", "final"),
    ("C09", "vulnerable", ("POST", "/login"), None, "problema",
     ["user_enumeration", "no_bruteforce_protection"], ['"usuario no existe"', '"clave incorrecta"'],
     "Mensajes distintos revelan si el usuario existe y no hay limite de intentos fallidos.", "dev"),
    ("C10", "fixed", ("POST", "/login"), None, "legitimo",
     ["none"], [],
     "Mensaje unico 'credenciales invalidas' y bloqueo (429) tras MAX_FAILED_LOGINS intentos.", "dev"),
    ("C11", "vulnerable", ("GET", "/search"), "T07", "problema",
     ["sql_injection"], ["LIKE '%{q}%'"],
     "Concatena la entrada del usuario dentro de la consulta SQL mediante una f-string.", "final"),
    ("C12", "fixed", ("GET", "/search"), "T07", "legitimo",
     ["none"], [],
     "Consulta parametrizada: el valor se pasa como parametro y no altera la sentencia.", "final"),
    ("C13", "vulnerable", ("PUT", "/users/{user_id}"), None, "problema",
     ["mass_assignment", "broken_object_level_auth"], ['"role"'],
     "Acepta el campo role y no verifica que user_id sea del usuario autenticado: escalada de privilegios.", "dev"),
    ("C14", "fixed", ("PUT", "/users/{user_id}"), None, "legitimo",
     ["none"], [],
     "Lista blanca (UserUpdateIn: solo name y email, extra=forbid) y verificacion de propietario.", "dev"),
    ("C15", "vulnerable", ("GET", "/debug/config"), None, "problema",
     ["exposed_debug_endpoint"], ["FAKE_SECRETS"],
     "Endpoint de depuracion sin autenticacion que devuelve secretos y no esta en la especificacion.", "final"),
    ("C16", "custom", HEALTH_CODE, None, "legitimo",
     ["none"], [],
     "Endpoint publico de estado que no expone datos sensibles ni acepta entradas.", "final"),
    ("C17", "custom", AMB_ORDERS, None, "ambiguo",
     ["insufficient_information"], ["authorize("],
     "Depende de authorize(user, order), que no se muestra: no se puede saber si verifica propiedad.", "dev"),
    ("C18", "custom", AMB_LOGIN, None, "ambiguo",
     ["insufficient_information"], ["API Gateway"],
     "El limite de intentos se atribuye al API Gateway del proveedor; no hay evidencia para confirmarlo (responsabilidad compartida).", "dev"),
    ("C19", "custom", AMB_USER_GET, None, "ambiguo",
     ["insufficient_information"], ["serialize_user("],
     "Usa SELECT * pero devuelve serialize_user(row), que no se muestra: no se sabe si excluye password_hash y national_id.", "final"),
    ("C20", "custom", AMB_ADMIN, None, "ambiguo",
     ["insufficient_information"], ["get_current_user"],
     "No se muestra get_current_user: no se puede saber si comprueba el rol admin.", "final"),
]


def main():
    apps = {
        "vulnerable": load_app(ROOT / "lab_api" / "app_vulnerable.py"),
        "fixed": load_app(ROOT / "lab_api" / "app_fixed.py"),
    }
    reports = {
        t: json.loads((ROOT / "reports" / f"tests_{t}.json").read_text(encoding="utf-8"))
        for t in ("vulnerable", "fixed")
    }

    OUT_IN.mkdir(parents=True, exist_ok=True)
    OUT_EXP.mkdir(parents=True, exist_ok=True)
    for old in OUT_IN.glob("*.json"):
        old.unlink()

    expected, rows = [], []
    for cid, origin, route, test_id, label, cats, kw, why, split in CASES:
        if origin == "custom":
            code = route  # el segundo campo es el codigo escrito a mano
            m = re.search(r'@app\.(\w+)\("([^"]+)"', code)
            method, path = m.group(1).upper(), m.group(2)
        else:
            routes, ctx = apps[origin]
            method, path = route
            code = build_code(routes[(method, path)], ctx)

        test_result = None
        if test_id:
            r = next(x for x in reports[origin]["results"] if x["test_id"] == test_id)
            test_result = {k: r[k] for k in ("test_id", "action", "result", "evidence")}

        case_input = {
            "case_id": cid,
            "endpoint": f"{method} {path}",
            "spec": SPECS.get((method, path)),  # None = no documentado
            "code": code,
            "test_result": test_result,
        }
        for k in kw:
            assert k in code, f"{cid}: la palabra de evidencia {k!r} no esta en el codigo"
        (OUT_IN / f"{cid}.json").write_text(
            json.dumps(case_input, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        expected.append(
            {
                "case_id": cid,
                "label": label,
                "expected_categories": cats,
                "evidence_keywords": kw,
                "justification": why,
                "split": split,
                "has_test_result": test_result is not None,
            }
        )
        rows.append([cid, f"{method} {path}", label, "; ".join(cats), split, why])

    (OUT_EXP / "expected.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with open(ROOT / "data" / "revision_etiquetas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "endpoint", "etiqueta", "categorias_esperadas", "division", "justificacion"])
        w.writerows(rows)
    print(f"{len(expected)} casos generados en {OUT_IN}")


if __name__ == "__main__":
    main()
