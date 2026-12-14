"""config.py - Parametres, contexte de reference et sources du generateur QR Sentinel.

DONNEES SYNTHETIQUES : rien ici ne pretend representer statistiquement les
transactions QR algeriennes. Les PDF du GIE Monetique servent UNIQUEMENT de
contexte (ordres de grandeur). Le code ne lit JAMAIS de PDF : les valeurs
retenues sont ecrites en dur dans REFERENCE_CONTEXT.

Execution depuis le dossier backend/ :
    python -m sim.config          # affiche le tableau des medianes + stats simulees
Imports ailleurs : from sim.config import ...   (sans prefixe "backend.")
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

# --------------------------------------------------------------------------
# Version, chemins, constantes generales
# --------------------------------------------------------------------------
SIM_VERSION = "0.1.0"
DATA_ORIGIN = "synthetic"
LABEL_SOURCE = "synthetic"
TIMEZONE = "Africa/Algiers"
DEFAULT_SEED = 42

# config.py = <racine>/backend/sim/config.py  ->  parents[2] = racine du depot
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_RAW = REPO_ROOT / "data" / "raw"
LAB_PACKS_DIR = DATA_RAW / "lab_packs"
DOCS_DIR = REPO_ROOT / "docs"

LICENSE_DATA = "CC BY 4.0 (a confirmer avec les regles du hackathon)"
LICENSE_CODE = "MIT (a confirmer avec les regles du hackathon)"

# Calendrier : jour 1 = 2026-09-01 ; jours 1-60 = 1er sept -> 30 oct 2026.
START_DATE = date(2026, 9, 1)
N_DAYS = 60
LAB_START_DAY = 61  # 2026-10-31 : premier jour des lab packs

# Split temporel (bornes incluses, numerotation des jours a partir de 1)
SPLIT_DAYS = {"train": (1, 42), "val": (43, 50), "test": (51, 60)}

FRAUD_RATE_ASSUMED = 0.015  # HYPOTHESE d'equipe, a rappeler partout


def day_to_date(day: int, start: date = START_DATE) -> date:
    """Jour 1 -> start. Jour 61 -> 2026-10-31."""
    return start + timedelta(days=day - 1)


@dataclass(frozen=True)
class SimConfig:
    """Parametres d'une execution (surchargeables en ligne de commande)."""
    seed: int = DEFAULT_SEED
    n_payers: int = 2000
    n_merchants: int = 300
    n_days: int = N_DAYS
    start_date: date = START_DATE
    target_transactions: int = 110_000  # cible ~100 000-120 000 (choix de simulation)

    @property
    def mean_tx_per_payer_day(self) -> float:
        return self.target_transactions / (self.n_payers * self.n_days)


# --------------------------------------------------------------------------
# Wilayas (centroides APPROXIMATIFS : hypothese_equipe, hors PDF)
# --------------------------------------------------------------------------
WILAYAS = {
    "Tizi Ouzou": {"lat": 36.71, "lon": 4.05, "weight": 0.22},
    "Alger":      {"lat": 36.75, "lon": 3.06, "weight": 0.20},
    "Oran":       {"lat": 35.70, "lon": -0.63, "weight": 0.09},
    "Béjaïa":     {"lat": 36.75, "lon": 5.06, "weight": 0.09},
    "Constantine": {"lat": 36.37, "lon": 6.61, "weight": 0.06},
    "Sétif":      {"lat": 36.19, "lon": 5.41, "weight": 0.06},
    "Annaba":     {"lat": 36.90, "lon": 7.77, "weight": 0.05},
    "Blida":      {"lat": 36.47, "lon": 2.83, "weight": 0.08},
    "Boumerdès":  {"lat": 36.76, "lon": 3.48, "weight": 0.08},
    "Bouira":     {"lat": 36.37, "lon": 3.90, "weight": 0.07},
}
MERCHANT_SPREAD_KM = 8.0   # dispersion des commercants autour du centroide
GPS_NOISE_KM = 0.15        # bruit de position au scan (payeur pres du commercant)

