"""Control del proceso de evaluacion: etiquetas revisadas, prototipo congelado, evaluacion final una sola vez.

Estas comprobaciones NO miden nada: solo impiden (y dejan constancia de) los atajos que quitarian valor a
la evaluacion final. Todo se guarda en reports/ para poder mostrarlo en la sustentacion.

Flujo:
  1) Revisar las 20 etiquetas:        completar data/revision_etiquetas.csv (revisado_por, fecha_revision, decision)
  2) Congelar el prototipo:           python tools/freeze.py        -> reports/FREEZE.json
  3) Evaluacion final (una vez):      python -m assistant.evaluate --system ... --split final --confirm-final
                                      -> reports/final_runs.jsonl
"""
import csv
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS_CSV = ROOT / "data" / "revision_etiquetas.csv"
EXPECTED = ROOT / "data" / "expected" / "expected.json"
FREEZE_PATH = ROOT / "reports" / "FREEZE.json"
FINAL_LOG = ROOT / "reports" / "final_runs.jsonl"
DECISIONS = ("confirma", "corrige")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint() -> dict:
    """Huellas del codigo, las instrucciones del modelo, las entradas y las respuestas esperadas."""
    code = hashlib.sha256()
    for p in sorted((ROOT / "assistant").glob("*.py")):
        code.update(p.name.encode())
        code.update(p.read_bytes())
    inputs = hashlib.sha256()
    for p in sorted((ROOT / "data" / "cases" / "inputs").glob("*.json")):
        inputs.update(p.name.encode())
        inputs.update(p.read_bytes())
    from . import ai_review  # importacion tardia: evita ciclos y costo si no se usa
    return {
        "code_sha256": code.hexdigest(),
        "prompt_sha256": _sha(ai_review.SYSTEM_PROMPT.encode()),
        "inputs_sha256": inputs.hexdigest(),
        "expected_sha256": _sha(EXPECTED.read_bytes()),
    }


# ----------------------------------------------------------------------------- 1) etiquetas revisadas
def labels_reviewed(csv_path: Path = LABELS_CSV, expected_path: Path = EXPECTED):
    """(ok, mensaje). Exige que cada uno de los casos tenga quien reviso, fecha y decision, y que la
    etiqueta del CSV coincida con la que usa el evaluador (expected.json)."""
    try:
        rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig", newline="")))
        expected = {e["case_id"]: e for e in json.loads(Path(expected_path).read_text(encoding="utf-8"))}
    except (OSError, ValueError) as e:
        return False, f"No se pudo leer la revision de etiquetas ({e})."
    problems = []
    ids = {r.get("id", "").strip() for r in rows}
    for cid in sorted(set(expected) - ids):
        problems.append(f"{cid}: no aparece en el CSV")
    for r in rows:
        cid = r.get("id", "").strip()
        if cid not in expected:
            problems.append(f"{cid or '(sin id)'}: no existe en expected.json")
            continue
        if not (r.get("revisado_por") or "").strip():
            problems.append(f"{cid}: falta 'revisado_por'")
        if not (r.get("fecha_revision") or "").strip():
            problems.append(f"{cid}: falta 'fecha_revision'")
        if (r.get("decision") or "").strip().lower() not in DECISIONS:
            problems.append(f"{cid}: 'decision' debe ser confirma o corrige")
        if (r.get("etiqueta") or "").strip() != expected[cid]["label"]:
            problems.append(f"{cid}: la etiqueta del CSV ({r.get('etiqueta')}) no coincide con expected.json "
                            f"({expected[cid]['label']}); si la corrigieron, actualicen los dos archivos")
    if problems:
        return False, ("Las etiquetas todavia no estan revisadas por una persona (el taller lo exige):\n  - "
                       + "\n  - ".join(problems[:12]) + ("\n  - ..." if len(problems) > 12 else ""))
    return True, f"{len(rows)} etiquetas revisadas."


# ----------------------------------------------------------------------------- 2) congelar
def write_freeze(path: Path = FREEZE_PATH, note: str = "") -> dict:
    rec = {
        "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "note": note,
        **fingerprint(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    return rec


def check_freeze(path: Path = FREEZE_PATH):
    """(ok, mensaje). La evaluacion final exige un congelamiento previo y que nada haya cambiado despues."""
    if not path.exists():
        return False, "El prototipo no esta congelado. Ejecuten primero:  python tools/freeze.py"
    frozen = json.loads(path.read_text(encoding="utf-8"))
    now = fingerprint()
    names = {"code_sha256": "el codigo del asistente o las instrucciones del modelo",
             "prompt_sha256": "las instrucciones del modelo",
             "inputs_sha256": "los casos de entrada", "expected_sha256": "las respuestas esperadas"}
    changed = [names[k] for k in names if frozen.get(k) != now[k]]
    if changed:
        return False, ("Cambio algo despues de congelar el prototipo: " + "; ".join(dict.fromkeys(changed)) +
                       ".\nSi fue intencional, vuelvan a congelar (python tools/freeze.py) y anoten el motivo en la bitacora; "
                       "no ajusten nada mirando resultados del split final.")
    return True, f"Prototipo congelado el {frozen['frozen_at']}."


# ----------------------------------------------------------------------------- 3) final una sola vez
def previous_final_runs(system, provider, model, path: Path = FINAL_LOG):
    if not path.exists():
        return []
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if r.get("system") == system and r.get("provider") == provider and r.get("model") == model:
            out.append(r)
    return out


def register_final(summary: dict, repeat_reason: str = "", path: Path = FINAL_LOG) -> dict:
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "system": summary.get("system"), "provider": summary.get("provider"), "model": summary.get("model"),
        "seed": summary.get("seed"), "temperature": summary.get("temperature"),
        "n_cases": summary.get("n_cases"), "accuracy": summary.get("accuracy"),
        "repeat_reason": repeat_reason or None,
        **fingerprint(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec
