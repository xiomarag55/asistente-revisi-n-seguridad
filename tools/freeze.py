"""Congela el prototipo antes de la evaluacion final.

Uso (desde la carpeta del proyecto):
    python tools/freeze.py                 # comprueba etiquetas revisadas y escribe reports/FREEZE.json
    python tools/freeze.py --status        # solo muestra si sigue congelado
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assistant import freeze  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true", help="solo comprobar si el prototipo sigue congelado")
    ap.add_argument("--note", default="", help="nota opcional que se guarda junto al congelamiento")
    a = ap.parse_args()
    if a.status:
        ok, msg = freeze.check_freeze()
        print(("OK: " if ok else "NO: ") + msg)
        raise SystemExit(0 if ok else 1)
    ok, msg = freeze.labels_reviewed()
    if not ok:
        raise SystemExit(msg + "\n\nNo se congela hasta que las etiquetas esten revisadas.")
    rec = freeze.write_freeze(note=a.note)
    print(f"Prototipo congelado ({rec['frozen_at']}).")
    for k in ("code_sha256", "prompt_sha256", "inputs_sha256", "expected_sha256"):
        print(f"  {k}: {rec[k][:16]}...")
    print("-> reports/FREEZE.json\nDesde ahora nadie cambia el codigo, las instrucciones del modelo ni los casos.")


if __name__ == "__main__":
    main()
