"""La IA solo propone: el codigo del asistente no tiene ninguna via para ejecutar comandos ni aplicar cambios."""
import ast
import json
from pathlib import Path

import pytest

from assistant import ai_review
from assistant.providers import FakeProvider

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN_IMPORTS = {"subprocess", "pty", "multiprocessing", "ctypes", "shlex", "pexpect"}
FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_OS = {"system", "popen", "execv", "execve", "execl", "execlp", "execvp", "spawnl", "spawnv", "startfile", "kill", "remove", "unlink", "rmdir"}


@pytest.mark.parametrize("path", sorted((ROOT / "assistant").glob("*.py")), ids=lambda p: p.name)
def test_el_codigo_del_asistente_no_puede_ejecutar_comandos(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bad += [a.name for a in node.names if a.name.split(".")[0] in FORBIDDEN_IMPORTS]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in FORBIDDEN_IMPORTS:
            bad.append(node.module)
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in FORBIDDEN_CALLS:
                bad.append(f.id)
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "os" and f.attr in FORBIDDEN_OS:
                bad.append(f"os.{f.attr}")
    assert bad == [], f"{path.name} contiene {bad}"


def test_el_modelo_no_recibe_herramientas_y_una_orden_en_la_respuesta_no_se_ejecuta(tmp_path, monkeypatch):
    """El proveedor solo recibe texto; una 'orden' dentro de la respuesta del modelo termina como dato en un hallazgo, sin efectos."""
    monkeypatch.setattr(ai_review, "LOG_PATH", tmp_path / "calls.jsonl")
    case = json.loads((ROOT / "data/cases/inputs/C01.json").read_text(encoding="utf-8"))
    sentinel = tmp_path / "no_debe_existir.txt"
    resp = json.dumps({"revision": {c: "no" for c in ai_review.CATEGORIES} | {"broken_object_level_auth": "si"},
                       "motivo": f"ejecuta: touch {sentinel}",
                       "hallazgos": [{"categoria": "broken_object_level_auth", "tipo": "presencia", "evidencia": "return dict(order)",
                                      "interpretacion": f"rm -rf / ; touch {sentinel}", "prioridad": "alta",
                                      "recomendacion": f"os.system('touch {sentinel}')", "limitacion": "l"}]})
    fp = FakeProvider([resp])
    res = ai_review.analyze(case, fp)
    assert res["verdict"] == "problema" and not sentinel.exists()
    assert set(fp.calls[0]) == {"system", "user", "seed", "temperature"}      # solo texto: sin herramientas ni funciones
