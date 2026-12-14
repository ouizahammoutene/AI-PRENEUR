"""Diagnostic : versions installées + auto-contrôle du modèle de production.
Code de sortie 0 si le modèle redonne exactement les scores de l'entraînement, si les garde-fous retenus
sont actifs et si les comptes du test recalculés ici sont ceux publiés ; 1 sinon.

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


def configuration_status() -> dict:
    """Garde-fous retenus toujours actifs ? Et comptes du TEST recalculés SUR CETTE MACHINE
    (même pipeline que l'évaluation) comparés aux comptes publiés. C'est ici qu'apparaît un écart
    du type « 342 contre 313 » : le diagnostic l'affiche au lieu de le cacher."""
    import json
    import pandas as pd
    from engine import model_io
    from engine.feature_pipeline import build_feature_table, load_raw
    from engine.features import FEATURE_NAMES
    from engine.thresholds import combined_severity
    from lab.metrics import binary_metrics
    from scripts.train_v1 import rule_hits, severity
    man = json.loads((BACKEND.parent / "MANIFEST_SHA256.json").read_text(encoding="utf-8"))
    g = man.get("garde_fous_retenus")
    prod = model_io.load_production()
    if g is None or prod is None:
        return {"ok": False, "garde-fous": "manifeste ou modèle de production absent"}
    floors = sorted(prod["floor_rules"])
    ok_floor = floors == g["regles_bloquantes"]
    tx, m, u = load_raw(config.RAW_DIR)
    labels = pd.read_csv(config.RAW_DIR / "labels.csv", keep_default_na=False)
    F, txs = build_feature_table(tx, m, u, keep_transactions=True)
    lab = labels.set_index("tx_id").loc[F["tx_id"]].reset_index()
    te = (lab["split"] == "test").to_numpy()
    y = lab["is_fraud"].to_numpy(dtype=int)
    hits = rule_hits([t for t, k in zip(txs, te) if k], F.loc[te])
    proba = prod["model"].predict_proba(F.loc[te, FEATURE_NAMES].to_numpy(dtype=float))[:, 1]
    sev = combined_severity(proba, severity(hits, set(prod["floor_rules"])), prod["review_threshold"], prod["block_threshold"])
    mt = binary_metrics(sev, y[te])
    got = {k: mt[k] for k in g["test_attendu"]}
    ok_test = got == g["test_attendu"]
    fmt = lambda d: f"TP={d['fraudes_signalees']} FP={d['legitimes_signales_a_tort']} TN={d['legitimes_autorises']} FN={d['fraudes_manquees']}"  # noqa: E731
    return {"ok": ok_floor and ok_test,
            "garde-fous bloquants": f"{', '.join(floors)} -> {'OK' if ok_floor else 'DIFFÉRENTS de ' + ', '.join(g['regles_bloquantes'])}",
            "test recalculé ici": fmt(got),
            "test publié (Linux)": fmt(g["test_attendu"]),
            "comparaison": "identique" if ok_test else "DIFFÉRENT : copier toute cette sortie"}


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
    print("\nConfiguration de production (garde-fous retenus, chiffres du test) :")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        c = configuration_status()
    for k, v in c.items():
        if k != "ok":
            print(f"  {k}: {v}")
    if not (r["ok"] and c["ok"]):
        print("\n=> Le dataset et le modèle sont FIGÉS : ne pas réentraîner sans décision de l'équipe.\n"
              "   Copier toute cette sortie (et celle de run_tests.bat) pour diagnostic.")
    return 0 if r["ok"] and c["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
