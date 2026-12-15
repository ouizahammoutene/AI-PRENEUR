"""Règles métier : déclenchement, décision plancher, raisons en français."""
from datetime import datetime

from engine import rules as R
from engine.contract import Decision, Transaction
from engine.feature_state import empty_state
from engine.features import compute_features


def _tx(**over):
    d = dict(transaction_id="t", timestamp=datetime(2026, 12, 14, 12), payer_id="p", merchant_id="m",
             amount_centimes=100_000, qr_type="dynamic", qr_age_s=10, device_id="D1",
             qr_beneficiary_id="ACC_m", merchant_account_id="ACC_m")
    d.update(over)
    return Transaction(**d)


def _f(**over):
    f = compute_features(_tx(), empty_state())
    f.update(device_known=1.0, device_age_h=500.0, device_n_1h=0.0, payer_n_hist_log=4.0)
    f.update(over)
    return f


def test_no_rule_on_ordinary_payment():
    assert R.evaluate(_tx(), _f()) == []


def test_beneficiary_mismatch_blocks_with_clear_reason():
    tx = _tx(qr_beneficiary_id="ACC_X00001")
    hits = R.evaluate(tx, compute_features(tx, empty_state()))
    h = [x for x in hits if x.code == "BENEFICIARY_MISMATCH"][0]
    assert h.decision == Decision.BLOCK and "ACC_X00001" in h.label and "commerçant" in h.label


def test_new_device_burst_review_then_block():
    assert R.rules_decision(R.evaluate(_tx(), _f(device_known=0.0, device_age_h=0.0, device_n_1h=1.0))) == Decision.AUTHORIZE
    h3 = R.evaluate(_tx(), _f(device_known=1.0, device_age_h=0.1, device_n_1h=2.0))
    assert R.rules_decision(h3) == Decision.REVIEW and "3 tentatives de paiement en moins d'une heure" in h3[0].label
    h5 = R.evaluate(_tx(), _f(device_known=1.0, device_age_h=0.2, device_n_1h=4.0))
    assert R.rules_decision(h5) == Decision.BLOCK
    # appareil ancien : pas de rafale « nouvel appareil »
    assert R.evaluate(_tx(), _f(device_age_h=300.0, device_n_1h=6.0)) == []


def test_impossible_travel_and_amount_and_mule():
    hits = R.evaluate(_tx(amount_centimes=5_000_000),
                      _f(dist_last_km=400.0, speed_kmh=1200.0, minutes_since_last=20.0, amount_ratio=25.0,
                         merchant_age_days=3.0, merchant_payers_24h=12.0))
    assert {h.code for h in hits} == {"IMPOSSIBLE_TRAVEL", "AMOUNT_UNUSUAL", "MULE_FANIN"}
    assert all(h.decision == Decision.REVIEW for h in hits)


def test_amount_extreme_replaces_unusual():
    hits = R.evaluate(_tx(amount_centimes=12_000_000), _f(amount_ratio=300.0))
    assert [h.code for h in hits] == ["AMOUNT_EXTREME"] and "120 000 DZD" in hits[0].label


def test_floor_rules_filter():
    hits = R.evaluate(_tx(amount_centimes=5_000_000), _f(amount_ratio=25.0))
    assert R.rules_decision(hits) == Decision.REVIEW            # baseline : toutes les règles
    assert R.rules_decision(hits, {"BENEFICIARY_MISMATCH"}) == Decision.AUTHORIZE  # signal seulement


def test_explanations_never_state_false_facts():
    """Chaque phrase du modèle n'est affichée que si elle est vraie pour la transaction."""
    from engine.explain_templates import TEMPLATES, sentence
    f = _f(payer_n_hist_log=6.4, device_known=1.0, device_age_h=500.0, payer_n_1h=0.0, is_night=0.0, hour=14.0,
           merchant_age_days=900.0, qr_static=0.0, beneficiary_mismatch=0.0, minutes_since_last=600.0)
    for name in ("payer_n_hist_log", "device_known", "device_age_h", "payer_n_1h", "is_night", "hour",
                 "merchant_age_days", "qr_static", "beneficiary_mismatch", "minutes_since_last"):
        assert sentence(name, f) is None, name
    assert sentence("device_age_h", _f(device_known=1.0, device_age_h=0.001)) == \
        "Appareil vu pour la première fois il y a moins d'une minute."
    assert set(TEMPLATES) >= set(__import__("engine.features", fromlist=["x"]).FEATURE_NAMES)
