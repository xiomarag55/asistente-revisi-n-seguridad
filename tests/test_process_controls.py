"""Controles del proceso: etiquetas revisadas, congelamiento, evaluacion final una sola vez, consistencia y metricas manuales."""
import csv
import json
import sys
from pathlib import Path

import pytest

from assistant import evaluate, freeze

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import consistency  # noqa: E402
import review_metrics  # noqa: E402


def _csv(path, rows):
    cols = ["id", "etiqueta", "revisado_por", "fecha_revision", "decision", "comentario"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({**{c: "" for c in cols}, **r})


def _expected(path, labels):
    path.write_text(json.dumps([{"case_id": k, "label": v} for k, v in labels.items()]), encoding="utf-8")


# ------------------------------------------------------------------ etiquetas
def test_un_csv_sin_firmar_bloquea_el_final(tmp_path):
    e = tmp_path / "e.json"; c = tmp_path / "c.csv"
    _expected(e, {"C01": "problema"})
    _csv(c, [{"id": "C01", "etiqueta": "problema"}])  # sin revisado_por, fecha ni decision
    ok, msg = freeze.labels_reviewed(c, e)
    assert ok is False and "revisado_por" in msg


def test_etiquetas_completas_y_coherentes_se_aceptan(tmp_path):
    e = tmp_path / "e.json"; c = tmp_path / "c.csv"
    _expected(e, {"C01": "problema", "C02": "legitimo"})
    _csv(c, [{"id": "C01", "etiqueta": "problema", "revisado_por": "Ana", "fecha_revision": "2026-11-26", "decision": "confirma"},
             {"id": "C02", "etiqueta": "legitimo", "revisado_por": "Luis", "fecha_revision": "2026-11-26", "decision": "corrige"}])
    assert freeze.labels_reviewed(c, e)[0] is True


def test_etiqueta_del_csv_distinta_de_la_del_evaluador_bloquea(tmp_path):
    e = tmp_path / "e.json"; c = tmp_path / "c.csv"
    _expected(e, {"C01": "problema"})
    _csv(c, [{"id": "C01", "etiqueta": "legitimo", "revisado_por": "Ana", "fecha_revision": "x", "decision": "corrige"}])
    ok, msg = freeze.labels_reviewed(c, e)
    assert not ok and "no coincide" in msg


def test_falta_un_caso_o_la_decision_bloquea(tmp_path):
    e = tmp_path / "e.json"; c = tmp_path / "c.csv"
    _expected(e, {"C01": "problema", "C02": "legitimo"})
    _csv(c, [{"id": "C01", "etiqueta": "problema", "revisado_por": "Ana", "fecha_revision": "x", "decision": "tal vez"}])
    ok, msg = freeze.labels_reviewed(c, e)
    assert not ok and "C02" in msg and "decision" in msg


# ------------------------------------------------------------------ congelar
def test_sin_congelar_no_se_puede_correr_el_final(tmp_path):
    assert freeze.check_freeze(tmp_path / "FREEZE.json")[0] is False


def test_congelado_y_sin_cambios_pasa_y_un_cambio_lo_detecta(tmp_path, monkeypatch):
    p = tmp_path / "FREEZE.json"
    freeze.write_freeze(p)
    assert freeze.check_freeze(p)[0] is True
    real = freeze.fingerprint()
    monkeypatch.setattr(freeze, "fingerprint", lambda: {**real, "code_sha256": "otro"})
    ok, msg = freeze.check_freeze(p)
    assert not ok and "codigo" in msg


def test_cambiar_las_respuestas_esperadas_tras_congelar_se_detecta(tmp_path, monkeypatch):
    p = tmp_path / "FREEZE.json"
    freeze.write_freeze(p)
    real = freeze.fingerprint()
    monkeypatch.setattr(freeze, "fingerprint", lambda: {**real, "expected_sha256": "otro"})
    ok, msg = freeze.check_freeze(p)
    assert not ok and "respuestas esperadas" in msg


# ------------------------------------------------------------------ final una sola vez
def test_el_final_se_registra_y_una_repeticion_queda_marcada(tmp_path):
    log = tmp_path / "final_runs.jsonl"
    summary = {"system": "ai", "provider": "GeminiProvider", "model": "m", "seed": "0", "temperature": "0",
               "n_cases": 10, "accuracy": "8/10"}
    assert freeze.previous_final_runs("ai", "GeminiProvider", "m", log) == []
    freeze.register_final(summary, path=log)
    assert len(freeze.previous_final_runs("ai", "GeminiProvider", "m", log)) == 1
    assert freeze.previous_final_runs("ai", "GeminiProvider", "otro", log) == []      # otro modelo = otra configuracion
    freeze.register_final(summary, "se cayo la red a mitad de corrida", path=log)
    last = json.loads(log.read_text(encoding="utf-8").splitlines()[-1])
    assert last["repeat_reason"] == "se cayo la red a mitad de corrida" and last["code_sha256"]


def test_el_cli_rechaza_el_final_sin_etiquetas_revisadas(monkeypatch):
    # Simula etiquetas sin revisar, sin depender del CSV ya firmado del entregable.
    monkeypatch.setattr(freeze, "labels_reviewed", lambda *a, **k: (False, "faltan etiquetas revisadas"))
    monkeypatch.setattr(sys, "argv", ["evaluate", "--system", "rules", "--split", "final", "--confirm-final"])
    with pytest.raises(SystemExit) as e:
        evaluate.main()
    assert "etiquetas" in str(e.value)


def test_el_cli_rechaza_el_final_sin_confirmacion(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["evaluate", "--system", "rules", "--split", "final"])
    with pytest.raises(SystemExit) as e:
        evaluate.main()
    assert "reservado" in str(e.value)


# ------------------------------------------------------------------ consistencia
def _rep(rows, **summ):
    return {"summary": {"system": "ai", "model": "m", **summ},
            "cases": [{"case_id": c, "got": g, "got_categories": cats} for c, g, cats in rows]}


def test_consistencia_cuenta_solo_casos_comunes_y_detecta_cambios():
    base = _rep([("C01", "problema", ["a"]), ("C02", "legitimo", []), ("C05", "problema", ["b"])])
    otra = _rep([("C01", "problema", ["a"]), ("C02", "problema", ["x"])])
    r = consistency.compare(base, otra)
    assert r["n_casos_comparados"] == 2 and r["mismo_veredicto"] == "1/2" and r["consistencia_veredicto_pct"] == 50.0


def test_consistencia_distingue_mismo_veredicto_con_otras_categorias():
    r = consistency.compare(_rep([("C01", "problema", ["a"])]), _rep([("C01", "problema", ["a", "b"])]))
    assert r["mismo_veredicto"] == "1/1" and r["mismas_categorias"] == "0/1"


# ------------------------------------------------------------------ metricas de revision humana
def test_plantillas_y_resumen_no_inventan_valores(tmp_path):
    ev = tmp_path / "eval.json"
    ev.write_text(json.dumps({"summary": {"system": "rules"}, "cases": [
        {"case_id": "C01", "findings": [{"id": "F-C01-1", "category": "x", "recommendation": "haz algo"}]},
        {"case_id": "C02", "findings": []}]}), encoding="utf-8")
    rc, tc = tmp_path / "rec.csv", tmp_path / "t.csv"
    assert review_metrics.make_templates([ev], rc, tc) == (1, 2)
    res = review_metrics.summarize(rc, tc)
    assert res["recomendaciones_utiles"]["rules"]["pendientes"] == 1
    assert res["recomendaciones_utiles"]["rules"]["porcentaje_utiles"] is None
    assert res["tiempo_revision"]["casos_medidos"] == 0


def test_resumen_con_datos_completos(tmp_path):
    rc, tc = tmp_path / "rec.csv", tmp_path / "t.csv"
    with open(rc, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=review_metrics.REC_COLS); w.writeheader()
        for i, (v, c) in enumerate([("si", "si"), ("si", "no"), ("parcial", "si"), ("si", "si")]):
            w.writerow({"sistema": "ai", "caso": f"C0{i}", "hallazgo": f"F{i}", "categoria": "x", "recomendacion": "r",
                        "valida_tecnicamente": v, "concreta": c, "responsable_claro": "si", "revisor": "a", "comentario": ""})
    with open(tc, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=review_metrics.TIME_COLS); w.writeheader()
        w.writerow({"caso": "C01", "minutos_manual": "10", "minutos_con_asistente": "4", "revisor": "a", "comentario": ""})
        w.writerow({"caso": "C02", "minutos_manual": "6", "minutos_con_asistente": "2", "revisor": "a", "comentario": ""})
        w.writerow({"caso": "C03", "minutos_manual": "", "minutos_con_asistente": "", "revisor": "", "comentario": ""})
    res = review_metrics.summarize(rc, tc)
    assert res["recomendaciones_utiles"]["ai"] == {"total": 4, "revisadas": 4, "utiles": 2, "porcentaje_utiles": 50.0, "pendientes": 0}
    t = res["tiempo_revision"]
    assert t["casos_medidos"] == 2 and t["casos_totales"] == 3 and t["promedio_minutos_manual"] == 8.0
    assert t["promedio_minutos_con_asistente"] == 3.0 and t["reduccion_pct"] == 62.5


# ------------------------------------------------------------------ resultados de practica (regresion)
def test_resultados_de_practica_no_cambian_con_los_controles_nuevos():
    """Los controles del proceso no tocan el analisis: reglas 8/10 y, con las respuestas reales guardadas, IA 7/10 e hibrido 9/10."""
    import subprocess
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "replay_hybrid.py")], capture_output=True, text=True, cwd=ROOT)
    assert out.returncode == 0, out.stderr[-400:]
    res = json.loads((ROOT / "reports" / "hibrido_dev_replay.json").read_text(encoding="utf-8"))
    assert res["aciertos"] == {"ai": "7/10", "rules": "8/10", "hybrid": "9/10"}
