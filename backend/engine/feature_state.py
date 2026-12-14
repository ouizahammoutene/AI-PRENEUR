"""État PASSÉ nécessaire au calcul des features — un seul format, deux producteurs.

- en ligne  : app/services/engine_runtime.build_state() le lit en base (SQL) ;
- hors ligne : OfflineStateBuilder le maintient en mémoire en parcourant le dataset dans
  l'ordre chronologique.
Un test vérifie que les deux producteurs donnent les MÊMES features.

Règle anti-fuite : l'état d'une transaction ne contient que des paiements dont l'horodatage
est STRICTEMENT antérieur au sien (les paiements de la même seconde ne se voient pas), et
aucun label. Tous les paiements tentés comptent (y compris bloqués) : c'est ce que voit le
système au moment du paiement.

Format (dict) :
  payer            {"n", "log_sum", "log_sq", "account_created_at"}
  payer_recent     [(ts, amount_centimes, device_id, merchant_id), ...]   24 dernières heures
  last             {"ts", "lat", "lon"} | None                             dernier paiement localisé
  device           {"first_seen": ts | None, "n": int}                     ce payeur + cet appareil
  payer_merchant_n int
  merchant         {"created_at", "n", "first_ts"}
  merchant_recent  [(ts, payer_id), ...]                                   24 dernières heures
"""
from __future__ import annotations

import math
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Optional

RECENT_WINDOW = timedelta(hours=24)


def amount_log(amount_centimes: int) -> float:
    return math.log1p(amount_centimes / 100)


def empty_state() -> dict:
    return {
        "payer": {"n": 0, "log_sum": 0.0, "log_sq": 0.0, "account_created_at": None},
        "payer_recent": [], "last": None, "device": {"first_seen": None, "n": 0},
        "payer_merchant_n": 0, "merchant": {"created_at": None, "n": 0, "first_ts": None},
        "merchant_recent": [],
    }


class OfflineStateBuilder:
    """Parcours chronologique. Appeler state_for(...) pour chaque transaction, puis commit()
    quand l'horodatage change (les transactions de la même seconde ne se voient pas)."""

    def __init__(self, payer_created: dict, merchant_created: dict):
        self.payer_created = payer_created
        self.merchant_created = merchant_created
        self.p_n = defaultdict(int)
        self.p_sum = defaultdict(float)
        self.p_sq = defaultdict(float)
        self.p_recent: dict[str, deque] = defaultdict(deque)
        self.p_last: dict[str, dict] = {}
        self.dev: dict[tuple, list] = {}
        self.pm = defaultdict(int)
        self.m_n = defaultdict(int)
        self.m_first: dict[str, datetime] = {}
        self.m_recent: dict[str, deque] = defaultdict(deque)
        self._pending: list = []

    def state_for(self, ts: datetime, payer: str, merchant: str, device: Optional[str]) -> dict:
        cut = ts - RECENT_WINDOW
        pr = self.p_recent[payer]
        while pr and pr[0][0] <= cut:
            pr.popleft()
        mr = self.m_recent[merchant]
        while mr and mr[0][0] <= cut:
            mr.popleft()
        d = self.dev.get((payer, device)) if device else None
        return {
            "payer": {"n": self.p_n[payer], "log_sum": self.p_sum[payer], "log_sq": self.p_sq[payer],
                      "account_created_at": self.payer_created.get(payer)},
            "payer_recent": list(pr),
            "last": self.p_last.get(payer),
            "device": {"first_seen": d[0] if d else None, "n": d[1] if d else 0},
            "payer_merchant_n": self.pm[(payer, merchant)],
            "merchant": {"created_at": self.merchant_created.get(merchant), "n": self.m_n[merchant],
                         "first_ts": self.m_first.get(merchant)},
            "merchant_recent": list(mr),
        }

    def add(self, ts, payer, merchant, amount_centimes, device, lat, lon) -> None:
        self._pending.append((ts, payer, merchant, amount_centimes, device, lat, lon))

    def commit(self) -> None:
        for ts, payer, merchant, amount, device, lat, lon in self._pending:
            la = amount_log(amount)
            self.p_n[payer] += 1
            self.p_sum[payer] += la
            self.p_sq[payer] += la * la
            self.p_recent[payer].append((ts, amount, device, merchant))
            if lat is not None and lon is not None:
                self.p_last[payer] = {"ts": ts, "lat": lat, "lon": lon}
            if device:
                d = self.dev.get((payer, device))
                self.dev[(payer, device)] = [ts, 1] if d is None else [d[0], d[1] + 1]
            self.pm[(payer, merchant)] += 1
            self.m_n[merchant] += 1
            self.m_first.setdefault(merchant, ts)
            self.m_recent[merchant].append((ts, payer))
        self._pending.clear()
