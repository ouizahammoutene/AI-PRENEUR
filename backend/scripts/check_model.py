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


def manifest_status() -> dict:
    """Fichiers figés modifiés ? Production toujours dans son état initial (pas de promotion Lab) ?"""
    import hashlib
    import json
    root = BACKEND.parent
    path = root / "MANIFEST_SHA256.json"
    if not path.exists():
        return {"manifeste": "absent"}
    man = json.loads(path.read_text(encoding="utf-8"))
    changed = [rel for rel, h in man["immuables"].items()
               if not (root / rel).exists() or hashlib.sha256((root / rel).read_bytes()).hexdigest() != h]
    mut = [rel for rel, h in man.get("etat_initial_modifiable", {}).items()
           if not (root / rel).exists() or hashlib.sha256((root / rel).read_bytes()).hexdigest() != h]
    return {"fichiers figés modifiés": ", ".join(changed) if changed else "aucun",
            "production / registre": "état initial" if not mut else
            "modifiés depuis le gel (promotion ou restauration via le Lab, ou réentraînement)"}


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
    print("\nGel (MANIFEST_SHA256.json) :")
    for k, v in manifest_status().items():
        print(f"  {k}: {v}")
    if not r["ok"]:
        print("\n=> Le dataset et le modèle sont FIGÉS : ne pas réentraîner sans décision de l'équipe.\n"
              "   Copier toute cette sortie (et celle de run_tests.bat) pour diagnostic.")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
