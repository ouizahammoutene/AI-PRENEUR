"""Manifeste d'empreintes SHA-256 du dataset et du modèle FIGÉS (MANIFEST_SHA256.json, racine).

À n'exécuter QUE après une régénération du dataset ou un réentraînement décidés explicitement :
le test tests/test_frozen_manifest.py échoue tant que le manifeste ne correspond plus aux fichiers.

    python -m scripts.make_manifest --raison "pourquoi le manifeste change"

- "immuables" : data/raw/*.csv, modèles v1, métriques publiées, référence d'auto-contrôle.
  Vérifiés strictement par les tests.
- "etat_initial_modifiable" : models/production.json et models/registry.json, qui changent
  légitimement lors d'une promotion dans le Lab. Enregistrés pour information (diagnostic).
- "garde_fous_retenus" : les règles bloquantes décidées par l'équipe et les comptes de test attendus
  (TP, FP, TN, FN) ; un test échoue si la production ne les utilise plus.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "MANIFEST_SHA256.json"
IMMUTABLE_GLOBS = ["data/raw/*.csv", "models/qrs_xgboost_v1.joblib", "models/qrs_hgb_v1_baseline.joblib",
                   "models/metrics_v1.json", "models/reference_qrs-xgboost-v1.json"]
MUTABLE = ["models/production.json", "models/registry.json"]


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def collect() -> dict:
    imm = {}
    for g in IMMUTABLE_GLOBS:
        files = sorted(ROOT.glob(g))
        if not files:
            raise FileNotFoundError(g)
        for p in files:
            imm[p.relative_to(ROOT).as_posix()] = sha256(p)
    mut = {m: sha256(ROOT / m) for m in MUTABLE if (ROOT / m).exists()}
    out = {"immuables": imm, "etat_initial_modifiable": mut}
    # Garde-fous bloquants retenus par l'équipe (production.json, "configurations") : vérifiés par
    # tests/test_frozen_manifest.py et par scripts/check_model.py (diagnostic).
    ptr = json.loads((ROOT / "models" / "production.json").read_text(encoding="utf-8"))
    conf = ptr.get("configurations", {}).get(ptr["version"])
    if conf:
        out["garde_fous_retenus"] = {"version": ptr["version"], "configuration": conf["nom"],
                                     "regles_bloquantes": sorted(conf["floor_rules"]),
                                     "test_attendu": {k: conf["metriques"]["systeme"]["test"][k] for k in
                                                      ("fraudes_signalees", "legitimes_signales_a_tort",
                                                       "legitimes_autorises", "fraudes_manquees")}}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raison", required=True, help="pourquoi le manifeste est (re)généré")
    a = ap.parse_args(argv)
    data = collect()
    data = {"description": "Empreintes SHA-256 du dataset synthetique et du modele v1 figes (QR Sentinel).",
            "genere_le": datetime.now().astimezone().isoformat(timespec="seconds"), "raison": a.raison, **data}
    MANIFEST.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{MANIFEST.name} : {len(data['immuables'])} fichiers immuables, {len(data['etat_initial_modifiable'])} fichiers d'état")
    return 0


if __name__ == "__main__":
    sys.exit(main())
