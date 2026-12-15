"""Phrases en français clair pour les features qui poussent le score vers la fraude."""
from __future__ import annotations


def _n(x: float) -> str:
    return f"{int(round(x)):,}".replace(",", " ")


def _age(hours: float) -> str:
    if hours < 1 / 60:
        return "moins d'une minute"
    if hours < 1:
        return f"{int(round(hours * 60))} min"
    return f"{hours:.0f} h" if hours < 48 else f"{hours / 24:.0f} jours"


def _when(cond, text):
    """Phrase affichée seulement si elle est VRAIE pour cette transaction (sinon None)."""
    return text if cond else None


TEMPLATES = {
    "amount_log": lambda f: f"Montant de {_n(2.718281828 ** f['amount_log'] - 1)} DZD.",
    "amount_z": lambda f: f"Montant inhabituel pour ce client ({f['amount_ratio']:.1f} fois son montant moyen).",
    "amount_ratio": lambda f: f"Montant {f['amount_ratio']:.1f} fois supérieur au montant moyen de ce client.",
    "payer_n_hist_log": lambda f: _when(f["payer_n_hist_log"] < 2.4,
                                        f"Client avec peu d'historique ({_n(2.718281828 ** f['payer_n_hist_log'] - 1)} tentatives de paiement)."),
    "payer_n_10m": lambda f: _when(f["payer_n_10m"] >= 1, f"{_n(f['payer_n_10m'])} autre(s) tentative(s) de paiement de ce client dans les 10 dernières minutes."),
    "payer_n_1h": lambda f: _when(f["payer_n_1h"] >= 1, f"{_n(f['payer_n_1h'])} autre(s) tentative(s) de paiement de ce client dans la dernière heure."),
    "payer_n_24h": lambda f: f"{_n(f['payer_n_24h'])} tentative(s) de paiement de ce client en 24 h.",
    "payer_sum_1h_log": lambda f: f"Cumul de {_n(2.718281828 ** f['payer_sum_1h_log'] - 1)} DZD présentés au paiement dans la dernière heure (tentatives de tous statuts).",
    "device_known": lambda f: _when(f["device_known"] == 0, "Appareil jamais utilisé auparavant par ce client."),
    "device_n_prev_log": lambda f: _when(f["device_n_prev_log"] < 1.8, "Appareil très peu utilisé par ce client jusqu'ici."),
    "device_age_h": lambda f: "Appareil jamais vu auparavant." if f["device_known"] == 0
    else _when(f["device_age_h"] < 72, f"Appareil vu pour la première fois il y a {_age(f['device_age_h'])}."),
    "device_n_1h": lambda f: _when(f["device_n_1h"] >= 1, f"{_n(f['device_n_1h'])} tentative(s) de paiement déjà faite(s) depuis cet appareil dans l'heure."),
    "n_devices_24h": lambda f: f"{_n(f['n_devices_24h'])} appareils différents utilisés en 24 h.",
    "payer_merchant_n_log": lambda f: "Première tentative de paiement de ce client chez ce commerçant." if f["payer_merchant_n_log"] == 0
    else "Commerçant rarement fréquenté par ce client.",
    "dist_last_km": lambda f: f"Paiement à {_n(f['dist_last_km'])} km de la tentative de paiement précédente.",
    "speed_kmh": lambda f: f"Déplacement implicite de {_n(f['speed_kmh'])} km/h depuis la tentative de paiement précédente.",
    "minutes_since_last": lambda f: _when(f["minutes_since_last"] < 60,
                                          f"Tentative de paiement précédente il y a {_age(f['minutes_since_last'] / 60)}."),
    "dist_payer_merchant_km": lambda f: f"Le client est à {_n(f['dist_payer_merchant_km'])} km du commerçant au moment du paiement.",
    "hour": lambda f: _when(f["hour"] < 7 or f["hour"] >= 22, f"Heure inhabituelle ({int(f['hour']):02d} h)."),
    "is_night": lambda f: _when(f["is_night"] == 1, "Paiement de nuit."),
    "merchant_age_days": lambda f: _when(f["merchant_age_days"] < 60, f"Commerçant enregistré il y a seulement {f['merchant_age_days']:.0f} jours."),
    "merchant_n_hist_log": lambda f: _when(f["merchant_n_hist_log"] < 3, "Commerçant avec très peu d'historique."),
    "merchant_n_1h": lambda f: f"{_n(f['merchant_n_1h'])} tentatives de paiement reçues par ce commerçant dans la dernière heure.",
    "merchant_n_24h": lambda f: f"{_n(f['merchant_n_24h'])} tentatives de paiement reçues par ce commerçant en 24 h.",
    "merchant_payers_24h": lambda f: f"{_n(f['merchant_payers_24h'])} payeurs différents chez ce commerçant en 24 h.",
    "merchant_fanin_ratio": lambda f: "Afflux de payeurs inhabituel pour ce commerçant.",
    "qr_static": lambda f: _when(f["qr_static"] == 1, "QR statique (imprimé, plus facile à remplacer)."),
    "qr_age_s": lambda f: f"QR généré il y a {_n(f['qr_age_s'])} s.",
    "beneficiary_mismatch": lambda f: _when(f["beneficiary_mismatch"] == 1, "Bénéficiaire du QR différent du compte du commerçant."),
    "payer_account_age_days": lambda f: _when(0 <= f["payer_account_age_days"] < 90, f"Compte client créé il y a {f['payer_account_age_days']:.0f} jours."),
    "device_missing": lambda f: _when(f["device_missing"] == 1, "Aucune information d'appareil."),
}


def sentence(name: str, feats: dict):
    """Phrase en français, ou None si aucune phrase vraie n'est disponible pour ce cas."""
    fn = TEMPLATES.get(name)
    return fn(feats) if fn else None
