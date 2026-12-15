"""Lab en ligne de commande (DONNÉES SYNTHÉTIQUES). Lancer depuis backend/ après seed_demo :

    python -m scripts.run_lab --all                         # tous les scénarios (prépare les caches)
    python -m scripts.run_lab --scenario rafale_lente
    python -m scripts.run_lab --scenario reference --candidate 0.10 0.50 BENEFICIARY_MISMATCH,NEW_DEVICE_BURST

Chaque exécution est enregistrée (table lab_runs, visible dans la page Lab) au nom de l'analyste
de démo. Ce script ne promeut JAMAIS un modèle : la promotion se fait dans la page Lab, par un humain.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import config, db  # noqa: E402
from lab import registry  # noqa: E402
from lab.scenarios import SCENARIOS  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=config.DB_PATH)
    ap.add_argument("--scenario", choices=list(SCENARIOS))
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--candidate", nargs=3, metavar=("SEUIL_REVIEW", "SEUIL_BLOCK", "GARDE_FOUS"),
                    help="ex. 0.10 0.50 BENEFICIARY_MISMATCH,NEW_DEVICE_BURST (ou '-' pour aucun)")
    a = ap.parse_args(argv)
    names = list(SCENARIOS) if a.all else [a.scenario or "reference"]
    cand = None
    if a.candidate:
        cand = {"review_threshold": float(a.candidate[0]), "block_threshold": float(a.candidate[1]),
                "floor_rules": [] if a.candidate[2] == "-" else a.candidate[2].split(",")}
    conn = db.connect(a.db)
    analyst = {"id": config.ANALYST_ID, "role": "analyst"}
    print("DONNÉES SYNTHÉTIQUES — modèles non ré-entraînés, fenêtre de test (jours 51-60)")
    for n in names:
        r = registry.create_run(conn, analyst, n, cand)
        rep = r["report"]
        print(f"\n[{r['id']}] {rep['scenario_label']} — {rep['fraudes']} fraudes / {rep['transactions']} paiements")
        for k, v in rep["systemes"].items():
            m = v["metriques"]
            print(f"   {k:14s} rappel={m['recall']:.3f} précision={m['precision']:.3f} "
                  f"fraudes_signalées={m['fraudes_signalees']} légitimes_à_tort={m['legitimes_signales_a_tort']}")
        if r["gate"]:
            print("   contrôle avant promotion :", "RÉUSSI" if r["gate"]["passed"] else "ÉCHEC",
                  "; ".join(f"{c['critere']} -> {'ok' if c['ok'] else 'NON'} ({c['valeur']})" for c in r["gate"]["checks"]))
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
