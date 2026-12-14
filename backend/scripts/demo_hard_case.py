"""Cas difficile officiel en ligne de commande : rafale de petits paiements depuis un
NOUVEL appareil, via le vrai flux (demande -> jeton -> confirmation). DONNEES SYNTHETIQUES.

Lancer depuis backend/ (apres seed_demo) :  python -m scripts.demo_hard_case [--payer P00404]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import config, db  # noqa: E402
from app.services import demo_service  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=config.DB_PATH)
    ap.add_argument("--payer", default=None, help="payeur (défaut : compte démo 'Client habituel')")
    ap.add_argument("--merchant", default=None)
    a = ap.parse_args(argv)
    conn = db.connect(a.db)
    payer_id = a.payer or conn.execute(
        "SELECT user_id FROM demo_accounts WHERE label='Client habituel'").fetchone()[0]
    user = dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?",
                             (payer_id,)).fetchone())
    out = demo_service.run_hard_case(conn, user, merchant_id=a.merchant)
    print(out["scenario"])
    print(f"Payeur {out['payer_id']} -> commerçant {out['merchant_id']}, nouvel appareil {out['new_device_id']}")
    for r in out["results"]:
        print(f"  {r['payment_id']}  {r['amount_centimes'] // 100:>6} DZD  {r['decision']:9s} {r['status']:12s} score={r['score']:.2f}")
        for reason in r["reasons"][:3]:
            print(f"      - {reason['label']}")
    print(out["note"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
