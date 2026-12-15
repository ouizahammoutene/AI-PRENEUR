"""Captures d'écrans clés, sur COPIES (base neuve + copie de models/), comme run_isolated.py.

Usage (racine du projet) :  python e2e/captures_ecrans.py --out docs/captures_v2 [--chrome CHEMIN] [--pages a,b]
Prépare des données live par l'API (1 850 DZD, 60 000 DZD, cas difficile), puis capture les pages
demandées en bureau (1366 px) et, pour les pages marquées mobiles, en 390 px. DONNÉES SYNTHÉTIQUES.
Code de sortie 0 seulement si aucune erreur JavaScript et si models/ réel est inchangé.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_isolated import BACKEND, MODELS, ROOT, tree_hash, wait_health  # noqa: E402

PORT = 8767


def call(base, method, path, body=None, token=None):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def prepare(base) -> dict:
    accs = {a["label"]: a["user_id"] for a in call(base, "GET", "/api/demo/accounts")}
    tok = {k: call(base, "POST", "/api/demo/login", {"user_id": v})["session_token"] for k, v in accs.items()}
    out = {"accounts": accs}
    hist = call(base, "GET", "/api/wallet/history", token=tok["Client habituel"])  # noqa: F841 (session valide)
    import sqlite3
    db = sqlite3.connect(os.environ["QRS_DB_PATH"])
    dev = db.execute("SELECT device_id FROM payments WHERE payer_user_id=? GROUP BY device_id ORDER BY COUNT(*) DESC LIMIT 1",
                     (accs["Client habituel"],)).fetchone()[0]
    for name, amount in (("autorise", 185_000), ("review_60000", 6_000_000)):
        req = call(base, "POST", "/api/merchant/payment-requests", {"amount_centimes": amount}, tok["Commerçant habituel"])
        r = call(base, "POST", f"/api/pay/{req['token']}/confirm",
                 {"idempotency_key": str(uuid.uuid4()), "device_id": dev, "device_os": "Android"}, tok["Client habituel"])
        out[name] = r["payment_id"]
    hc = call(base, "POST", "/api/demo/hard-case", {}, tok["Client habituel"])
    out["hard_case"] = [x["decision"] for x in hc["results"]]
    out["block"] = next(x["payment_id"] for x in reversed(hc["results"]) if x["decision"] == "BLOCK")
    out["compte_autre"] = db.execute("SELECT p.beneficiary_account_id FROM payments p JOIN merchants m ON m.id=p.merchant_id "
                                     "WHERE p.beneficiary_account_id<>m.account_id GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1").fetchone()[0]
    out["seed"] = db.execute("SELECT id FROM payments WHERE source='seed_csv' ORDER BY created_at DESC LIMIT 1").fetchone()[0]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--pages", default="detail_review,detail_block")
    a = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    before = tree_hash(MODELS)
    tmp = Path(tempfile.mkdtemp(prefix="qrs_cap_"))
    shutil.copytree(MODELS, tmp / "models")
    env = dict(os.environ, QRS_MODELS_DIR=str(tmp / "models"), QRS_DB_PATH=str(tmp / "cap.db"), PYTHONUTF8="1")
    os.environ.update({"QRS_DB_PATH": env["QRS_DB_PATH"]})
    subprocess.run([sys.executable, "-m", "scripts.seed_demo", "--db", env["QRS_DB_PATH"]], cwd=BACKEND, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    log = open(tmp / "serveur.log", "w", encoding="utf-8")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
                              cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT)
    errors: list[str] = []
    try:
        base = f"http://127.0.0.1:{PORT}"
        if not wait_health(base):
            print("serveur non démarré")
            return 1
        d = prepare(base)
        print("données live :", {k: v for k, v in d.items() if k != "accounts"})
        pages = {
            "detail_review": (f"/analyste/paiements/{d['review_60000']}", "Analyste", False),
            "detail_block": (f"/analyste/paiements/{d['block']}", "Analyste", False),
            "detail_historique": (f"/analyste/paiements/{d['seed']}", "Analyste", False),
            "graphe_paiement": (f"/analyste/graphe?type=payment&id={d['block']}", "Analyste", False),
            "graphe_client": (f"/analyste/graphe?type=payer&id={d['accounts']['Client habituel']}", "Analyste", False),
            "graphe_compte": (f"/analyste/graphe?type=account&id={d['compte_autre']}", "Analyste", False),
            "soc": ("/analyste", "Analyste", False),
            "risques": ("/analyste/risques", "Analyste", False),
            "politiques": ("/analyste/politiques", "Analyste", False),
            "lab": ("/analyste/lab", "Analyste", False),
            # parcours mobile (390 px) : commerçant, client, paiement, aperçu d'alerte
            "m_commercant": ("/commercant", "Commerçant habituel", True),
            "m_client": ("/client", "Client habituel", True),
            "m_paiement_resume": ("PAY", "Client habituel", True),
            "m_paiement_resultat": ("PAY_RESULT", "Client habituel", True),
            "m_alerte": (f"/analyste/paiements/{d['review_60000']}", "Analyste", True),
            "m_soc": ("/analyste", "Analyste", True),
        }
        mobile_only = {"m_commercant", "m_client", "m_paiement_resume", "m_paiement_resultat", "m_alerte", "m_soc"}
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=a.chrome) if a.chrome else p.chromium.launch()
            for name in a.pages.split(","):
                path, who, mobile = pages[name]
                for w in ((390,) if name in mobile_only else (1366, 390) if mobile else (1366,)):
                    pg = browser.new_context(viewport={"width": w, "height": 900}, locale="fr-FR").new_page()
                    pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
                    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    pg.goto(base + "/")
                    pg.get_by_test_id(f"login-{d['accounts'][who]}").click()
                    pg.wait_for_load_state("networkidle")
                    if path in ("PAY", "PAY_RESULT"):
                        mtok = call(base, "POST", "/api/demo/login", {"user_id": d["accounts"]["Commerçant habituel"]})["session_token"]
                        req = call(base, "POST", "/api/merchant/payment-requests", {"amount_centimes": 185_000}, mtok)
                        path = f"/pay/{req['token']}"
                    pg.goto(base + path)
                    pg.wait_for_load_state("networkidle")
                    if name == "m_commercant":
                        pg.get_by_test_id("create-request").click()
                        pg.get_by_test_id("qr-block").locator("img").wait_for()
                    if name == "m_paiement_resultat":
                        pg.get_by_test_id("confirm-pay").click()
                        pg.get_by_test_id("pay-result").wait_for()
                    pg.wait_for_timeout(400)
                    if name.startswith("graphe_"):          # survol d'un lien : type de relation + source SQL
                        edge = pg.get_by_test_id("graph-edge").first
                        edge.hover(force=True)
                        pg.wait_for_timeout(200)
                    f = out_dir / (f"{name}.png" if name in mobile_only else f"{name}{'_mobile' if w == 390 else ''}.png")
                    pg.add_style_tag(content="header{position:static!important} aside[data-testid=sidebar]{position:static!important;height:auto!important}")
                    pg.screenshot(path=str(f), full_page=True)
                    print("capture :", f)
                    pg.context.close()
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=15)
        log.close()
        shutil.rmtree(tmp, ignore_errors=True)
    same = before == tree_hash(MODELS)
    print("erreurs JS :", errors or "aucune")
    print("models/ réel :", "INCHANGÉ" if same else "MODIFIÉ !")
    return 0 if same and not errors else 1


if __name__ == "__main__":
    sys.exit(main())
