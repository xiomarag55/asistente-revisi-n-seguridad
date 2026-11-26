"""Verificacion ANTES de enviar material a un modelo (requisito del taller: "no se envian contrasenas,
tokens reales ni informacion personal a servicios externos").

Los casos del laboratorio son sinteticos: usan correos @lab.test, tokens de laboratorio (tok-...) y secretos
marcados FAKE. Esta verificacion es independiente del modelo y no cambia el texto que se envia: si el material
contiene algo con aspecto de dato REAL (clave de nube, token JWT, llave privada, tarjeta, correo de un dominio
real, o el valor de una clave de API de este equipo), el envio se bloquea y el caso se analiza solo con reglas.

Solo devuelve el TIPO de lo encontrado, nunca el valor, para no copiar el secreto a los registros.
"""
import os
import re

SYNTHETIC_EMAIL_DOMAINS = ("lab.test", "example.com", "example.org", "example.net")
SYNTHETIC_TLDS = (".test", ".invalid", ".example", ".localhost")

PATTERNS = {
    "clave_aws": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "clave_google": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "clave_tipo_sk": re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
    "token_github": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "token_slack": re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"),
    "token_jwt": re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),
    "llave_privada": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "credenciales_en_url": re.compile(r"\b[a-z][a-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@"),
    "secreto_largo": re.compile(
        r"(?i)\b(?:secret|api[_-]?key|access[_-]?key|private[_-]?key)\w*\W{1,4}[A-Za-z0-9+/_\-]{32,}"),
}
EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@([A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+)\b")
CARD_RUN = re.compile(r"\b(?:\d[ \-]?){13,19}\b")
ENV_SECRET_NAMES = ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY")


class OutboundBlocked(Exception):
    """El material contiene algo con aspecto de dato real; no se envia."""

    def __init__(self, kinds):
        self.kinds = sorted(set(kinds))
        super().__init__("envio bloqueado: " + ", ".join(self.kinds))


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


def _synthetic_domain(domain: str) -> bool:
    d = domain.lower()
    return d in SYNTHETIC_EMAIL_DOMAINS or d.endswith(SYNTHETIC_TLDS)


def find_leaks(text: str) -> list:
    """Lista de TIPOS de dato sensible real hallados (vacia si el material esta limpio)."""
    text = text or ""
    kinds = []
    for kind, rx in PATTERNS.items():
        if rx.search(text):
            kinds.append(kind)
    for m in EMAIL.finditer(text):
        if not _synthetic_domain(m.group(1)):
            kinds.append("correo_de_dominio_real")
            break
    for m in CARD_RUN.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits):
            kinds.append("numero_de_tarjeta")
            break
    for name in ENV_SECRET_NAMES:
        val = os.environ.get(name, "")
        if len(val) >= 8 and val in text:
            kinds.append("clave_de_api_del_equipo")
            break
    return sorted(set(kinds))


def assert_clean(text: str) -> None:
    kinds = find_leaks(text)
    if kinds:
        raise OutboundBlocked(kinds)
