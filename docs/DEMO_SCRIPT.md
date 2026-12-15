# Script de démonstration — QR Sentinel, premier module de Bank Sentinel (≈ 8 minutes)

Matériel : **2 téléphones + 1 PC**. Téléphone 1 = commerçant, téléphone 2 = client (appareil photo natif,
aucun scanner intégré), PC = Security Operations Center et Investigation Center. Le modèle et le dataset sont
**figés** : les chiffres ci-dessous sont ceux de la configuration de production v1.1, vérifiés à l'écran par
`e2e/rehearsal_demo.py`. Si un écran affiche autre chose, **dire le chiffre de l'écran** et le signaler.
Phrase d'ouverture obligatoire : **« Toutes les données sont synthétiques. »**
Mise en ligne (tunnel ou Wi-Fi) et checklist de précharge : `docs/DEPLOIEMENT_DEMO.md`.

| Temps | Où | Action | À dire |
|---|---|---|---|
| 0:00 | PC — accueil | Montrer le bandeau | « QR Sentinel, premier module de Bank Sentinel : paiement QR instantané avec détection de fraude avant tout transfert. Toutes les données sont synthétiques : portefeuilles simulés, aucun vrai virement. » |
| 0:30 | Téléphone 1 — Encaisser | Saisir 1850 → **Générer le QR** | « QR dynamique, unique, valable 5 minutes ; le montant est enregistré côté serveur, le client ne peut pas le modifier. » Montrer le compte à rebours et le statut « En attente du client ». |
| 1:00 | Téléphone 2 — appareil photo | Scanner le QR → écran **Résumé du paiement** | « Le client vérifie le commerçant et le montant avant de confirmer. » (Si l'écran demande un compte : choisir *Client habituel*.) |
| 1:20 | Téléphone 2 | **Confirmer** | Plein écran : « Paiement autorisé », raisons, « Paiement simulé, aucun argent réel déplacé ». Téléphone 1 passe seul à « Utilisé · Payé ». |
| 1:50 | Téléphone 1 → 2 | Nouveau QR de **60000** → scanner → confirmer | « Paiement en examen. Attention : ce n'est pas le modèle — sa probabilité est quasi nulle. C'est la règle de politique « montant extrême » : au moins 50 fois le montant habituel. Elle n'a attrapé aucune fraude dans nos tests ; c'est un choix métier qui impose un examen humain. Aucun débit. » |
| 2:30 | Téléphone 2 — Mon portefeuille | Scénario **Rafale depuis un nouvel appareil** → bouton | « Huit petits paiements en quelques secondes depuis un appareil jamais vu, par le vrai flux. Chaque montant est petit, donc invisible pour une règle de montant ; le moteur bloque et explique : appareil vu il y a moins d'une minute, N tentatives de paiement en moins d'une heure. » (Base neuve : le 1er passe, les 7 suivants sont bloqués ; après les paiements précédents, les 8 peuvent l'être.) |
| 3:00 | Téléphone 2 | Scénario **QR dynamique altéré (simulation)** → bouton | « Simulation étiquetée : le QR indique un autre compte que celui du commerçant. Même moteur que le vrai paiement, mais rien n'est enregistré ni compté. » Montrer le reçu : BLOQUÉ. |
| 3:30 | PC — 01 Vue d'ensemble | Montrer indicateurs + flux | « Le flux s'actualise toutes les 3 secondes — ce n'est pas du streaming. Live, historique synthétique et simulations sont comptés séparément : la simulation a son badge mais n'entre dans aucun chiffre live. » |
| 4:00 | PC — Alertes prioritaires → alerte 60 000 DZD | Ouvrir → **Reçu de décision** | « Le reçu sépare la probabilité brute du modèle, les seuils, la règle qui a imposé le plancher, et la décision. Ici le modèle seul aurait autorisé. » Qualifier **Légitime**. « Un verdict ne déplace aucun argent : le paiement retenu n'est pas libéré. » |
| 4:40 | PC — même page, Traçabilité | Faire défiler | « Quatre étapes reconstruites uniquement depuis la base ; ce qui n'est pas enregistré est écrit « non journalisé ». » |
| 5:00 | PC — alerte BLOCK → **Voir les relations** | Survoler un lien | « Chaque lien vient d'une jointure SQL, affichée au survol. Un lien n'est pas une preuve de fraude ; il oriente l'enquête. Nos données n'ont aucun appareil partagé : le graphe le dit au lieu d'inventer. » Qualifier ensuite l'alerte **Fraude confirmée**. |
| 5:40 | PC — Decision Policies | Montrer la bande | « Seuils choisis sur la validation : examen à 0,23, blocage à 0,27 — une bande très étroite : sur le test, 13 examens contre 322 blocages. Chaque règle a son rôle et sa précision mesurée. » |
| 6:10 | PC — Model Performance | Limites en tête, puis tableau | « Sur le test synthétique : 313 fraudes signalées sur 376, 22 légitimes signalés à tort sur 18 249, précision 0,93, rappel 0,83. Et nos limites d'abord : fuite connue sur les mules, trajet impossible à 33 %, aucune détection de l'ingénierie sociale. » |
| 6:50 | PC — Fraud Intelligence Lab | Le dernier rejeu stocké s'affiche ; choisir « Rafale lente » | « Verdict en tête. Rafale ralentie : XGBoost seul signale 46 % des paiements, la production 75 % grâce à la règle — mais par attaque, 36 sur 40 contre 40 sur 40, et ce scénario est construit à la limite de la règle. Et voici où nous échouons : montants modérément inhabituels, trajet impossible depuis l'appareil habituel. » |
| 7:40 | — | Conclusion | « Paiement sécurisé, décision expliquée, analyste dans la boucle, limites mesurées. Données synthétiques : les chiffres valident la mécanique, pas une performance réelle. » |

## Variantes et secours

- **Solde insuffisant** : téléphone 2 → Changer de compte → *Client solde faible* (500 DZD), payer un QR de 1 850 DZD :
  refus, aucun débit, événement d'audit dédié.
- **Un seul PC, pas de téléphone** : 3 onglets (commerçant, client, analyste) sur la même adresse ; ouvrir le lien
  sous le QR dans l'onglet client.
- **Le navigateur plante / l'interface ne répond plus** : `docs/DEMO_PLAN_B.md` (captures dans l'ordre +
  `scripts\demo_hard_case.bat` en console).
- **Question « et les mules à 100 % ? »** : artefact du générateur (aucun paiement légitime à plus de 0,71 km du
  commerçant, toutes les mules au-delà) — `docs/METRICS.md`, section fuite.
- Après la démo : `scripts\reset_demo.bat` avant tout nouveau passage.
- Écrans non optimisés mobile : Security Operations Center, Risk Analytics, Lab et graphe de relations (bureau).
