# QR Sentinel Lab — protocole (Phase 4)

> **DONNÉES SYNTHÉTIQUES.** Le Lab mesure la robustesse du système face à **nos propres
> hypothèses** de fraude, pas face à de vrais fraudeurs.

## Rôle

Environnement d'expérimentation **séparé du flux de paiement** pour :
simuler des scénarios de fraude, les rejouer sur le **même pipeline que la production**, comparer
règles seules / HistGradientBoosting / XGBoost / production / candidat, mesurer la robustesse,
analyser les erreurs et tester des seuils. Il **ne remplace jamais** la production de lui-même.

## Fonctionnement

1. **Scénario** (`backend/lab/scenarios.py`) : le générateur (`sim/`) est relancé avec la même graine ;
   paiements légitimes et légitimes difficiles **identiques** au dataset principal ; seules les
   fraudes changent (familles et paramètres), toutes injectées dans la fenêtre de test (jours 51-60).
2. **Rejeu** (`backend/lab/runner.py`) : features via `engine.feature_pipeline` (même
   `compute_features` que la production), règles via `engine.rules.evaluate`, modèles **déjà
   entraînés** (aucun ré-entraînement). Résultat mis en cache dans `data/processed/lab/`.
3. **Comparaison** : précision, rappel, F1, fraudes signalées / manquées, légitimes signalés à tort,
   rappel par famille, légitimes difficiles, courbe PR.
4. **Analyse d'erreurs** : fraudes manquées par famille et exemples ; features qui distinguent les
   fraudes manquées des fraudes attrapées (écart standardisé) ; fausses alertes par type et par règle.
5. **Matrice de robustesse** : dernière exécution de chaque scénario × système.

Preuve du « même pipeline » : `tests/test_lab.py::test_lab_replay_reproduces_published_production_metrics`
rejoue le Lab sur le jeu de test principal et retrouve **exactement** les chiffres de `docs/METRICS.md`
pour les quatre systèmes.

## Scénarios

| Nom | Ce qui change |
|---|---|
| reference | 6 familles, paramètres d'origine (seul scénario utilisable pour une promotion) |
| rafale_lente | nouvel appareil, 3-4 paiements espacés de 10-25 min |
| rafale_micro | nouvel appareil, 4-6 paiements de 50-300 DZD |
| mule_discrete | 6-9 victimes sur 12 h, 1 500-6 000 DZD (sous le seuil de la règle mule) |
| montant_modere | 5-10 × le montant habituel (au lieu de 15-40) |
| trajet_impossible_appareil_connu | famille jamais vue, sans le signal « nouvel appareil » |
| qr_dynamique_altere | famille jamais vue : seul le bénéficiaire change |

## Résultats obtenus (production v1.1, exécution du 15/12/2026, rappel — fausses alertes entre parenthèses)

Les attaques détectées et le détail sont dans `docs/METRICS.md` (section Lab).

| Scénario | Règles seules | HGB | XGBoost seul | Production v1.1 |
|---|---|---|---|---|
| Référence | 0,831 (397) | 0,858 (21) | 0,872 (19) | 0,872 (24) |
| Rafale lente | 0,437 (388) | 0,401 (21) | 0,458 (20) | **0,754** (25) |
| Rafale micro | 0,600 (389) | 0,830 (21) | 0,845 (19) | 0,845 (24) |
| Mule discrète | 0,000 (388) | 1,000 (21) | 1,000 (19) | 1,000 (24) |
| Montant modéré | 0,124 (389) | 0,181 (21) | 0,105 (19) | **0,105** (24) |
| Trajet impossible, appareil habituel | 0,826 (398) | 0,140 (21) | 0,070 (19) | **0,070** (24) |
| QR dynamique altéré | 1,000 (388) | 1,000 (21) | 1,000 (19) | 1,000 (24) |

Lecture : la règle « rafale » aide sur la rafale ralentie (par transaction 0,458 → 0,754 ; par attaque 36/40 → 40/40),
mais ce scénario est construit à la limite de la règle : ce n'est pas une preuve de robustesse générale ; le modèle
est aveugle aux montants modérément inhabituels et au trajet impossible depuis l'appareil habituel
(la règle trajet impossible les attrape mais avec beaucoup de fausses alertes, à cause d'un défaut
du générateur légitime). Chiffres synthétiques, une seule graine.

## Promotion (validation humaine obligatoire)

1. Exécution du scénario **reference** avec un **candidat** (deux seuils + liste de garde-fous,
   même modèle XGBoost).
2. **Contrôle automatique** (`lab/gate.py`) : rappel ≥ production − 0,02 ; fausses alertes ≤
   production × 1,2 + 5 ; précision des BLOCK ≥ 0,90.
3. **Validation humaine** : rôle analyste, nom du validateur, case de confirmation.
4. Effet : nouveau fichier `models/qrs_xgboost_v1_lab<N>.joblib`, `models/registry.json`,
   `models/production.json`, table `model_registry`, audit `LAB_PROMOTION`. Les paiements suivants
   utilisent le nouveau modèle. **Retour arrière** : bouton « Restaurer » (même exigences), audit
   `MODEL_RESTORED`.

**Limite méthodologique** : le scénario de référence porte sur la fenêtre de test. Des seuils choisis
en regardant ce scénario sont réglés sur le test ; pour un candidat promu, les métriques ne sont plus
une évaluation indépendante. En production réelle, il faudrait une nouvelle période jamais vue.
