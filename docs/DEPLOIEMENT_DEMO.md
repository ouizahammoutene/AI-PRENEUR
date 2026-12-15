# Mise en ligne de la démo (2 téléphones + PC)

Tout est servi par **un seul serveur** (FastAPI sert l'API et l'interface compilée `frontend/dist`) : même
origine, aucun réglage CORS, aucun CDN à l'exécution (graphiques et graphe inclus dans `dist`, la démo marche
hors ligne une fois installée). Le lien encodé dans le QR est construit avec **l'adresse ouverte dans le
navigateur du commerçant** (`window.location.origin`).

> ⚠️ **Sécurité.** La connexion de démo se fait **sans mot de passe** (choix d'un compte). Exposer le serveur
> sur Internet = **espace analyste ouvert à toute personne qui a l'adresse**. Tunnel temporaire uniquement,
> pendant la démo, puis on le coupe. Données 100 % synthétiques. **Aucun hébergeur public n'est recommandé** :
> la persistance du fichier SQLite n'y a pas été vérifiée.

## Voie principale : tunnel temporaire (téléphones sur n'importe quel réseau)

1. PC : `scripts\start_demo.bat` (serveur sur http://localhost:8000).
2. Dans une autre fenêtre, ouvrir un tunnel HTTPS vers le port 8000 avec l'outil de tunnel installé par l'équipe
   (par exemple `cloudflared tunnel --url http://localhost:8000` ou `ngrok http 8000`). Noter l'adresse
   `https://…` affichée. **[NON VÉRIFIÉ ICI]** : aucun outil de tunnel n'a été exécuté dans cet environnement.
3. **Ouvrir la page commerçant par l'adresse du tunnel** (téléphone 1 : `https://…/commercant`). Si elle est
   ouverte par `localhost`, le QR pointe vers `localhost` et le téléphone client ne pourra pas l'ouvrir — la page
   l'affiche alors en avertissement.
4. Téléphone 2 : appareil photo natif → scanner le QR → la page « Résumé du paiement » s'ouvre.

## Secours : Wi-Fi local (sans Internet)

1. PC et téléphones sur le **même Wi-Fi** (un partage de connexion du téléphone convient).
2. PC : `scripts\start_demo_reseau.bat` (écoute sur toutes les interfaces, affiche les adresses IPv4).
3. Windows peut demander d'autoriser Python dans le **pare-feu** : accepter pour les réseaux **privés** seulement.
4. Ouvrir la page commerçant par `http://<IPv4 du PC>:8000/commercant` (pas `localhost`).
5. Sans HTTPS, certains téléphones affichent « non sécurisé » : c'est attendu en démo locale.

## Variables d'environnement

| Variable | Défaut | Rôle |
|---|---|---|
| `QRS_DB_PATH` | `backend/qr_sentinel.db` | Base SQLite de démo (une copie pour les tests et répétitions). |
| `QRS_PUBLIC_BASE_URL` | `http://localhost:5173` | Champ `pay_url` renvoyé par l'API à la création d'un QR. **L'interface ne l'utilise pas** : le QR affiché utilise l'adresse ouverte dans le navigateur. |
| `QRS_DEMO_SIMULATIONS` | `1` (activé) | `0` désactive les simulations de démo (QR dynamique altéré) : l'endpoint répond 403. |
| `QRS_MODELS_DIR` | `models/` | Dossier de modèles alternatif (tests isolés, répétition). |
| `QRS_PAYMENT_REQUEST_TTL_S` | `300` | Durée de validité d'un QR (secondes). |

## Checklist de précharge (15 minutes avant)

1. `scripts\reset_demo.bat` (base neuve ; efface les paiements et verdicts de démo précédents).
2. `scripts\run_lab.bat` (stocke les rejeux du Lab : la page Lab les affiche sans relancer un calcul d'une minute).
3. Optionnel : `scripts\demo_traffic.bat` pour peupler le flux et la file (avec `--simulate-verdicts`, les verdicts ajoutés sont marqués **simulés** et comptés à part).
4. `scripts\start_demo.bat` (ou `start_demo_reseau.bat`), puis le tunnel.
5. **Ouvrir la page commerçant par l'adresse du tunnel (ou l'IP Wi-Fi), jamais par `localhost`** — sinon le QR pointe vers localhost.
6. Trois sessions connectées : téléphone 1 *Commerçant habituel*, téléphone 2 *Client habituel*, PC *Analyste*
   (01 Vue d'ensemble ouverte).
7. Test à blanc : un QR de 1 850 DZD scanné et confirmé → « Paiement autorisé ». Puis `reset_demo.bat` si
   l'on veut repartir de zéro (et refaire les étapes 2 à 6).
8. Plan B prêt : `docs/DEMO_PLAN_B.md`, captures sur clé USB.
9. Après la démo : **couper le tunnel**.

## Écrans et mobile

- Optimisés et testés à 390 px (navigateur headless) : Encaisser (commerçant), Mon portefeuille (client),
  Résumé et résultat du paiement, aperçu d'une alerte (reçu de décision).
- **Non optimisés mobile (bureau)** : Security Operations Center, Risk Analytics, Lab, graphe de relations ; ils
  restent lisibles sans débordement horizontal à 390 px mais sont conçus pour le PC.
- Pas d'application mobile, pas de scanner intégré : l'appareil photo du téléphone ouvre le lien du QR.
