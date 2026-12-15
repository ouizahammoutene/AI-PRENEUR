# QR Sentinel — Contrat figé (Phase 0)

Statut : **validé le 14/12/2026** (corrections §7) ; mis à jour en Phase 2 (§8) et Phase 3 (§9) et Phase 4 (§10). Ce document complète
`docs/DATA_CONTRACT.md` (contrat moteur) ; il fixe l'argent, la base, les endpoints
et la correspondance avec les CSV. Toute donnée est **synthétique** (Algérie, DZD).

## 1. Argent : entiers uniquement

- Unité interne partout (base de données, ledger, API de paiement) : **centimes de DZD, `int`**.
  Nom de champ : `amount_centimes`. 1 DZD = 100 centimes.
- Aucun `float` pour un montant stocké, transféré ou comparé à un solde.
- Affichage : formatage côté frontend (`1 850,00 DZD`).
- Les CSV contiennent `amount_dzd` en **DZD entiers** (vérifié : int64, 0 valeur décimale,
  min 50, max 300 000). Conversion au chargement : `amount_centimes = amount_dzd * 100`.

**Changement de contrat moteur (annoncé, à faire en Phase 1)** :
`Transaction.amount_dzd: float` → `Transaction.amount_centimes: int (> 0)`.
Une propriété en lecture seule `amount_dzd` (float, = centimes / 100) reste disponible
pour le calcul des features uniquement (jamais pour l'argent).
`/score` acceptera `amount_centimes` ; `docs/DATA_CONTRACT.md` et `tests/test_api_smoke.py`
seront mis à jour dans le même commit.

## 2. Correspondance CSV → contrat moteur (`engine/contract.py`)

Les CSV **gardent leurs noms de colonnes** (pas de renommage) ; une seule fonction
`engine/io_mapping.py::row_to_transaction()` fait la traduction.

| CSV (`data/raw/`) | Champ `Transaction` | Traitement |
|---|---|---|
| transactions.tx_id | transaction_id | tel quel |
| transactions.timestamp | timestamp | ISO 8601, fuseau +01:00 |
| transactions.payer_id | payer_id | tel quel |
| transactions.merchant_id | merchant_id | tel quel |
| transactions.amount_dzd (int DZD) | amount_centimes | × 100 |
| transactions.qr_type | qr_type | `static` / `dynamic` |
| transactions.qr_age_seconds | qr_age_s | vide → None (QR statique) |
| transactions.beneficiary_account_id | qr_beneficiary_id | compte encodé dans le QR |
| transactions.payer_device_id | device_id | tel quel |
| transactions.device_os | device_os | tel quel |
| transactions.payer_lat / payer_lon | payer_lat / payer_lon | tel quel |
| merchants.lat / lon (jointure merchant_id) | merchant_lat / merchant_lon | jointure |
| merchants.category | merchant_category | jointure |
| merchants.registered_account_id | merchant_account_id (**nouveau, optionnel**) | jointure ; permet la règle « bénéficiaire ≠ compte du commerçant » |
| transactions.payer_wilaya, data_origin | — | métadonnées, non transmises au moteur |
| users.account_created_at | — | donnée de référence (âge du compte), lue par l'état des features, pas par `Transaction` |
| labels.* (is_fraud, fraud_family, attack_id, hard_legit_type, split, label_source) | — | **jamais** transmis au moteur ; joints uniquement pour l'entraînement et l'évaluation |

Dans l'application, la même `Transaction` est construite **côté serveur** à partir de la
demande de paiement en base (montant, commerçant, compte bénéficiaire) + signaux du client
(appareil, position). Le moteur voit donc le même format en ligne et hors ligne.

`qr_age_s` est **calculé côté serveur** : `now - payment_requests.created_at` au moment de la
confirmation (jamais envoyé par le client).

## 3. Schéma SQL (SQLite, module unique `backend/app/db.py`)

Fichier : `backend/qr_sentinel.db` (régénérable par `scripts/seed_demo.py`).

| Table | Colonnes principales | Contraintes |
|---|---|---|
| users | id, role (`payer`/`merchant`/`analyst`), display_name, home_wilaya, created_at | |
| merchants | id (M…), user_id, name, category, wilaya, lat, lon, account_id | account_id unique |
| wallets | id, owner_user_id, account_id, balance_centimes (int), updated_at | CHECK balance_centimes ≥ 0 ; account_id unique |
| devices | id, user_id, os, first_seen_at | |
| sessions | token, user_id, created_at, expires_at | connexion **démo** (choix d'un compte), pas une vraie authentification |
| payment_requests | id, token, merchant_id, amount_centimes, beneficiary_account_id, qr_type, status (`PENDING`/`USED`/`EXPIRED`/`CANCELLED`), created_at, expires_at, used_at | token unique ; CHECK amount_centimes > 0 |
| payments | id (= transaction_id), request_id (NULL pour l'historique importé), payer_user_id, merchant_id, amount_centimes, idempotency_key, device_id, device_os, payer_lat, payer_lon, created_at, score, decision, model_version, reasons_json, status (`SETTLED`/`HELD_REVIEW`/`BLOCKED`/`REJECTED_FUNDS`) | request_id unique (un paiement par demande) ; **UNIQUE (payer_user_id, idempotency_key)** ; colonne `source` (`seed_csv` / `live`) |
| ledger_entries | id, payment_id, wallet_id, delta_centimes, balance_after_centimes, created_at | deux lignes par transfert (débit + crédit, somme = 0) |
| alerts | id, payment_id, decision (`REVIEW`/`BLOCK`), status (`OPEN`/`CLOSED`), created_at | payment_id unique |
| analyst_verdicts | id, alert_id, verdict (`CONFIRMED_FRAUD`/`LEGITIMATE`/`TRANSFERRED`), analyst, comment, simulated (bool), created_at | |
| audit_log | id, ts, actor, action, entity_type, entity_id, details_json | ajout seulement |
| model_registry | version, path, metrics_json, status (`candidate`/`production`), approved_by, approved_at | une seule ligne `production` (Lab, Phase 4) |

**Ajouts de la Phase 1** (aucun renommage) :
- `payments` : colonnes `qr_type`, `qr_age_s`, `beneficiary_account_id` (nécessaires à l'état
  du moteur et identiques pour l'historique et le direct), `source` (`seed_csv`/`live`),
  `response_json` (réponse renvoyée telle quelle en cas de rejeu de la même clé d'idempotence).
  `decision`, `score` et `model_version` sont NULL pour l'historique importé (non scoré) ;
  son `status` vaut `SETTLED` (paiement passé, hors portefeuilles simulés, **sans ledger**).
- table `demo_accounts (user_id, label, description, sort_order)` : comptes proposés par
  `GET /api/demo/accounts`, choisis de façon déterministe par `seed_demo.py`.
- `devices` : clé primaire `(id, user_id)`.
- Contrôles d'intégrité SQL : `typeof(...) = 'integer'` sur tous les montants, solde ≥ 0.
- Horodatages stockés au format fixe `YYYY-MM-DDTHH:MM:SS.mmm+01:00` (comparables en texte).

Trois notions séparées, jamais confondues : **décision du moteur** (`payments.decision`),
**verdict humain** (`analyst_verdicts`, avec `simulated=true` si généré pour la démo),
**étiquette synthétique** (`labels.csv`, uniquement pour l'évaluation hors ligne).

## 4. Sécurité du paiement

1. Jeton : `secrets.token_urlsafe(24)` (192 bits), lien `/pay/<jeton>`. L'identifiant interne
   de la demande n'est jamais exposé au client.
2. Expiration : 5 minutes par défaut (`PAYMENT_REQUEST_TTL_S`, configurable).
3. Usage unique / anti-rejeu : dans la transaction de confirmation,
   `UPDATE payment_requests SET status='USED' WHERE token=:t AND status='PENDING' AND expires_at > now`
   — si 0 ligne modifiée → refus (409 déjà utilisé / 410 expiré).
4. Anti-doublon : le client envoie `idempotency_key` (UUID). Même clé rejouée → **même réponse**,
   aucune nouvelle écriture. Clé différente sur un jeton déjà utilisé → 409.
5. Montant, commerçant et compte bénéficiaire **relus en base** ; tout montant envoyé par
   le client est ignoré.
6. Payeur = utilisateur de la session (pas un champ du corps de requête).
7. Ordre dans **une seule transaction SQL** (`BEGIN IMMEDIATE` sous SQLite) :
   verrou jeton → construction `Transaction` → `score_transaction()` →
   si AUTHORIZE et solde suffisant : débit + crédit + 2 lignes de ledger → enregistrement
   du paiement → alerte si REVIEW/BLOCK → audit. Toute erreur → rollback complet.
8. **Stack de repli retenue en Phase 1** (SQLAlchemy non installable dans l'environnement de
   développement) : tout l'accès SQL passe par `sqlite3` (bibliothèque standard) dans
   **un seul module** `backend/app/db.py`. SQLAlchemy est retiré de `requirements.txt`.
   Connexion avec `isolation_level=None` (aucune transaction
   implicite du driver) ; chaque écriture métier passe par `db.immediate(conn)` :
   `BEGIN IMMEDIATE` … `COMMIT`, `ROLLBACK` sur toute exception. Une connexion par requête
   HTTP (et par thread), mode WAL, `busy_timeout` 15 s. L'état du moteur (historique payeur,
   appareils connus, commerçant) est **lu depuis la base dans cette même transaction**.
9. REVIEW et BLOCK : **aucun solde ne bouge**. Solde insuffisant → `REJECTED_FUNDS`, aucun mouvement.
10. Journal d'audit pour : création de demande, consultation du jeton, confirmation, décision,
   transfert, verdict analyste, changement de modèle.

## 5. Endpoints

Existants (inchangés sauf le montant, cf. §1) : `GET /health`, `POST /score`.

| Méthode | Chemin | Rôle | Effet |
|---|---|---|---|
| GET | /api/demo/accounts | public | liste des comptes démo |
| POST | /api/demo/login | public | `{user_id}` → jeton de session démo |
| GET | /api/me | tous | profil + solde |
| POST | /api/merchant/payment-requests | commerçant | `{amount_centimes}` → `{token, pay_url, expires_at}` |
| GET | /api/merchant/payment-requests/{token} | commerçant | statut (polling) + décision |
| GET | /api/merchant/payments | commerçant | historique |
| GET | /api/pay/{token} | payeur | commerçant, montant, expiration (lecture serveur) |
| POST | /api/pay/{token}/confirm | payeur | `{idempotency_key, device_id, device_os, lat?, lon?}` → décision, statut, solde |
| GET | /api/wallet/history | tous | lignes de ledger du portefeuille |
| POST | /api/demo/hard-case | payeur | rejoue la série officielle « petits paiements depuis un nouvel appareil » (vrais jetons, vrai flux) |
| GET | /api/analyst/transactions | analyste | filtres : décision, statut, dates, commerçant |
| GET | /api/analyst/queue | analyste | alertes OPEN (REVIEW d'abord par score) — **seule route analyste livrée en Phase 1** |
| GET | /api/analyst/payments/{id} | analyste | détail + raisons en clair |
| POST | /api/analyst/alerts/{id}/verdict | analyste | `{verdict, comment}` |
| GET | /api/analyst/reports | analyste | fraudes confirmées / fausses alertes / en attente (séparés) |
| GET | /api/analyst/audit | analyste | journal |
| GET | /api/metrics/model | analyste | métriques **test** figées à l'entraînement (P, R, F1, courbe PR, matrice de confusion, seuils) |
| GET/POST | /api/lab/scenarios, /api/lab/runs, /api/lab/runs/{id} | analyste | Phase 4 |

Session : en-tête `Authorization: Bearer <session_token>`. Erreurs : corps JSON
`{"code": ..., "message": ...}` ; 401 sans session, 403 mauvais rôle, 404 jeton inconnu,
409 `TOKEN_ALREADY_USED` / `IDEMPOTENCY_KEY_REUSED`, 410 `TOKEN_EXPIRED`, 422 entrée invalide
(montant non entier refusé). Le corps de `/confirm` n'accepte que `idempotency_key`,
`device_id`, `device_os`, `lat`, `lon` : tout autre champ est ignoré.

Toutes les routes `/api/analyst/*`, `/api/metrics/*` et `/api/lab/*` renvoient **403** pour
un rôle autre qu'analyste (401 sans session).

Le QR est dessiné **côté frontend** (paquet npm `qrcode`) à partir de `pay_url` :
pas de dépendance Python supplémentaire.

## 6. Décisions produit

- Un verdict `LEGITIMATE` sur un paiement REVIEW **ne déclenche pas** de transfert en V1
  (le brief réserve le transfert à AUTHORIZE) ; il est compté comme fausse alerte.
- `TRANSFERRED` = dossier transmis à une autre équipe ; reste « en attente » dans les rapports.

## 7. Corrections validées (14/12/2026)

1. **Comptes démo = payeurs du CSV.** `scripts/seed_demo.py` crée en base les utilisateurs,
   commerçants et portefeuilles à partir de `users.csv` / `merchants.csv`, et charge
   l'historique de `transactions.csv` dans `payments` (`source='seed_csv'`, sans ledger ni
   mouvement de solde). Le moteur lit son état depuis la base, dans la transaction de
   confirmation : un comportement « habituel » existe donc dès la démo.
2. **Simulateur de signaux côté client** (page `/pay/<jeton>`) : choix de l'appareil
   (habituel / nouveau), de l'OS et de la position (habituelle / autre wilaya), clairement
   libellé « simulation démo ». **Cas difficile officiel** : bouton + script
   `scripts/demo_hard_case.py` qui rejoue une série de petits paiements depuis un nouvel
   appareil en passant par le vrai flux (création de demande → jeton → confirmation).
   QR statique détourné et bénéficiaire différent : uniquement hors ligne (dataset) et Lab.
3. **SQLite** : `isolation_level=None` + `BEGIN IMMEDIATE` manuel (§4.8). Test de concurrence :
   N confirmations simultanées (threads) du même jeton → exactement 1 paiement, 1 débit,
   les autres reçoivent 409 ou la réponse idempotente.
4. **UNIQUE (payer_user_id, idempotency_key)** sur `payments`.
5. **`qr_age_s` calculé côté serveur** (§2).
6. **Routes analyste : 403** pour les autres rôles, couvert par un test.

## 8. Phase 2 — moteur réel (14/12/2026)

- `score_transaction(tx, state)` : **signature inchangée**. Le vrai moteur (features sur le passé +
  XGBoost + règles garde-fous + deux seuils) remplace le stub. `state` suit le format de
  `engine/feature_state.py` (voir `docs/FEATURES.md`) ; `state=None` = aucun historique (`POST /score`).
- Modèle de production désigné par `models/production.json` ; promotion uniquement avec
  `--promote-by "<nom>"` (décision humaine), tracée dans `models/registry.json` et copiée par
  `seed_demo.py` dans la table `model_registry`. Sans modèle : règles seules, `model_version='rules-only'`.
- `Reason.code` est préfixé : `RULE_…` (garde-fou appliqué), `SIGNAL_…` (règle non bloquante,
  affichée seulement), `MODEL_…` (contribution du modèle). `weight` : 1.0 BLOCK, 0.5 REVIEW,
  0.1 signal, contribution log-odds pour le modèle.
- **Changement de signature (fonction interne, pas d'API HTTP)** :
  `engine.api.decision_from_score(score, review_threshold, block_threshold)` n'a plus de seuils
  par défaut (les seuils viennent du modèle). Les constantes `MODEL_VERSION`, `REVIEW_THRESHOLD`,
  `BLOCK_THRESHOLD` et `STUB_*` de `engine/api.py` ont été déplacées dans `engine/stub.py`.
- Le moteur factice de la Phase 1 est conservé dans `engine/stub.py` **uniquement pour les tests de
  mécanique de paiement** (fixture `stub_engine`) : il n'est plus branché en production.
- `build_state(conn, payer_id, merchant_id, now_s, device_id)` : nouveau paramètre `device_id`
  (service interne).
- `seed_demo.py` : décalage de l'historique pour finir la veille de la démo (`--demo-date`,
  `--no-shift`) ; le décalage est écrit dans `audit_log` (`DATABASE_SEEDED`).
- Dataset v2 : `merchants.csv` contient 20 commerçants créés par l'injection (M00301–M00320).
- Aucun nom de champ ni de route HTTP n'a changé.

## 9. Phase 3 — parcours analyste et interface (14/12/2026)

Routes du §5 désormais implémentées (noms inchangés), toutes **403** hors rôle analyste :
`GET /api/analyst/transactions` (paramètres `decision`, `status`, `source` = `live` | `seed_csv` | `all`
— défaut `live` —, `payer_id`, `merchant_id`, `date_from`, `date_to`, `limit` ≤ 500, `offset`),
`GET /api/analyst/payments/{id}`, `POST /api/analyst/alerts/{id}/verdict` `{verdict, comment}`,
`GET /api/analyst/reports`, `GET /api/analyst/audit` (`action`, `limit`), `GET /api/metrics/model`.

Règles des verdicts : un verdict **ne déplace aucun argent** ; il ferme l'alerte (`CLOSED`) ;
`TRANSFERRED` reste compté « en attente » et peut encore être qualifié ; une alerte déjà qualifiée
`CONFIRMED_FRAUD` ou `LEGITIMATE` renvoie 409. Rapports : `humain` (fraudes confirmées / fausses
alertes / en attente) et `simule` (verdicts `simulated=1` du script de démo) **séparés** ;
`evaluation_hors_ligne` = chiffres du jeu de test synthétique, présentés comme tels.

**Ajouts de champs (aucun renommage)** :
- `GET /api/me` (payeur) : `usual_device {device_id, device_os}` et `last_location {lat, lon}`,
  utilisés par le simulateur de signaux.
- `GET /api/pay/{token}` : `merchant_lat`, `merchant_lon` (option « chez le commerçant »).

Interface : React + Vite + TypeScript + Tailwind + Recharts dans `frontend/`. Compilée dans
`frontend/dist`, elle est servie par FastAPI sur le même port (toute URL hors `/api`, `/score`,
`/health`, `/docs` renvoie `index.html`). Le QR encode `<origine de la page>/pay/<jeton>` : ouvrir
la page commerçant via l'IP du PC pour qu'un téléphone du même réseau puisse le scanner.
Session de démo par onglet (`sessionStorage`) ; clé d'idempotence générée une fois par page de
paiement (double clic = même réponse).

## 10. Phase 4 — Lab (14/12/2026)

Routes (analyste uniquement, 403 sinon) : `GET /api/lab/scenarios` (scénarios, règles, configuration
de production), `GET /api/lab/runs` (historique + matrice de robustesse), `POST /api/lab/runs`
`{scenario, candidate?: {review_threshold, block_threshold, floor_rules}}`, `GET /api/lab/runs/{id}`,
`POST /api/lab/runs/{id}/promote` `{approved_by, confirm: true}`, `POST /api/lab/restore`
`{version, approved_by, confirm: true}`.

Nouvelle table `lab_runs (id, created_at, created_by, scenario, candidate_json, report_json,
gate_json, promoted_version)`. Variable d'environnement `QRS_MODELS_DIR` (dossier de modèles
alternatif, utilisée par les tests de bout en bout). Le générateur accepte des paramètres de
fraude ; avec les valeurs par défaut, le dataset principal est **identique octet par octet**.
Protocole et résultats : `docs/LAB_PROTOCOL.md`.

## Extension v1.1 de ScoreResult (accord de l'équipe, 15/12/2026)

Champs **optionnels** ajoutés à `engine.contract.ScoreResult`, `None` par défaut, rétro-compatibles :
`model_proba` (probabilité brute du modèle), `rule_floor` (garde-fous à l'origine du plancher),
`features` (valeurs des features au scoring). `POST /score` les renvoie en plus. Décision, score,
seuils et règles inchangés. Détail : `docs/DATA_CONTRACT.md`, section ScoreResult.
