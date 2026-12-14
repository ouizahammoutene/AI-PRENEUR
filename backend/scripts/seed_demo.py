"""Cree la base de demo depuis data/raw/*.csv (DONNEES SYNTHETIQUES).

Lancer depuis backend/ :  python -m scripts.seed_demo [--db chemin] [--keep]

- users      : payeurs (users.csv), un compte par commercant (merchants.csv), 1 analyste
- merchants  : merchants.csv (compte enregistre = registered_account_id)
- wallets    : un par payeur et par commercant ; soldes de demo (pas de vrais fonds)
- devices    : appareils vus dans l'historique (premiere apparition)
- payments   : historique de transactions.csv, source='seed_csv', SANS ledger ni
               mouvement de solde (passe hors du systeme de portefeuilles simules)
- labels.csv n'est JAMAIS charge en base (anti-fuite).
"""
from __future__ import annotations

import argparse
import csv
import sys
import json
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import config, db  # noqa: E402

CATEGORY_FR = {
    "alimentation": "Alimentation", "boulangerie": "Boulangerie", "pharmacie": "Pharmacie",
    "recharge_telephonique": "Recharge téléphonique", "restauration": "Restauration",
    "services": "Services", "transport_taxi": "Taxi", "vetements": "Vêtements",
}


def norm_ts(s: str, shift_days: int = 0) -> str:
    """'2026-09-01T00:03:07+01:00' -> format unique en base, décalé de shift_days jours."""
    if not s.endswith("+01:00"):
        raise ValueError(f"fuseau inattendu : {s}")
    return config.fmt(datetime.fromisoformat(s) + timedelta(days=shift_days))


def compute_shift_days(last_ts: str, demo_date: date) -> int:
    """Décalage (jours entiers) pour que le dernier jour d'historique soit la VEILLE de la démo.
    Jours entiers : heures, écarts et ordre des paiements sont conservés à l'identique."""
    last_day = datetime.fromisoformat(last_ts).date()
    return ((demo_date - timedelta(days=1)) - last_day).days


