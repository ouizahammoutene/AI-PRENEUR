# Checklist Windows finale (1 page) — à exécuter sur ton PC, sorties à me coller

Résultats sous Windows : **[IMPOSSIBLE ICI]** tant que tu ne m'as pas collé les sorties. Travaille dans un
**nouveau dossier** (`docs/GUIDE_GIT_WINDOWS.md`), dans l'Invite de commandes (`cmd`), depuis la racine du
projet. **Si une sortie diffère de l'attendu : arrête-toi et colle-la-moi.**

| # | Commande | Attendu | À me coller |
|---|---|---|---|
| 1 | `git status` puis `git log --oneline -3` | `working tree clean` ; en haut, le dernier commit de la livraison | les lignes |
| 2 | `python --version` | `Python 3.10.x` à `3.13.x` | la ligne |
| 3 | `scripts\install_backend.bat` | « Auto-contrôle du modèle : OK », bloc « Configuration de production » avec `-> OK` et `comparaison: identique`, puis « Installation terminée » et l'encadré « NE PAS lancer train_model.bat » | les 40 dernières lignes ; **tout** s'il y a ATTENTION, ÉCHEC ou ERREUR |
| 4 | `scripts\run_tests.bat` | dernière ligne `136 passed` (avertissements normaux) | la dernière ligne ; en cas d'échec, tout le bloc `FAILURES` |
| 5 | `scripts\diagnostic.bat` (≈ 15 s) | voir l'encadré ci-dessous | **toute** la sortie |
| 6 | `scripts\start_demo.bat` | page http://localhost:8000 ; en-tête « QR Sentinel — premier module de BANK SENTINEL » | une capture d'écran ou l'erreur |
| 7 | Navigateur : commerçant M00248 → 1850 → client P00404 → Confirmer | « Autorisé » | la décision |
| 8 | Navigateur : analyste A0001 → 01 Security Operations Center → Model Performance | ligne « XGBoost + 3 garde-fous (production) » : 313 fraudes signalées, 22 légitimes signalés à tort | une capture |
| 9 | (optionnel) `scripts\run_e2e.bat` dans une **autre** fenêtre | `E2E OK`, puis `models/ réel : INCHANGÉ` | les 15 dernières lignes |

**Sortie attendue de l'étape 5 (diagnostic)** — valeurs obtenues sous Linux [EXÉC] :
```
Auto-contrôle du modèle : OK          ecart_max: 0.0   decisions_changees: 0
fichiers figés modifiés: aucun        production / registre: état initial
garde-fous bloquants: AMOUNT_EXTREME, BENEFICIARY_MISMATCH, NEW_DEVICE_BURST -> OK
test recalculé ici: TP=313 FP=22 TN=18227 FN=63
test publié (Linux): TP=313 FP=22 TN=18227 FN=63      comparaison: identique
```

**Si Windows donne un autre résultat (comme l'ancien « 342 contre 313 »)** : le diagnostic l'affiche au
lieu de le cacher — `test recalculé ici: TP=…` diffère, `comparaison: DIFFÉRENT`, code de sortie 1.
L'installation affiche ATTENTION et **continue** (rien n'est réentraîné). `run_tests.bat` échoue alors
surtout sur `test_lab_replay_reproduces_published_production_metrics` (comptes recalculés ≠ publiés).
Lecture rapide :
- `ecart_max` > 0 → le modèle ne redonne pas ses scores sur ta machine (versions de XGBoost, pandas, numpy) ;
- `ecart_max` = 0 mais comptes différents → règles ou données (vérifier « fichiers figés modifiés ») ;
- `garde-fous … DIFFÉRENTS` → `models\production.json` a été écrasé : `git checkout -- models` le restaure.
**Ne réentraîne pas.** Colle-moi : la sortie complète du diagnostic (versions comprises) et le bloc
`FAILURES` de `run_tests.bat`.

**Opérations destructrices** : `reset_demo.bat` et `demarrage_rapide.bat` recréent la base de démo
(paiements et verdicts de démo perdus) ; `train_model.bat` (demande maintenant de taper `REENTRAINER`) et
`regenerate_data.bat` **cassent le gel** et peuvent écraser la configuration v1.1 : jamais sans décision.
