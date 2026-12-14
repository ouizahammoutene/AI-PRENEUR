# Checklist Windows — à exécuter sur ton PC, sorties à me coller

Ces commandes ne peuvent pas être exécutées sous Linux par l'assistant : leur résultat sous
Windows est **[IMPOSSIBLE ICI]** tant que tu ne m'as pas collé les sorties. Fais-les dans un
**nouveau dossier** (voir `docs/GUIDE_GIT_WINDOWS.md`), dans l'Invite de commandes (`cmd`).
Si une sortie diffère de l'attendu, **arrête-toi** et colle-la-moi avant de continuer.

| # | Commande (depuis la racine du projet) | Résultat attendu | À me coller |
|---|---|---|---|
| 1 | `python --version` | `Python 3.10.x` à `3.13.x` | la ligne |
| 2 | `scripts\install_backend.bat` | « Auto-contrôle du modèle : OK », puis « Installation terminée » | les 30 dernières lignes ; **tout** s'il affiche ÉCHEC ou ERREUR |
| 3 | `scripts\run_tests.bat` | dernière ligne : `119 passed` (des avertissements sont normaux) | la dernière ligne ; en cas d'échec, tout le bloc `FAILURES` |
| 4 | `scripts\diagnostic.bat` | « Auto-contrôle du modèle : OK », « fichiers figés modifiés : aucun », « production / registre : état initial » | toute la sortie (versions comprises) |
| 5 | `scripts\start_demo.bat` | le navigateur s'ouvre sur http://localhost:8000 ; la fenêtre affiche `Uvicorn running on http://127.0.0.1:8000` | une capture d'écran de la page d'accueil, ou toute erreur affichée |
| 6 | (dans le navigateur) parcours rapide : commerçant M00248 → 1850 → client P00404 → Confirmer | « Autorisé » | la décision affichée |
| 7 | (optionnel) `scripts\run_e2e.bat` dans une **autre** fenêtre | `E2E OK` puis `models/ réel : INCHANGÉ` | les 15 dernières lignes |

Points de vigilance :
- Étape 2 : si « Auto-contrôle du modèle : ÉCHEC » apparaît, c'est le cas déjà vu (342 au lieu de 313).
  **Ne réentraîne pas** : colle la sortie de l'étape 4, on diagnostique ensemble.
- Étape 3 : `test_frozen_manifest` ou `test_dataset_contract` en échec = un fichier figé a changé
  (extraction incomplète, antivirus, fins de ligne). Colle le message exact.
- Opérations destructrices : `reset_demo.bat` et `demarrage_rapide.bat` **recréent la base** (les
  paiements et verdicts de démo sont perdus) ; `train_model.bat` et `regenerate_data.bat` **cassent le
  gel** : ne les lance pas sans décision.
