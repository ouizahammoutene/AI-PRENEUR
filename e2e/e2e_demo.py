"""Test de bout en bout dans un vrai navigateur (Playwright + Chrome/Chromium).

NE PAS lancer directement contre la vraie base : utiliser e2e/run_isolated.py (scripts\\run_e2e.bat),
qui démarre un serveur dédié sur des COPIES de la base et de models/ (le Lab y promeut un modèle).
    pip install playwright && python -m playwright install chromium
    python e2e/run_isolated.py

Parcours : commerçant crée une demande -> QR -> client ouvre le lien, choisit les signaux,
confirme -> AUTHORIZE (soldes) ; 60 000 DZD -> REVIEW ; lien réutilisé -> refusé ; cas difficile
-> BLOCK ; analyste : file, détail, verdicts, rapports séparés, page modèle. DONNÉES SYNTHÉTIQUES.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

PAYER, MERCHANT, ANALYST = "P00404", "M00248", "A0001"
APPROVER = "Test E2E (automatique)"  # validateur FICTIF : à n'utiliser que sur des copies (run_isolated.py)


def money(text: str) -> int:
    """'49 998,50 DZD' -> centimes (int)."""
    t = re.sub(r"[^\d,−-]", "", text.replace(" ", "").replace("\xa0", ""))
    neg = t.startswith(("−", "-"))
    ent, dec = t.lstrip("−-").split(",")
    v = int(ent) * 100 + int(dec)
    return -v if neg else v


def read_money(loc) -> int:
    expect(loc).to_have_text(re.compile(r"\d,\d\d DZD"))
    return money(loc.inner_text())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    ap.add_argument("--shots", default=None)
    ap.add_argument("--chrome", default=None, help="chemin d'un Chrome installé (sinon Chromium de Playwright)")
    a = ap.parse_args(argv)
    shots = Path(a.shots) if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    step = lambda m: print("  ✓", m, flush=True)  # noqa: E731

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=a.chrome) if a.chrome else p.chromium.launch()

        def ctx():
            c = browser.new_context(viewport={"width": 1366, "height": 900}, locale="fr-FR")
            pg = c.new_page()
            pg.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
            pg.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            return pg

        def shot(pg, name):
            if shots:   # capture pleine page : en-tête et barre latérale non collants (sinon dupliqués dans l'image)
                pg.add_style_tag(content="header{position:static!important} aside[data-testid=sidebar]{position:static!important;height:auto!important}")
                pg.screenshot(path=str(shots / f"{name}.png"), full_page=True)

        m, c, an = ctx(), ctx(), ctx()

        # ---- commerçant
        m.goto(a.base + "/")
        expect(m.get_by_text("données entièrement synthétiques")).to_be_visible()
        m.get_by_test_id(f"login-{MERCHANT}").click()
        expect(m).to_have_url(re.compile(r"/commercant$"))
        m_bal0 = read_money(m.get_by_test_id("merchant-balance"))
        m.fill("#amount", "1850,50")
        m.get_by_test_id("create-request").click()
        expect(m.get_by_test_id("qr-block").locator("img")).to_be_visible()
        link = m.get_by_test_id("pay-link").inner_text()
        assert "/pay/" in link
        shot(m, "01_commercant_qr")
        step("commerçant : demande de 1 850,50 DZD, QR affiché")

        # ---- client : ouvre le lien, se connecte, paie (appareil habituel, chez le commerçant)
        c.goto(link)
        c.get_by_test_id(f"login-{PAYER}").click()
        expect(c.get_by_test_id("pay-amount")).to_have_text(re.compile(r"1\s850,50"))
        expect(c.get_by_test_id("signal-simulator")).to_be_visible()
        shot(c, "02_client_confirmation")
        c.get_by_test_id("confirm-pay").click()
        res = c.get_by_test_id("pay-result")
        expect(res).to_be_visible()
        expect(res.locator("[data-decision]")).to_have_attribute("data-decision", "AUTHORIZE")
        expect(c.get_by_test_id("simulated-note")).to_contain_text("aucun argent réel déplacé")
        shot(c, "03_client_autorise")
        step("client : paiement AUTHORIZE")
        expect(m.get_by_test_id("request-status")).to_have_text("Utilisé", timeout=10_000)
        expect(m.get_by_test_id("request-payment-status")).to_have_text("Payé")
        m.reload()
        assert read_money(m.get_by_test_id("merchant-balance")) == m_bal0 + 185_050
        step("commerçant : statut « Utilisé / Payé », solde +1 850,50 DZD")

        # ---- rejeu du même lien : refusé
        c.goto(link)
        expect(c.get_by_test_id("pay-unavailable")).to_be_visible()
        expect(c.get_by_test_id("confirm-pay")).to_have_count(0)
        step("lien déjà utilisé : paiement impossible")

        # ---- REVIEW : montant extrême
        c.goto(a.base + "/client")
        bal_before = read_money(c.get_by_test_id("client-balance"))
        m.fill("#amount", "60000")
        m.get_by_test_id("create-request").click()
        expect(m.get_by_test_id("request-status")).to_have_text("En attente du client")
        link2 = m.get_by_test_id("pay-link").inner_text()
        assert link2 != link
        c.goto(link2)
        c.get_by_test_id("confirm-pay").click()
        expect(c.get_by_test_id("pay-result").locator("[data-decision]")).to_have_attribute("data-decision", "REVIEW")
        expect(c.get_by_test_id("reasons")).to_contain_text("Montant extrême")
        shot(c, "04_client_review")
        c.goto(a.base + "/client")
        assert read_money(c.get_by_test_id("client-balance")) == bal_before
        step("60 000 DZD : REVIEW avec raison « Montant extrême », aucun débit")

        # ---- cas difficile
        c.get_by_test_id("scenario-select").select_option("rafale")
        c.get_by_test_id("hard-case").click()
        hc = c.get_by_test_id("hard-case-results")
        expect(hc).to_be_visible(timeout=15_000)
        decisions = hc.locator("[data-decision]").evaluate_all("els => els.map(e => e.dataset.decision)")
        assert len(decisions) == 8 and decisions[-1] in ("REVIEW", "BLOCK"), decisions
        assert sum(d != "AUTHORIZE" for d in decisions) >= 4, decisions
        expect(hc).to_contain_text("appareil")
        shot(c, "05_cas_difficile")
        step(f"cas difficile : {decisions}")

        # ---- simulation étiquetée : QR dynamique altéré (aucun paiement enregistré)
        c.get_by_test_id("scenario-select").select_option("qr_altere")
        c.get_by_test_id("run-simulation").click()
        sim = c.get_by_test_id("simulation-result")
        expect(sim).to_be_visible(timeout=15_000)
        expect(sim.get_by_test_id("decision-receipt")).to_contain_text("Reçu de décision (simulation)")
        expect(sim.get_by_test_id("decision-receipt").locator("[data-decision]").first).to_have_attribute("data-decision", "BLOCK")
        step("simulation QR altéré : reçu de décision complet, BLOCK, hors statistiques")

        # ---- analyste
        an.goto(a.base + "/analyste")
        an.get_by_test_id(f"login-{ANALYST}").click()
        expect(an.get_by_test_id("bucket-confirmed")).to_be_visible()
        # SOC : la simulation apparaît dans le flux (badge) mais dans AUCUN indicateur live
        expect(an.get_by_test_id("feed-simulation").first).to_be_visible(timeout=10_000)
        expect(an.get_by_test_id("feed-live").first).to_be_visible()
        n_block_live = sum(d == "BLOCK" for d in decisions)
        expect(an.get_by_test_id("kpi-block").locator(".text-3xl")).to_have_text(str(n_block_live))
        expect(an.get_by_test_id("kpi-simulations").locator(".text-3xl")).to_have_text("1")
        shot(an, "08b_soc")
        step(f"SOC : flux live + simulation (badge), {n_block_live} BLOCK live, simulation non comptée")
        an.goto(a.base + "/analyste/file")
        rows = an.get_by_test_id("queue").locator("tbody tr")
        expect(rows.first).to_be_visible()
        n_alerts = rows.count()
        assert n_alerts >= 1 + sum(d != "AUTHORIZE" for d in decisions), n_alerts
        shot(an, "06_file_de_revue")
        an.get_by_test_id("queue").locator("tbody tr").first.locator("a").click()   # REVIEW en tête
        expect(an.get_by_test_id("reasons")).to_be_visible()
        shot(an, "07_detail_alerte")
        expect(an.get_by_test_id("decision-receipt")).to_be_visible()
        expect(an.get_by_test_id("timeline-humain")).to_be_visible()
        detail_url = an.url
        an.get_by_test_id("open-graph").click()
        expect(an.get_by_test_id("relation-graph")).to_be_visible()
        expect(an.get_by_test_id("graph-warning")).to_contain_text("pas une preuve de fraude")
        assert an.get_by_test_id("graph-edge").count() >= 3
        an.goto(detail_url)
        step("analyste : reçu de décision, traçabilité en 4 étapes, graphe de relations du paiement")
        an.get_by_test_id("v-legit").click()
        expect(an.get_by_test_id("verdict-msg")).to_contain_text("Aucun solde")
        an.goto(a.base + "/analyste/file")
        an.get_by_test_id("queue").locator("tbody tr").first.locator("a").click()
        an.get_by_test_id("v-fraud").click()
        expect(an.get_by_test_id("verdict-msg")).to_contain_text("Fraude confirmée")
        an.goto(a.base + "/analyste")
        expect(an.get_by_test_id("bucket-confirmed")).to_contain_text("1")
        expect(an.get_by_test_id("bucket-false")).to_contain_text("1")
        pend = an.get_by_test_id("bucket-pending").locator(".text-3xl").inner_text()
        assert int(pend) == n_alerts - 2, (pend, n_alerts)
        shot(an, "08_rapports")
        step("analyste : 1 fausse alerte + 1 fraude confirmée, rapports séparés, reste en attente")

        an.goto(a.base + "/analyste/modele")
        expect(an.get_by_test_id("synthetic-warning")).to_be_visible()
        expect(an.get_by_test_id("pr-curve").locator("svg path.recharts-curve").first).to_be_visible()
        expect(an.get_by_test_id("confusion")).to_be_visible()
        expect(an.get_by_test_id("families")).to_contain_text("Trajet impossible")
        expect(an.get_by_test_id("brand")).to_contain_text("Premier module de Bank Sentinel")
        for g in ("Security Operations Center", "Investigation Center", "Fraud Intelligence Lab"):
            expect(an.get_by_test_id(f"nav-{g}")).to_be_visible()
        expect(an.get_by_test_id("configuration")).to_contain_text("non réentraîné")
        sim = an.get_by_test_id("cost-simulator")
        expect(sim).to_contain_text("illustratif, données synthétiques")
        expect(sim).to_contain_text("ni un gain ni une économie réels")
        shot(an, "09_modele")
        an.get_by_test_id("cost-example").click()
        last = an.get_by_test_id("cost-table").locator("tbody tr").first.locator("td").last
        expect(last).not_to_have_text("—")
        expect(an.get_by_test_id("limits")).to_be_visible()
        expect(an.get_by_test_id("known-leak").first).to_be_visible()
        an.goto(a.base + "/analyste/politiques")
        expect(an.get_by_test_id("narrow-band")).to_contain_text("Bande étroite")
        expect(an.get_by_test_id("role-AMOUNT_EXTREME")).to_contain_text("politique")
        for code in ("MULE_FANIN", "IMPOSSIBLE_TRAVEL", "AMOUNT_UNUSUAL"):
            expect(an.get_by_test_id(f"role-{code}")).to_contain_text("non bloquant")
        for code in ("BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST"):
            expect(an.get_by_test_id(f"role-{code}")).to_contain_text("Garde-fou bloquant")
        shot(an, "09b_politiques")
        an.goto(a.base + "/analyste/transactions")
        expect(an.get_by_test_id("tx-table").locator("tbody tr").first).to_be_visible()
        an.goto(a.base + "/analyste/audit")
        expect(an.locator("td", has_text="ANALYST_VERDICT").first).to_be_visible()
        step("analyste : modèle (courbe PR, matrice, configuration v1.1, simulateur illustratif), menus BANK SENTINEL, transactions, journal")

        # ---- Lab : rejeu, candidat, contrôle, promotion humaine, retour arrière
        an.goto(a.base + "/analyste/lab")
        expect(an.get_by_test_id("lab-prod")).to_contain_text("qrs-xgboost-v1")
        an.get_by_test_id("lab-scenario").select_option("rafale_lente")
        an.get_by_test_id("lab-run").click()
        expect(an.get_by_test_id("lab-row-production")).to_be_visible(timeout=90_000)
        expect(an.get_by_test_id("error-analysis")).to_be_visible()
        expect(an.get_by_test_id("scenario-verdict")).to_contain_text("attaques détectées")
        expect(an.get_by_test_id("gate")).to_have_count(0)            # sans candidat : rien à promouvoir
        step("Lab : scénario « rafale lente » rejoué, analyse d'erreurs affichée")
        an.get_by_test_id("lab-scenario").select_option("reference")
        an.get_by_test_id("use-candidate").check()
        an.get_by_test_id("cand-review_threshold").fill("0.1")
        an.get_by_test_id("cand-block_threshold").fill("0.5")
        an.get_by_test_id("rule-MULE_FANIN").uncheck()
        an.get_by_test_id("rule-AMOUNT_EXTREME").uncheck()
        an.get_by_test_id("lab-run").click()
        expect(an.get_by_test_id("lab-row-candidat")).to_be_visible(timeout=90_000)
        expect(an.get_by_test_id("gate")).to_contain_text("réussi")
        expect(an.get_by_test_id("promote")).to_be_disabled()         # nom + confirmation obligatoires
        an.get_by_test_id("approver").fill(APPROVER)
        expect(an.get_by_test_id("promote")).to_be_disabled()
        an.get_by_test_id("confirm-promo").check()
        an.get_by_test_id("promote").click()
        expect(an.get_by_test_id("promoted")).to_contain_text("lab")
        expect(an.get_by_test_id("lab-prod")).to_contain_text("dérivé de qrs-xgboost-v1")
        expect(an.get_by_test_id("robustness")).to_be_visible()
        shot(an, "10_lab")
        an.goto(a.base + "/analyste/modele")
        expect(an.get_by_test_id("prod-differs")).to_contain_text(APPROVER)
        step(f"Lab : candidat contrôlé puis promu (validateur fictif « {APPROVER} », sur copie)")
        an.goto(a.base + "/analyste/lab")
        an.get_by_placeholder("Nom de la personne qui valide").first.fill(APPROVER)
        an.get_by_test_id("restore-qrs-xgboost-v1").click()
        expect(an.get_by_test_id("lab-prod")).not_to_contain_text("dérivé", timeout=10_000)
        step("Lab : retour à qrs-xgboost-v1")

        # ---- rôle : le client ne voit pas les pages analyste
        c.goto(a.base + "/analyste/file")
        expect(c.get_by_text("Connexion requise")).to_be_visible()
        step("client sur une page analyste : connexion analyste exigée")
        browser.close()

    real_errors = [e for e in errors if "401" not in e and "403" not in e and "409" not in e]
    if real_errors:
        print("ERREURS NAVIGATEUR :", *real_errors, sep="\n  ")
        return 1
    print("E2E OK — aucune erreur JavaScript")
    return 0


if __name__ == "__main__":
    sys.exit(main())
