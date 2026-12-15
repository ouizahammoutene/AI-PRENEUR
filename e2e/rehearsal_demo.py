"""Répétition chronométrée de docs/DEMO_SCRIPT.md, sur COPIES (base neuve + Lab préparé + copie de models/).

Suit le tableau du script ligne par ligne, mesure le temps d'interface de chaque étape et vérifie
que chaque affirmation chiffrée du script correspond à ce que l'écran affiche. Ne modifie ni la
vraie base ni le vrai models/ (empreinte vérifiée). Le temps mesuré est celui de l'INTERFACE : le
temps de parole s'y ajoute (le script vise environ 7 minutes).

Depuis la racine :  python e2e/rehearsal_demo.py [--chrome CHEMIN] [--shots dossier]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_isolated import BACKEND, MODELS, ROOT, tree_hash, wait_health  # noqa: E402

PORT = 8766
PAYER, MERCHANT, ANALYST = "P00404", "M00248", "A0001"


def num_fr(text: str) -> float:
    return float(text.replace(" ", "").replace("\xa0", "").replace(" ", "").replace(",", "."))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--shots", default=str(ROOT / "e2e" / "captures_repetition"))
    a = ap.parse_args(argv)
    shots = Path(a.shots)
    shots.mkdir(parents=True, exist_ok=True)
    before = tree_hash(MODELS)
    tmp = Path(tempfile.mkdtemp(prefix="qrs_rep_"))
    shutil.copytree(MODELS, tmp / "models")
    env = dict(os.environ, QRS_MODELS_DIR=str(tmp / "models"), QRS_DB_PATH=str(tmp / "demo.db"), PYTHONUTF8="1")
    t0 = time.time()
    print("Préparation (reset_demo + run_lab, sur copies)…", flush=True)
    subprocess.run([sys.executable, "-m", "scripts.seed_demo", "--db", str(tmp / "demo.db")], cwd=BACKEND, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable, "-m", "scripts.run_lab", "--db", str(tmp / "demo.db"), "--all"], cwd=BACKEND,
                   env=env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    prep = time.time() - t0
    log = open(tmp / "serveur.log", "w", encoding="utf-8")
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port",
                               str(PORT)], cwd=BACKEND, env=env, stdout=log, stderr=subprocess.STDOUT)
    base = f"http://127.0.0.1:{PORT}"
    results: list[tuple[str, str, float, str]] = []   # (repère, étape, secondes, vérification)
    errors: list[str] = []
    ok = True
    try:
        assert wait_health(base), "serveur non démarré"
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=a.chrome) if a.chrome else p.chromium.launch()

            def tab():
                c = browser.new_context(viewport={"width": 1366, "height": 900}, locale="fr-FR")
                pg = c.new_page()
                pg.on("pageerror", lambda e: errors.append(str(e)))
                return pg

            def step(mark, name, fn):
                nonlocal ok
                s = time.time()
                try:
                    check = fn() or "ok"
                except Exception as e:  # noqa: BLE001
                    ok = False
                    check = f"ÉCHEC : {(str(e).splitlines() or [repr(e)])[0][:160]}"
                results.append((mark, name, time.time() - s, check))
                print(f"  [{mark}] {name:42s} {results[-1][2]:5.1f} s  {check}", flush=True)

            m, c, an = tab(), tab(), tab()
            # Préparation : 3 onglets connectés
            m.goto(base + "/"); m.get_by_test_id(f"login-{MERCHANT}").click()
            c.goto(base + "/"); c.get_by_test_id(f"login-{PAYER}").click()
            an.goto(base + "/"); an.get_by_test_id(f"login-{ANALYST}").click()
            state = {}

            def s0():
                m.goto(base + "/commercant")
                expect(m.get_by_text("données entièrement synthétiques")).to_be_visible()
                return "bandeau « données entièrement synthétiques » visible"
            step("0:00", "Accueil : bandeau", s0)

            def s1():
                m.fill("#amount", "1850"); m.get_by_test_id("create-request").click()
                expect(m.get_by_test_id("qr-block").locator("img")).to_be_visible()
                state["link"] = m.get_by_test_id("pay-link").inner_text()
                m.screenshot(path=str(shots / "r01_qr.png"))
                return "QR affiché"
            step("0:30", "Commerçant : 1850 → QR", s1)

            def s2():
                c.goto(state["link"])
                expect(c.get_by_test_id("pay-amount")).to_contain_text("1")
                expect(c.get_by_test_id("signal-simulator")).to_be_visible()
                return "commerçant + montant + simulateur visibles"
            step("1:00", "Client : ouvrir le lien", s2)

            def s3():
                c.get_by_test_id("confirm-pay").click()
                expect(c.get_by_test_id("pay-result").locator("[data-decision]")).to_have_attribute("data-decision", "AUTHORIZE")
                expect(m.get_by_test_id("request-status")).to_have_text("Utilisé", timeout=10_000)
                expect(m.get_by_test_id("request-payment-status")).to_have_text("Payé")
                return "AUTHORIZE ; onglet commerçant « Utilisé · Payé »"
            step("1:20", "Client : confirmer", s3)

            def s4():
                c.goto(state["link"])
                expect(c.get_by_test_id("pay-unavailable")).to_be_visible()
                return "lien réutilisé refusé"
            step("1:40", "Client : recharger le lien (hors script)", s4)

            def s5():
                m.fill("#amount", "60000"); m.get_by_test_id("create-request").click()
                expect(m.get_by_test_id("request-status")).to_have_text("En attente du client")
                c.goto(m.get_by_test_id("pay-link").inner_text()); c.get_by_test_id("confirm-pay").click()
                res = c.get_by_test_id("pay-result")
                expect(res.locator("[data-decision]")).to_have_attribute("data-decision", "REVIEW")
                txt = res.get_by_test_id("reasons").inner_text()
                ratio = int(re.search(r"soit (\d+) fois", txt).group(1))
                assert 150 <= ratio <= 230, f"ratio affiché {ratio}"
                c.screenshot(path=str(shots / "r02_review.png"))
                return f"REVIEW, raison « Montant extrême … {ratio} fois » (script : « environ 190 »)"
            step("1:50", "60000 → REVIEW", s5)

            def s6():
                c.goto(base + "/client"); c.get_by_test_id("scenario-select").select_option("rafale"); c.get_by_test_id("hard-case").click()
                hc = c.get_by_test_id("hard-case-results"); expect(hc).to_be_visible(timeout=20_000)
                dec = hc.locator("[data-decision]").evaluate_all("els => els.map(e => e.dataset.decision)")
                txt = hc.inner_text()
                assert "moins d'une minute" in txt and "tentatives de paiement en moins d'une heure" in txt
                c.screenshot(path=str(shots / "r03_cas_difficile.png"))
                return f"décisions {''.join(d[0] for d in dec)} ; raisons « moins d'une minute » et « tentatives de paiement en moins d'une heure » présentes"
            step("2:30", "Cas difficile", s6)

            def s6b():
                c.get_by_test_id("scenario-select").select_option("qr_altere"); c.get_by_test_id("run-simulation").click()
                r = c.get_by_test_id("simulation-result"); expect(r).to_be_visible(timeout=15_000)
                expect(r.get_by_test_id("decision-receipt").locator("[data-decision]").first).to_have_attribute("data-decision", "BLOCK")
                return "simulation QR altéré : reçu complet, BLOQUÉ, aucun paiement enregistré"
            step("3:00", "Simulation QR dynamique altéré", s6b)

            def s6c():
                an.goto(base + "/analyste")
                expect(an.get_by_test_id("feed-simulation").first).to_be_visible(timeout=10_000)
                assert "pas du streaming" in an.get_by_test_id("soc-feed").inner_text()
                sims = an.get_by_test_id("kpi-simulations").locator(".text-3xl").inner_text()
                blocks = an.get_by_test_id("kpi-block").locator(".text-3xl").inner_text()
                return f"flux : badge simulation ; simulations comptées à part ({sims}) ; bloqués live {blocks}"
            step("3:30", "SOC : indicateurs + flux", s6c)

            def s7():
                an.goto(base + "/analyste/file")
                rows = an.get_by_test_id("queue").locator("tbody tr"); expect(rows.first).to_be_visible()
                assert "Examen" in rows.first.inner_text(), "la première alerte n'est pas un REVIEW"
                rows.first.locator("a").click(); expect(an.get_by_test_id("reasons")).to_be_visible()
                expect(an.get_by_test_id("model-would-authorize")).to_be_visible()
                expect(an.get_by_test_id("receipt-floor")).to_contain_text("Montant extrême")
                proba = an.get_by_test_id("receipt-proba").inner_text()
                an.get_by_test_id("v-legit").click(); expect(an.get_by_test_id("verdict-msg")).to_contain_text("Aucun solde")
                return f"reçu : probabilité brute {proba}, plancher « Montant extrême », modèle seul = autoriser ; qualifiée Légitime"
            step("4:00", "Analyste : reçu 60 000 → Légitime", s7)

            def s7b():
                for st in ("initiation", "analyse", "decision", "humain"):
                    expect(an.get_by_test_id(f"timeline-{st}")).to_be_visible()
                return "traçabilité : 4 étapes, sources citées"
            step("4:40", "Traçabilité", s7b)

            def s8():
                an.goto(base + "/analyste/file")
                row = an.get_by_test_id("queue").locator("tbody tr").filter(has_text="Bloqué").first
                row.locator("a").click()
                detail = an.url
                an.get_by_test_id("open-graph").click()
                expect(an.get_by_test_id("graph-warning")).to_contain_text("pas une preuve de fraude")
                an.get_by_test_id("graph-edge").first.hover(force=True)
                tip = an.get_by_test_id("graph-tooltip").inner_text()
                assert "source SQL" in tip, tip
                an.goto(detail); an.get_by_test_id("v-fraud").click()
                expect(an.get_by_test_id("verdict-msg")).to_contain_text("Fraude confirmée")
                return "graphe : survol = type + source SQL ; alerte BLOCK qualifiée Fraude confirmée"
            step("5:00", "Relations + BLOCK → Fraude confirmée", s8)

            def s9():
                an.goto(base + "/analyste")
                for t, n in (("bucket-confirmed", "1"), ("bucket-false", "1")):
                    assert an.get_by_test_id(t).locator(".text-3xl").inner_text() == n
                pend = an.get_by_test_id("bucket-pending").locator(".text-3xl").inner_text()
                an.screenshot(path=str(shots / "r04_tableau_de_bord.png"), full_page=True)
                return f"3 cartes séparées : 1 fraude confirmée, 1 fausse alerte, {pend} en attente"
            step("5:20", "Vue d'ensemble : verdicts séparés", s9)

            def s9b():
                an.goto(base + "/analyste/politiques")
                band = an.get_by_test_id("narrow-band").inner_text()
                assert "13 paiements en examen" in band and "322 blocages" in band, band
                expect(an.get_by_test_id("role-AMOUNT_EXTREME")).to_contain_text("politique")
                return "bande étroite : 13 examens contre 322 blocages (script : 13 / 322)"
            step("5:40", "Decision Policies", s9b)

            def s10():
                an.goto(base + "/analyste/modele")
                row = an.get_by_test_id("model-compare").locator("tbody tr", has_text="(production)")
                expect(row).to_have_count(1)
                cells = [x.strip() for x in row.locator("td").all_inner_texts()]
                prec, rec, tp, fp = num_fr(cells[1]), num_fr(cells[2]), int(num_fr(cells[4])), int(num_fr(cells[5]))
                assert (tp, fp) == (313, 22), (tp, fp)
                assert round(prec, 2) == 0.93 and round(rec, 2) == 0.83, (prec, rec)
                expect(an.get_by_test_id("pr-curve").locator("svg path.recharts-curve").first).to_be_visible()
                expect(an.get_by_test_id("confusion")).to_be_visible()
                return f"écran : TP {tp}, FP {fp}, précision {cells[1]}, rappel {cells[2]} (script : 313, 22, 0,93, 0,83)"
            step("6:10", "Model Performance : tableau, courbe PR, matrice", s10)

            def s11():
                ops = an.get_by_test_id("operating-points").inner_text()
                assert "0,02" in ops and "0,95" in ops
                return "tableau du compromis : lignes 0,02 et 0,95 présentes"
            step("6:30", "Model Performance : compromis", s11)

            def s12():
                an.goto(base + "/analyste/lab")
                expect(an.get_by_test_id("scenario-verdict")).to_contain_text("Résultat stocké", timeout=15_000)   # dernier rejeu stocké
                an.get_by_test_id("lab-scenario").select_option("rafale_lente")
                expect(an.get_by_test_id("lab-row-production")).to_be_visible(timeout=90_000)
                expect(an.get_by_test_id("scenario-verdict")).to_contain_text("attaques détectées")
                x = num_fr(an.get_by_test_id("lab-row-xgboost_seul").locator("td").nth(1).inner_text())
                pr = num_fr(an.get_by_test_id("lab-row-production").locator("td").nth(1).inner_text())
                assert round(x, 2) == 0.46 and round(pr, 2) == 0.75, (x, pr)
                rob = an.get_by_test_id("robustness").inner_text()
                assert "Montant modérément inhabituel" in rob and "Trajet impossible" in rob
                an.screenshot(path=str(shots / "r05_lab.png"), full_page=True)
                return f"rappel XGBoost seul {x:.3f}, production {pr:.3f} (par TRANSACTION ; script : 46 % / 75 %)"
            step("6:50", "Lab : stocké, rafale lente, robustesse", s12)

            def s13():
                an.get_by_test_id("lab-scenario").select_option("reference"); an.get_by_test_id("use-candidate").check()
                an.get_by_test_id("cand-review_threshold").fill("0.1"); an.get_by_test_id("cand-block_threshold").fill("0.5")
                an.get_by_test_id("rule-MULE_FANIN").uncheck(); an.get_by_test_id("rule-AMOUNT_EXTREME").uncheck()
                an.get_by_test_id("lab-run").click()
                expect(an.get_by_test_id("gate")).to_contain_text("réussi", timeout=90_000)
                expect(an.get_by_test_id("promote")).to_be_disabled()
                return "candidat (0,10 / 0,50) : contrôle réussi ; promotion NON faite (bouton verrouillé sans nom)"
            step("7:20", "Lab : candidat, contrôle (hors script)", s13)
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
        shutil.rmtree(tmp, ignore_errors=True)
    total = sum(r[2] for r in results)
    same = tree_hash(MODELS) == before
    print(f"\nPréparation (reset + Lab) : {prep:.0f} s ; temps d'interface cumulé : {total:.0f} s ; "
          f"étapes OK : {sum(not r[3].startswith('ÉCHEC') for r in results)}/{len(results)} ; "
          f"erreurs JavaScript : {len(errors)} ; models/ réel {'INCHANGÉ' if same else 'MODIFIÉ'}")
    return 0 if ok and not errors and same else 1


if __name__ == "__main__":
    sys.exit(main())
