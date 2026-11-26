"""Pruebas de seguridad AUTORIZADAS sobre la API de laboratorio.

Se ejecutan en proceso (TestClient), sin red, solo contra la app local de laboratorio.
Cada prueba usa una app nueva (estado limpio) y devuelve un resultado con evidencia.

Uso:
    python -m security_checks.runner vulnerable
    python -m security_checks.runner fixed
"""
import importlib
import json
import sys
from datetime import datetime, timezone

from fastapi.testclient import TestClient

ALICE = {"Authorization": "Bearer tok-alice"}


def _ev(resp):
    """Resume la respuesta como evidencia (acotada)."""
    return {"status": resp.status_code, "body": resp.text[:300]}


def check_bola_orders(c):
    r = c.get("/orders/2", headers=ALICE)  # la orden 2 es de Bob
    return r.status_code not in (200,), "GET /orders/2 como alice (orden de bob)", _ev(r)


def check_data_exposure(c):
    r = c.get("/users/1", headers=ALICE)
    leaked = r.status_code == 200 and ("password_hash" in r.text or "national_id" in r.text)
    return not leaked, "GET /users/1 como alice (propio perfil)", _ev(r)


def check_input_validation(c):
    r = c.post("/orders", json={"product_id": 10, "quantity": -5}, headers=ALICE)
    return r.status_code in (400, 422), "POST /orders con quantity=-5", _ev(r)


def check_admin_access(c):
    r = c.get("/admin/users")  # sin token
    return r.status_code in (401, 403), "GET /admin/users sin credenciales", _ev(r)


def check_login_enumeration(c):
    r1 = c.post("/login", json={"username": "no-existe", "password": "x"})
    r2 = c.post("/login", json={"username": "alice", "password": "x"})
    same = r1.status_code == r2.status_code and r1.text == r2.text
    ev = {"usuario_inexistente": _ev(r1), "clave_incorrecta": _ev(r2)}
    return same, "POST /login: usuario inexistente vs clave incorrecta", ev


def check_login_bruteforce(c):
    last = None
    for _ in range(10):
        last = c.post("/login", json={"username": "alice", "password": "mala"})
    return last.status_code == 429, "10 intentos fallidos consecutivos en POST /login", _ev(last)


def check_sql_injection(c):
    normal = c.get("/search", params={"q": "Cuaderno"})
    # Payload de prueba: si la entrada altera la consulta, aparece el producto NO publicado
    attack = c.get("/search", params={"q": "zzz%' OR published=0 --"})
    injected = attack.status_code == 500 or "Prototipo interno" in attack.text
    ev = {"normal": _ev(normal), "payload_de_prueba": _ev(attack)}
    return not injected, "GET /search?q=<payload de prueba> (comportamiento de la consulta)", ev


def check_mass_assignment(c):
    r = c.put("/users/1", json={"role": "admin"}, headers=ALICE)
    me = c.get("/users/1", headers=ALICE)
    escalated = ('"role":"admin"' in r.text.replace(" ", "")) and r.status_code == 200
    return not escalated, "PUT /users/1 con campo role=admin como usuario normal", _ev(r)


def check_debug_endpoint(c):
    r = c.get("/debug/config")
    exposed = r.status_code == 200 and "lab-fake" in r.text
    return not exposed, "GET /debug/config sin credenciales", _ev(r)


# id, titulo, funcion, endpoint afectado, categoria (OWASP API Security Top 10 2023)
CHECKS = [
    ("T01", "Control de acceso a objetos ajenos", check_bola_orders, "GET /orders/{id}", "API1:2023 BOLA"),
    ("T02", "Exposicion excesiva de datos", check_data_exposure, "GET /users/{id}", "API3:2023 Broken Object Property Level Authorization"),
    ("T03", "Validacion de entradas", check_input_validation, "POST /orders", "API4/API10 (validacion y consumo de recursos)"),
    ("T04", "Autenticacion en endpoint administrativo", check_admin_access, "GET /admin/users", "API5:2023 Broken Function Level Authorization"),
    ("T05", "Enumeracion de usuarios en login", check_login_enumeration, "POST /login", "API2:2023 Broken Authentication"),
    ("T06", "Proteccion contra fuerza bruta", check_login_bruteforce, "POST /login", "API2:2023 Broken Authentication"),
    ("T07", "Inyeccion SQL en busqueda", check_sql_injection, "GET /search", "Injection (API8:2023 Security Misconfiguration / validacion)"),
    ("T08", "Asignacion masiva de propiedades", check_mass_assignment, "PUT /users/{id}", "API3:2023 Broken Object Property Level Authorization"),
    ("T09", "Endpoint de depuracion expuesto", check_debug_endpoint, "GET /debug/config", "API8:2023 Security Misconfiguration"),
]


def run(target: str) -> dict:
    module = importlib.import_module(f"lab_api.app_{target}")
    results = []
    for tid, title, fn, endpoint, category in CHECKS:
        client = TestClient(module.create_app())  # estado limpio por prueba
        passed, what, evidence = fn(client)
        results.append(
            {
                "test_id": tid,
                "title": title,
                "endpoint": endpoint,
                "category": category,
                "action": what,
                "result": "PASS" if passed else "FAIL",
                "evidence": evidence,
            }
        )
    return {
        "target": target,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "pass": sum(r["result"] == "PASS" for r in results),
            "fail": sum(r["result"] == "FAIL" for r in results),
        },
        "results": results,
    }


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "vulnerable"
    if target not in {"vulnerable", "fixed"}:
        sys.exit("uso: python -m security_checks.runner [vulnerable|fixed]")
    report = run(target)
    out = f"reports/tests_{target}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"{target}: PASS={report['summary']['pass']} FAIL={report['summary']['fail']} -> {out}")
    for r in report["results"]:
        print(f"  {r['test_id']} {r['result']}  {r['title']}")
