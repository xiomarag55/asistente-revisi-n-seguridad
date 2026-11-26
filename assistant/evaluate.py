"""Evaluador: compara un sistema (reglas, IA o hibrido) con los resultados esperados.

Uso:
    python -m assistant.evaluate --system rules  --split dev
    python -m assistant.evaluate --system ai     --split dev
    python -m assistant.evaluate --system hybrid --split dev
    python -m assistant.evaluate --system ai --split dev --cases C01,C05      # probar pocos casos
    python -m assistant.evaluate --system ai --split final --confirm-final    # solo con el prototipo congelado

El split 'final' esta reservado: no se debe usar para ajustar nada. Exige --confirm-final, ademas:
  - etiquetas revisadas por una persona (data/revision_etiquetas.csv completo),
  - prototipo congelado (python tools/freeze.py) y sin cambios desde entonces,
  - una sola corrida por sistema y modelo (queda en reports/final_runs.jsonl); repetirla exige --repeat-final "motivo".
"""
import argparse
import json
import os
import time
from collections import Counter
from pathlib import Path

from .schema import evidence_traceable

ROOT = Path(__file__).resolve().parent.parent
EXPECTED_VERDICT = {"problema": "problema", "legitimo": "legitimo", "ambiguo": "no_concluyente"}


def load_system(name):
    if name == "rules":
        from .rules import analyze
        return analyze
    if name == "ai":
        from .ai_review import analyze
        return analyze
    if name == "hybrid":
        from .ai_review import analyze_hybrid
        return analyze_hybrid
    raise SystemExit(f"sistema desconocido: {name}")


def _config(system):
    """(proveedor, modelo) que usara el sistema, sin llamar al servicio."""
    if system == "rules":
        return None, None
    from .ai_review import get_provider
    p = get_provider()
    return type(p).__name__, getattr(p, "model", None)


