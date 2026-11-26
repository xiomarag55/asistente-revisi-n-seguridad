"""Metricas que necesitan a una persona: RECOMENDACIONES UTILES y TIEMPO DE REVISION HUMANA.

1) Generar las plantillas a partir de los resultados de una evaluacion:
       python tools/review_metrics.py templates reports/eval_rules_dev.json reports/eval_ai_dev.json reports/eval_hybrid_dev.json
   -> reports/revision_recomendaciones.csv   (una fila por recomendacion que dio el sistema)
   -> reports/tiempos_revision.csv           (una fila por caso)

2) Una persona las completa (ver docs/PAUTA_REVISION.md; la pauta se fija ANTES de mirar los resultados).

3) Resumir:
       python tools/review_metrics.py summary
   -> reports/metricas_revision.json  y tabla en pantalla. Si faltan filas por completar, lo dice: no inventa valores.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REC_CSV = ROOT / "reports" / "revision_recomendaciones.csv"
TIME_CSV = ROOT / "reports" / "tiempos_revision.csv"
OUT_JSON = ROOT / "reports" / "metricas_revision.json"
REC_COLS = ["sistema", "caso", "hallazgo", "categoria", "recomendacion",
            "valida_tecnicamente", "concreta", "responsable_claro", "revisor", "comentario"]
TIME_COLS = ["caso", "minutos_manual", "minutos_con_asistente", "revisor", "comentario"]


def _read(path):
    return list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))


def make_templates(eval_paths, rec_path=REC_CSV, time_path=TIME_CSV):
    recs, cases = [], []
    for ep in eval_paths:
        rep = json.loads(Path(ep).read_text(encoding="utf-8"))
        system = rep["summary"]["system"]
        for c in rep["cases"]:
            if c["case_id"] not in cases:
                cases.append(c["case_id"])
            for f in c.get("findings", []):
                recs.append({"sistema": system, "caso": c["case_id"], "hallazgo": f["id"], "categoria": f["category"],
                             "recomendacion": f["recommendation"]})
    rec_path.parent.mkdir(exist_ok=True)
    with open(rec_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=REC_COLS, lineterminator="\n")
        w.writeheader()
        for r in recs:
            w.writerow({**{k: "" for k in REC_COLS}, **r})
    with open(time_path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=TIME_COLS, lineterminator="\n")
        w.writeheader()
        for cid in sorted(cases):
            w.writerow({**{k: "" for k in TIME_COLS}, "caso": cid})
    return len(recs), len(cases)


def _num(x):
    try:
        v = float(str(x).replace(",", "."))
        return v if v >= 0 else None
    except ValueError:
        return None


def summarize(rec_path=REC_CSV, time_path=TIME_CSV):
    out = {"recomendaciones_utiles": {}, "tiempo_revision": {}}
    if rec_path.exists():
        by = {}
        for r in _read(rec_path):
            by.setdefault(r["sistema"], []).append(r)
        for system, rows in by.items():
            done = [r for r in rows if r["valida_tecnicamente"].strip().lower() in ("si", "parcial", "no")
                    and r["concreta"].strip().lower() in ("si", "no")]
            useful = [r for r in done if r["valida_tecnicamente"].strip().lower() == "si"
                      and r["concreta"].strip().lower() == "si"]
            out["recomendaciones_utiles"][system] = {
                "total": len(rows), "revisadas": len(done), "utiles": len(useful),
                "porcentaje_utiles": round(100 * len(useful) / len(done), 1) if done else None,
                "pendientes": len(rows) - len(done),
            }
    if time_path.exists():
        rows = _read(time_path)
        done = [(r["caso"], _num(r["minutos_manual"]), _num(r["minutos_con_asistente"])) for r in rows]
        done = [d for d in done if d[1] is not None and d[2] is not None]
        if done:
            m = sum(d[1] for d in done) / len(done)
            a = sum(d[2] for d in done) / len(done)
            out["tiempo_revision"] = {
                "casos_medidos": len(done), "casos_totales": len(rows),
                "promedio_minutos_manual": round(m, 2), "promedio_minutos_con_asistente": round(a, 2),
                "reduccion_pct": round(100 * (m - a) / m, 1) if m > 0 else None,
            }
        else:
            out["tiempo_revision"] = {"casos_medidos": 0, "casos_totales": len(rows)}
    return out


def main(argv):
    if len(argv) >= 3 and argv[1] == "templates":
        n_rec, n_cases = make_templates(argv[2:])
        print(f"Plantillas creadas: {n_rec} recomendaciones y {n_cases} casos.\n"
              f"  {REC_CSV.relative_to(ROOT)}\n  {TIME_CSV.relative_to(ROOT)}")
    elif len(argv) == 2 and argv[1] == "summary":
        res = summarize()
        OUT_JSON.parent.mkdir(exist_ok=True)
        OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        print("RECOMENDACIONES UTILES (pauta: tecnicamente valida Y concreta)")
        if not res["recomendaciones_utiles"]:
            print("  (sin datos: faltan las plantillas o no estan completadas)")
        for s, v in res["recomendaciones_utiles"].items():
            pct = "n/d" if v["porcentaje_utiles"] is None else f"{v['porcentaje_utiles']} %"
            print(f"  {s:8} utiles {v['utiles']}/{v['revisadas']} ({pct})  | pendientes de revisar: {v['pendientes']}")
        t = res["tiempo_revision"]
        print("TIEMPO DE REVISION HUMANA")
        if t.get("casos_medidos"):
            print(f"  {t['casos_medidos']}/{t['casos_totales']} casos medidos | manual {t['promedio_minutos_manual']} min | "
                  f"con asistente {t['promedio_minutos_con_asistente']} min | reduccion {t['reduccion_pct']} %")
        else:
            print("  (sin datos: completen minutos_manual y minutos_con_asistente)")
        print(f"-> {OUT_JSON.relative_to(ROOT)}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