# --------------------------------------------------------------------------
# Categories de commercants (TOUT est hypothese_equipe)
#   tx_share       : part des transactions normales
#   merchant_share : part des commercants
#   median_dzd     : mediane du montant "habituel" (avant multiplicateur payeur)
#   sigma          : ecart-type log du montant dans la categorie
#   step           : pas d'arrondi (montants entiers, souvent ronds)
# --------------------------------------------------------------------------
CATEGORIES = {
    "alimentation":          {"tx_share": 0.24, "merchant_share": 0.26, "median_dzd": 1500, "sigma": 0.80, "step": 50},
    "boulangerie":           {"tx_share": 0.16, "merchant_share": 0.12, "median_dzd": 150,  "sigma": 0.50, "step": 10},
    "pharmacie":             {"tx_share": 0.08, "merchant_share": 0.09, "median_dzd": 1800, "sigma": 0.80, "step": 50},
    "restauration":          {"tx_share": 0.12, "merchant_share": 0.15, "median_dzd": 1200, "sigma": 0.70, "step": 50},
    "transport_taxi":        {"tx_share": 0.12, "merchant_share": 0.10, "median_dzd": 400,  "sigma": 0.60, "step": 50},
    "recharge_telephonique": {"tx_share": 0.14, "merchant_share": 0.12, "median_dzd": 500,  "sigma": 0.60, "step": 50},
    "vetements":             {"tx_share": 0.05, "merchant_share": 0.07, "median_dzd": 4500, "sigma": 0.80, "step": 100},
    "services":              {"tx_share": 0.09, "merchant_share": 0.09, "median_dzd": 2500, "sigma": 0.90, "step": 100},
}

# Modele de montant (hypothese_equipe) :
#   amount = arrondi( median_cat * m_payeur * exp(sigma_cat * z * k) )
#   m_payeur ~ LogNormal(0, PAYER_AMOUNT_SIGMA)   (habitude propre au payeur)
#   z ~ N(0,1) ; k = TAIL_SIGMA_MULT avec proba TAIL_PROB, sinon 1 (queue lourde)
PAYER_AMOUNT_SIGMA = 0.50
TAIL_PROB = 0.03
TAIL_SIGMA_MULT = 1.8
MIN_AMOUNT_DZD = 50
MAX_AMOUNT_DZD = 300_000

# --------------------------------------------------------------------------
# Rythmes (hypothese_equipe)
# --------------------------------------------------------------------------
# Profils horaires : bosses gaussiennes (centre h, largeur h, amplitude) + plancher
HOUR_BASELINE = 0.01
HOUR_PROFILES = {
    "boulangerie":           [(7.5, 1.5, 1.0), (17.5, 1.5, 0.6)],
    "alimentation":          [(10.0, 2.0, 0.7), (18.0, 2.5, 1.0)],
    "pharmacie":             [(11.0, 2.5, 0.8), (17.0, 2.5, 0.9)],
    "restauration":          [(13.0, 1.3, 1.0), (20.0, 1.8, 0.9)],
    "transport_taxi":        [(8.0, 1.5, 1.0), (13.0, 2.0, 0.5), (17.5, 1.8, 0.9), (22.0, 2.0, 0.3)],
    "recharge_telephonique": [(12.0, 4.0, 0.6), (19.0, 3.0, 0.8)],
    "vetements":             [(15.0, 3.0, 1.0), (19.0, 2.0, 0.7)],
    "services":              [(10.5, 2.0, 1.0), (15.0, 2.0, 0.7)],
}

# Rythme hebdomadaire. Cle = datetime.weekday() (lundi=0 ... dimanche=6).
# Week-end algerien = vendredi (4) et samedi (5) : HYPOTHESE d'equipe.
WEEKEND_WEEKDAYS = (4, 5)
WEEKDAY_MULTIPLIER = {6: 1.0, 0: 1.0, 1: 1.0, 2: 1.0, 3: 1.10, 4: 0.60, 5: 0.90}

