# Conformité au brief C1 — où et comment chaque exigence est couverte

QR Sentinel est le premier module de BANK SENTINEL ; ce tableau ne couvre que le brief C1. Chiffres :
configuration de production v1.1, données synthétiques (`docs/METRICS.md`).

| Exigence du brief | Implémentation | Preuve |
|---|---|---|
| Accepter un paiement avec montant DZD, commerçant, payeur, heure, signaux appareil / localisation | `POST /api/pay/{jeton}/confirm` ; montant et commerçant relus en base ; heure serveur ; appareil et position optionnels (simulateur de signaux) | test_payment_security.py, E2E |
| Rendre AUTHORIZE / REVIEW / BLOCK | `engine/scoring.py` : modèle + 3 garde-fous bloquants + deux seuils | test_engine_real.py, E2E (les 3 décisions) |
| Expliquer les signaux en langage clair | Raisons Règle / Signal / Modèle en français, jamais fausses | test_rules.py::test_explanations_never_state_false_facts |
| File d'attente des paiements à examiner | Investigation Center → File d'alertes (`GET /api/analyst/queue`) et alertes prioritaires du SOC (`GET /api/soc/alerts`) | test_analyst.py |
| Verdicts CONFIRMED_FRAUD / LEGITIMATE / TRANSFERRED + journal | `POST /api/analyst/alerts/{id}/verdict`, journal d'audit | test_analyst.py, page Journal |
| Fraudes détectées et fausses alertes présentées séparément ; alerte ≠ fraude confirmée | Security Operations Center → Vue d'ensemble : fraudes confirmées / fausses alertes / en attente ; verdicts simulés et simulations de démo à part | test_analyst.py::test_simulated_verdicts_counted_separately |
| Modèle supervisé simple + règles transparentes + deux seuils | XGBoost (+ baseline HistGradientBoosting), 6 règles lisibles (3 garde-fous bloquants dont 1 métier, 3 signaux non bloquants), seuils REVIEW/BLOCK choisis sur la validation | docs/FEATURES.md, docs/METRICS.md |
| Précision, rappel, F1, courbe PR, matrice de confusion, compromis | docs/METRICS.md, page Modèle | test_registry_gate.py (cohérence) |
| Split temporel, aucune info future, aucun label en entrée | train 1-42 / val 43-50 / test 51-60 ; état strictement antérieur | test_future_invariance.py, test_no_label_leak.py, test_lab_same_pipeline.py |
| Nombre de fraudes signalées et de légitimes signalés à tort | Test : 313 fraudes signalées (sur 376), 22 légitimes signalés à tort (sur 18 249) ; détail par famille avec effectifs | docs/METRICS.md, test_configuration_garde_fous.py |
| Cas difficile : petits paiements depuis un nouvel appareil | Bouton + `POST /api/demo/hard-case` + `scripts/demo_hard_case.py`, vrai flux | test_engine_real.py::test_hard_case_new_device_burst_is_flagged, test_configuration_garde_fous.py (BLOCK), E2E |
| Données synthétiques algériennes, signalées comme telles | Bandeau sur chaque page, data card, avertissements dans les métriques | docs/DATA_CARD.md |
| Sécurité : jeton imprévisible, expiration, usage unique, anti-rejeu, idempotence, montant serveur, solde, atomicité, ledger, audit | `app/services/payment_service.py`, `app/db.py` (BEGIN IMMEDIATE) | test_payment_security.py (19 tests dont concurrence et rollback) |
| REVIEW et BLOCK ne bougent aucun solde | Transfert seulement si AUTHORIZE et solde suffisant | test_payment_security.py::test_review_and_block_move_no_balance |
| Lab séparé, rejeu, comparaison, robustesse, erreurs, seuils, promotion humaine | `backend/lab/`, page Lab | test_lab.py, docs/LAB_PROTOCOL.md |
| Interface en français, DZD, montants entiers | Centimes entiers partout (contrôles SQL `typeof = integer`) | test_engine_decisions.py::test_amount_must_be_positive_int |

Hors périmètre assumé : vraie authentification (connexion de démo), vrais virements, lecteur de QR
par caméra dans l'application (l'appareil photo du téléphone lit le QR), analyse de graphe.
