# Plan B de démonstration — si le navigateur (ou l'interface) plante

Règle d'or : **ne pas déboguer devant le jury.** Dire « je passe au plan B » et enchaîner. Première phrase
inchangée : **« Toutes les données sont synthétiques. »**

## Avant la présentation (à préparer une fois)

1. Copier `docs\captures\` (10 images) et `docs\DEMO_SCRIPT.md` sur une clé USB **et** sur un téléphone.
2. Imprimer `docs/DEMO_SCRIPT.md` et `presentation/jury_15_questions.md`.
3. Vérifier, sur le PC de démo, que `scripts\demo_hard_case.bat` fonctionne (après `reset_demo.bat`).
4. Garder ouvert un second navigateur (ex. Edge si la démo tourne sous Chrome).

## Niveau 1 — le navigateur plante, le serveur tourne encore (perte ≈ 30 s)

1. Rouvrir `http://localhost:8000` dans le second navigateur.
2. La session est propre à chaque onglet : sur l'accueil, recliquer le compte voulu
   (Commerçant habituel M00248, Client habituel P00404, Analyste A0001).
3. Reprendre à l'étape du script en cours. Les paiements déjà faits restent en base : la file de revue
   les montre toujours.

## Niveau 2 — l'interface ne répond plus (perte ≈ 1 min)

1. Arrêter `start_demo.bat` (Ctrl+C), le relancer, attendre « Application startup complete ».
2. Si cela échoue encore : passer au niveau 3 sans insister.

## Niveau 3 — démo sans navigateur (≈ 5 min, captures + console)

Projeter les captures dans l'ordre, en disant le texte prévu de `DEMO_SCRIPT.md` :

| Script | Capture | À dire en plus |
|---|---|---|
| 0:30–1:20 | `01_commercant_qr.png`, `02_client_confirmation.png`, `03_client_autorise.png` | « Capture de notre démo, prise par le test automatique. » |
| 2:10 | `04_client_review.png` | 60 000 DZD → REVIEW, raison « Montant extrême », aucun débit. |
| 2:40 | **console en direct** : `scripts\demo_hard_case.bat` (sinon `05_cas_difficile.png`) | Montre en vrai, sans navigateur, 8 petits paiements d'un nouvel appareil → BLOCK avec les raisons en français. |
| 3:20–3:50 | `06_file_de_revue.png`, `07_detail_alerte.png` | Une alerte n'est jamais une fraude confirmée ; seul l'analyste qualifie. |
| 4:10 | `08_rapports.png` | Fraudes confirmées, fausses alertes et en attente séparées. |
| 4:40–5:20 | `09_modele.png` | 313/376, 22 fausses alertes, précision 0,93, rappel 0,83, données synthétiques ; fuite « distance » ; simulateur illustratif. |
| 5:40 | `10_lab.png` | Rafale lente 46 % → 75 % par transaction (36/40 → 40/40 attaques), scénario à la limite de la règle ; nos échecs. |

Optionnel si le temps le permet : `scripts\diagnostic.bat` (≈ 15 s) montre en direct que le modèle
redonne exactement ses scores, que les 3 garde-fous retenus sont actifs et que le test donne
`TP=313 FP=22 TN=18227 FN=63`.

## Niveau 4 — le PC de démo est inutilisable

Captures depuis la clé USB ou le téléphone, script imprimé, mêmes phrases. Proposer au jury de
relancer la démo complète à la fin, sur un autre PC si l'équipe en a un prêt (`install_backend.bat`
puis `start_demo.bat`).

## À ne jamais faire en plan B

- Ne pas réentraîner ni lancer `regenerate_data.bat` « pour réparer » : le modèle et les données sont figés.
- Ne pas annoncer de chiffres autres que ceux des captures et de `docs/METRICS.md`.
- Ne pas dire qu'une alerte est une fraude.
