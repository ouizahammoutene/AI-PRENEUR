# Features, état passé et règles (Phase 2)

Une seule fonction calcule les features : `engine/features.py::compute_features(tx, state)`.
Elle est utilisée **à l'identique** pour l'entraînement, l'évaluation, le Lab et la production.

## État passé (`engine/feature_state.py`)

Seuls les paiements **strictement antérieurs** (horodatage < celui de la transaction) entrent dans
l'état ; tous les paiements tentés comptent (y compris bloqués) ; aucun label.

| Clé | Contenu |
|---|---|
| payer | nombre de paiements passés, somme et somme des carrés de log(1 + montant DZD), date de création du compte |
| payer_recent | paiements du payeur des 24 dernières heures (date, montant, appareil, commerçant) |
| last | dernier paiement localisé du payeur (date, position) |
| device | première apparition et nombre de paiements de ce couple payeur + appareil |
| payer_merchant_n | paiements passés de ce payeur chez ce commerçant |
| merchant | date de création, nombre de paiements reçus, premier paiement reçu |
| merchant_recent | paiements reçus par le commerçant en 24 h (date, payeur) |

Deux producteurs : `OfflineStateBuilder` (mémoire, parcours chronologique) et
`app/services/engine_runtime.build_state` (SQL, dans la transaction de confirmation).
Équivalence vérifiée par `tests/test_lab_same_pipeline.py`.

## Les 31 features

| Feature | Définition |
|---|---|
| amount_log | log(1 + montant en DZD) |
| amount_z | écart du log-montant à la moyenne du payeur, en écarts-types (≥ 0,30) ; 0 si < 3 paiements |
| amount_ratio | montant / montant moyen (géométrique) du payeur ; 1 si < 3 paiements |
| payer_n_hist_log | log(1 + nombre de paiements passés du payeur) |
| payer_n_10m, payer_n_1h, payer_n_24h | paiements du payeur dans les 10 min / 1 h / 24 h précédentes |
| payer_sum_1h_log | log(1 + montant cumulé du payeur sur 1 h) |
| device_missing | aucun identifiant d'appareil |
| device_known | appareil déjà utilisé par ce payeur |
| device_n_prev_log | log(1 + paiements passés avec cet appareil) |
| device_age_h | heures depuis la 1re apparition de l'appareil (plafond 720 ; 0 si inconnu) |
| device_n_1h | paiements de ce payeur avec cet appareil dans l'heure |
| n_devices_24h | appareils distincts du payeur en 24 h (celui-ci compris) |
| payer_merchant_n_log | log(1 + paiements passés de ce payeur chez ce commerçant) |
| dist_last_km, speed_kmh, minutes_since_last | distance, vitesse implicite et délai depuis le dernier paiement localisé |
| dist_payer_merchant_km | distance entre la position du payeur et le commerçant |
| hour, is_night | heure locale, paiement entre 0 h et 6 h |
| merchant_age_days | jours depuis la création du commerçant |
| merchant_n_hist_log | log(1 + paiements reçus par le commerçant) |
| merchant_n_1h, merchant_n_24h, merchant_payers_24h | paiements et payeurs distincts reçus en 1 h / 24 h |
| merchant_fanin_ratio | payeurs distincts en 24 h / (moyenne quotidienne de paiements + 1) |
| qr_static, qr_age_s | QR statique ; âge du QR dynamique en secondes (-1 si statique), **calculé par le serveur** |
| beneficiary_mismatch | compte bénéficiaire du QR ≠ compte enregistré du commerçant |
| payer_account_age_days | jours depuis la création du compte client |

## Règles (`engine/rules.py`)

| Code | Condition | Décision plancher |
|---|---|---|
| BENEFICIARY_MISMATCH | bénéficiaire du QR ≠ compte du commerçant | BLOCK |
| NEW_DEVICE_BURST | appareil inconnu ou vu il y a < 24 h ET ≥ 3 paiements en 1 h depuis cet appareil (≥ 5 : BLOCK) | REVIEW / BLOCK |
| IMPOSSIBLE_TRAVEL | ≥ 150 km du dernier paiement ET ≥ 300 km/h | REVIEW |
| AMOUNT_EXTREME | ≥ 50 × le montant habituel ET ≥ 50 000 DZD (≥ 4 paiements d'historique) | REVIEW |
| AMOUNT_UNUSUAL | ≥ 10 × le montant habituel ET ≥ 10 000 DZD (sinon) | REVIEW |
| MULE_FANIN | commerçant créé il y a < 14 jours ET ≥ 10 payeurs distincts en 24 h | REVIEW |

**Garde-fous** (imposent leur plancher en production). À l'entraînement, le critère automatique était :
précision en validation ≥ 0,5 sur au moins 5 déclenchements, plus la règle de **politique** AMOUNT_EXTREME.
**Production v1.1 (décision d'équipe, `docs/ANALYSE_GARDE_FOUS.md`)** : garde-fous BENEFICIARY_MISMATCH,
NEW_DEVICE_BURST et AMOUNT_EXTREME (garde-fou métier, aucune fraude détectée sur nos données) ;
MULE_FANIN devient un signal non bloquant (30 fausses alertes de test, aucune fraude en plus). Les règles
non bloquantes sont affichées comme **signaux** (« Signal (non bloquant) : … »).
La liste retenue est enregistrée dans le modèle (`floor_rules`) et dans `docs/METRICS.md`.

## Décision

`décision finale = la plus sévère(décision du modèle selon 2 seuils, plancher des garde-fous)`.
Score affiché = max(probabilité du modèle, seuil correspondant au plancher). Raisons affichées :
règles déclenchées, puis jusqu'à 3 contributions positives du modèle (XGBoost `pred_contribs`),
traduites en phrases qui ne sont affichées **que si elles sont vraies** pour la transaction.