# --------------------------------------------------------------------------
# Payeurs, appareils, QR (hypothese_equipe)
# --------------------------------------------------------------------------
PAYER_ACTIVITY_SIGMA = 0.60          # heterogeneite du rythme de transactions
N_DEVICES_PROBS = {1: 0.80, 2: 0.20}
DEVICE_OS_PROBS = {"Android": 0.82, "iOS": 0.18}
N_HABITUAL_MERCHANTS = (3, 10)       # bornes du nombre de commercants habituels
HABITUAL_ZIPF_S = 1.1                # queue lourde sur les commercants habituels
P_HABITUAL_MERCHANT = 0.88           # sinon : exploration d'un autre commercant
P_LOCAL_MERCHANT = 0.93              # commercant dans la wilaya d'attache
STATIC_QR_SHARE = 0.60               # A CONFIRMER (aucune donnee)
DYNAMIC_QR_AGE_MEDIAN_S = 20.0       # delai generation -> paiement (dynamique)
DYNAMIC_QR_AGE_SIGMA = 0.60
DYNAMIC_QR_AGE_CLIP_S = (3, 600)
ACCOUNT_AGE_DAYS = (30, 1500)        # anciennete des comptes avant le jour 1

# --------------------------------------------------------------------------
# Contexte de reference (valeurs ECRITES EN DUR, jamais lues depuis les PDF)
# Statuts : issu_du_pdf | derive_du_pdf | hypothese_equipe
# --------------------------------------------------------------------------
STATUT_PDF = "issu_du_pdf"
STATUT_DERIVE = "dérivé_du_pdf"
STATUT_HYP = "hypothèse_équipe"
STATUTS = (STATUT_PDF, STATUT_DERIVE, STATUT_HYP)

# Noms de fichiers = identifiants de SOURCES
_MOB = "ACTIVITÉ_PAIEMENT_MOBILE.pdf"
_MOB_AN = "ACTIVITÉ_PAIEMENT_MOBILE_AN.pdf"
_WEB = "ACTIVITÉ_PAIEMENT_SUR_INTERNET.pdf"
_WEB_AN = "ACTIVITÉ_PAIEMENT_SUR_INTERNET_AN.pdf"
_TPE = "ACTIVITÉ_PAIEMENT_SUR_TPE.pdf"
_TPE_AN = "ACTIVITÉ_PAIEMENT_SUR_TPE_AN.pdf"
_ATM = "ACTIVITÉ_RETRAIT_SUR_ATM.pdf"
_ATM_AN = "ACTIVITÉ_RETRAIT_SUR_ATM_AN.pdf"
_MOY = "MOYENS_DISPOSITIFS_PAIEMENT.pdf"

_OCT = "octobre 2026"


def _ref(valeur, unite, document, page, date_, traitement, statut):
    return {
        "valeur": valeur,
        "unite": unite,
        "source": {"document": document, "page": page, "date": date_},
        "traitement": traitement,
        "statut": statut,
    }


def _hyp(valeur, unite, traitement):
    return _ref(valeur, unite, None, None, None, traitement, STATUT_HYP)


