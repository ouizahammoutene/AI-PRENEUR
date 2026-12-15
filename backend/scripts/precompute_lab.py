"""Précalcule (ou vérifie) les données des 7 scénarios du Lab : data/processed/lab/*.joblib.

Sans ces fichiers, le premier rejeu d'un scénario régénère tout le jeu (pic mesuré ≈ 780 Mo) et dépasse
une instance de 512 Mo. Avec eux, un rejeu reste sous ≈ 220 Mo. Les fichiers sont versionnés ; au build
Render, ce script vérifie seulement qu'ils se relisent (pas de calcul si tout est présent).

Depuis backend/ :  python -m scripts.precompute_lab [--check]
--check : code de sortie 1 si un fichier manque ou ne se relit pas (aucun calcul).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import joblib

BACKEND = Path(__file__).resolve().parent.parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from lab import runner  # noqa: E402
from lab.scenarios import SCENARIOS  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    total, bad = 0, []
    for name in SCENARIOS:
        path = runner._cache_path(name)
        if path.exists():
            try:
                joblib.load(path)
                total += path.stat().st_size
                print(f"  {name:34s} OK      {path.stat().st_size / 1e6:5.1f} Mo  {path.name}")
                continue
            except Exception as e:  # noqa: BLE001
                print(f"  {name:34s} ILLISIBLE ({type(e).__name__})")
        if a.check:
            bad.append(name)
            print(f"  {name:34s} MANQUANT {path.name}")
            continue
        t0 = time.time()
        runner.prepare(name, use_cache=False)
        total += path.stat().st_size
        print(f"  {name:34s} calculé en {time.time() - t0:.0f} s  {path.stat().st_size / 1e6:5.1f} Mo")
    print(f"Total : {total / 1e6:.1f} Mo dans {runner.CACHE_DIR}")
    if bad:
        print("ÉCHEC : données du Lab manquantes ou illisibles :", ", ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
