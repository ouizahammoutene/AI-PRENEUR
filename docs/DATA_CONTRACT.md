# Contrat de données

Source de vérité : `backend/engine/contract.py` (pydantic, sans FastAPI : importable dans Colab).

## Transaction (entrée du moteur)

| Colonne | Type | Remarque |
|---|---|---|
| transaction_id | str | unique |
| timestamp | datetime | heure du paiement (Africa/Algiers) |
| payer_id, merchant_id | str | |
| amount_centimes | int strict | > 0, centimes de DZD (1 DZD = 100). Propriété dérivée `amount_dzd` (float) pour les features uniquement. Changé en Phase 1 (était `amount_dzd: float`). |
| qr_type | `static` \| `dynamic` | |
| qr_age_s | float, optionnel | délai génération → paiement (QR dynamique) |
| device_id, device_os | str, optionnel | |
| payer_lat/lon, merchant_lat/lon | float, optionnel | |
| merchant_category | str, optionnel | |
| qr_beneficiary_id | str, optionnel | bénéficiaire encodé dans le QR (détection de mismatch) |
| merchant_account_id | str, optionnel | compte enregistré du commerçant (`merchants.registered_account_id`) |

Correspondance avec les colonnes des CSV : voir `docs/CONTRAT.md` §2.

## Sortie : ScoreResult

`transaction_id`, `score` ∈ [0,1], `decision` (AUTHORIZE / REVIEW / BLOCK), `explanation` (liste de raisons `code/label/weight` + résumé), `model_version`, `review_threshold`, `block_threshold`.

Extension v1.1 (additive, champs **optionnels**, `None` par défaut ; la décision et le `score` ne changent pas) :
- `model_proba` : probabilité brute du modèle, avant le plancher des garde-fous (`None` en mode « règles seules ») ;
- `rule_floor` : codes des garde-fous dont la décision est celle des règles (liste vide si aucun) ;
- `features` : valeurs des features au moment du scoring (`None` pour une valeur manquante).

`score` reste `max(model_proba, plancher)`. Stockés dans `payments.model_proba`, `payments.rule_floor`
(JSON avec les seuils appliqués) et `payments.features_json`, colonnes ajoutées nullables : les paiements
antérieurs affichent « non enregistrée ».

Règle : score ≥ block → BLOCK ; score ≥ review → REVIEW ; sinon AUTHORIZE.

## Actions d'analyste

`AnalystAction` : `alert_id`, `verdict` (CONFIRMED_FRAUD / LEGITIMATE / TRANSFERRED), `analyst`, `comment`, `timestamp`.

## Règles anti-fuite

1. `Transaction` ne contient **aucun label** (`is_fraud`, famille d'attaque) : les labels synthétiques sont stockés à part et ne sont jamais passés au moteur.
2. Les features d'une transaction n'utilisent que les transactions **strictement antérieures** (état mis à jour *après* le scoring).
3. Découpage temporel train (j1–42) / val (j43–50) / test (j51–60) ; familles d'attaques inconnues réservées au test et au Lab.
4. Labels synthétiques ≠ prédictions du modèle ≠ verdicts humains (trois champs distincts).
5. Seuils calibrés sur la validation uniquement.

## Compteurs du brief C1 (à vérifier avec le texte du brief)

Hypothèse de travail : transactions analysées, AUTHORIZE, REVIEW, BLOCK. Remplacer si le brief impose d'autres compteurs.
