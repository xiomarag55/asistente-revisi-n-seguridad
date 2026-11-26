"""Recalcula el HIBRIDO (IA + reglas) sobre el split dev SIN llamar al modelo: reutiliza las respuestas reales que el
modelo dio y quedaron en la bitacora (resultados_previos/ai_calls_v2.jsonl, qwen3:8b, semilla 0, temperatura 0).

No reemplaza la corrida real del hibrido (python -m assistant.evaluate --system hybrid --split dev); sirve para
comprobar el calculo en cualquier computador y para tener evidencia aunque la cache local no este disponible.

Uso:  python tools/replay_hybrid.py        ->  reports/hibrido_dev_replay.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from assistant import ai_review, rules  # noqa: E402
from assistant.schema import evidence_traceable  # noqa: E402
from assistant.providers import FakeProvider  # noqa: E402

WANT = {"problema": "problema", "legitimo": "legitimo", "ambiguo": "no_concluyente"}


def main():
    log_path = ROOT / "resultados_previos" / "ai_calls_v2.jsonl"
    calls = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    expected = {e["case_id"]: e for e in json.loads((ROOT / "data/expected/expected.json").read_text(encoding="utf-8"))}
    dev_ids = [c for c, e in expected.items() if e["split"] == "dev"]
    first = {}
    for c in calls:                                   # primera respuesta de cada caso dev (la corrida de evaluacion)
        if c["case_id"] in dev_ids and c["case_id"] not in first:
            first[c["case_id"]] = c["raw_response"]
    missing = [c for c in dev_ids if c not in first]
    if missing:
        raise SystemExit(f"Faltan respuestas guardadas para: {missing}")
    ai_review.USE_CACHE = False
    import tempfile
    ai_review.LOG_PATH = Path(tempfile.mkdtemp()) / "replay.jsonl"      # no ensucia logs/ai_calls.jsonl
    rows, ok = [], {"ai": 0, "rules": 0, "hybrid": 0}
    trace = {"ai": [], "rules": [], "hybrid": []}
    human = []
    for cid in dev_ids:
        case = json.loads((ROOT / f"data/cases/inputs/{cid}.json").read_text(encoding="utf-8"))
        a = ai_review.analyze(case, FakeProvider([first[cid]]))
        h = ai_review.analyze_hybrid(case, FakeProvider([first[cid]]))
        r = rules.analyze(case)
        want = WANT[expected[cid]["label"]]
        for k, v in (("ai", a), ("rules", r), ("hybrid", h)):
            ok[k] += v["verdict"] == want
            trace[k] += [evidence_traceable(f.get("evidence"), case) for f in v["findings"]]
        if h.get("human_review"):
            human.append(cid)
        rows.append({"case_id": cid, "esperado": want, "ia": a["verdict"], "reglas": r["verdict"],
                     "hibrido": h["verdict"], "hibrido_ok": h["verdict"] == want, "revision_humana": bool(h.get("human_review"))})
        print(f"{cid}: esperado={want:14} IA={a['verdict']:14} reglas={r['verdict']:14} hibrido={h['verdict']:14} "
              f"{'OK ' if h['verdict'] == want else 'ERR'}")
    n = len(dev_ids)
    out = {"nota": "Recalculado desde respuestas reales registradas en la bitacora; no es una nueva llamada al modelo.",
           "modelo_de_las_respuestas": next((c["model"] for c in calls), None),
           "aciertos": {k: f"{v}/{n}" for k, v in ok.items()},
           "trazabilidad": {k: (f"{sum(v)}/{len(v)}" if v else "n/a") for k, v in trace.items()},
           "hibrido_casos_a_revision_humana": human, "casos": rows}
    dest = ROOT / "reports" / "hibrido_dev_replay.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nAciertos:", out["aciertos"], "| trazabilidad:", out["trazabilidad"], "| a revision humana (hibrido):", human,
          f"-> {dest.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
