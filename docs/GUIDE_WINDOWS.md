# Guide pas à pas — installer, démarrer et tester QR Sentinel seul (Windows)

Ce guide suppose que vous partez de zéro avec le ZIP du projet. Toutes les commandes se tapent
dans l'**Invite de commandes** (`cmd`) ou en double-cliquant sur les fichiers `.bat` du dossier
`scripts\`. Données **entièrement synthétiques** : aucun vrai compte, aucun vrai virement.

---

## 1. Prérequis (une seule fois)

| Logiciel | Obligatoire ? | Où le trouver | Point d'attention |
|---|---|---|---|
| **Python 3.12** (3.10 à 3.13 acceptés), 64 bits | oui | python.org → Downloads → Windows | Cocher **« Add python.exe to PATH »** à l'installation |
| Navigateur (Chrome, Edge, Firefox) | oui | — | — |
| Node.js 20 LTS | **non** (seulement pour modifier l'interface) | nodejs.org | L'interface compilée (`frontend\dist`) est déjà dans le ZIP |
| Connexion Internet | à l'installation | — | pour télécharger les paquets Python (environ 200 Mo) |

Vérifier Python : ouvrir `cmd` et taper `python --version` (ou `py --version`). Il doit afficher
`Python 3.10.x` à `3.13.x`. S'il ouvre le Microsoft Store, Python n'est pas installé correctement :
réinstaller depuis python.org en cochant « Add python.exe to PATH ».

---

## 2. Installer (≈ 2 à 5 minutes)

1. Décompresser le ZIP dans un dossier **sans accents ni espaces de préférence**, par exemple
   `C:\hackathon\fraude`. (Ne pas travailler directement dans le ZIP.)
2. Double-cliquer sur `scripts\install_backend.bat`, ou dans `cmd` :
   ```bat
   cd C:\hackathon\fraude
   scripts\install_backend.bat
   ```
   Ce script : vérifie la version de Python, crée l'environnement `.venv`, installe les paquets
   (`requirements.txt`), **contrôle le modèle sur votre machine**, puis crée la base de démo
   `backend\qr_sentinel.db` à partir des CSV.

   **Auto-contrôle du modèle** : le script recalcule 2 000 transactions de référence et vérifie que
   le modèle fourni redonne exactement les scores de l'entraînement. Si vos versions de bibliothèques
   (ou Windows) donnent d'autres scores, il affiche « Auto-contrôle du modèle : ÉCHEC » et propose de
   **réentraîner localement** (même recette, ≈ 15 s) : tapez votre nom et Entrée. C'est normal et
   sans risque ; les chiffres de `docs\METRICS.md` et de la page Modèle sont alors recalculés sur
   votre machine et peuvent différer légèrement de ceux du ZIP (ex. 304 au lieu de 313 fraudes
   signalées). **Pour la présentation, utilisez les chiffres de la page Modèle.**
3. Fin attendue :
   ```
   Base créée : ...\backend\qr_sentinel.db
     payments        113217
   Historique décalé de NN jours : il se termine la veille du AAAA-MM-JJ.
   [QR Sentinel] Installation terminée.
   ```

**Raccourci tout-en-un** : `scripts\demarrage_rapide.bat` installe si besoin, recrée la base,
prépare le Lab (≈ 1 min) et lance la démo dans le navigateur.

---

## 3. Vérifier que tout marche (tests automatiques)

```bat
scripts\run_tests.bat
```
Résultat attendu (≈ 30 à 90 s) : **`94 passed`**. Quelques avertissements (`InconsistentVersionWarning`,
`StarletteDeprecationWarning`, message XGBoost sur un « serialized model ») peuvent apparaître : ils
sont sans effet tant que les 94 tests passent.

Si `test_lab_replay_reproduces_published_production_metrics` ou `test_run_and_promotion_flow`
échouent, le modèle ne donne pas les mêmes scores sur votre machine :
```bat
scripts\diagnostic.bat      :: affiche vos versions et le résultat de l'auto-contrôle
scripts\train_model.bat     :: réentraîne localement (tapez votre nom), ≈ 15 s
scripts\reset_demo.bat      :: recharge le registre des modèles dans la base
scripts\run_tests.bat       :: doit maintenant afficher 94 passed
```

Ce que couvrent les tests (fichiers dans `backend\tests\`) :

| Fichier | Vérifie |
|---|---|
| test_payment_security.py | paiement autorisé (soldes, grand livre nul), REVIEW/BLOCK sans mouvement, rejeu, expiration, montant forgé ignoré, idempotence, 10 confirmations simultanées = 1 débit, solde insuffisant, rôles, rollback |
| test_api_*.py | les mêmes parcours via l'API HTTP |
| test_engine_real.py | vrai moteur : décisions, raisons en clair, **cas difficile** |
| test_no_label_leak.py, test_future_invariance.py | aucune étiquette en entrée, features calculées sur le passé uniquement |
| test_lab_same_pipeline.py | mêmes features en base (production) et hors ligne (entraînement) |
| test_rules.py, test_thresholds.py | règles, raisons vraies, deux seuils |
| test_split_by_campaign.py | dataset valide, split temporel, campagnes non coupées |
| test_analyst.py | file de revue, verdicts, rapports séparés, 403 |
| test_lab.py | Lab : même pipeline, production intacte, contrôle + validation humaine, 403 |
| test_registry_gate.py | registre des modèles cohérent |

---

## 4. Démarrer la démo

1. **Avant chaque présentation**, repartir d'une base propre :
   ```bat
   scripts\reset_demo.bat
   scripts\run_lab.bat          (optionnel, ≈ 1 min : remplit la matrice de robustesse du Lab)
   scripts\demo_traffic.bat     (optionnel : ≈ 80 paiements « en direct » par le vrai flux, pour remplir le tableau de bord)
   ```
2. Lancer :
   ```bat
   scripts\start_demo.bat
   ```
   Le navigateur s'ouvre sur **http://localhost:8000**. La fenêtre noire doit rester ouverte
   (c'est le serveur). Pour arrêter : `Ctrl + C` dans cette fenêtre.
3. Ouvrir **un onglet par rôle** (la connexion de démo est propre à chaque onglet) :
   commerçant **M00248**, client **P00404**, analyste **A0001**.

Le déroulé minute par minute est dans `docs/DEMO_SCRIPT.md`.

### Scanner le QR avec un vrai téléphone (optionnel)

1. PC et téléphone sur le **même Wi-Fi**.
2. Lancer `scripts\start_demo_reseau.bat` au lieu de `start_demo.bat` ; il affiche l'adresse IPv4
   du PC (ex. `192.168.1.20`). Autoriser Python si le pare-feu Windows le demande (réseau privé).
3. Sur le PC, ouvrir la page commerçant via **http://192.168.1.20:8000** (pas `localhost`) :
   le QR contiendra cette adresse, et le téléphone pourra l'ouvrir avec l'appareil photo.
4. Si le réseau bloque (Wi-Fi d'hôtel, d'université) : ouvrir le lien sous le QR dans un autre
   onglet, c'est le même parcours.

---

## 5. Essayer chaque fonctionnalité à la main

| Je veux voir… | Où / comment | Résultat attendu |
|---|---|---|
| Un paiement autorisé | Commerçant : 1850 → QR ; client : ouvrir le lien → Confirmer | AUTHORIZE, solde client −1 850 DZD, commerçant +1 850 |
| Le QR à usage unique | Rouvrir le même lien après paiement | « Ce QR n'est plus utilisable : Utilisé » |
| L'expiration | Attendre 5 min avant de confirmer | Refus « Ce QR a expiré » |
| Un REVIEW | Commerçant : 60000 → client P00404 confirme | REVIEW « Montant extrême », aucun débit |
| Le cas difficile officiel | Client → Mon portefeuille → **Rejouer le cas difficile** | Rafale bloquée, raisons « N paiements en moins d'une heure depuis un appareil… » |
| Le simulateur de signaux | Page de paiement, panneau jaune à droite | Choisir « Nouvel appareil » ou « Une autre wilaya », comparer les décisions |
| Le solde insuffisant | Se connecter P00983 (500 DZD), payer 1 000 DZD chez M00248 | AUTHORIZE par le moteur mais « Solde insuffisant », aucun mouvement |
| La file de revue + verdict | Analyste → File de revue → alerte → bouton de verdict | L'alerte sort de la file, le tableau de bord se met à jour |
| Les rapports séparés | Analyste → Tableau de bord | Fraudes confirmées / fausses alertes / en attente, séparées |
| Les métriques | Analyste → Modèle | Précision, rappel, F1, courbe PR, matrice, familles, limites |
| Le Lab | Analyste → Lab → scénario → Lancer le rejeu | Comparaison des systèmes, analyse d'erreurs, matrice de robustesse |
| Une promotion de seuils | Lab → Référence + « Tester un candidat » (0,10 / 0,50, garde-fous bénéficiaire + rafale) | Contrôle réussi → nom + case → Promouvoir ; « Restaurer qrs-xgboost-v1 » pour revenir |
| Le journal d'audit | Analyste → Journal | Chaque création, décision, transfert, verdict, promotion |
| L'API brute | http://localhost:8000/docs | Documentation interactive FastAPI |
| Le cas difficile en console | `scripts\demo_hard_case.bat` | Liste des 8 paiements, décisions et raisons |

---

## 6. Test de bout en bout dans un navigateur (optionnel)

1. Lancer `scripts\run_e2e.bat` (inutile de démarrer la démo avant ; la première fois, il
   télécharge Playwright + Chromium, ≈ 150 Mo). Arrêter `start_demo.bat` n'est pas nécessaire :
   le test utilise son propre serveur sur le port **8765**.
2. Le test est **isolé** : il crée une base neuve et une copie de `models\` dans un dossier
   temporaire, y fait une promotion de démonstration dans le Lab (validateur fictif
   « Test E2E (automatique) ») puis la restaure. **Votre base et votre dossier `models\` ne sont
   jamais modifiés** : l'empreinte de `models\` est vérifiée avant et après.
3. Attendu : une série de `✓`, `E2E OK — aucune erreur JavaScript`, puis
   `[E2E isolé] models/ réel : INCHANGÉ`. Les captures d'écran sont écrites dans `e2e\captures\`.

---

## 7. Où sont les choses

| Dossier / fichier | Contenu |
|---|---|
| `backend\app\` | API FastAPI : routes (`routers\`), logique (`services\`), base `db.py` |
| `backend\engine\` | moteur de fraude : features, règles, modèle, seuils, explications |
| `backend\sim\` | générateur de données synthétiques et familles de fraude |
| `backend\lab\` | Lab : scénarios, rejeu, contrôle, promotion |
| `backend\scripts\` | seed, entraînement, Lab, trafic de démo, cas difficile |
| `backend\tests\` | 94 tests automatiques |
| `frontend\src\` | interface React ; `frontend\dist\` = version compilée servie par le backend |
| `data\raw\` | dataset synthétique (CSV) ; `labels.csv` n'est jamais lu par le moteur |
| `models\` | modèle de production, baseline, métriques, registre |
| `docs\` | contrat, métriques, data card, features, Lab, script de démo, conformité C1, captures |
| `e2e\e2e_demo.py` | test de bout en bout dans le navigateur |

---

## 8. Commandes avancées

```bat
scripts\diagnostic.bat         :: versions installées + auto-contrôle du modèle (à m'envoyer en cas de souci)
scripts\train_model.bat        :: ré-entraîne (≈ 15 s) ; demande le nom du validateur pour promouvoir
scripts\reset_demo.bat         :: indispensable ensuite pour recharger le registre dans la base
scripts\regenerate_data.bat    :: régénère les CSV (identiques : graine 42) + 33 contrôles
scripts\start_backend.bat      :: API seule avec rechargement automatique (développement)
scripts\start_dev_frontend.bat :: interface en mode développement sur http://localhost:5173 (Node.js)
scripts\install_frontend.bat   :: recompile frontend\dist après modification de l'interface
```

Après un ré-entraînement avec d'autres versions de bibliothèques, les chiffres peuvent bouger
légèrement : `docs\METRICS.md` est régénéré automatiquement par le script.

---

## 9. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| Tests du Lab en échec, chiffres différents (ex. 342 au lieu de 313) | Le modèle fourni ne redonne pas les mêmes scores avec vos versions | `scripts\diagnostic.bat` puis `scripts\train_model.bat`, `reset_demo.bat`, `run_tests.bat` |
| `Python introuvable` | Python absent ou pas dans le PATH | Réinstaller Python 3.12 en cochant « Add python.exe to PATH », rouvrir `cmd` |
| `Version de Python non supportee` | Python 3.9 ou 3.14 | Installer Python 3.12 |
| Échec de `pip install` (proxy, réseau) | Pas d'accès à pypi.org | Changer de réseau (partage de connexion du téléphone) et relancer `install_backend.bat` |
| `Environnement absent` | Installation non faite | `scripts\install_backend.bat` |
| `[Errno 10048]` / port 8000 occupé | Un serveur tourne déjà | Fermer l'autre fenêtre, ou `netstat -ano | findstr :8000` puis `taskkill /PID <n> /F` |
| `PermissionError` / « fichier utilisé par un autre processus » pendant `reset_demo` | Le serveur utilise la base | Arrêter le serveur (`Ctrl+C`) puis relancer `reset_demo.bat` |
| Page blanche / 404 sur http://localhost:8000 | `frontend\dist` absent | Vérifier le dossier, sinon `install_frontend.bat` (Node.js) |
| « Session absente ou expirée » | Session de démo expirée (12 h) ou base recréée | Bouton « Changer de compte » puis reconnexion |
| Les dates de l'historique semblent anciennes | Base créée un autre jour | `reset_demo.bat` le jour de la démo |
| Le téléphone n'ouvre pas le QR | `localhost` dans le QR, ou pare-feu | Ouvrir la page commerçant via l'IP du PC, autoriser Python (réseau privé) |
| Windows SmartScreen bloque un `.bat` | Fichier téléchargé | Clic droit → Propriétés → « Débloquer », ou lancer depuis `cmd` |
| Le Lab est lent la première fois | Génération du scénario (≈ 10 s chacun) | Normal ; `run_lab.bat` les prépare tous à l'avance |
| Caractères bizarres dans la console | Encodage de la console | Sans effet ; les scripts forcent l'UTF-8 (`PYTHONUTF8=1`) |

Limites connues du prototype : `docs\METRICS.md` (section Limites) et `docs\LAB_PROTOCOL.md`.
