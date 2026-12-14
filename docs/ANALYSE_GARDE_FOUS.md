# Analyse des garde-fous (étape 7) — ANALYSE SEULE, rien n'est appliqué

> Données **synthétiques**. Une alerte n'est jamais une fraude confirmée. Ces chiffres
> décrivent le comportement du prototype sur son propre jeu simulé, pas une performance réelle.
> Modèle `qrs-xgboost-v1` **inchangé** (aucun réentraînement). Seuils re-choisis sur la
> **validation** (jours 43-50) ; mesure sur le **test** (jours 51-60) et les 7 scénarios du Lab.
> Reproduire : `cd backend` puis `python scripts\analyse_garde_fous.py sortie.json` (lecture seule).

## Options comparées

| Option | Règles qui imposent une décision | Seuils REVIEW / BLOCK (validation) |
|---|---|---|
| PROD (actuelle) | AMOUNT_EXTREME (politique), BENEFICIARY_MISMATCH, MULE_FANIN, NEW_DEVICE_BURST | 0.2314 / 0.27 (re-calcul identique) |
| A | BENEFICIARY_MISMATCH, NEW_DEVICE_BURST seulement | 0.2314 / 0.27 |
| A+AE (variante prudente) | A + AMOUNT_EXTREME (politique) | 0.2314 / 0.27 |
| B1 | aucune (toutes les règles = explication affichée) | 0.2314 / 0.27 |
| B2 | toutes les règles, plafonnées à REVIEW (jamais BLOCK) | 0.95 / 0.95 (sélection dégénérée, voir plus bas) |

## Jeu de test (18 625 transactions, 376 fraudes synthétiques)

| Option | TP | FP | TN | FN | Précision | Rappel | F1 | FP venant d'une règle seule |
|---|---|---|---|---|---|---|---|---|
| PROD | 313 | 52 | 18 197 | 63 | 0.858 | 0.832 | 0.845 | 35 |
| A | 313 | 17 | 18 232 | 63 | 0.948 | 0.832 | 0.887 | 0 |
| A+AE | 313 | 22 | 18 227 | 63 | 0.934 | 0.832 | 0.880 | 5 |
| B1 | 313 | 17 | 18 232 | 63 | 0.948 | 0.832 | 0.887 | 0 |
| B2 | 336 | 388 | 17 861 | 40 | 0.464 | 0.894 | 0.611 | 388 |

Validation (15 405 tx, 186 fraudes) : PROD TP 179 / FP 26 ; A et B1 TP 179 / FP 10 ; A+AE TP 179 / FP 14 ; B2 TP 164 / FP 297.

Par famille (test ; transactions, puis attaques détectées) — **identique pour PROD, A, A+AE et B1** :
beneficiary_mismatch_dynamic 71 tx, 25/25 ; burst_new_device 93 tx, 13/13 ; impossible_travel
81 tx, 20/60 ; mule_fanin 55 tx, 3/3 ; static_qr_swap 26 tx, 5/5 ; unusual_amount 50 tx, 34/37.
Familles minuscules (mule_fanin : 3 attaques ; static_qr_swap : 5) : aucune conclusion à en tirer.

Légitimes difficiles signalés à tort (test) : `new_popular_merchant` 30/48 avec PROD, 0/48 avec A et A+AE.
Les 35 fausses alertes que PROD ajoute viennent de MULE_FANIN (30) et AMOUNT_EXTREME (5) ;
sur le test, les garde-fous n'ajoutent **aucune** fraude détectée.

## Lab — 7 scénarios (fenêtre de test, même modèle)

| Scénario | PROD rappel (att.) FP | A | B1 | B2 |
|---|---|---|---|---|
| reference | 0.872 (99/135) 54 | 0.872 (99/135) 19 | 0.872 (99/135) 19 | 0.912 (129/135) 397 |
| rafale_lente | **0.754 (40/40)** 55 | **0.754 (40/40)** 20 | 0.458 (36/40) 20 | 0.437 (40/40) 388 |
| rafale_micro | 0.845 (40/40) 54 | 0.845 (40/40) 19 | 0.845 (40/40) 19 | 0.630 (40/40) 389 |
| mule_discrete | 1.000 (10/10) 54 | 1.000 (10/10) 19 | 1.000 (10/10) 19 | 0.169 (7/10) 388 |
| montant_modere | 0.105 (9/80) 54 | 0.105 (9/80) 19 | 0.105 (9/80) 19 | 0.124 (11/80) 389 |
| trajet_impossible_appareil_connu | 0.070 (5/60) 54 | 0.070 (5/60) 19 | 0.070 (5/60) 19 | 0.826 (60/60) 398 |
| qr_dynamique_altere | 1.000 (40/40) 54 | 1.000 (40/40) 19 | 1.000 (40/40) 19 | 1.000 (40/40) 388 |

A+AE : même rappel et mêmes attaques que A dans les 7 scénarios, 24-25 FP par scénario.
Rappel = par transaction ; (att.) = attaques avec au moins une transaction signalée.
`rafale_lente` est le seul scénario où une règle bloquante change le rappel (142 transactions,
40 attaques). Il a été **construit au seuil de la règle NEW_DEVICE_BURST** : l'écart y est donc
en partie mécanique.

## Fuite indirecte (même modèle pour toutes les options)

Aucune feature n'a d'AUC univariée > 0.75 sur le test. Queues « pures » :
- `dist_payer_merchant_km` : 55 transactions de test au-delà du maximum légitime du train, toutes frauduleuses (artefact du simulateur, à documenter dans DATA_CARD) ;
- `beneficiary_mismatch` : 97, toutes frauduleuses (signal voulu, par construction) ;
- `device_n_1h` : 9, toutes frauduleuses.

Ces fuites touchent **toutes** les options de la même façon : elles ne départagent pas A et PROD.
En revanche, elles gonflent les chiffres absolus de toutes les options.

## B2 : pourquoi la sélection est dégénérée

Plafonner toutes les règles à REVIEW fait dépasser le budget d'alertes par les seules règles.
Le choix du seuil sur la validation pousse alors le modèle à 0.95, et le système retombe sur
« règles seules ». B2 n'est pas une option viable telle quelle.

## Recommandation (non appliquée)

**Option A.** Elle donne le même rappel que PROD partout : test, toutes les familles et les 7 scénarios.
Elle compte **35 fausses alertes de moins** sur le test (52 → 17) et 35 de moins dans chaque scénario du Lab.

Elle se justifie aussi par la transparence et le risque métier :
- **Les deux garde-fous gardés ont un sens métier clair.** Un bénéficiaire différent du QR signé, c'est une altération prouvée. Une rafale sur un appareil neuf est le seul cas où une règle protège (rafale_lente : 4 attaques de plus).
- **MULE_FANIN produit 30 fausses alertes sur des commerçants nouveaux et populaires**, sans détecter une fraude de plus. Elle peut rester affichée comme **signal d'enquête**, non bloquante.
- **AMOUNT_EXTREME est une règle de politique (choix métier), pas statistique.** La retirer est une **décision métier** (plafond réglementaire ou appétence au risque) ; ses 5 fausses alertes de test ne suffisent pas à trancher. Variante prudente A+AE : même rappel, 22 FP au lieu de 17 sur le test.
- **B1 perd 4 attaques de rafale lente.** B2 noie l'analyste (388 fausses alertes).

L'appliquer modifierait `models/production.json` (garde-fous), METRICS, DEMO_SCRIPT et jury_qa, ainsi que des captures : c'est un **ARRÊT OBLIGATOIRE** qui attend l'accord explicite de l'équipe.
