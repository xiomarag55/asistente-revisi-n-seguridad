"""Verificacion previa al envio: nada con aspecto de dato real sale hacia el servicio de IA."""
import json
from pathlib import Path

import pytest

from assistant import ai_review
from assistant.outbound_check import OutboundBlocked, assert_clean, find_leaks
from assistant.providers import FakeProvider

ROOT = Path(__file__).resolve().parent.parent


def load(cid):
    return json.loads((ROOT / f"data/cases/inputs/{cid}.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def no_log(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_review, "LOG_PATH", tmp_path / "calls.jsonl")


def test_los_20_casos_sinteticos_pasan_la_verificacion():
    """El material real del laboratorio (correos @lab.test, tokens tok-..., FAKE_SECRETS) no se bloquea."""
    for p in sorted((ROOT / "data/cases/inputs").glob("*.json")):
        case = json.loads(p.read_text(encoding="utf-8"))
        msg = ai_review.SYSTEM_PROMPT + ai_review.build_user_message(case)
        assert find_leaks(msg) == [], p.name


@pytest.mark.parametrize("texto,tipo", [
    ("clave AKIAABCDEFGHIJKLMNOP", "clave_aws"),
    ("AIza" + "A" * 35, "clave_google"),
    ("sk-" + "a1B2" * 8, "clave_tipo_sk"),
    ("eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk123", "token_jwt"),
    ("-----BEGIN RSA PRIVATE KEY-----", "llave_privada"),
    ("postgres://admin:hunter2@db.interno:5432/x", "credenciales_en_url"),
    ("api_key = 'Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0LmNb'", "secreto_largo"),
    ("contacto: maria.perez@empresa-real.com", "correo_de_dominio_real"),
    ("tarjeta 4111 1111 1111 1111", "numero_de_tarjeta"),
])
def test_detecta_datos_con_aspecto_real(texto, tipo):
    assert tipo in find_leaks(texto)


def test_no_confunde_datos_sinteticos_ni_numeros_comunes():
    assert find_leaks("alice@lab.test bob@example.com tok-alice FAKE_SECRETS sha256$abc 1234567890123") == []


def test_la_clave_de_api_del_propio_equipo_nunca_se_envia(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "clave-de-prueba-12345")
    assert find_leaks("hola clave-de-prueba-12345 fin") == ["clave_de_api_del_equipo"]
    with pytest.raises(OutboundBlocked):
        assert_clean("x clave-de-prueba-12345")


def test_el_aviso_no_contiene_el_valor_encontrado():
    try:
        assert_clean("AKIAABCDEFGHIJKLMNOP")
    except OutboundBlocked as e:
        assert "AKIAABCDEFGHIJKLMNOP" not in str(e)


def test_envio_bloqueado_no_llama_al_modelo_usa_reglas_y_queda_en_la_bitacora(tmp_path):
    case = load("C01")
    case["code"] += "\n# aws_key = AKIAABCDEFGHIJKLMNOP\n"
    fp = FakeProvider(["{}"])
    res = ai_review.analyze(case, fp)
    assert fp.calls == []                                   # el modelo nunca recibio el material
    assert res["fallback"] is True and res["human_review"] is True
    assert "envio_bloqueado" in res["flags"] and "ia_no_disponible" not in res["flags"]
    assert res["verdict"] == "problema"                     # las reglas siguen analizando
    rec = json.loads((tmp_path / "calls.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["blocked_before_send"] is True and rec["leak_kinds"] == ["clave_aws"]
    assert "AKIAABCDEFGHIJKLMNOP" not in json.dumps(rec)    # la bitacora guarda el tipo, no el secreto


def test_hibrido_con_envio_bloqueado_tambien_se_detiene():
    case = load("C01")
    case["code"] += "\n# token = eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijk123\n"
    fp = FakeProvider(["{}"])
    res = ai_review.analyze_hybrid(case, fp)
    assert fp.calls == [] and res["system"] == "hybrid" and "envio_bloqueado" in res["flags"]


def test_una_falla_del_servicio_de_ia_queda_en_la_bitacora_sin_claves(tmp_path):
    from assistant.providers import ProviderError
    case = load("C01")
    fp = FakeProvider([ProviderError("Gemini respondio HTTP 429")])
    res = ai_review.analyze(case, fp)
    assert res["fallback"] is True and "ia_no_disponible" in res["flags"] and res["verdict"] == "problema"
    rec = json.loads((tmp_path / "calls.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert rec["accepted"] is False and "429" in rec["service_error"] and rec["case_id"] == "C01"
