# Déploiement sur Render (SQLite)

Fichier lu par Render : `render.yaml` (racine). Service web Python 3.12.13, région Frankfurt, branche
`qr-sentinel-v1`, plan `free`. Base SQLite recréée à chaque démarrage dans `/tmp/qrs/` (le disque du plan
gratuit est éphémère : paiements et verdicts de démo disparaissent à chaque redémarrage ou mise en veille).

| Étape Render | Commande | Ce qu'elle fait |
|---|---|---|
| Build | `pip install -r backend/requirements-render.txt && cd backend && python -m scripts.precompute_lab --check` | Installe les versions testées (épinglées), vérifie que les données précalculées des 7 scénarios du Lab se relisent (aucun calcul). |
| Start | `mkdir -p … && cd backend && python -m scripts.seed_demo --db "$QRS_DB_PATH" && … uvicorn app.main:app --host 0.0.0.0 --port "$PORT"` | Recrée la base de démo (113 217 transactions synthétiques, mêmes comptes), précharge le modèle, sert l'API et l'interface. |
| Health check | `/health` | Render attend une réponse 200. |

Mesures locales avec la commande de démarrage exacte (copie propre, Linux, Python 3.12.13) :
`/health` prêt en 3,8 s ; mémoire 148 Mo après démarrage, 158 Mo après paiements, SOC et graphe, **238 Mo au
maximum après les 7 scénarios du Lab** (sans les données précalculées : ≈ 780 Mo, au-delà de 512 Mo).
Données du Lab versionnées : `data/processed/lab/`, 7 fichiers, 11,1 Mo (hors `MANIFEST_SHA256.json`).

`QRS_PUBLIC_BASE_URL` vide = adresse Render automatique (`RENDER_EXTERNAL_URL`). Le QR affiché utilise de
toute façon l'adresse ouverte dans le navigateur du commerçant.

Secours local : `scripts\start_demo.bat` (un PC) ou `scripts\start_demo_reseau.bat` (Wi-Fi), voir
`docs/DEPLOIEMENT_DEMO.md`.
