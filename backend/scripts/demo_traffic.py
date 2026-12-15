"""Génère du trafic de DÉMONSTRATION par le VRAI flux de paiement (demande -> jeton ->
confirmation -> moteur), pour que le tableau de bord et la file de l'analyste ne soient pas
vides. DONNÉES SYNTHÉTIQUES.

Lancer depuis backend/ (après seed_demo) :
    python -m scripts.demo_traffic [--normal 60] [--simulate-verdicts]

- paiements ordinaires : payeurs actifs, commerçant et appareil habituels, montant typique ;
- scénarios : 2 cas difficiles (rafale, nouvel appareil), 2 montants extrêmes, 1 nouvel appareil isolé ;
- --simulate-verdicts : ajoute des verdicts SIMULÉS (simulated=1) sur une partie des alertes, à partir
  du scénario connu du script. Ils sont affichés et comptés à part, jamais comme décisions humaines.
Les comptes démo (Client habituel, etc.) ne sont pas utilisés, pour garder la démo en direct propre.
"""
from __future__ import annotations

import argparse
import random
import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import config, db  # noqa: E402
from app.services import analyst_service, demo_service, payment_service  # noqa: E402


def _user(conn, uid):
    return dict(conn.execute("SELECT id, role, display_name, home_wilaya FROM users WHERE id=?", (uid,)).fetchone())


def _habits(conn, payer):
    m = conn.execute("SELECT merchant_id, COUNT(*) n FROM payments WHERE payer_user_id=? GROUP BY merchant_id "
                     "ORDER BY n DESC LIMIT 1", (payer,)).fetchone()[0]
    d = conn.execute("SELECT device_id, device_os, COUNT(*) n FROM payments WHERE payer_user_id=? "
                     "GROUP BY device_id ORDER BY n DESC LIMIT 1", (payer,)).fetchone()
    amts = [r[0] for r in conn.execute("SELECT amount_centimes FROM payments WHERE payer_user_id=? AND merchant_id=?",
                                       (payer, m))]
    return m, d["device_id"], d["device_os"], amts


def _pay(conn, payer_user, merchant_id, amount_centimes, device, os_, actor):
    mrow = conn.execute("SELECT user_id, lat, lon FROM merchants WHERE id=?", (merchant_id,)).fetchone()
    req = payment_service.create_payment_request(conn, {"id": mrow["user_id"], "role": "merchant"}, amount_centimes,
                                                 actor=actor)
    return payment_service.confirm_payment(conn, payer_user, req["token"], "dt-" + secrets.token_hex(8),
                                           {"device_id": device, "device_os": os_, "lat": mrow["lat"], "lon": mrow["lon"]},
                                           actor=actor)


def run(db_path: Path, n_normal: int = 60, simulate_verdicts: bool = False, seed: int = 7) -> dict:
    rng = random.Random(seed)
    conn = db.connect(db_path)
    demo_ids = {r[0] for r in conn.execute("SELECT user_id FROM demo_accounts")}
    payers = [r[0] for r in conn.execute(
        "SELECT payer_user_id FROM payments WHERE source='seed_csv' GROUP BY payer_user_id HAVING COUNT(*) >= 60")]
    payers = [p for p in payers if p not in demo_ids]
    rng.shuffle(payers)
    actor = "demo:traffic"
    out = {"normal": [], "scenarios": []}
    it = iter(payers)
    for _ in range(n_normal):
        p = next(it)
        m, dev, os_, amts = _habits(conn, p)
        r = _pay(conn, _user(conn, p), m, int(rng.choice(amts)), dev, os_, actor)
        out["normal"].append(r["decision"])
    for _ in range(2):   # cas difficile officiel
        p = next(it)
        res = demo_service.run_hard_case(conn, _user(conn, p))
        out["scenarios"] += [("burst_new_device", x["payment_id"], x["decision"]) for x in res["results"]]
    for _ in range(2):   # montant extrême, appareil habituel
        p = next(it)
        m, dev, os_, amts = _habits(conn, p)
        r = _pay(conn, _user(conn, p), m, max(80_000 * 100, 200 * max(amts)), dev, os_, actor)
        out["scenarios"].append(("amount_extreme", r["payment_id"], r["decision"]))
    p = next(it)          # nouvel appareil isolé, montant courant
    m, _, _, amts = _habits(conn, p)
    r = _pay(conn, _user(conn, p), m, int(rng.choice(amts)), "DNEW-" + secrets.token_hex(3).upper(), "Android", actor)
    out["scenarios"].append(("new_device_single", r["payment_id"], r["decision"]))

    n_sim = 0
    if simulate_verdicts:
        analyst = _user(conn, config.ANALYST_ID)
        sim_map = {"burst_new_device": "CONFIRMED_FRAUD", "amount_extreme": "LEGITIMATE"}
        for kind, pid, dec in out["scenarios"]:
            a = conn.execute("SELECT id FROM alerts WHERE payment_id=? AND status='OPEN'", (pid,)).fetchone()
            if a and kind in sim_map and rng.random() < 0.5:
                analyst_service.record_verdict(conn, analyst, a["id"], sim_map[kind],
                                               "Verdict SIMULÉ par scripts/demo_traffic.py", simulated=True)
                n_sim += 1
    out["simulated_verdicts"] = n_sim
    conn.close()
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=config.DB_PATH)
    ap.add_argument("--normal", type=int, default=60)
    ap.add_argument("--simulate-verdicts", action="store_true")
    a = ap.parse_args(argv)
    out = run(a.db, a.normal, a.simulate_verdicts)
    from collections import Counter
    print("DONNÉES SYNTHÉTIQUES — trafic de démonstration par le vrai flux de paiement")
    print("Paiements ordinaires :", dict(Counter(out["normal"])))
    print("Scénarios :", dict(Counter(f"{k}:{d}" for k, _, d in out["scenarios"])))
    print("Verdicts simulés (comptés à part) :", out["simulated_verdicts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