def _read(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _opt_float(v: str):
    return float(v) if v not in ("", None) else None


def seed(db_path: Path, raw_dir: Path = config.RAW_DIR, reset: bool = True, quiet: bool = False,
         demo_date: date | None = None, shift: bool = True) -> dict:
    t0 = time.time()
    if reset:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(db_path) + suffix)
            if p.exists():
                p.unlink()
    users = _read(raw_dir / "users.csv")
    merchants = _read(raw_dir / "merchants.csv")
    txs = _read(raw_dir / "transactions.csv")
    now_s = config.fmt(config.now())
    demo_date = demo_date or config.now().date()
    shift_days = compute_shift_days(max(t["timestamp"] for t in txs), demo_date) if shift else 0

    # Comptes demo : choix deterministe a partir de l'historique
    per_payer = Counter(t["payer_id"] for t in txs)
    ranked = [p for p, _ in per_payer.most_common()]
    demo_payer, low_payer, third_payer = ranked[0], ranked[1], ranked[2]
    fav = Counter(t["merchant_id"] for t in txs if t["payer_id"] == demo_payer).most_common(2)
    demo_merchant = fav[0][0]
    second_merchant = fav[1][0] if len(fav) > 1 else merchants[1]["merchant_id"]

    conn = db.connect(db_path)
    db.init_schema(conn)
    with db.immediate(conn):
        conn.executemany(
            "INSERT INTO users (id, role, display_name, home_wilaya, created_at) VALUES (?, 'payer', ?, ?, ?)",
            [(u["payer_id"], f"Client {u['payer_id']}", u["home_wilaya"], norm_ts(u["account_created_at"], shift_days))
             for u in users])
        conn.executemany(
            "INSERT INTO users (id, role, display_name, home_wilaya, created_at) VALUES (?, 'merchant', ?, ?, ?)",
            [(m["merchant_id"], f"Commerce {m['merchant_id']}", m["wilaya"], norm_ts(m["created_at"], shift_days))
             for m in merchants])
        conn.execute(
            "INSERT INTO users (id, role, display_name, home_wilaya, created_at) VALUES (?, 'analyst', ?, NULL, ?)",
            (config.ANALYST_ID, "Analyste fraude (démo)", now_s))
        conn.executemany(
            "INSERT INTO merchants (id, user_id, name, category, wilaya, lat, lon, account_id) VALUES (?,?,?,?,?,?,?,?)",
            [(m["merchant_id"], m["merchant_id"],
              f"{CATEGORY_FR.get(m['category'], m['category'].capitalize())} {m['merchant_id']} — {m['wilaya']}",
              m["category"], m["wilaya"], float(m["lat"]), float(m["lon"]), m["registered_account_id"])
             for m in merchants])
        wallets = []
        for u in users:
            bal = config.DEMO_LOW_BALANCE_CENTIMES if u["payer_id"] == low_payer else config.DEMO_PAYER_BALANCE_CENTIMES
            wallets.append((u["payer_id"], f"ACC_{u['payer_id']}", bal, now_s))
        wallets += [(m["merchant_id"], m["registered_account_id"], 0, now_s) for m in merchants]
        conn.executemany(
            "INSERT INTO wallets (owner_user_id, account_id, balance_centimes, updated_at) VALUES (?,?,?,?)", wallets)

        first_seen: dict[tuple, tuple] = {}
        for t in txs:
            key = (t["payer_device_id"], t["payer_id"])
            ts = norm_ts(t["timestamp"], shift_days)
            if key not in first_seen or ts < first_seen[key][0]:
                first_seen[key] = (ts, t["device_os"])
        conn.executemany(
            "INSERT INTO devices (id, user_id, os, first_seen_at) VALUES (?,?,?,?)",
            [(d, p, os_, ts) for (d, p), (ts, os_) in first_seen.items()])

        conn.executemany(
            "INSERT INTO payments (id, request_id, payer_user_id, merchant_id, amount_centimes, qr_type, qr_age_s, "
            "beneficiary_account_id, idempotency_key, device_id, device_os, payer_lat, payer_lon, created_at, "
            "score, decision, model_version, reasons_json, status, source) "
            "VALUES (?, NULL, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, 'SETTLED', 'seed_csv')",
            [(t["tx_id"], t["payer_id"], t["merchant_id"], int(t["amount_dzd"]) * 100, t["qr_type"],
              _opt_float(t["qr_age_seconds"]), t["beneficiary_account_id"], t["payer_device_id"], t["device_os"],
              _opt_float(t["payer_lat"]), _opt_float(t["payer_lon"]), norm_ts(t["timestamp"], shift_days))
             for t in txs])

        demo = [
            (demo_payer, "Client habituel", f"Payeur avec le plus long historique ({per_payer[demo_payer]} paiements). Solde 50 000 DZD.", 1),
            (third_payer, "Client 2", f"Autre payeur actif ({per_payer[third_payer]} paiements). Solde 50 000 DZD.", 2),
            (low_payer, "Client solde faible", "Solde de 500 DZD : démontre le refus pour solde insuffisant.", 3),
            (demo_merchant, "Commerçant habituel", "Commerce le plus fréquenté par le client habituel.", 4),
            (second_merchant, "Commerçant 2", "Deuxième commerce du client habituel.", 5),
            (config.ANALYST_ID, "Analyste", "File de revue et verdicts.", 6),
        ]
        conn.executemany("INSERT INTO demo_accounts (user_id, label, description, sort_order) VALUES (?,?,?,?)", demo)
        conn.execute(
            "INSERT INTO audit_log (ts, actor, action, entity_type, entity_id, details_json) "
            "VALUES (?, 'seed_demo', 'DATABASE_SEEDED', 'database', ?, ?)",
            (now_s, str(db_path), json.dumps({"payments": len(txs), "synthetic": True, "shift_days": shift_days,
                                              "demo_date": demo_date.isoformat()})))
        from engine import model_io
        reg_path = model_io.MODELS_DIR / "registry.json"
        if reg_path.exists():
            for r in json.loads(reg_path.read_text(encoding="utf-8")):
                conn.execute(
                    "INSERT INTO model_registry (version, path, metrics_json, status, approved_by, approved_at) "
                    "VALUES (?,?,?,?,?,?)",
                    (r["version"], r["path"], json.dumps({**r["metrics"], "review_threshold": r["review_threshold"],
                                                          "block_threshold": r["block_threshold"],
                                                          "synthetic_data": True}),
                     r["status"], r["approved_by"], r["approved_at"]))

    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("users", "merchants", "wallets", "devices", "payments", "ledger_entries", "demo_accounts")}
    conn.close()
    counts["seconds"] = round(time.time() - t0, 1)
    counts["shift_days"] = shift_days
    if not quiet:
        print(f"Base créée : {db_path}")
        for k, v in counts.items():
            print(f"  {k:15s} {v}")
        print("Comptes démo :", ", ".join(f"{d[1]}={d[0]}" for d in demo))
        print(f"Historique décalé de {shift_days} jours : il se termine la veille du {demo_date.isoformat()}.")
        print("DONNÉES SYNTHÉTIQUES — aucun vrai compte, aucune vraie banque.")
    return {"counts": counts, "demo": {d[1]: d[0] for d in demo}, "shift_days": shift_days}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", type=Path, default=config.DB_PATH)
    ap.add_argument("--raw", type=Path, default=config.RAW_DIR)
    ap.add_argument("--demo-date", type=date.fromisoformat, default=None,
                    help="date de la démo (AAAA-MM-JJ) ; l'historique finit la veille. Défaut : aujourd'hui")
    ap.add_argument("--no-shift", action="store_true", help="garder les dates d'origine (sept.-oct. 2026)")
    a = ap.parse_args(argv)
    seed(a.db, a.raw, demo_date=a.demo_date, shift=not a.no_shift)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