def evaluate(system, split, only=None, out_name=None, verbose=False):
    expected = [e for e in json.loads((ROOT / "data/expected/expected.json").read_text(encoding="utf-8"))
                if e["split"] == split]
    if only:
        expected = [e for e in expected if e["case_id"] in only]
    analyze = load_system(system)

    rows, times = [], []
    for i, e in enumerate(expected, 1):
        case = json.loads((ROOT / f"data/cases/inputs/{e['case_id']}.json").read_text(encoding="utf-8"))
        t0 = time.time()
        res = analyze(case)
        dt = time.time() - t0
        times.append(dt)

        want = EXPECTED_VERDICT[e["label"]]
        got = res["verdict"]
        cats = {f["category"] for f in res["findings"]}
        want_cats = set(e["expected_categories"]) - {"none", "insufficient_information"}
        trace = [evidence_traceable(f.get("evidence"), case) for f in res["findings"]]
        key_hit = None
        if e["label"] == "problema" and res["findings"]:
            blob = " ".join(f["evidence"] for f in res["findings"])
            key_hit = any(k in blob for k in e["evidence_keywords"])
        rows.append({
            "case_id": e["case_id"], "label": e["label"], "expected": want, "got": got,
            "ok": want == got,
            "expected_categories": sorted(want_cats), "got_categories": sorted(cats),
            "category_recall": (want_cats <= cats) if want_cats else None,
            "extra_categories": sorted(cats - want_cats),
            "traceable": trace, "key_evidence_hit": key_hit,
            "human_review": bool(res.get("human_review")), "fallback": bool(res.get("fallback")),
            "flags": res.get("flags", []),
            "seconds": round(dt, 2), "notes": res.get("notes", ""),
            "model": res.get("model"), "checklist": res.get("checklist"), "from_cache": res.get("from_cache"),
            "findings": res["findings"],
        })
        print(f"  [{i}/{len(expected)}] {e['case_id']}: esperado={want:14} obtenido={got:14} "
              f"{'OK ' if want == got else 'ERR'} ({dt:.1f}s)", flush=True)

    problems = [r for r in rows if r["label"] == "problema"]
    legit = [r for r in rows if r["label"] == "legitimo"]
    amb = [r for r in rows if r["label"] == "ambiguo"]
    all_trace = [t for r in rows for t in r["traceable"]]
    summary = {
        "system": system, "split": split, "provider": os.environ.get("AI_PROVIDER", "ollama") if system != "rules" else None,
        "model": next((r["model"] for r in rows if r.get("model")), None) if system != "rules" else None,
        "seed": os.environ.get("AI_SEED", "0"), "temperature": os.environ.get("AI_TEMPERATURE", "0"),
        "n_cases": len(rows),
        "accuracy": f"{sum(r['ok'] for r in rows)}/{len(rows)}",
        "problems_detected": f"{sum(r['got']=='problema' for r in problems)}/{len(problems)}",
        "problems_missed": [r["case_id"] for r in problems if r["got"] != "problema"],
        "category_recall_on_problems": f"{sum(bool(r['category_recall']) for r in problems)}/{len(problems)}",
        "false_alarms": [r["case_id"] for r in legit if r["got"] == "problema"],
        "legit_ok": f"{sum(r['got']=='legitimo' for r in legit)}/{len(legit)}",
        "ambiguous_recognized": f"{sum(r['got']=='no_concluyente' for r in amb)}/{len(amb)}",
        "overconfident_on_ambiguous": [r["case_id"] for r in amb if r["got"] != "no_concluyente"],
        "traceability": f"{sum(all_trace)}/{len(all_trace)}" if all_trace else "n/a",
        "human_review_cases": [r["case_id"] for r in rows if r["human_review"]],
        "fallback_cases": [r["case_id"] for r in rows if r["fallback"]],
        "confusion": {f"{k[0]} -> {k[1]}": v for k, v in Counter((r["expected"], r["got"]) for r in rows).items()},
        "total_seconds": round(sum(times), 2),
        "avg_seconds_per_case": round(sum(times) / max(len(times), 1), 2),
    }
    report = {"summary": summary, "cases": rows}
    suffix = "_subset" if only else ""
    out = ROOT / "reports" / (out_name or f"eval_{system}_{split}{suffix}.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", default="rules", choices=["rules", "ai", "hybrid"])
    ap.add_argument("--split", default="dev", choices=["dev", "final"])
    ap.add_argument("--cases", help="lista separada por comas, p. ej. C01,C05")
    ap.add_argument("--model", help="nombre del modelo (por defecto qwen3:8b en Ollama)")
    ap.add_argument("--provider", choices=["ollama", "gemini", "openai"], help="servicio de IA (por defecto ollama)")
    ap.add_argument("--seed", type=int, default=0, help="semilla del modelo (para medir consistencia)")
    ap.add_argument("--temperature", type=float, default=0.0, help="0 = determinista; >0 = variacion")
    ap.add_argument("--no-cache", action="store_true", help="no reutilizar respuestas guardadas en logs/ai_cache.json")
    ap.add_argument("--confirm-final", action="store_true")
    ap.add_argument("--repeat-final", metavar="MOTIVO", help="permite repetir una evaluacion final ya registrada; el motivo queda anotado")
    a = ap.parse_args()
    if a.split == "final" and not a.confirm_final:
        raise SystemExit("El split 'final' esta reservado. Usa --confirm-final solo cuando el prototipo este congelado.")
    if a.model:
        os.environ["AI_MODEL"] = a.model
    if a.provider:
        os.environ["AI_PROVIDER"] = a.provider
    if a.split == "final":
        from . import freeze
        if a.cases:
            raise SystemExit("La evaluacion final se corre con los 10 casos reservados completos (sin --cases).")
        ok, msg = freeze.labels_reviewed()
        if not ok:
            raise SystemExit(msg)
        ok, msg = freeze.check_freeze()
        if not ok:
            raise SystemExit(msg)
        prov, mdl = _config(a.system)
        prev = freeze.previous_final_runs(a.system, prov, mdl)
        if prev and not a.repeat_final:
            raise SystemExit(f"Ya existe una evaluacion final de '{a.system}' con este modelo (ver reports/final_runs.jsonl). "
                             "Si debe repetirse por una causa tecnica (no para mejorar el resultado), use --repeat-final \"motivo\"; "
                             "el motivo queda registrado y debe declararse en el informe.")
    os.environ["AI_SEED"] = str(a.seed)
    os.environ["AI_TEMPERATURE"] = str(a.temperature)
    if a.no_cache:
        from . import ai_review
        ai_review.USE_CACHE = False
    only = set(a.cases.split(",")) if a.cases else None
    print(f"== {a.system} / {a.split} / seed={a.seed} temp={a.temperature} ==", flush=True)
    tag = f"_s{a.seed}_t{a.temperature}" if (a.seed or a.temperature) else ""
    name = f"eval_{a.system}_{a.split}{'_subset' if only else ''}{tag}.json"
    report, out = evaluate(a.system, a.split, only, out_name=name)
    if a.split == "final":
        from . import freeze
        freeze.register_final(report["summary"], a.repeat_final or "")
        print("Evaluacion final registrada en reports/final_runs.jsonl")
    s = report["summary"]
    print("\nRESUMEN")
    for k, v in s.items():
        if k not in ("system", "split"):
            print(f"  {k}: {v}")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
