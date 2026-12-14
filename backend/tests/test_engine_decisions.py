"""Contrat moteur (montant en centimes entiers) et decisions du moteur FACTICE.
Sans FastAPI : execute partout. Sera etendu en Phase 2 (vrai moteur)."""
from datetime import datetime

import pytest
from pydantic import ValidationError

from engine.stub import score_transaction  # moteur factice de la Phase 1 (conservé pour les tests de mécanique)
from engine.contract import Transaction


def _tx(amount, **over):
    d = dict(transaction_id="t1", timestamp=datetime(2026, 9, 1, 10), payer_id="p1",
             merchant_id="m1", amount_centimes=amount, qr_type="dynamic")
    d.update(over)
    return Transaction(**d)


@pytest.mark.parametrize("amount,decision", [(100_000, "AUTHORIZE"), (2_500_000, "REVIEW"),
                                             (15_000_000, "BLOCK")])
def test_stub_three_decisions_in_centimes(amount, decision):
    assert score_transaction(_tx(amount)).decision.value == decision


@pytest.mark.parametrize("bad", [1000.5, 1000.0, "1000", 0, -1])
def test_amount_must_be_positive_int(bad):
    with pytest.raises(ValidationError):
        _tx(bad)


def test_amount_dzd_is_derived_for_features_only():
    tx = _tx(185_050)
    assert tx.amount_dzd == 1850.5 and "amount_dzd" not in tx.model_dump()
