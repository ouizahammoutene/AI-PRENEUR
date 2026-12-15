# Architecture (monolithe modulaire)

```
Navigateur (React + Vite + Tailwind + Recharts, frontend/dist)
        │  HTTP JSON, même origine (http://localhost:8000)
FastAPI  backend/app ── routers/ (demo, merchant, pay, wallet, analyst, lab)
        │               services/ (auth, payment, analyst, demo, engine_runtime, audit)
        │               db.py : sqlite3, BEGIN IMMEDIATE, une connexion par requête
        ├── engine/  : contract (Pydantic), features (passé uniquement), rules, scoring
        │              (XGBoost + garde-fous + 2 seuils), explain_templates, model_io
        ├── lab/     : scenarios, runner (rejeu, même pipeline), gate, registry (promotion humaine)
        └── sim/     : générateur synthétique + familles de fraude + légitimes difficiles
SQLite  backend/qr_sentinel.db : users, merchants, wallets, devices, sessions, payment_requests,
        payments, ledger_entries, alerts, analyst_verdicts, audit_log, model_registry, lab_runs
Fichiers models/ (joblib, metrics, registry, production.json), data/raw/ (CSV synthétiques)
```

Flux d'un paiement : demande (commerçant) → jeton `token_urlsafe` → page client → confirmation →
`BEGIN IMMEDIATE` → verrou du jeton → état passé lu en base → `score_transaction(tx, state)` →
si AUTHORIZE et solde suffisant : débit + crédit + 2 lignes de grand livre → paiement, alerte,
audit → `COMMIT` (ou `ROLLBACK` complet). Détails : `docs/CONTRAT.md`.