REFERENCE_CONTEXT = {
    # ---- issu_du_pdf : paiement mobile (contexte, PAS du QR) ----
    "mobile_intra_montant_moyen_oct2026": _ref(965.11, "DZD", _MOB, "p.4", _OCT, "valeur reprise telle quelle (moyenne, pas mediane)", STATUT_PDF),
    "mobile_intra_montant_moyen_plage_2026": _ref([862.60, 975.44], "DZD", _MOB, "p.4", "janv.-oct. 2026", "min et max mensuels repris tels quels", STATUT_PDF),
    "mobile_intra_montant_moyen_2025": _ref(825.79, "DZD", _MOB_AN, "p.2", "2025", "valeur reprise telle quelle ; le texte attribue l'usage surtout aux recharges telephoniques", STATUT_PDF),
    "p2p_intra_montant_moyen_oct2026": _ref(13158.52, "DZD", _MOB, "p.6", _OCT, "valeur reprise telle quelle", STATUT_PDF),
    "p2p_intra_montant_moyen_2025": _ref(13623.31, "DZD", _MOB_AN, "p.3", "2025", "valeur reprise telle quelle", STATUT_PDF),
    # ---- issu_du_pdf : mobile interbancaire (DZ Mob Pay) ----
    "qr_interbancaire_transactions_oct2026": _ref(5396, "transactions/mois", _MOB, "p.8", _OCT, "valeur reprise telle quelle (national, interbancaire)", STATUT_PDF),
    "comptes_mobile_particuliers_oct2026": _ref(144124, "comptes", _MOB, "p.7", _OCT, "valeur reprise telle quelle", STATUT_PDF),
    "comptes_mobile_commercants_oct2026": _ref(20805, "comptes", _MOB, "p.7", _OCT, "valeur reprise telle quelle", STATUT_PDF),
    # ---- issu_du_pdf : cartes (TPE / ATM / internet) : contexte uniquement ----
    "tpe_montant_moyen_oct2026": _ref(11734.53, "DZD", _TPE, "p.4", _OCT, "valeur reprise telle quelle ; carte, pas QR : NON utilisee pour caler le modele", STATUT_PDF),
    "tpe_montant_moyen_plage_2026": _ref([8599.95, 12850.82], "DZD", _TPE, "p.4", "janv.-oct. 2026", "min et max mensuels repris tels quels", STATUT_PDF),
    "tpe_montant_moyen_2025": _ref(8870.89, "DZD", _TPE_AN, "p.2", "2025", "valeur reprise telle quelle", STATUT_PDF),
    "atm_retrait_moyen_oct2026": _ref(17702.19, "DZD", _ATM, "p.4", _OCT, "valeur reprise telle quelle", STATUT_PDF),
    "atm_retrait_moyen_plage_2026": _ref([17702.19, 19468.89], "DZD", _ATM, "p.4", "janv.-oct. 2026", "min et max mensuels repris tels quels", STATUT_PDF),
    "atm_retrait_moyen_2025": _ref(18683.67, "DZD", _ATM_AN, "p.2", "2025", "valeur reprise telle quelle", STATUT_PDF),
    "internet_montant_moyen_habituel": _ref(4000, "DZD", _WEB, "p.4", _OCT, "ordre de grandeur 'aux alentours de 4 000 dinars' cite dans le texte", STATUT_PDF),
    "internet_montant_moyen_2025": _ref(5348.44, "DZD", _WEB_AN, "p.2", "2025", "valeur reprise telle quelle", STATUT_PDF),
    # ---- issu_du_pdf : parc monetique, fin octobre 2026 ----
    "cartes_en_circulation_fin_oct2026": _ref(24_080_000, "cartes", _MOY, "p.3", "fin octobre 2026", "arrondi publie '24,08 M'", STATUT_PDF),
    "cartes_actives_fin_oct2026": _ref(10_520_000, "cartes", _MOY, "p.3", "fin octobre 2026", "arrondi publie '10,52 M'", STATUT_PDF),
    "ratio_cartes_actives_oct2026": _ref(0.4376, "ratio", _MOY, "p.6", _OCT, "43,76 % repris tel quel", STATUT_PDF),
    "atm_en_exploitation_fin_oct2026": _ref(5000, "ATM", _MOY, "p.3", "fin octobre 2026", "valeur reprise telle quelle", STATUT_PDF),
    "tpe_en_exploitation_fin_oct2026": _ref(135932, "TPE", _MOY, "p.3", "fin octobre 2026", "valeur reprise telle quelle", STATUT_PDF),
    "web_marchands_fin_oct2026": _ref(1119, "web-marchands", _MOY, "p.3", "fin octobre 2026", "valeur reprise telle quelle", STATUT_PDF),
    # ---- derive_du_pdf : valeurs calculees a partir des precedentes ----
    "ratio_payeurs_commercants_mobile": _ref(6.93, "ratio", _MOB, "p.7", _OCT, "144 124 / 20 805 = 6,927 arrondi a 6,93", STATUT_DERIVE),
    "qr_tx_par_compte_particulier_par_mois": _ref(0.037, "tx/compte/mois", _MOB, "p.7-8", _OCT, "5 396 / 144 124 = 0,0374 ; comptes 'en service', pas forcement actifs", STATUT_DERIVE),
    # ---- hypothese_equipe : choix de simulation (aucun PDF) ----
    "taux_fraude": _hyp(FRAUD_RATE_ASSUMED, "ratio", "HYPOTHESE : aucun PDF ne donne de taux de fraude"),
    "densite_simulee_tx_par_payeur_par_mois": _hyp(27.5, "tx/payeur/mois", "CHOIX DE SIMULATION (110 000 tx / 2 000 payeurs / 2 mois de 30 j). Environ 700 fois le ratio observe (0,037) : NON realiste, a ne jamais presenter comme tel"),
    "medianes_par_categorie_dzd": _hyp({k: v["median_dzd"] for k, v in CATEGORIES.items()}, "DZD", "HYPOTHESE : ordres de grandeur plausibles, NON calibres sur les moyennes TPE (cartes)"),
    "parts_transactions_par_categorie": _hyp({k: v["tx_share"] for k, v in CATEGORIES.items()}, "ratio", "HYPOTHESE"),
    "parts_commercants_par_categorie": _hyp({k: v["merchant_share"] for k, v in CATEGORIES.items()}, "ratio", "HYPOTHESE"),
    "ponderation_wilayas": _hyp({k: v["weight"] for k, v in WILAYAS.items()}, "ratio", "HYPOTHESE (ni ONS ni ONCA utilises)"),
    "centroides_wilayas": _hyp({k: [v["lat"], v["lon"]] for k, v in WILAYAS.items()}, "degres", "HYPOTHESE : centroides approximatifs ecrits a la main"),
    "queue_lourde_montants": _hyp({"payer_sigma": PAYER_AMOUNT_SIGMA, "tail_prob": TAIL_PROB, "tail_sigma_mult": TAIL_SIGMA_MULT}, "parametres", "HYPOTHESE : log-normale + melange de queue lourde"),
    "weekend_algerien": _hyp(list(WEEKEND_WEEKDAYS), "weekday() (lun=0)", "HYPOTHESE : vendredi et samedi"),
    "multiplicateurs_hebdo": _hyp(WEEKDAY_MULTIPLIER, "multiplicateur", "HYPOTHESE"),
    "part_qr_statique": _hyp(STATIC_QR_SHARE, "ratio", "HYPOTHESE, A CONFIRMER (aucune donnee)"),
    "os_appareils": _hyp(DEVICE_OS_PROBS, "ratio", "HYPOTHESE"),
    "calendrier": _hyp({"jour_1": START_DATE.isoformat(), "n_jours": N_DAYS, "lab_packs_jour_debut": LAB_START_DAY}, "dates", "CHOIX DE SIMULATION : fenetre sept.-oct. 2026, les pics saisonniers des PDF ne sont PAS simules par date"),
}

