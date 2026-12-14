"""Entraînement + choix des seuils (validation) + évaluation (test) — DONNÉES SYNTHÉTIQUES.

Lancer depuis backend/ :
    python -m scripts.train_v1 --promote-by "Nom de la personne qui valide"

Sans --promote-by, le modèle est enregistré comme CANDIDAT et le moteur de production
n'est pas modifié (promotion = décision humaine). Sorties :
    models/qrs_<backend>_v1.joblib, models/metrics_v1.json, models/registry.json,
    models/production.json (si promu), docs/METRICS.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from engine import rules as R  # noqa: E402
from engine.feature_pipeline import build_feature_table, load_raw  # noqa: E402
from engine.features import FEATURE_NAMES  # noqa: E402
from engine.model_io import MODELS_DIR, PRODUCTION_POINTER, save_bundle  # noqa: E402
from engine.thresholds import combined_severity, select_thresholds  # noqa: E402
from lab.metrics import binary_metrics, hard_legit_report, per_family, pr_curve  # noqa: E402
from sim.fraud_holdout_families import HOLDOUT_FAMILIES  # noqa: E402

RAW = BACKEND.parent / "data" / "raw"
DOCS = BACKEND.parent / "docs"
SEED = 42


SEV = {R.Decision.AUTHORIZE: 0, R.Decision.REVIEW: 1, R.Decision.BLOCK: 2}


def rule_hits(txs, F: pd.DataFrame) -> list:
    recs = F[FEATURE_NAMES].to_dict("records")
    return [R.evaluate(t, f) for t, f in zip(txs, recs)]


def severity(hits_list, floor_rules=None) -> np.ndarray:
    return np.array([SEV[R.rules_decision(h, floor_rules)] for h in hits_list])


def rule_stats(hits_list, y, mask) -> dict:
    out = {}
    for code in R.ALL_RULES:
        fired = np.array([any(h.code == code for h in hs) for hs in hits_list]) & mask
        n = int(fired.sum())
        out[code] = {"declenchements": n, "fraudes": int(y[fired].sum()),
                     "precision": float(y[fired].mean()) if n else None}
    return out


def fit_xgb(X, y, Xv, yv):
    import xgboost as xgb
    m = xgb.XGBClassifier(n_estimators=600, max_depth=5, learning_rate=0.05, subsample=0.9,
                          colsample_bytree=0.9, min_child_weight=2, eval_metric="aucpr",
                          early_stopping_rounds=50, tree_method="hist", random_state=SEED, n_jobs=2)
    m.fit(X, y, eval_set=[(Xv, yv)], verbose=False)
    return m


def fit_hgb(X, y):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=300, learning_rate=0.06, max_leaf_nodes=31,
                                          early_stopping=False, random_state=SEED).fit(X, y)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--promote-by", default=None, help="nom de la personne qui valide la promotion")
    ap.add_argument("--version", default="v1")
    a = ap.parse_args(argv)
    t0 = time.time()

    tx, merchants, users = load_raw(RAW)
    labels = pd.read_csv(RAW / "labels.csv", keep_default_na=False)
    F, txs = build_feature_table(tx, merchants, users, keep_transactions=True)
    lab = labels.set_index("tx_id").loc[F["tx_id"]].reset_index()
    assert (lab["tx_id"].to_numpy() == F["tx_id"].to_numpy()).all()
    X = F[FEATURE_NAMES].to_numpy(dtype=float)
    y = lab["is_fraud"].to_numpy(dtype=int)
    split = lab["split"].to_numpy()
    tr, va, te = split == "train", split == "val", split == "test"
    hits = rule_hits(txs, F)
    rsev_all = severity(hits)                      # baseline : toutes les règles
    stats_val = rule_stats(hits, y, va)
    floor_rules = sorted(set(R.POLICY_RULES) | {c for c, v in stats_val.items()
                                                if v["declenchements"] >= 5 and v["precision"] >= R.FLOOR_MIN_PRECISION})
    rsev = severity(hits, set(floor_rules))        # garde-fous retenus sur la validation
    print("règles (validation) :", {c: (v["declenchements"], None if v["precision"] is None else round(v["precision"], 3))
                                    for c, v in stats_val.items()}, "-> garde-fous :", floor_rules)
    print(f"features : {X.shape}, {time.time() - t0:.1f} s ; fraudes train/val/test = "
          f"{y[tr].sum()}/{y[va].sum()}/{y[te].sum()}")

    try:
        import xgboost  # noqa: F401
        backend = "xgboost"
    except ImportError:
        backend = "hgb"
    models = {"hgb": fit_hgb(X[tr], y[tr])}
    if backend == "xgboost":
        models["xgboost"] = fit_xgb(X[tr], y[tr], X[va], y[va])
    proba = {k: m.predict_proba(X)[:, 1] for k, m in models.items()}

    zeros = np.zeros_like(rsev)
    systems = {"regles_seules": {"sev": rsev_all, "score": rsev_all / 2.0, "thresholds": None}}
    for k in models:
        th = select_thresholds(proba[k][va], zeros[va], y[va])
        systems[f"{k}_seul"] = {"sev": combined_severity(proba[k], zeros, th["review_threshold"], th["block_threshold"]),
                                "score": proba[k], "thresholds": th}
    prod_key = backend
    th = select_thresholds(proba[prod_key][va], rsev[va], y[va])
    t_r, t_b = th["review_threshold"], th["block_threshold"]
    floor = np.where(rsev == 2, t_b, np.where(rsev == 1, t_r, 0.0))
    systems[f"{prod_key}_plus_regles"] = {"sev": combined_severity(proba[prod_key], rsev, t_r, t_b),
                                          "score": np.maximum(proba[prod_key], floor), "thresholds": th}
    production_system = f"{prod_key}_plus_regles"

    report = {"version": a.version, "backend": backend, "production_system": production_system,
              "genere_le": datetime.now().isoformat(timespec="seconds"),
              "avertissement": "Métriques calculées sur des DONNÉES SYNTHÉTIQUES (générateur QR Sentinel). "
                               "Elles ne mesurent pas une performance réelle et ne sont pas représentatives.",
              "donnees": {"transactions": int(len(y)), "fraudes": int(y.sum()),
                          "par_split": {s: {"transactions": int((split == s).sum()), "fraudes": int(y[split == s].sum())}
                                        for s in ("train", "val", "test")},
                          "familles_reservees_au_test": list(HOLDOUT_FAMILIES)},
              "regles": {"stats_validation": stats_val, "stats_test": rule_stats(hits, y, te),
                         "garde_fous": floor_rules, "regles_de_politique": list(R.POLICY_RULES),
                         "critere": f"précision validation >= {R.FLOOR_MIN_PRECISION} et >= 5 déclenchements, "
                                    f"ou règle de politique imposée ({', '.join(R.POLICY_RULES)})"},
              "systemes": {}}
    for name, s in systems.items():
        ent = {"seuils": s["thresholds"], "validation": binary_metrics(s["sev"][va], y[va]),
               "test": binary_metrics(s["sev"][te], y[te]),
               "test_par_famille": per_family(s["sev"][te], lab[te]),
               "test_legitimes_difficiles": hard_legit_report(s["sev"][te], lab[te]),
               "test_courbe_pr": pr_curve(s["score"][te], y[te])}
        report["systemes"][name] = ent

    # Analyse d'erreurs : quelles règles déclenchent sur les fausses alertes du système de production
    codes = np.array(["|".join(h.code for h in hs) for hs, m in zip(hits, te) if m])
    sev_te = systems[production_system]["sev"][te]
    fp = (sev_te >= 1) & (y[te] == 0)
    report["analyse_erreurs"] = {
        "fausses_alertes_par_regle": pd.Series([c or "(modèle seul)" for c in codes[fp]]).value_counts().to_dict(),
        "fraudes_manquees_par_famille": lab[te].loc[(sev_te == 0) & (y[te] == 1), "fraud_family"].value_counts().to_dict(),
    }
    # Points de fonctionnement (ILLUSTRATION du compromis, pas une sélection : seuils fixés sur la validation)
    ops = []
    for t in (0.02, 0.05, 0.10, t_r, 0.50, 0.80, 0.95):
        sev_t = combined_severity(proba[prod_key][te], rsev[te], t, max(t, t_b))
        m = binary_metrics(sev_t, y[te])
        ops.append({"seuil_review": float(t), "fraudes_signalees": m["fraudes_signalees"],
                    "fraudes_manquees": m["fraudes_manquees"], "legitimes_signales_a_tort": m["legitimes_signales_a_tort"],
                    "precision": m["precision"], "rappel": m["recall"], "retenu": bool(t == t_r)})
    report["points_de_fonctionnement_test"] = ops
    imp = models[prod_key].feature_importances_ if hasattr(models[prod_key], "feature_importances_") else None
    if imp is not None:
        report["importance_features"] = dict(sorted(zip(FEATURE_NAMES, map(float, imp)), key=lambda kv: -kv[1])[:12])

    data_hash = hashlib.sha256((RAW / "transactions.csv").read_bytes()).hexdigest()[:16]
    fname = f"qrs_{prod_key}_{a.version}.joblib"
    bundle = {"version": f"qrs-{prod_key}-{a.version}", "backend": prod_key, "model": models[prod_key],
              "feature_names": FEATURE_NAMES, "review_threshold": t_r, "block_threshold": t_b,
              "threshold_policy": th["policy"], "trained_on": "train (jours 1-42)", "data_sha256_16": data_hash,
              "trained_at": report["genere_le"], "synthetic_data": True, "floor_rules": floor_rules}
    from engine import selfcheck
    bundle["environment"] = selfcheck.environment()
    save_bundle(bundle, MODELS_DIR / fname)
    ref_ids = F.loc[te, "tx_id"].sample(n=min(selfcheck.N_REF, int(te.sum())), random_state=SEED).tolist()
    selfcheck.write_reference(bundle, F, ref_ids)
    save_bundle({**bundle, "version": f"qrs-hgb-{a.version}", "backend": "hgb", "model": models["hgb"]},
                MODELS_DIR / f"qrs_hgb_{a.version}_baseline.joblib")
    (MODELS_DIR / f"metrics_{a.version}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    reg_path = MODELS_DIR / "registry.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8")) if reg_path.exists() else []
    reg = [r for r in reg if r["version"] != bundle["version"]]
    prod = report["systemes"][production_system]["test"]
    entry = {"version": bundle["version"], "path": fname, "status": "candidate", "approved_by": None,
             "approved_at": None, "metrics": {k: prod[k] for k in ("precision", "recall", "f1", "taux_fausses_alertes")},
             "review_threshold": t_r, "block_threshold": t_b, "synthetic_data": True}
    if a.promote_by:
        for r in reg:
            if r["status"] == "production":
                r["status"] = "candidate"
        entry.update(status="production", approved_by=a.promote_by, approved_at=report["genere_le"])
        PRODUCTION_POINTER.write_text(json.dumps({"version": bundle["version"], "path": fname}, indent=1), encoding="utf-8")
    reg.append(entry)
    reg_path.write_text(json.dumps(reg, ensure_ascii=False, indent=1), encoding="utf-8")

    write_markdown(report, DOCS / "METRICS.md")
    print(f"modèle {bundle['version']} ({entry['status']}) - seuils REVIEW={t_r:.4f} BLOCK={t_b:.4f} - {time.time() - t0:.0f} s")
    for name, s in report["systemes"].items():
        m = s["test"]
        print(f"  {name:22s} P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f} "
              f"fraudes_signalees={m['fraudes_signalees']} legit_a_tort={m['legitimes_signales_a_tort']} "
              f"AP={s['test_courbe_pr']['average_precision']:.3f}")
    return 0


def _pct(x):
    return f"{100 * x:.1f} %"


def write_markdown(rep: dict, path: Path) -> None:
    L = ["# Métriques du modèle " + rep["version"], "",
         "> **DONNÉES SYNTHÉTIQUES.** " + rep["avertissement"] + " Les fraudes ont été injectées par notre "
         "propre générateur : un modèle qui les retrouve apprend surtout nos hypothèses de simulation.", "",
         f"Généré le {rep['genere_le']} par `scripts/train_v1.py`. Système de production : `{rep['production_system']}`.",
         "", "## Données", ""]
    d = rep["donnees"]
    L += ["| Split | Jours | Transactions | Fraudes |", "|---|---|---|---|"]
    for s, days in (("train", "1-42"), ("val", "43-50"), ("test", "51-60")):
        L.append(f"| {s} | {days} | {d['par_split'][s]['transactions']:,} | {d['par_split'][s]['fraudes']:,} |".replace(",", " "))
    L += ["", f"Familles réservées au test (jamais vues à l'entraînement ni pour les seuils) : "
          f"{', '.join(d['familles_reservees_au_test'])}.", "",
          "## Comparaison sur le TEST (jours 51-60)", "",
          "« Signalé » = REVIEW ou BLOCK. Seuils choisis sur la validation (jours 43-50).", "",
          "| Système | Précision | Rappel | F1 | Fraudes signalées | Légitimes signalés à tort | Fraudes manquées | Taux de fausses alertes | AP (courbe PR) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for name, s in rep["systemes"].items():
        m = s["test"]
        L.append(f"| {name} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1']:.3f} | {m['fraudes_signalees']} | "
                 f"{m['legitimes_signales_a_tort']} | {m['fraudes_manquees']} | {_pct(m['taux_fausses_alertes'])} | "
                 f"{s['test_courbe_pr']['average_precision']:.3f} |")
    p = rep["systemes"][rep["production_system"]]
    th = p["seuils"]
    rg = rep["regles"]
    L += ["", "## Règles métier (validation → garde-fous)", "",
          f"Critère : {rg['critere']}. Les autres règles restent affichées comme *signaux non bloquants*.", "",
          "| Règle | Déclenchements val | Précision val | Déclenchements test | Précision test | Garde-fou |", "|---|---|---|---|---|---|"]
    for c, v in rg["stats_validation"].items():
        t = rg["stats_test"][c]
        fmt = lambda x: "—" if x is None else f"{x:.2f}"
        L.append(f"| {c} | {v['declenchements']} | {fmt(v['precision'])} | {t['declenchements']} | {fmt(t['precision'])} | "
                 f"{('oui (politique)' if c in rg['regles_de_politique'] else 'oui') if c in rg['garde_fous'] else 'non'} |")
    L += ["", f"Seuils de production : REVIEW ≥ {th['review_threshold']:.4f}, BLOCK ≥ {th['block_threshold']:.4f} "
          f"(politique : alertes ≤ {_pct(th['policy']['max_alert_rate'])} des paiements, précision des BLOCK ≥ "
          f"{_pct(th['policy']['block_min_precision'])} sur la validation).", "",
          "### Matrice de confusion (production, test)", "",
          "| | Signalé | Autorisé |", "|---|---|---|"]
    cm = p["test"]["matrice_confusion"]
    L += [f"| Fraude (étiquette synthétique) | {cm['vrai_fraude']['signale']} | {cm['vrai_fraude']['autorise']} |",
          f"| Légitime | {cm['vrai_legitime']['signale']} | {cm['vrai_legitime']['autorise']} |", "",
          "### Décisions par étiquette (production, test)", "", "| Décision | Fraudes | Légitimes |", "|---|---|---|"]
    for k, v in p["test"]["decisions_par_label"].items():
        L.append(f"| {k} | {v['fraude']} | {v['legitime']} |")
    L += ["", "### Par famille de fraude (production, test)", "",
          "| Famille | Réservée au test | Transactions | Rappel (transactions) | Bloquées | Attaques détectées |",
          "|---|---|---|---|---|---|"]
    for fam, v in p["test_par_famille"].items():
        L.append(f"| {fam} | {'oui' if v['reservee_au_test'] else 'non'} | {v['transactions']} | "
                 f"{_pct(v['rappel_transactions'])} | {v['bloquees']} | {v['attaques_detectees']}/{v['attaques']} |")
    L += ["", "### Légitimes difficiles (production, test)", "", "| Type | Transactions | Signalés à tort | Taux |", "|---|---|---|---|"]
    for t, v in p["test_legitimes_difficiles"].items():
        L.append(f"| {t} | {v['transactions']} | {v['signales_a_tort']} | {_pct(v['taux_signales'])} |")
    ea = rep["analyse_erreurs"]
    L += ["", "### Analyse d'erreurs (production, test)", "",
          "Fausses alertes, par règles ou signaux présents sur le paiement (« modèle seul » = aucun) :", ""]
    L += [f"- {k} : {v}" for k, v in ea["fausses_alertes_par_regle"].items()]
    L += ["", "Fraudes manquées par famille :", ""]
    L += [f"- {k} : {v}" for k, v in ea["fraudes_manquees_par_famille"].items()] or ["- aucune"]
    L += ["", "## Compromis fraudes manquées / fausses alertes", "",
          "Baisser le seuil REVIEW attrape plus de fraudes (rappel ↑) mais envoie plus de clients légitimes en "
          "examen (fausses alertes ↑, charge analyste ↑, paiements retardés). Monter le seuil fait l'inverse : "
          "moins de dérangement, plus de fraudes qui passent. Un BLOCK à tort coûte plus cher qu'un examen, d'où "
          "l'exigence de précision sur le seuil BLOCK. Ici les deux seuils sont proches : sur la validation, presque "
          "tout ce que le modèle signale est très sûr, donc le modèle seul produit peu de REVIEW ; les REVIEW "
          "viennent surtout des règles.", "",
          "Points de fonctionnement sur le test, système de production, en faisant varier le seuil REVIEW "
          "(**illustration** : le seuil retenu a été fixé sur la validation, pas sur ce tableau) :", "",
          "| Seuil REVIEW | Fraudes signalées | Fraudes manquées | Légitimes signalés à tort | Précision | Rappel |",
          "|---|---|---|---|---|---|"]
    for o in rep["points_de_fonctionnement_test"]:
        L.append(f"| {o['seuil_review']:.2f}{' (retenu)' if o['retenu'] else ''} | {o['fraudes_signalees']} | "
                 f"{o['fraudes_manquees']} | {o['legitimes_signales_a_tort']} | {o['precision']:.3f} | {o['rappel']:.3f} |")
    L += ["", "La courbe précision-rappel complète est dans `models/metrics_v1.json` (clé `test_courbe_pr`).", "",
          "## Limites", "",
          "- Données entièrement synthétiques ; fraudes injectées selon nos propres hypothèses.",
          "- Petits effectifs par famille en test (quelques attaques) : les pourcentages par famille sont fragiles.",
          "- Un seul tirage (graine 42), pas d'intervalle de confiance.",
          "- Les familles réservées au test mesurent une généralisation *vers nos autres hypothèses*, pas vers la fraude réelle.",
          "- Les décisions d'analystes ne sont pas utilisées ici : « fraude » = étiquette synthétique du jeu de test.",
          "- Circularité : la règle « bénéficiaire différent » encode exactement le mécanisme injecté ; ses 100 % ne "
          "prouvent rien sur des détournements réels.",
          "- Une famille absente de la validation ne peut pas y être jugée : la règle « trajet impossible » paraît "
          "inutile en validation (aucune fraude de ce type) mais attrape une partie de la famille réservée au test. "
          "Elle souffre aussi d'un défaut du générateur légitime (paiements dans une autre wilaya sans temps de "
          "trajet), qui crée de faux « trajets impossibles ».",
          "- La règle « montant extrême » est une règle de POLITIQUE (examen humain imposé), pas une règle apprise.",
          "- Avec un autre jeu de données, l'écart entre systèmes peut s'inverser."]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
