# Usage : python scripts/analyse_garde_fous.py [sortie.json]  (depuis backend/, lecture seule)
"""ANALYSE SEULE (étape 7) : aucune écriture dans models/ ni dans la config. Lecture du modèle de production figé."""
import json, sys, warnings, time
warnings.simplefilter("ignore")
import numpy as np, pandas as pd
from pathlib import Path
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from engine import model_io, rules as R
from engine.feature_pipeline import load_raw, build_feature_table
from engine.features import FEATURE_NAMES
from engine.thresholds import combined_severity, select_thresholds
from lab.metrics import binary_metrics, per_family, hard_legit_report
from lab import runner

RAW = BACKEND.parent / "data" / "raw"
b = model_io.load_production()
t0 = time.time()
tx, m, u = load_raw(RAW)
F, txs = build_feature_table(tx, m, u, keep_transactions=True)
lab = pd.read_csv(RAW/"labels.csv", keep_default_na=False).set_index("tx_id").loc[F["tx_id"]].reset_index()
y = lab["is_fraud"].to_numpy().astype(int); split = lab["split"].to_numpy(); va, te = split == "val", split == "test"
p = b["model"].predict_proba(F[FEATURE_NAMES].to_numpy(float))[:, 1]
recs = F[FEATURE_NAMES].to_dict("records")
SEV = {R.Decision.AUTHORIZE: 0, R.Decision.REVIEW: 1, R.Decision.BLOCK: 2}
hits = [[(h.code, SEV[h.decision]) for h in R.evaluate(t, f)] if (v or e) else [] for t, f, v, e in zip(txs, recs, va, te)]
print(f"features {time.time()-t0:.0f}s ; val {va.sum()} tx / {y[va].sum()} fraudes ; test {te.sum()} tx / {y[te].sum()} fraudes")

def rsev(hs_list, floor, cap=2):
    return np.array([min(cap, max([s for c, s in hs if c in floor], default=0)) for hs in hs_list])

PROD = sorted(b["floor_rules"])
configs = {  # nom -> (règles comptées, plafond de sévérité imposé par les règles)
  "PROD": (PROD, 2),
  "A": (["BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST"], 2),
  "A+AE": (["AMOUNT_EXTREME", "BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST"], 2),
  "B1": ([], 2),                    # règles = explication seulement
  "B2": (list(R.ALL_RULES), 1),     # toute règle => au plus REVIEW, jamais BLOCK
}
res = {}
for name, (floor, cap) in configs.items():
    rs = rsev(hits, set(floor), cap)
    th_val = select_thresholds(p[va], rs[va], y[va])
    th = th_val if name != "PROD" else {"review_threshold": b["review_threshold"], "block_threshold": b["block_threshold"]}
    sev = combined_severity(p, rs, th["review_threshold"], th["block_threshold"])
    r = dict(floor=floor, cap=cap, th=th, th_val_recalc=th_val, val=binary_metrics(sev[va], y[va]), test=binary_metrics(sev[te], y[te]),
             fam=per_family(sev[te], lab[te].reset_index(drop=True)), hl=hard_legit_report(sev[te], lab[te].reset_index(drop=True)))
    # attribution des FP en test : modèle seul vs règle
    ms = combined_severity(p, np.zeros_like(rs), th["review_threshold"], th["block_threshold"])
    fp = te & (sev >= 1) & (y == 0)
    r["fp_par_modele"] = int((fp & (ms >= 1)).sum()); r["fp_par_regle_seule"] = int((fp & (ms == 0)).sum())
    tp = te & (sev >= 1) & (y == 1)
    r["tp_par_regle_seule"] = int((tp & (ms == 0)).sum())
    res[name] = r

lab_out = {}
for scn in ["reference","rafale_lente","rafale_micro","mule_discrete","montant_modere","trajet_impossible_appareil_connu","qr_dynamique_altere"]:
    prep = runner.prepare(scn)
    yy = prep["labels"]["is_fraud"].to_numpy().astype(int)
    pp = b["model"].predict_proba(prep["F"][FEATURE_NAMES].to_numpy(float))[:, 1]
    hh = [[(c, s) for c, s, _ in hs] for hs in prep["hits"]]
    lab_out[scn] = {}
    for name, r in res.items():
        rs = rsev(hh, set(r["floor"]), r["cap"])
        sev = combined_severity(pp, rs, r["th"]["review_threshold"], r["th"]["block_threshold"])
        mm = binary_metrics(sev, yy); fam = per_family(sev, prep["labels"])
        lab_out[scn][name] = dict(TP=mm["fraudes_signalees"], FP=mm["legitimes_signales_a_tort"], FN=mm["fraudes_manquees"],
                                  TN=mm["legitimes_autorises"], R=round(mm["recall"], 3), P=round(mm["precision"], 3),
                                  att=sum(v["attaques_detectees"] for v in fam.values()), att_tot=sum(v["attaques"] for v in fam.values()),
                                  fam={k: (v["transactions"], round(v["rappel_transactions"], 3), v["attaques_detectees"], v["attaques"]) for k, v in fam.items()})
json.dump({"configs": res, "lab": lab_out}, open(sys.argv[1] if len(sys.argv) > 1 else "analyse_garde_fous.json", "w"), indent=1, default=str)
print("ok", time.time()-t0)
