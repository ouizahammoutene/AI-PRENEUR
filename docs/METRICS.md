# Métriques du modèle v1

> **DONNÉES SYNTHÉTIQUES.** Métriques calculées sur des DONNÉES SYNTHÉTIQUES (générateur QR Sentinel). Elles ne mesurent pas une performance réelle et ne sont pas représentatives. Les fraudes ont été injectées par notre propre générateur : un modèle qui les retrouve apprend surtout nos hypothèses de simulation.

Généré le 2026-12-14T15:50:57 par `scripts/train_v1.py`. Système de production : `xgboost_plus_regles`.

## Données

| Split | Jours | Transactions | Fraudes |
|---|---|---|---|
| train | 1-42 | 79 187 | 959 |
| val | 43-50 | 15 405 | 186 |
| test | 51-60 | 18 625 | 376 |

Familles réservées au test (jamais vues à l'entraînement ni pour les seuils) : beneficiary_mismatch_dynamic, impossible_travel.

## Comparaison sur le TEST (jours 51-60)

« Signalé » = REVIEW ou BLOCK. Seuils choisis sur la validation (jours 43-50).

| Système | Précision | Rappel | F1 | Fraudes signalées | Légitimes signalés à tort | Fraudes manquées | Taux de fausses alertes | AP (courbe PR) |
|---|---|---|---|---|---|---|---|---|
| regles_seules | 0.448 | 0.838 | 0.584 | 315 | 388 | 61 | 2.1 % | 0.581 |
| hgb_seul | 0.935 | 0.809 | 0.867 | 304 | 21 | 72 | 0.1 % | 0.923 |
| xgboost_seul | 0.948 | 0.832 | 0.887 | 313 | 17 | 63 | 0.1 % | 0.921 |
| xgboost_plus_regles | 0.858 | 0.832 | 0.845 | 313 | 52 | 63 | 0.3 % | 0.915 |

## Règles métier (validation → garde-fous)

Critère : précision validation >= 0.5 et >= 5 déclenchements, ou règle de politique imposée (AMOUNT_EXTREME). Les autres règles restent affichées comme *signaux non bloquants*.

| Règle | Déclenchements val | Précision val | Déclenchements test | Précision test | Garde-fou |
|---|---|---|---|---|---|
| BENEFICIARY_MISMATCH | 15 | 1.00 | 97 | 1.00 | oui |
| NEW_DEVICE_BURST | 54 | 1.00 | 67 | 1.00 | oui |
| IMPOSSIBLE_TRAVEL | 78 | 0.03 | 188 | 0.40 | non |
| AMOUNT_EXTREME | 5 | 0.00 | 5 | 0.00 | oui (politique) |
| AMOUNT_UNUSUAL | 265 | 0.23 | 314 | 0.23 | non |
| MULE_FANIN | 44 | 0.73 | 58 | 0.48 | oui |

Seuils de production : REVIEW ≥ 0.2314, BLOCK ≥ 0.2700 (politique : alertes ≤ 3.0 % des paiements, précision des BLOCK ≥ 95.0 % sur la validation).

### Matrice de confusion (production, test)

| | Signalé | Autorisé |
|---|---|---|
| Fraude (étiquette synthétique) | 313 | 63 |
| Légitime | 52 | 18197 |

### Décisions par étiquette (production, test)

| Décision | Fraudes | Légitimes |
|---|---|---|
| AUTHORIZE | 63 | 18197 |
| REVIEW | 4 | 39 |
| BLOCK | 309 | 13 |

### Par famille de fraude (production, test)

| Famille | Réservée au test | Transactions | Rappel (transactions) | Bloquées | Attaques détectées |
|---|---|---|---|---|---|
| beneficiary_mismatch_dynamic | oui | 71 | 100.0 % | 71 | 25/25 |
| burst_new_device | non | 93 | 95.7 % | 88 | 13/13 |
| impossible_travel | oui | 81 | 33.3 % | 24 | 20/60 |
| mule_fanin | non | 55 | 100.0 % | 55 | 3/3 |
| static_qr_swap | non | 26 | 100.0 % | 26 | 5/5 |
| unusual_amount | non | 50 | 90.0 % | 45 | 34/37 |

### Légitimes difficiles (production, test)

| Type | Transactions | Signalés à tort | Taux |
|---|---|---|---|
| big_purchase | 42 | 2 | 4.8 % |
| new_phone | 42 | 4 | 9.5 % |
| new_popular_merchant | 48 | 30 | 62.5 % |
| small_burst_known | 91 | 0 | 0.0 % |
| traveler | 40 | 0 | 0.0 % |

### Analyse d'erreurs (production, test)

Fausses alertes, par règles ou signaux présents sur le paiement (« modèle seul » = aucun) :

- MULE_FANIN : 30
- AMOUNT_UNUSUAL : 12
- (modèle seul) : 5
- AMOUNT_EXTREME : 5

Fraudes manquées par famille :

- impossible_travel : 54
- unusual_amount : 5
- burst_new_device : 4

## Compromis fraudes manquées / fausses alertes

Baisser le seuil REVIEW attrape plus de fraudes (rappel ↑) mais envoie plus de clients légitimes en examen (fausses alertes ↑, charge analyste ↑, paiements retardés). Monter le seuil fait l'inverse : moins de dérangement, plus de fraudes qui passent. Un BLOCK à tort coûte plus cher qu'un examen, d'où l'exigence de précision sur le seuil BLOCK. Ici les deux seuils sont proches : sur la validation, presque tout ce que le modèle signale est très sûr, donc le modèle seul produit peu de REVIEW ; les REVIEW viennent surtout des règles.

Points de fonctionnement sur le test, système de production, en faisant varier le seuil REVIEW (**illustration** : le seuil retenu a été fixé sur la validation, pas sur ce tableau) :

| Seuil REVIEW | Fraudes signalées | Fraudes manquées | Légitimes signalés à tort | Précision | Rappel |
|---|---|---|---|---|---|
| 0.02 | 338 | 38 | 112 | 0.751 | 0.899 |
| 0.05 | 334 | 42 | 80 | 0.807 | 0.888 |
| 0.10 | 329 | 47 | 66 | 0.833 | 0.875 |
| 0.23 (retenu) | 313 | 63 | 52 | 0.858 | 0.832 |
| 0.50 | 290 | 86 | 44 | 0.868 | 0.771 |
| 0.80 | 265 | 111 | 36 | 0.880 | 0.705 |
| 0.95 | 240 | 136 | 35 | 0.873 | 0.638 |

La courbe précision-rappel complète est dans `models/metrics_v1.json` (clé `test_courbe_pr`).

## Limites

- Données entièrement synthétiques ; fraudes injectées selon nos propres hypothèses.
- Petits effectifs par famille en test (quelques attaques) : les pourcentages par famille sont fragiles.
- Un seul tirage (graine 42), pas d'intervalle de confiance.
- Les familles réservées au test mesurent une généralisation *vers nos autres hypothèses*, pas vers la fraude réelle.
- Les décisions d'analystes ne sont pas utilisées ici : « fraude » = étiquette synthétique du jeu de test.
- Circularité : la règle « bénéficiaire différent » encode exactement le mécanisme injecté ; ses 100 % ne prouvent rien sur des détournements réels.
- Une famille absente de la validation ne peut pas y être jugée : la règle « trajet impossible » paraît inutile en validation (aucune fraude de ce type) mais attrape une partie de la famille réservée au test. Elle souffre aussi d'un défaut du générateur légitime (paiements dans une autre wilaya sans temps de trajet), qui crée de faux « trajets impossibles ».
- La règle « montant extrême » est une règle de POLITIQUE (examen humain imposé), pas une règle apprise.
- Avec un autre jeu de données, l'écart entre systèmes peut s'inverser.
