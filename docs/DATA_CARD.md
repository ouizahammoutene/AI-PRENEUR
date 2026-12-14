# Data card — jeu de données QR Sentinel (v2, Phase 2)

> **DONNÉES ENTIÈREMENT SYNTHÉTIQUES.** Aucune transaction réelle, aucun client réel, aucune
> banque réelle. Les données ne sont **ni réelles ni représentatives** des paiements QR en
> Algérie : elles servent à construire et démontrer un prototype. Toute métrique obtenue
> dessus mesure l'adéquation à **nos propres hypothèses de simulation**.

## Contenu

| Fichier | Lignes | Rôle |
|---|---|---|
| `data/raw/transactions.csv` | 113 217 | paiements (entrées du moteur, aucun label) |
| `data/raw/labels.csv` | 113 217 | étiquettes synthétiques, split, famille, attaque, légitime difficile |
| `data/raw/merchants.csv` | 320 | 300 commerçants + 20 créés par l'injection (14 mules, 6 nouveaux commerces légitimes) |
| `data/raw/users.csv` | 2 000 | payeurs |

60 jours (01/09–30/10/2026, heure d'Alger), 10 wilayas, 8 catégories, montants en DZD entiers.
Split **temporel** : train jours 1–42, validation 43–50, test 51–60.

Régénération (déterministe, graine 42) depuis `backend/` : `python -m sim.generate main --seed 42`
→ écrit les 4 CSV et exécute 33 contrôles de validité (tous réussis pour la version livrée).

## Méthode

1. **Comportement légitime** (`sim/normal_behavior.py`, inchangé depuis l'étape 1) : profils latents
   par payeur (rythme, montant typique, commerçants habituels, 1–2 appareils, wilaya), rythmes
   jour/semaine, voyages, nouveaux commerçants.
2. **Légitimes difficiles** (`sim/hard_legit.py`) : paiements légitimes qui ressemblent à des fraudes,
   pour mesurer les fausses alertes.
3. **Fraudes apprises** (`sim/fraud_train_families.py`) : présentes dans les trois splits, avec au
   moins 3 attaques en validation et 3 en test par famille.
4. **Fraudes réservées au test** (`sim/fraud_holdout_families.py`) : uniquement jours 51–60, jamais
   vues à l'entraînement ni pour choisir les seuils ; elles mesurent la généralisation.
5. Tri chronologique, renumérotation `T0000001…`, split par jour. Une attaque (`attack_id`) n'est
   jamais à cheval sur deux splits (contrôle automatique).

## Familles de fraude — transactions (attaques)

| Famille | Mécanisme simulé | Train | Val | Test | Total |
|---|---|---|---|---|---|
| static_qr_swap | QR statique d'un commerçant recouvert : tous ses paiements QR statiques sur 1–3 jours vont vers un compte mule (bénéficiaire ≠ compte du commerçant) | 147 (22) | 15 (5) | 26 (5) | 188 |
| burst_new_device | **Cas difficile officiel** : compte volé, 5–10 petits paiements (200–1 500 DZD) espacés de 40 s à 8 min, depuis un appareil jamais vu, chez des commerçants locaux | 417 (56) | 76 (11) | 93 (13) | 586 |
| mule_fanin | Commerçant créé 1–6 jours avant ; 15–35 victimes différentes (souvent d'autres wilayas) paient 3 000–25 000 DZD en ~5 h avec leur propre appareil | 200 (8) | 59 (3) | 55 (3) | 314 |
| unusual_amount | Prise de contrôle sur l'appareil habituel : 1–2 paiements de 15 à 40 fois la médiane du payeur, commerçant nouveau pour lui, 30 % la nuit | 195 (154) | 36 (29) | 50 (37) | 281 |
| beneficiary_mismatch_dynamic | *Réservée au test.* QR dynamique altéré (appli piégée) : payeur, appareil, commerçant et montant habituels, seul le bénéficiaire change | — | — | 71 (25) | 71 |
| impossible_travel | *Réservée au test.* Paiement à plus de 250 km du paiement précédent, 5 à 40 min après ; appareil inconnu une fois sur deux ; 2 à 10 fois la médiane | — | — | 81 (60) | 81 |

Taux de fraude : train 1,21 %, validation 1,21 %, test 2,02 % (plus élevé : familles réservées),
global 1,34 %. Le taux de 1–2 % est une **hypothèse d'équipe** (aucune source ne donne de taux de
fraude pour le QR en Algérie).

## Légitimes difficiles (is_fraud = 0)

| Type | Ressemble à | Train | Val | Test | Total |
|---|---|---|---|---|---|
| new_phone | rafale nouvel appareil (changement de téléphone ; 3 premiers paiements étiquetés) | 256 | 62 | 42 | 360 |
| small_burst_known | rafale (3–5 petits paiements en 30 min, appareil habituel) | 413 | 93 | 91 | 597 |
| big_purchase | montant inhabituel (8–20 × la médiane, en journée) | 131 | 27 | 42 | 200 |
| traveler | trajet impossible (voyage avec ≥ 6 h de route) | 150 | 32 | 40 | 222 |
| new_popular_merchant | mule (nouveau commerce avec 10–25 clients locaux le jour d'ouverture) | 71 | 21 | 48 | 140 |

## Anti-fuite

- `transactions.csv` ne contient aucune colonne de label (contrôle automatique) ; le moteur n'ouvre
  jamais `labels.csv` (test `test_no_label_leak.py`).
- Les paramètres latents (profils, probabilités) ne sont jamais écrits.

## Décalage temporel pour la démo

`scripts/seed_demo.py` décale **tout** l'historique (paiements, création des comptes et des
commerçants) d'un nombre **entier** de jours pour que le dernier jour d'historique soit la
**veille** de la date de démo (`--demo-date AAAA-MM-JJ`, défaut : aujourd'hui ; `--no-shift`
pour garder les dates d'origine). Heures, écarts et ordre sont conservés : les features
(qui ne dépendent que d'écarts de temps et de l'heure) sont identiques avant et après décalage
— vérifié par `test_lab_same_pipeline.py`, qui compare 400 transactions entre la base décalée et
le pipeline hors ligne. Sans ce décalage, les features « dernières 24 h » seraient vides en démo.

## Limites connues

- Toutes les distributions sont des hypothèses d'équipe ; pas de calibrage sur données réelles.
- **Défaut du générateur légitime** : un paiement chez un commerçant d'une autre wilaya place le
  payeur à la position du commerçant sans temps de trajet. Cela crée de faux « trajets
  impossibles » légitimes et rend la règle correspondante très bruitée (voir `docs/METRICS.md`).
- **Fuite indirecte « distance au commerçant »** : le générateur place toujours le payeur légitime à moins de
  0,71 km du commerçant, alors que les 314 transactions de mule (`mule_fanin`, 20,6 % de toutes les fraudes)
  sont toutes au-delà (victimes d'autres wilayas). La feature `dist_payer_merchant_km` sépare donc parfaitement
  cette famille : sa détection à 100 % mesure un artefact, pas une capacité. Corriger exige de régénérer les
  données (positions légitimes réalistes) et de réentraîner : non fait, le dataset est figé
  (`MANIFEST_SHA256.json`). Chiffres : `docs/METRICS.md`, section fuite.
- Effectifs faibles par famille en validation et en test (3 attaques de mule et 5 de QR statique détourné en
  test) : aucune conclusion par famille en dessous de 10 attaques.
- Une seule graine ; les fraudes sont des mécanismes simplifiés, sans adaptation de l'attaquant.
