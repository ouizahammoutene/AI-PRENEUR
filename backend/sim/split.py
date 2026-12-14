"""split.py - Split temporel par jour (etape 1 : version minimale).

Jours 1-42 train, 43-50 val, 51-60 test (config.SPLIT_DAYS). Aucun split aleatoire.
L'etape 3 ajoutera la verification campagne par campagne et les lab packs (jour >= 61).
"""
from __future__ import annotations

import pandas as pd

from sim import config as C


def day_index(timestamps: pd.Series, start_date=C.START_DATE) -> pd.Series:
    """Numero de jour (1 = start_date) d'apres la date locale (10 premiers caracteres ISO)."""
    d = pd.to_datetime(timestamps.str[:10], format="%Y-%m-%d")
    return (d - pd.Timestamp(start_date)).dt.days + 1


def assign_split(day: pd.Series) -> pd.Series:
    """train / val / test selon le jour ; chaine vide hors des jours 1-60."""
    out = pd.Series("", index=day.index, dtype=object)
    for name, (lo, hi) in C.SPLIT_DAYS.items():
        out[(day >= lo) & (day <= hi)] = name
    return out