# --------------------------------------------------------------------------
# SOURCES : data_card.py genere le tableau des sources a partir de cette liste
# --------------------------------------------------------------------------
_ORIGINE = "GIE Monétique (document fourni par les organisateurs du hackathon)"
_LIC = "non précisée dans le document"


def _src(doc, titre, date_):
    return {"document": doc, "titre": titre, "origine": _ORIGINE, "date_ou_version": date_,
            "licence": _LIC, "usage": "contexte uniquement", "republie": False}


SOURCES = [
    _src(_MOB, "Activité paiement mobile", _OCT),
    _src(_MOB_AN, "Activité paiement mobile (2016-2025)", "2016-2025"),
    _src(_WEB, "Activité paiement sur internet", _OCT),
    _src(_WEB_AN, "Activité paiement sur internet (2016-2025)", "2016-2025"),
    _src(_TPE, "Activité paiement sur TPE", _OCT),
    _src(_TPE_AN, "Activité paiement sur TPE (2016-2025)", "2016-2025"),
    _src(_ATM, "Activité retrait sur ATM", _OCT),
    _src(_ATM_AN, "Activité retrait sur ATM (2016-2025)", "2016-2025"),
    _src(_MOY, "Moyens et dispositifs de paiement", _OCT),
]


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------
def hour_weights(category: str) -> list[float]:
    """Probabilites par heure (0..23) pour une categorie, somme = 1."""
    w = []
    for h in range(24):
        v = HOUR_BASELINE
        for centre, largeur, amp in HOUR_PROFILES[category]:
            v += amp * math.exp(-0.5 * ((h + 0.5 - centre) / largeur) ** 2)
        w.append(v)
    total = sum(w)
    return [x / total for x in w]


