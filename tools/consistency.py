"""Consistencia: compara dos corridas del MISMO sistema sobre los mismos casos (por ejemplo semilla 0 / temperatura 0
contra semilla 1 / temperatura 0.7) y cuenta cuantos casos cambian de veredicto o de categorias.

Uso:
    python -m assistant.evaluate --system ai --split dev --cases C01,C09,C13,C17 --seed 1 --temperature 0.7
    python tools/consistency.py reports/eval_ai_dev.json reports/eval_ai_dev_subset_s1_t0.7.json

Se comparan solo los casos presentes en las dos corridas. Salida: reports/consistencia.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def compare(base: dict, other: dict) -> dict:
    a = {c["case_id"]: c for c in base["cases"]}
    b = {c["case_id"]: c for c in other["cases"]}
    common = sorted(set(a) & set(b))
    rows = []
    for cid in common:
        same_verdict = a[cid]["got"] == b[cid]["got"]
        same_cats = a[cid]["got_categories"] == b[cid]["got_categories"]
        rows.append({
            "case_id": cid,
            "veredicto_base": a[cid]["got"], "veredicto_repeticion": b[cid]["got"],
            "categorias_base": a[cid]["got_categories"], "categorias_repeticion": b[cid]["got_categories"],
            "mismo_veredicto": same_verdict, "mismas_categorias": same_cats,
        })
    n = len(rows)
    sv, sc = sum(r["mismo_veredicto"] for r in rows), sum(r["mismas_categorias"] for r in rows)
    sa, sb = base["summary"], other["summary"]
    return {
        "n_casos_comparados": n,
        "mismo_veredicto": f"{sv}/{n}" if n else "n/a",
        "mismas_categorias": f"{sc}/{n}" if n else "n/a",
        "consistencia_veredicto_pct": round(100 * sv / n, 1) if n else None,
        "base": {k: sa.get(k) for k in ("system", "model", "seed", "temperature")},
        "repeticion": {k: sb.get(k) for k in ("system", "model", "seed", "temperature")},
        "casos": rows,
    }


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    base = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    other = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    res = compare(base, other)
    if not res["n_casos_comparados"]:
        raise SystemExit("Las dos corridas no tienen casos en comun.")
    out = ROOT / "reports" / "consistencia.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Casos comparados: {res['n_casos_comparados']}  | mismo veredicto: {res['mismo_veredicto']}  | "
          f"mismas categorias: {res['mismas_categorias']}")
    for r in res["casos"]:
        flag = "igual " if r["mismo_veredicto"] and r["mismas_categorias"] else "CAMBIA"
        print(f"  {r['case_id']}: {flag}  {r['veredicto_base']} -> {r['veredicto_repeticion']}")
    print(f"-> {out}")


if __name__ == "__main__":
    main(sys.argv)
