"""Analiza la API de laboratorio completa y devuelve los hallazgos en JSON (stdout).

Combina las pruebas autorizadas (security_checks.runner) con las reglas estaticas (assistant.rules)
aplicadas a cada endpoint del codigo fuente. Lo usa el frontend web.

Uso: python tools/analyze_api.py [vulnerable|fixed]
"""
import ast
import json
import re
import sys
import textwrap
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assistant.rules import TEST_CATEGORY, analyze  # noqa: E402
from assistant.schema import CATEGORY_INFO  # noqa: E402
from security_checks.runner import run  # noqa: E402

HTTP_METHODS = {"get", "post", "put", "delete", "patch"}


def _norm_endpoint(ep):
    return re.sub(r"\{[^}]*\}", "{}", ep)


def extract_endpoints(source):
    lines = source.splitlines()
    out = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for d in node.decorator_list:
            if (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)
                    and d.func.attr in HTTP_METHODS and d.args and isinstance(d.args[0], ast.Constant)):
                start = min(x.lineno for x in node.decorator_list)
                code = textwrap.dedent("\n".join(lines[start - 1:node.end_lineno]))
                out.append({
                    "endpoint": f"{d.func.attr.upper()} {d.args[0].value}",
                    "function": node.name,
                    "line": start,
                    "code": code,
                })
    return sorted(out, key=lambda e: e["line"])


def main(target):
    t0 = time.time()
    source = (ROOT / "lab_api" / f"app_{target}.py").read_text(encoding="utf-8")
    tests = run(target)["results"]
    endpoints = extract_endpoints(source)

    findings = []
    for i, ep in enumerate(endpoints, 1):
        case_id = f"E{i:02d}"
        ep_tests = [t for t in tests if _norm_endpoint(t["endpoint"]) == _norm_endpoint(ep["endpoint"])]
        merged = {}
        for test in ep_tests or [None]:
            case = {"case_id": case_id, "endpoint": ep["endpoint"], "code": ep["code"],
                    "spec": None, "test_result": test}
            for f in analyze(case)["findings"]:
                confirmed = bool(test and test["result"] == "FAIL"
                                 and TEST_CATEGORY.get(test["test_id"]) == f["category"])
                if f["category"] not in merged or confirmed:
                    merged[f["category"]] = (f, test, confirmed)
        for n, (f, test, confirmed) in enumerate(merged.values(), 1):
            findings.append({
                **f,
                "id": f"F-{case_id}-{n}",
                "endpoint": ep["endpoint"],
                "function": ep["function"],
                "line": ep["line"],
                "test_id": test["test_id"] if confirmed else None,
                "owasp": test["category"] if confirmed else None,
                "confirmed_by_test": confirmed,
            })

    tests_out = [{k: t[k] for k in ("test_id", "title", "endpoint", "category", "action", "result")}
                 for t in tests]
    print(json.dumps({
        "target": target,
        "analyzed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "seconds": round(time.time() - t0, 2),
        "endpoints": [{k: e[k] for k in ("endpoint", "function", "line")} for e in endpoints],
        "tests": tests_out,
        "findings": findings,
        "categories": {k: {"priority": v[0]} for k, v in CATEGORY_INFO.items()},
    }, ensure_ascii=False))


if __name__ == "__main__":
    tgt = sys.argv[1] if len(sys.argv) > 1 else "vulnerable"
    if tgt not in {"vulnerable", "fixed"}:
        sys.exit("uso: python tools/analyze_api.py [vulnerable|fixed]")
    main(tgt)
