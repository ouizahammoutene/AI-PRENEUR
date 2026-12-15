"""Règles métier transparentes. Chaque règle : un code, une décision PLANCHER (le système
ne peut pas décider moins sévère) et une raison en français clair pour l'analyste.

Elles servent (1) de baseline "règles seules", (2) de garde-fous combinés au modèle :
décision finale = la plus sévère entre la décision du modèle et celle des règles.
"""
from __future__ import annotations

from dataclasses import dataclass

from .contract import Decision, Transaction

SEVERITY = {Decision.AUTHORIZE: 0, Decision.REVIEW: 1, Decision.BLOCK: 2}

# Seuils des règles (hypothèses d'équipe, documentés dans docs/FEATURES.md)
BURST_REVIEW_N = 3          # 3e paiement en 1 h depuis un appareil récent -> REVIEW
BURST_BLOCK_N = 5           # 5e -> BLOCK
NEW_DEVICE_MAX_AGE_H = 24.0
TRAVEL_MIN_KM = 150.0
TRAVEL_MIN_KMH = 300.0
AMOUNT_RATIO_REVIEW = 10.0
AMOUNT_MIN_DZD = 10_000
AMOUNT_EXTREME_RATIO = 50.0
AMOUNT_EXTREME_MIN_DZD = 50_000
MULE_MAX_AGE_DAYS = 14.0
MULE_MIN_PAYERS_24H = 10


@dataclass
class RuleHit:
    code: str
    decision: Decision
    label: str


def _fmt_int(x: float) -> str:
    return f"{int(round(x)):,}".replace(",", " ")


def _fmt_age(hours: float) -> str:
    if hours < 1 / 60:
        return "moins d'une minute"
    if hours < 1:
        return f"{int(round(hours * 60))} min"
    if hours < 48:
        return f"{hours:.0f} h"
    return f"{hours / 24:.0f} jours"


def evaluate(tx: Transaction, f: dict) -> list[RuleHit]:
    hits: list[RuleHit] = []
    if f["beneficiary_mismatch"]:
        hits.append(RuleHit("BENEFICIARY_MISMATCH", Decision.BLOCK,
                            f"Le compte bénéficiaire encodé dans le QR ({tx.qr_beneficiary_id}) n'est pas le compte "
                            f"enregistré du commerçant ({tx.merchant_account_id}) : QR possiblement détourné."))
    recent_device = f["device_known"] == 0 or f["device_age_h"] < NEW_DEVICE_MAX_AGE_H
    n_burst = f["device_n_1h"] + 1  # ce paiement compris
    if not f["device_missing"] and recent_device and n_burst >= BURST_REVIEW_N:
        dec = Decision.BLOCK if n_burst >= BURST_BLOCK_N else Decision.REVIEW
        age = "jamais vu auparavant" if f["device_known"] == 0 else f"vu pour la première fois il y a {_fmt_age(f['device_age_h'])}"
        hits.append(RuleHit("NEW_DEVICE_BURST", dec,
                            f"{int(n_burst)} tentatives de paiement en moins d'une heure depuis un appareil {age}."))
    if f["dist_last_km"] >= TRAVEL_MIN_KM and f["speed_kmh"] >= TRAVEL_MIN_KMH:
        hits.append(RuleHit("IMPOSSIBLE_TRAVEL", Decision.REVIEW,
                            f"Tentative de paiement à {_fmt_int(f['dist_last_km'])} km de la précédente, {_fmt_int(f['minutes_since_last'])} min "
                            f"plus tard (≈ {_fmt_int(f['speed_kmh'])} km/h) : trajet impossible."))
    if f["amount_ratio"] >= AMOUNT_EXTREME_RATIO and tx.amount_centimes >= AMOUNT_EXTREME_MIN_DZD * 100 \
            and f["payer_n_hist_log"] > 1.6:
        hits.append(RuleHit("AMOUNT_EXTREME", Decision.REVIEW,
                            f"Montant extrême : {_fmt_int(tx.amount_centimes / 100)} DZD, soit {f['amount_ratio']:.0f} fois "
                            f"le montant habituel de ce client."))
    elif f["amount_ratio"] >= AMOUNT_RATIO_REVIEW and tx.amount_centimes >= AMOUNT_MIN_DZD * 100 \
            and f["payer_n_hist_log"] > 1.6:
        hits.append(RuleHit("AMOUNT_UNUSUAL", Decision.REVIEW,
                            f"Montant {f['amount_ratio']:.0f} fois supérieur au montant habituel de ce client."))
    if f["merchant_age_days"] < MULE_MAX_AGE_DAYS and f["merchant_payers_24h"] + 1 >= MULE_MIN_PAYERS_24H:
        hits.append(RuleHit("MULE_FANIN", Decision.REVIEW,
                            f"Commerçant enregistré il y a {f['merchant_age_days']:.0f} jours qui reçoit déjà "
                            f"{int(f['merchant_payers_24h']) + 1} payeurs différents en 24 h (compte mule possible)."))
    return hits


ALL_RULES = ("BENEFICIARY_MISMATCH", "NEW_DEVICE_BURST", "IMPOSSIBLE_TRAVEL", "AMOUNT_EXTREME", "AMOUNT_UNUSUAL",
             "MULE_FANIN")
# Règles de POLITIQUE : imposées quel que soit leur score en validation (choix métier, pas
# détection statistique). Leur coût en fausses alertes est mesuré et publié dans METRICS.md.
POLICY_RULES = ("AMOUNT_EXTREME",)
FLOOR_MIN_PRECISION = 0.5   # une règle ne devient garde-fou que si >= 50 % de ses alertes (validation) sont des fraudes


def rules_decision(hits: list[RuleHit], floor_rules=None) -> Decision:
    """Décision des règles. floor_rules=None : toutes les règles comptent (baseline « règles
    seules ») ; sinon seules les règles garde-fous (choisies sur la validation) imposent un plancher."""
    d = Decision.AUTHORIZE
    for h in hits:
        if floor_rules is not None and h.code not in floor_rules:
            continue
        if SEVERITY[h.decision] > SEVERITY[d]:
            d = h.decision
    return d


def most_severe(a: Decision, b: Decision) -> Decision:
    return a if SEVERITY[a] >= SEVERITY[b] else b
