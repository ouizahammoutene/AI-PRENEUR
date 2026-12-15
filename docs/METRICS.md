# Métriques — QR Sentinel (modèle qrs-xgboost-v1, configuration v1.1)

> **DONNÉES SYNTHÉTIQUES.** Métriques calculées sur des DONNÉES SYNTHÉTIQUES (générateur QR Sentinel). Elles ne mesurent pas une performance réelle et ne sont pas représentatives. Les fraudes ont été injectées par notre propre générateur : un modèle qui les retrouve apprend surtout nos hypothèses de simulation. **Une alerte n'est jamais une fraude confirmée.**

Document généré le 2026-12-14T23:57:55 par `scripts/ecrire_metrics_md.py` à partir de `models/metrics_v1.json` (entraînement du 2026-12-14T15:50:57, figé) et de `models/production.json`. Aucun chiffre n'est saisi à la main.

## Configuration de production v1.1 (décision d'équipe)

- Modèle **inchangé** (non réentraîné), seuils **inchangés** : REVIEW ≥ 0.2314, BLOCK ≥ 0.2700 (re-choisis sur la validation : mêmes valeurs).
- Garde-fous bloquants : AMOUNT_EXTREME, BENEFICIARY_MISMATCH, NEW_DEVICE_BURST. Signal non bloquant (affiché, n'impose rien) : MULE_FANIN.
- Décision : Equipe QR Sentinel, 2026-12-14T23:51:43 ; analyse : `docs/ANALYSE_GARDE_FOUS.md`.
- Pourquoi : même rappel que la configuration initiale sur le test et dans les 7 scénarios du Lab, 30 fausses alertes de moins sur le test (règle MULE_FANIN sur des nouveaux commerces populaires).
- **AMOUNT_EXTREME est un garde-fou MÉTIER**, pas une règle performante : plafond de montant par rapport aux habitudes du client. Sur nos données il ne détecte aucune fraude (0 fraude sur 5 déclenchements en validation, 0 sur 5 en test). Il ne détecte pas l'ingénierie sociale : il signale un paiement atypique et impose un examen humain.

## Données

| Split | Jours | Transactions | Fraudes (synthétiques) |
|---|---|---|---|
| train | 1-42 | 79 187 | 959 |
| val | 43-50 | 15 405 | 186 |
| test | 51-60 | 18 625 | 376 |

Familles réservées au test (jamais vues à l'entraînement ni pour les seuils) : beneficiary_mismatch_dynamic, impossible_travel.

## Comparaison sur le TEST (jours 51-60, 18 625 paiements dont 376 fraudes synthétiques)

« Signalé » = REVIEW ou BLOCK. Tous les seuils sont choisis sur la validation. Même jeu de test pour tous.

| Système | TP (fraudes signalées) | FP (légitimes signalés) | TN | FN (fraudes manquées) | Précision | Rappel | F1 | AP |
|---|---|---|---|---|---|---|---|---|
| Règles seules (baseline) | 315 | 388 | 17 861 | 61 | 0.448 | 0.838 | 0.584 | 0.581 |
| HistGradientBoosting seul (baseline ML) | 304 | 21 | 18 228 | 72 | 0.935 | 0.809 | 0.867 | 0.923 |
| XGBoost seul | 313 | 17 | 18 232 | 63 | 0.948 | 0.832 | 0.887 | 0.921 |
| XGBoost + 4 garde-fous (configuration initiale) | 313 | 52 | 18 197 | 63 | 0.858 | 0.832 | 0.845 | 0.915 |
| **XGBoost + 3 garde-fous (production v1.1)** | 313 | 22 | 18 227 | 63 | 0.934 | 0.832 | 0.880 | 0.920 |

Validation (production v1.1) : TP 179, FP 14, FN 7.

Lecture honnête : sur le test, les garde-fous n'ajoutent **aucune** fraude détectée au modèle seul ; la production v1.1 a 5 fausses alertes de plus que XGBoost seul (AMOUNT_EXTREME, choix métier). Leur intérêt mesuré se limite au scénario « rafale lente » du Lab (voir plus bas).

## Règles

| Règle | Déclench. val | Précision val | Déclench. test | Précision test | Rôle en production v1.1 |
|---|---|---|---|---|---|
| BENEFICIARY_MISMATCH | 15 | 1.00 | 97 | 1.00 | garde-fou bloquant |
| NEW_DEVICE_BURST | 54 | 1.00 | 67 | 1.00 | garde-fou bloquant |
| IMPOSSIBLE_TRAVEL | 78 | 0.03 | 188 | 0.40 | signal non bloquant |
| AMOUNT_EXTREME | 5 | 0.00 | 5 | 0.00 | garde-fou métier (politique) |
| AMOUNT_UNUSUAL | 265 | 0.23 | 314 | 0.23 | signal non bloquant |
| MULE_FANIN | 44 | 0.73 | 58 | 0.48 | signal non bloquant |

### Matrice de confusion (production v1.1, test)

| | Signalé | Autorisé |
|---|---|---|
| Fraude (étiquette synthétique) | 313 | 63 |
| Légitime | 22 | 18 227 |

### Décisions par étiquette (production v1.1, test)

| Décision | Fraudes | Légitimes |
|---|---|---|
| AUTHORIZE | 63 | 18 227 |
| REVIEW | 4 | 9 |
| BLOCK | 309 | 13 |

### Par famille de fraude (production v1.1, test)

Une famille avec moins de 10 attaques est marquée « effectif trop faible » : aucune conclusion.

| Famille | Réservée au test | Transactions | Attaques | Rappel (transactions) | Attaques détectées | Remarque |
|---|---|---|---|---|---|---|
| beneficiary_mismatch_dynamic | oui | 71 | 25 | 100.0 % | 25/25 | règle qui encode exactement le mécanisme injecté |
| burst_new_device | non | 93 | 13 | 95.7 % | 13/13 |  |
| impossible_travel | oui | 81 | 60 | 33.3 % | 20/60 |  |
| mule_fanin | non | 55 | 3 | 100.0 % | 3/3 | effectif trop faible ; détection expliquée par la fuite « distance » (voir plus bas) |
| static_qr_swap | non | 26 | 5 | 100.0 % | 5/5 | effectif trop faible |
| unusual_amount | non | 50 | 37 | 90.0 % | 34/37 |  |

### Légitimes difficiles (production v1.1, test)

| Type | Transactions | Signalés à tort | Taux |
|---|---|---|---|
| big_purchase | 42 | 2 | 4.8 % |
| new_phone | 42 | 4 | 9.5 % |
| new_popular_merchant | 48 | 0 | 0.0 % |
| small_burst_known | 91 | 0 | 0.0 % |
| traveler | 40 | 0 | 0.0 % |

## Fausses alertes : qui les cause (test)

Une fausse alerte est causée soit par le **modèle** (score ≥ seuil REVIEW), soit par un **garde-fou** alors que le modèle seul aurait autorisé. Une règle non bloquante présente sur l'alerte n'en est pas la cause.

| Cause | Production v1.1 | Configuration initiale |
|---|---|---|
| (modèle) | 17 | 17 |
| AMOUNT_EXTREME | 5 | 5 |
| MULE_FANIN | 0 | 30 |
| **Total** | **22** | **52** |

Signaux présents (non causaux) sur les fausses alertes du modèle : AMOUNT_UNUSUAL 12.

Fraudes manquées par famille (production v1.1, test) : impossible_travel 54, unusual_amount 5, burst_new_device 4.

## Compromis fraudes manquées / fausses alertes

Baisser le seuil REVIEW attrape plus de fraudes mais envoie plus de clients légitimes en examen ; le monter fait l'inverse. Un BLOCK à tort coûte plus cher qu'un examen, d'où l'exigence de précision du seuil BLOCK.

Points de fonctionnement sur le test, production v1.1 (**illustration** : le seuil retenu a été fixé sur la validation, pas sur ce tableau) :

| Seuil REVIEW | Fraudes signalées | Fraudes manquées | Légitimes signalés à tort | Précision | Rappel |
|---|---|---|---|---|---|
| 0.02 | 338 | 38 | 84 | 0.801 | 0.899 |
| 0.05 | 334 | 42 | 50 | 0.870 | 0.888 |
| 0.10 | 329 | 47 | 36 | 0.901 | 0.875 |
| 0.23 (retenu) | 313 | 63 | 22 | 0.934 | 0.832 |
| 0.50 | 290 | 86 | 14 | 0.954 | 0.771 |
| 0.80 | 265 | 111 | 6 | 0.978 | 0.705 |
| 0.95 | 239 | 137 | 5 | 0.980 | 0.636 |

## Lab — 7 scénarios rejoués (fenêtre de test, mêmes modèles, rien de réentraîné)

Rappel par transaction ; entre parenthèses : attaques détectées / attaques, puis fausses alertes.

| Scénario | Transactions frauduleuses | Règles seules | HGB seul | XGBoost seul | Production v1.1 |
|---|---|---|---|---|---|
| Référence (6 familles, paramètres standard) | 431 | 0.831 (126/135) ; 397 | 0.858 (97/135) ; 21 | 0.872 (99/135) ; 19 | 0.872 (99/135) ; 24 |
| Rafale lente (cas difficile ralenti) | 142 | 0.437 (40/40) ; 388 | 0.401 (34/40) ; 21 | 0.458 (36/40) ; 20 | 0.754 (40/40) ; 25 |
| Rafale de micro-paiements | 200 | 0.600 (40/40) ; 389 | 0.830 (40/40) ; 21 | 0.845 (40/40) ; 19 | 0.845 (40/40) ; 24 |
| Mule discrète | 71 | 0.000 (0/10) ; 388 | 1.000 (10/10) ; 21 | 1.000 (10/10) ; 19 | 1.000 (10/10) ; 24 |
| Montant modérément inhabituel | 105 | 0.124 (11/80) ; 389 | 0.181 (16/80) ; 21 | 0.105 (9/80) ; 19 | 0.105 (9/80) ; 24 |
| Trajet impossible, appareil habituel | 86 | 0.826 (60/60) ; 398 | 0.140 (12/60) ; 21 | 0.070 (5/60) ; 19 | 0.070 (5/60) ; 24 |
| QR dynamique altéré (bénéficiaire différent) | 124 | 1.000 (40/40) ; 388 | 1.000 (40/40) ; 21 | 1.000 (40/40) ; 19 | 1.000 (40/40) ; 24 |

**Rafale lente — à nuancer.** C'est le seul des 7 scénarios où un garde-fou change le rappel. Par **transaction** : XGBoost seul signale 65/142 paiements de la rafale, la production 107/142. Par **attaque** : 36/40 contre 40/40, soit 4 attaques de différence. Le scénario (3 à 4 petits paiements espacés de 10 à 25 minutes depuis un appareil neuf) est construit **juste à la limite de la règle** NEW_DEVICE_BURST (« 3 paiements en moins d'une heure depuis un appareil neuf ») et sur un rythme que le modèle n'a jamais vu : l'écart est en partie mécanique et ne prouve pas une robustesse générale. Une rafale un peu plus lente échapperait aussi à la règle.

## Fuite indirecte connue : la distance payeur-commerçant

Dans tout le jeu, **aucun paiement légitime n'a lieu à plus de 0.71 km du commerçant**, alors que 314 paiements frauduleux (20.6 % des fraudes) sont au-delà, tous de la famille mule_fanin (314/314 transactions). La feature `dist_payer_merchant_km` sépare donc parfaitement cette famille : ses 100 % de détection mesurent un **artefact du générateur**, pas une capacité réelle. Aucune feature prise seule n'a une AUC supérieure à 0,75 sur le test, mais cette queue « pure » gonfle les chiffres absolus de tous les systèmes qui utilisent le modèle. Correction possible (non faite, elle exige une régénération des données et un réentraînement) : placer les payeurs légitimes à des distances réalistes. Voir aussi `docs/DATA_CARD.md`.

## Limites

- Données entièrement synthétiques ; fraudes injectées selon nos propres hypothèses ; un seul tirage (graine 42), pas d'intervalle de confiance.
- Petits effectifs : familles à moins de 10 attaques en test (mule_fanin 3, static_qr_swap 5) ; aucune conclusion par famille dans ce cas.
- Les familles réservées au test mesurent une généralisation *vers nos autres hypothèses*, pas vers la fraude réelle.
- Circularité : la règle « bénéficiaire différent » encode exactement le mécanisme injecté ; ses 100 % ne prouvent rien sur des détournements réels.
- La règle « trajet impossible » est bruitée par un défaut du générateur légitime (paiement dans une autre wilaya sans temps de trajet).
- Aucune règle ni aucun modèle ici ne détecte l'ingénierie sociale (fraude au président, faux conseiller) : le client y paie lui-même, depuis son appareil, chez un bénéficiaire qui peut sembler normal.
- Les décisions d'analystes ne sont pas utilisées : « fraude » = étiquette synthétique du jeu de test.
- Avec un autre jeu de données, l'écart entre systèmes peut s'inverser.
