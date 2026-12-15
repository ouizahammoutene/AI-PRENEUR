# QR Sentinel

> **Démarrer seul sous Windows : lire `docs/GUIDE_WINDOWS.md`.** Démo : `docs/DEMO_SCRIPT.md`. Plan B : `docs/DEMO_PLAN_B.md`.
> Questions du jury : `presentation/jury_15_questions.md`. Checklist Windows : `docs/CHECKLIST_WINDOWS.md`.
> Raccourci : `scripts\demarrage_rapide.bat` (installe, prépare, lance http://localhost:8000).

Prototype de paiement QR instantané avec détection de fraude intégrée — hackathon
AI-PRENEUR (Algérie), challenge C1. **Toutes les données sont synthétiques** : aucun vrai
compte, aucun vrai virement, aucune banque réelle. Elles ne sont ni réelles ni représentatives.

**QR Sentinel, premier module de Bank Sentinel.** Paiement QR sécurisé + vrai moteur de fraude + centre
opérationnel antifraude en trois espaces (thème sombre, interface en français) :

- **01 Security Operations Center** — « que se passe-t-il ? » : indicateurs (live, historique synthétique et
  simulations toujours séparés), flux actualisé toutes les 3 s (pas du streaming), alertes prioritaires,
  Risk Analytics, Model Performance (limites en tête), Decision Policies (lecture seule).
- **02 Investigation Center** — « que doit faire l'analyste ? » : file d'alertes, reçu de décision (probabilité
  brute, seuils, garde-fou, décision), traçabilité en 4 étapes depuis la base, graphe de relations (SVG, ≤ 25
  voisins, un lien n'est pas une preuve de fraude), verdicts, journal d'audit.
- **03 Fraud Intelligence Lab** — « notre moteur est-il fiable ? » : scénarios rejoués, verdict en tête,
  comparaison règles / HGB / XGBoost, analyse d'erreurs, promotion avec validation humaine.
- Parcours démo **2 téléphones + PC** (commerçant, client, analyste) ; simulation étiquetée « QR dynamique
  altéré » (même moteur, aucun paiement enregistré). Mise en ligne : `docs/DEPLOIEMENT_DEMO.md`.

Documents : `docs/CONTRAT.md`, `docs/METRICS.md` (métriques **synthétiques**), `docs/DATA_CARD.md`,
`docs/FEATURES.md`, `docs/LAB_PROTOCOL.md`, `docs/ANALYSE_GARDE_FOUS.md`, `docs/DEPLOIEMENT_RENDER.md` (Render, SQLite). Captures : `docs/captures/`
(parcours), `docs/captures/ecrans/` (graphe, analyses, politiques), `docs/captures/mobile/` (390 px).

## Windows — installation et lancement

Prérequis : Python 3.10+ (Node.js 20+ seulement pour modifier le frontend : `frontend\dist` est fourni).
Depuis la racine du projet :

```bat
scripts\install_backend.bat     :: crée .venv, installe, crée la base de démo (historique décalé à hier)
scripts\run_tests.bat           :: tests backend (pytest) : 136 passed attendus
scripts\diagnostic.bat          :: versions + auto-contrôle du modèle sur cette machine
scripts\start_demo.bat          :: API + interface sur http://localhost:8000 (ouvre le navigateur)
```

Autres scripts :

```bat
scripts\reset_demo.bat          :: base de démo neuve (à faire avant chaque présentation)
scripts\run_lab.bat             :: Lab : rejoue les 7 scénarios (≈ 1 min) -> matrice de robustesse
scripts\demo_traffic.bat        :: remplit le tableau de bord par le vrai flux de paiement
scripts\start_demo_reseau.bat   :: démo accessible au téléphone sur le même Wi-Fi (scan du QR)
scripts\install_frontend.bat    :: recompile frontend\dist (Node.js requis)
scripts\start_backend.bat + scripts\start_dev_frontend.bat   :: mode développement (Vite, port 5173)
scripts\train_model.bat         :: ré-entraîne — uniquement sur décision : dataset et modèle sont figés
scripts\regenerate_data.bat     :: régénère le dataset synthétique (graine 42)
scripts\run_e2e.bat             :: test de bout en bout ISOLÉ (copies de la base et de models\)
python e2e\rehearsal_demo.py    :: répétition chronométrée de docs\DEMO_SCRIPT.md (copies)
python e2e\captures_ecrans.py --out docs\captures\ecrans --pages graphe_paiement,politiques   :: captures sur copies (bureau ; pages m_* = 390 px)
```

## Scénario de démonstration (≈ 5 min)

Ouvrir **trois onglets** sur http://localhost:8000 (une session par onglet).
1. Onglet 1 — *Commerçant habituel* (M00248) : saisir 1 850 → **Générer le QR**.
2. Onglet 2 — ouvrir le lien sous le QR (ou scanner) → *Client habituel* (P00404) → commerçant et
   montant affichés, simulateur de signaux à droite → **Confirmer** → **AUTHORIZE**, solde débité ;
   l'onglet 1 passe à « Utilisé · Payé ». Rouvrir le même lien : refusé (usage unique).
3. Commerçant : 60 000 → client : confirmer → **REVIEW** « Montant extrême » ; aucun débit.
4. Client → *Mon portefeuille* → **Rejouer le cas difficile** (rafale depuis un nouvel appareil) →
   **BLOCK** avec raisons (« N tentatives de paiement en moins d'une heure depuis un appareil vu… »).
5. Onglet 3 — *Analyste* (A0001) : file de revue → détail → **Légitime** puis **Fraude confirmée**
   sur une autre alerte → tableau de bord : fraudes confirmées, fausses alertes et en attente séparées.
6. **Lab** (analyste) : scénario « Rafale lente » → la production tient grâce à la règle, XGBoost seul
   non ; puis « Référence » + candidat (REVIEW 0,10 / BLOCK 0,50, garde-fous bénéficiaire et rafale) →
   contrôle réussi → nom + confirmation → **Promouvoir** ; « Restaurer qrs-xgboost-v1 » pour revenir.
7. **Modèle** : comparaison règles / HistGradientBoosting / XGBoost, courbe précision-rappel,
   matrice de confusion, familles (dont deux jamais vues), limites. Rappeler : données synthétiques.

Solde insuffisant : client P00983 (solde 500 DZD) chez M00248 → un paiement de 1 000 DZD est jugé
AUTHORIZE par le moteur mais refusé pour **solde insuffisant**, sans mouvement d'argent (vérifié).
Bénéficiaire détourné (BLOCK) : non jouable dans l'interface (le serveur fixe le bénéficiaire) ;
il est démontré hors ligne (familles « QR statique détourné » et « bénéficiaire différent ») et par les tests.

## Parcours API (Phase 1)

1. `GET /api/demo/accounts` puis `POST /api/demo/login {"user_id": "M00248"}` → `session_token`
   (connexion de démo, pas une vraie authentification). En-tête : `Authorization: Bearer <token>`.
2. Commerçant : `POST /api/merchant/payment-requests {"amount_centimes": 185000}` → `token`, `pay_url`.
3. Client (`P00404`) : `GET /api/pay/<token>` puis
   `POST /api/pay/<token>/confirm {"idempotency_key": "<uuid>", "device_id": "...", "device_os": "Android"}`.
4. AUTHORIZE → transfert entre portefeuilles simulés ; REVIEW / BLOCK → aucun solde ne bouge,
   alerte créée (`GET /api/analyst/queue` avec le compte `A0001`).

Scénarios de démo vérifiés (client P00404, commerçant M00248) :
- montant courant, appareil habituel → AUTHORIZE ;
- 60 000 DZD (≈ 190 × son montant habituel) → REVIEW (règle de politique « montant extrême ») ;
- QR dont le bénéficiaire n'est pas le compte du commerçant → BLOCK. En démo, c'est une **simulation**
  étiquetée (`POST /api/demo/simulations/qr-altere`) : même moteur, aucun paiement enregistré, aucune
  statistique live ; désactivable avec `QRS_DEMO_SIMULATIONS=0` ;
- cas difficile `POST /api/demo/hard-case` : rafale de 8 petits paiements depuis un nouvel appareil →
  sur une base neuve, le 1er passe et les 7 suivants sont bloqués, avec raisons en clair (vérifié). Le
  nombre exact dépend des paiements faits juste avant par le même client.

Une alerte (REVIEW/BLOCK) n'est **jamais** une fraude confirmée : seule une décision d'analyste
(ou l'étiquette synthétique du jeu de test, hors ligne) l'établit.