def validate_config() -> None:
    """Leve AssertionError si la configuration est incoherente."""
    def close(x, y=1.0):
        return abs(x - y) < 1e-9

    assert close(sum(c["tx_share"] for c in CATEGORIES.values())), "tx_share != 1"
    assert close(sum(c["merchant_share"] for c in CATEGORIES.values())), "merchant_share != 1"
    assert close(sum(w["weight"] for w in WILAYAS.values())), "poids wilayas != 1"
    assert close(sum(N_DEVICES_PROBS.values())) and close(sum(DEVICE_OS_PROBS.values()))
    assert set(HOUR_PROFILES) == set(CATEGORIES)
    assert day_to_date(LAB_START_DAY) == START_DATE + timedelta(days=N_DAYS)
    assert SPLIT_DAYS["train"][0] == 1 and SPLIT_DAYS["test"][1] == N_DAYS
    docs = {s["document"] for s in SOURCES}
    for key, ref in REFERENCE_CONTEXT.items():
        assert set(ref) == {"valeur", "unite", "source", "traitement", "statut"}, key
        assert ref["statut"] in STATUTS, key
        doc = ref["source"]["document"]
        if ref["statut"] == STATUT_HYP:
            assert doc is None, f"{key}: une hypothese ne cite aucun PDF"
        else:
            assert doc in docs, f"{key}: document absent de SOURCES"
            assert ref["source"]["page"] and ref["source"]["date"], key
    for s in SOURCES:
        assert s["usage"] == "contexte uniquement" and s["republie"] is False


def amount_summary(n: int = 400_000, seed: int = DEFAULT_SEED) -> dict:
    """Monte-Carlo du modele de montant (hors fraude) : stats globales et par categorie.

    La meme formule sera utilisee dans normal_behavior.py ; un test verifiera la coherence.
    """
    import numpy as np

    rng = np.random.default_rng(seed)
    names = list(CATEGORIES)
    shares = np.array([CATEGORIES[c]["tx_share"] for c in names])
    med = np.array([CATEGORIES[c]["median_dzd"] for c in names], dtype=float)
    sig = np.array([CATEGORIES[c]["sigma"] for c in names])
    step = np.array([CATEGORIES[c]["step"] for c in names], dtype=float)

    cat = rng.choice(len(names), size=n, p=shares)
    m_payer = np.exp(rng.normal(0.0, PAYER_AMOUNT_SIGMA, size=n))
    k = np.where(rng.random(n) < TAIL_PROB, TAIL_SIGMA_MULT, 1.0)
    rel = np.exp(sig[cat] * rng.normal(size=n) * k)  # ecart a l'habitude du payeur
    raw = med[cat] * m_payer * rel
    amount = np.clip(np.round(raw / step[cat]) * step[cat], MIN_AMOUNT_DZD, MAX_AMOUNT_DZD)

    out = {
        "global": {
            "moyenne": float(amount.mean()), "mediane": float(np.median(amount)),
            "p90": float(np.quantile(amount, 0.90)), "p99": float(np.quantile(amount, 0.99)),
            "part_>=5x_habitude": float((rel >= 5).mean()),
            "part_>=10x_habitude": float((rel >= 10).mean()),
        },
        "par_categorie": {},
    }
    for i, name in enumerate(names):
        a = amount[cat == i]
        out["par_categorie"][name] = {"mediane_cfg": CATEGORIES[name]["median_dzd"],
                                      "moyenne_sim": float(a.mean()), "mediane_sim": float(np.median(a))}
    return out


def _print_table() -> None:
    s = amount_summary()
    print("Categorie                 part_tx  mediane_cfg  sigma  moyenne_sim  mediane_sim")
    for name, c in CATEGORIES.items():
        r = s["par_categorie"][name]
        print(f"{name:<24} {c['tx_share']:>7.2f} {c['median_dzd']:>12} {c['sigma']:>6.2f} "
              f"{r['moyenne_sim']:>12.0f} {r['mediane_sim']:>12.0f}")
    g = s["global"]
    print(f"\nGLOBAL (modele sans fraude) : moyenne={g['moyenne']:.0f} DZD  mediane={g['mediane']:.0f}  "
          f"p90={g['p90']:.0f}  p99={g['p99']:.0f}")
    print(f"Part des transactions >= 5x l'habitude du payeur : {g['part_>=5x_habitude']*100:.2f} %")
    print(f"Part des transactions >= 10x l'habitude du payeur : {g['part_>=10x_habitude']*100:.2f} %")


if __name__ == "__main__":
    validate_config()
    _print_table()
