"""Diagnostic : versions installées + auto-contrôle du modèle de production.
Code de sortie 0 si le modèle redonne exactement les scores de l'entraînement, 1 sinon.

    python -m scripts.check_model
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import config  # noqa: E402
from engine import selfcheck  # noqa: E402


def main() -> int:
    print("Environnement :")
    for k, v in selfcheck.environment().items():
        print(f"  {k:10s} {v}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = selfcheck.run(config.RAW_DIR)
    print("\nAuto-contrôle du modèle :", "OK" if r["ok"] else "ÉCHEC")
    for k, v in r.items():
        if k != "ok":
            print(f"  {k}: {v}")
    if not r["ok"]:
        print("\n=> Réentraîner localement : scripts\\train_model.bat (même recette, environ 15 s),\n"
              "   puis scripts\\reset_demo.bat.")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
