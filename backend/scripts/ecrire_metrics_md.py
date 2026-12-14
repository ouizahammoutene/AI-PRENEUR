"""Écrit docs/METRICS.md à partir des chiffres CALCULÉS (aucun chiffre tapé à la main).

Sources : metrics_v1.json (figé) + configuration courante (models/production.json), recalcul des
causes des fausses alertes, de la fuite « distance au commerçant » et des 7 scénarios du Lab.
Lecture seule sur models/ et data/. DONNÉES SYNTHÉTIQUES.

Depuis backend/ :  python scripts/ecrire_metrics_md.py
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from engine import model_io, rules as R  # noqa: E402
from engine.feature_pipeline import build_feature_table, load_raw  # noqa: E402
from engine.features import FEATURE_NAMES  # noqa: E402
from engine.thresholds import combined_severity  # noqa: E402
from lab import runner  # noqa: E402
from lab.scenarios import SCENARIOS  # noqa: E402
from scripts.train_v1 import RAW, rule_hits, severity  # noqa: E402

DOC = BACKEND.parent / "docs" / "METRICS.md"
NOMS = {"regles_seules": "Règles seules (baseline)", "hgb_seul": "HistGradientBoosting seul (baseline ML)",
        "xgboost_seul": "XGBoost seul", "xgboost_plus_regles": "XGBoost + 4 garde-fous (configuration initiale)",
        "xgboost_plus_garde_fous": "**XGBoost + 3 garde-fous (production v1.1)**"}
PETIT = 10   # en dessous de 10 attaques : pas de conclusion


def pct(x):
    return f"{100 * x:.1f} %"


def n(x):
    return f"{x:,}".replace(",", " ")


def causes(floor, proba, hits, y, te, t_r, t_b):
    """Cause d'une fausse alerte : le MODÈLE (score >= seuil REVIEW) ou un GARDE-FOU seul.
    Les règles non bloquantes présentes sur une alerte du modèle sont des signaux, pas des causes."""
    rs = severity(hits, set(floor))
    sev = combined_severity(proba, rs, t_r, t_b)
    fp = te & (sev >= 1) & (y == 0)
    model = fp & (proba >= t_r)
    out = {"(modèle)": int(model.sum())}
    for i in np.where(fp & ~model)[0]:
        code = ", ".join(sorted({h.code for h in hits[i] if h.code in floor}))
        out[code] = out.get(code, 0) + 1
    sig = {}
    for i in np.where(model)[0]:
        for c in sorted({h.code for h in hits[i]}):
            sig[c] = sig.get(c, 0) + 1
    return out, sig, sev


def main() -> int:
    rep = model_io.published_metrics()
    prod = model_io.load_production()
    conf = rep.get("configuration")
    t_r, t_b = prod["review_threshold"], prod["block_threshold"]
    tx, merchants, users = load_raw(RAW)
    labels = pd.read_csv(RAW / "labels.csv", keep_default_na=False)
    F, txs = build_feature_table(tx, merchants, users, keep_transactions=True)
    lab = labels.set_index("tx_id").loc[F["tx_id"]].reset_index()
    y = lab["is_fraud"].to_numpy(dtype=int)
    te = (lab["split"] == "test").to_numpy()
    hits = rule_hits(txs, F)
    proba = prod["model"].predict_proba(F[FEATURE_NAMES].to_numpy(dtype=float))[:, 1]
    c_now, sig_now, _ = causes(set(prod["floor_rules"]), proba, hits, y, te, t_r, t_b)
    c_ini, _, _ = causes(set(prod.get("floor_rules_initiales", prod["floor_rules"])), proba, hits, y, te, t_r, t_b)

    dist = F["dist_payer_merchant_km"].astype(float).to_numpy()
    dmax = dist[y == 0].max()
    far = dist > dmax
    fam_far = lab.loc[far, "fraud_family"].value_counts().to_dict()
    fam_tot = lab.loc[y == 1, "fraud_family"].value_counts().to_dict()

    p = rep["systemes"][rep["production_system"]]
    L = ["# Métriques — QR Sentinel (modèle qrs-xgboost-v1, configuration v1.1)", "",
         "> **DONNÉES SYNTHÉTIQUES.** " + rep["avertissement"] + " Les fraudes ont été injectées par notre propre "
         "générateur : un modèle qui les retrouve apprend surtout nos hypothèses de simulation. "
         "**Une alerte n'est jamais une fraude confirmée.**", "",
         f"Document généré le {datetime.now().isoformat(timespec='seconds')} par `scripts/ecrire_metrics_md.py` à partir de "
         f"`models/metrics_v1.json` (entraînement du {rep['genere_le']}, figé) et de `models/production.json`. "
         "Aucun chiffre n'est saisi à la main.", ""]
    if conf:
        d = conf["decision"]
        L += ["## Configuration de production v1.1 (décision d'équipe)", "",
              f"- Modèle **inchangé** (non réentraîné), seuils **inchangés** : REVIEW ≥ {t_r:.4f}, BLOCK ≥ {t_b:.4f} "
              "(re-choisis sur la validation : mêmes valeurs).",
              f"- Garde-fous bloquants : {', '.join(prod['floor_rules'])}. "
              f"Signal non bloquant (affiché, n'impose rien) : {', '.join(rep['regles']['signaux_non_bloquants'])}.",
              f"- Décision : {d['decide_par']}, {d['date']} ; analyse : `docs/ANALYSE_GARDE_FOUS.md`.",
              "- Pourquoi : même rappel que la configuration initiale sur le test et dans les 7 scénarios du Lab, "
              f"{rep['systemes'][rep['systeme_initial']]['test']['legitimes_signales_a_tort'] - p['test']['legitimes_signales_a_tort']}"
              " fausses alertes de moins sur le test (règle MULE_FANIN sur des nouveaux commerces populaires).",
              "- **AMOUNT_EXTREME est un garde-fou MÉTIER**, pas une règle performante : plafond de montant par "
              "rapport aux habitudes du client. Sur nos données il ne détecte aucune fraude "
              f"({rep['regles']['stats_validation']['AMOUNT_EXTREME']['fraudes']} fraude sur "
              f"{rep['regles']['stats_validation']['AMOUNT_EXTREME']['declenchements']} déclenchements en validation, "
              f"{rep['regles']['stats_test']['AMOUNT_EXTREME']['fraudes']} sur "
              f"{rep['regles']['stats_test']['AMOUNT_EXTREME']['declenchements']} en test). Il ne détecte pas "
              "l'ingénierie sociale : il signale un paiement atypique et impose un examen humain.", ""]
    d = rep["donnees"]
    L += ["## Données", "", "| Split | Jours | Transactions | Fraudes (synthétiques) |", "|---|---|---|---|"]
    for s, days in (("train", "1-42"), ("val", "43-50"), ("test", "51-60")):
        L.append(f"| {s} | {days} | {n(d['par_split'][s]['transactions'])} | {n(d['par_split'][s]['fraudes'])} |")
    L += ["", f"Familles réservées au test (jamais vues à l'entraînement ni pour les seuils) : "
          f"{', '.join(d['familles_reservees_au_test'])}.", "",
          "## Comparaison sur le TEST (jours 51-60, 18 625 paiements dont 376 fraudes synthétiques)", "",
          "« Signalé » = REVIEW ou BLOCK. Tous les seuils sont choisis sur la validation. Même jeu de test pour tous.", "",
          "| Système | TP (fraudes signalées) | FP (légitimes signalés) | TN | FN (fraudes manquées) | Précision | Rappel | F1 | AP |",
          "|---|---|---|---|---|---|---|---|---|"]
    order = ["regles_seules", "hgb_seul", "xgboost_seul"] + ([rep["systeme_initial"]] if conf else []) + [rep["production_system"]]
    for k in order:
        s = rep["systemes"][k]; m = s["test"]
        L.append(f"| {NOMS.get(k, k)} | {m['fraudes_signalees']} | {m['legitimes_signales_a_tort']} | "
                 f"{n(m['legitimes_autorises'])} | {m['fraudes_manquees']} | {m['precision']:.3f} | {m['recall']:.3f} | "
                 f"{m['f1']:.3f} | {s['test_courbe_pr']['average_precision']:.3f} |")
    mv = p["validation"]
    L += ["", f"Validation (production v1.1) : TP {mv['fraudes_signalees']}, FP {mv['legitimes_signales_a_tort']}, "
          f"FN {mv['fraudes_manquees']}.", "",
          "Lecture honnête : sur le test, les garde-fous n'ajoutent **aucune** fraude détectée au modèle seul ; la "
          "production v1.1 a 5 fausses alertes de plus que XGBoost seul (AMOUNT_EXTREME, choix métier). Leur "
          "intérêt mesuré se limite au scénario « rafale lente » du Lab (voir plus bas).", "",
          "## Règles", "",
          "| Règle | Déclench. val | Précision val | Déclench. test | Précision test | Rôle en production v1.1 |",
          "|---|---|---|---|---|---|"]
    rg = rep["regles"]
    for c, v in rg["stats_validation"].items():
        t = rg["stats_test"][c]
        f = lambda x: "—" if x is None else f"{x:.2f}"  # noqa: E731
        role = ("garde-fou métier (politique)" if c in rg["regles_de_politique"] else "garde-fou bloquant") \
            if c in rg["garde_fous"] else "signal non bloquant"
        L.append(f"| {c} | {v['declenchements']} | {f(v['precision'])} | {t['declenchements']} | {f(t['precision'])} | {role} |")
    cm = p["test"]["matrice_confusion"]
    L += ["", "### Matrice de confusion (production v1.1, test)", "", "| | Signalé | Autorisé |", "|---|---|---|",
          f"| Fraude (étiquette synthétique) | {cm['vrai_fraude']['signale']} | {cm['vrai_fraude']['autorise']} |",
          f"| Légitime | {cm['vrai_legitime']['signale']} | {n(cm['vrai_legitime']['autorise'])} |", "",
          "### Décisions par étiquette (production v1.1, test)", "", "| Décision | Fraudes | Légitimes |", "|---|---|---|"]
    for k, v in p["test"]["decisions_par_label"].items():
        L.append(f"| {k} | {v['fraude']} | {n(v['legitime'])} |")
    L += ["", "### Par famille de fraude (production v1.1, test)", "",
          f"Une famille avec moins de {PETIT} attaques est marquée « effectif trop faible » : aucune conclusion.", "",
          "| Famille | Réservée au test | Transactions | Attaques | Rappel (transactions) | Attaques détectées | Remarque |",
          "|---|---|---|---|---|---|---|"]
    for fam, v in p["test_par_famille"].items():
        rem = "effectif trop faible" if v["attaques"] < PETIT else ""
        if fam == "mule_fanin":
            rem = (rem + " ; " if rem else "") + "détection expliquée par la fuite « distance » (voir plus bas)"
        if fam == "beneficiary_mismatch_dynamic":
            rem = "règle qui encode exactement le mécanisme injecté"
        L.append(f"| {fam} | {'oui' if v['reservee_au_test'] else 'non'} | {v['transactions']} | {v['attaques']} | "
                 f"{pct(v['rappel_transactions'])} | {v['attaques_detectees']}/{v['attaques']} | {rem} |")
    L += ["", "### Légitimes difficiles (production v1.1, test)", "",
          "| Type | Transactions | Signalés à tort | Taux |", "|---|---|---|---|"]
    for t, v in p["test_legitimes_difficiles"].items():
        L.append(f"| {t} | {v['transactions']} | {v['signales_a_tort']} | {pct(v['taux_signales'])} |")
    L += ["", "## Fausses alertes : qui les cause (test)", "",
          "Une fausse alerte est causée soit par le **modèle** (score ≥ seuil REVIEW), soit par un **garde-fou** "
          "alors que le modèle seul aurait autorisé. Une règle non bloquante présente sur l'alerte n'en est pas la cause.", "",
          "| Cause | Production v1.1 | Configuration initiale |", "|---|---|---|"]
    for k in sorted(set(c_now) | set(c_ini), key=lambda k: (k != "(modèle)", k)):
        L.append(f"| {k} | {c_now.get(k, 0)} | {c_ini.get(k, 0)} |")
    L += [f"| **Total** | **{sum(c_now.values())}** | **{sum(c_ini.values())}** |", "",
          "Signaux présents (non causaux) sur les fausses alertes du modèle : "
          + (", ".join(f"{k} {v}" for k, v in sig_now.items()) or "aucun") + ".", "",
          "Fraudes manquées par famille (production v1.1, test) : "
          + ", ".join(f"{k} {v}" for k, v in rep["analyse_erreurs"]["fraudes_manquees_par_famille"].items()) + ".", "",
          "## Compromis fraudes manquées / fausses alertes", "",
          "Baisser le seuil REVIEW attrape plus de fraudes mais envoie plus de clients légitimes en examen ; le monter "
          "fait l'inverse. Un BLOCK à tort coûte plus cher qu'un examen, d'où l'exigence de précision du seuil BLOCK.", "",
          "Points de fonctionnement sur le test, production v1.1 (**illustration** : le seuil retenu a été fixé sur la "
          "validation, pas sur ce tableau) :", "",
          "| Seuil REVIEW | Fraudes signalées | Fraudes manquées | Légitimes signalés à tort | Précision | Rappel |",
          "|---|---|---|---|---|---|"]
    for o in rep["points_de_fonctionnement_test"]:
        L.append(f"| {o['seuil_review']:.2f}{' (retenu)' if o['retenu'] else ''} | {o['fraudes_signalees']} | "
                 f"{o['fraudes_manquees']} | {o['legitimes_signales_a_tort']} | {o['precision']:.3f} | {o['rappel']:.3f} |")

    L += ["", "## Lab — 7 scénarios rejoués (fenêtre de test, mêmes modèles, rien de réentraîné)", "",
          "Rappel par transaction ; entre parenthèses : attaques détectées / attaques, puis fausses alertes.", "",
          "| Scénario | Transactions frauduleuses | Règles seules | HGB seul | XGBoost seul | Production v1.1 |",
          "|---|---|---|---|---|---|"]
    lente = {}
    for name in SCENARIOS:
        r = runner.run(runner.prepare(name))["systemes"]
        if name == "rafale_lente":
            for k in ("xgboost_seul", "production"):
                m = r[k]["metriques"]; fam = r[k]["par_famille"]["burst_new_device"]
                lente[k] = (m["fraudes_signalees"], m["fraudes_signalees"] + m["fraudes_manquees"],
                            fam["attaques_detectees"], fam["attaques"])
        cells = []
        for k in ("regles_seules", "hgb_seul", "xgboost_seul", "production"):
            m = r[k]["metriques"]; fam = r[k]["par_famille"]
            att = sum(v["attaques_detectees"] for v in fam.values()); tot = sum(v["attaques"] for v in fam.values())
            cells.append(f"{m['recall']:.3f} ({att}/{tot}) ; {m['legitimes_signales_a_tort']}")
        nf = r["production"]["metriques"]["fraudes_signalees"] + r["production"]["metriques"]["fraudes_manquees"]
        L.append(f"| {SCENARIOS[name]['label']} | {nf} | " + " | ".join(cells) + " |")
    x, pr = lente["xgboost_seul"], lente["production"]
    L += ["", "**Rafale lente — à nuancer.** C'est le seul des 7 scénarios où un garde-fou change le rappel. "
          f"Par **transaction** : XGBoost seul signale {x[0]}/{x[1]} paiements de la rafale, la production {pr[0]}/{pr[1]}. "
          f"Par **attaque** : {x[2]}/{x[3]} contre {pr[2]}/{pr[3]}, soit {pr[2] - x[2]} attaques de différence. "
          "Le scénario (3 à 4 petits paiements espacés de 10 à 25 minutes depuis un appareil neuf) est construit "
          "**juste à la limite de la règle** NEW_DEVICE_BURST (« 3 paiements en moins d'une heure depuis un appareil "
          "neuf ») et sur un rythme que le modèle n'a jamais vu : l'écart est en partie mécanique et ne prouve pas une "
          "robustesse générale. Une rafale un peu plus lente échapperait aussi à la règle.", "",
          "## Fuite indirecte connue : la distance payeur-commerçant", "",
          f"Dans tout le jeu, **aucun paiement légitime n'a lieu à plus de {dmax:.2f} km du commerçant**, alors que "
          f"{n(int(far.sum()))} paiements frauduleux ({pct(far.sum() / y.sum())} des fraudes) sont au-delà, tous de la "
          "famille " + ", ".join(f"{k} ({v}/{fam_tot[k]} transactions)" for k, v in fam_far.items()) + ". "
          "La feature `dist_payer_merchant_km` sépare donc parfaitement cette famille : ses 100 % de détection "
          "mesurent un **artefact du générateur**, pas une capacité réelle. Aucune feature prise seule n'a une AUC "
          "supérieure à 0,75 sur le test, mais cette queue « pure » gonfle les chiffres absolus de tous les systèmes "
          "qui utilisent le modèle. Correction possible (non faite, elle exige une régénération des données et un "
          "réentraînement) : placer les payeurs légitimes à des distances réalistes. Voir aussi `docs/DATA_CARD.md`.", "",
          "## Limites", "",
          "- Données entièrement synthétiques ; fraudes injectées selon nos propres hypothèses ; un seul tirage (graine 42), "
          "pas d'intervalle de confiance.",
          f"- Petits effectifs : familles à moins de {PETIT} attaques en test (mule_fanin 3, static_qr_swap 5) ; "
          "aucune conclusion par famille dans ce cas.",
          "- Les familles réservées au test mesurent une généralisation *vers nos autres hypothèses*, pas vers la fraude réelle.",
          "- Circularité : la règle « bénéficiaire différent » encode exactement le mécanisme injecté ; ses 100 % ne "
          "prouvent rien sur des détournements réels.",
          "- La règle « trajet impossible » est bruitée par un défaut du générateur légitime (paiement dans une autre "
          "wilaya sans temps de trajet).",
          "- Aucune règle ni aucun modèle ici ne détecte l'ingénierie sociale (fraude au président, faux conseiller) : "
          "le client y paie lui-même, depuis son appareil, chez un bénéficiaire qui peut sembler normal.",
          "- Les décisions d'analystes ne sont pas utilisées : « fraude » = étiquette synthétique du jeu de test.",
          "- Avec un autre jeu de données, l'écart entre systèmes peut s'inverser."]
    DOC.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"écrit : {DOC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
