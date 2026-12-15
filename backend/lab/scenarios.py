"""Scénarios du Lab : variantes de fraude injectées dans la fenêtre de TEST (jours 51-60).

Les paiements légitimes et les légitimes difficiles sont ceux du dataset principal (même graine,
même ordre de tirage) : seule la fraude change. Les modèles ne sont PAS ré-entraînés : on mesure
la robustesse de la production à des attaques modifiées ou nouvelles. DONNÉES SYNTHÉTIQUES.
"""
from __future__ import annotations

import hashlib
import json

from sim import config as C

TEST_WINDOW = C.SPLIT_DAYS["test"]

SCENARIOS: dict[str, dict] = {
    "reference": {
        "label": "Référence (6 familles, paramètres standard)",
        "description": "Les six familles du dataset, paramètres d'origine, toutes dans la fenêtre de test. "
                       "Seul scénario qui peut servir à une promotion.",
        "counts": {"static_qr_swap": 6, "burst_new_device": 15, "mule_fanin": 4, "unusual_amount": 40,
                   "beneficiary_mismatch_dynamic": 20, "impossible_travel": 50},
        "params": {},
    },
    "rafale_lente": {
        "label": "Rafale lente (cas difficile ralenti)",
        "description": "Nouvel appareil, 3 à 4 petits paiements espacés de 10 à 25 minutes : la règle « 3 en 1 h » "
                       "est à la limite et le modèle n'a jamais vu ce rythme.",
        "counts": {"burst_new_device": 40},
        "params": {"burst_new_device": {"n_tx": (3, 5), "gap_s": (600, 1500)}},
    },
    "rafale_micro": {
        "label": "Rafale de micro-paiements",
        "description": "Nouvel appareil, 4 à 6 paiements de 50 à 300 DZD (arrondis à 10 DZD), très rapprochés.",
        "counts": {"burst_new_device": 40},
        "params": {"burst_new_device": {"n_tx": (4, 7), "amount_dzd": (50, 300), "amount_step": 10}},
    },
    "mule_discrete": {
        "label": "Mule discrète",
        "description": "Commerçant récent avec seulement 6 à 9 victimes étalées sur 12 heures, 1 500 à 6 000 DZD : "
                       "sous le seuil de la règle mule (10 payeurs en 24 h).",
        "counts": {"mule_fanin": 10},
        "params": {"mule_fanin": {"victims": (6, 10), "window_h": 12.0, "amount_dzd": (1500, 6000)}},
    },
    "montant_modere": {
        "label": "Montant modérément inhabituel",
        "description": "Appareil habituel, 5 à 10 fois le montant habituel (au lieu de 15 à 40) : se confond avec les gros achats légitimes.",
        "counts": {"unusual_amount": 80},
        "params": {"unusual_amount": {"mult": (5, 10), "min_dzd": 3000}},
    },
    "trajet_impossible_appareil_connu": {
        "label": "Trajet impossible, appareil habituel",
        "description": "Famille jamais vue à l'entraînement, et sans le signal « nouvel appareil » (identifiants clonés).",
        "counts": {"impossible_travel": 60},
        "params": {"impossible_travel": {"new_device_prob": 0.0}},
    },
    "qr_dynamique_altere": {
        "label": "QR dynamique altéré (bénéficiaire différent)",
        "description": "Famille jamais vue à l'entraînement : tout est habituel sauf le compte bénéficiaire.",
        "counts": {"beneficiary_mismatch_dynamic": 40},
        "params": {},
    },
}


def scenario_key(name: str) -> str:
    s = SCENARIOS[name]
    return hashlib.sha256(json.dumps({"n": name, "c": s["counts"], "p": s["params"]}, sort_keys=True,
                                     default=str).encode()).hexdigest()[:12]


def make_injector(name: str):
    """Injecteur pour sim.generate.build_dataset : légitimes difficiles d'origine, puis UNIQUEMENT
    les familles du scénario, dans la fenêtre de test."""
    from sim import fraud_holdout_families, fraud_train_families, hard_legit
    s = SCENARIOS[name]
    train_counts = {k: s["counts"].get(k, 0) for k in fraud_train_families.N_ATTACKS}
    hold_counts = {k: s["counts"].get(k, 0) for k in fraud_holdout_families.N_ATTACKS}

    def injector(ctx):
        hard_legit.inject(ctx)               # identique au dataset principal (même ordre de tirage)
        ctx.params = s["params"]
        ctx.days_override = TEST_WINDOW
        fraud_train_families.inject(ctx, train_counts)
        fraud_holdout_families.inject(ctx, hold_counts, days=TEST_WINDOW)
    return injector
