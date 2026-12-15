# Script de démonstration — QR Sentinel, premier module de BANK SENTINEL (≈ 7 minutes)

**Préparation (10 min avant)** : `scripts\reset_demo.bat`, `scripts\run_lab.bat`, puis
`scripts\start_demo.bat`. Ouvrir 3 onglets sur http://localhost:8000 et se connecter :
onglet 1 *Commerçant habituel* (M00248), onglet 2 *Client habituel* (P00404), onglet 3 *Analyste* (A0001).
Garder ce script imprimé. Le modèle et le dataset sont **figés** (ne pas réentraîner) : les chiffres ci-dessous
sont ceux de la configuration de production v1.1, vérifiés à l'écran par `e2e/rehearsal_demo.py`. Si la page Modèle
affiche autre chose, **dire les chiffres de l'écran** et le signaler à l'équipe. Phrase d'ouverture obligatoire : **« Toutes les données sont synthétiques. »**

| Temps | Écran | Action | À dire |
|---|---|---|---|
| 0:00 | Accueil | Montrer le bandeau jaune | « QR Sentinel, premier module de BANK SENTINEL, est un prototype de paiement QR instantané avec détection de fraude intégrée. Toutes les données sont synthétiques : portefeuilles simulés, aucun vrai virement. » |
| 0:30 | Onglet 1 | Saisir 1850 → Générer le QR | « Le commerçant crée une demande. Le QR est dynamique, unique, valable 5 minutes, à usage unique. Le montant est enregistré côté serveur. » |
| 1:00 | Onglet 2 | Ouvrir le lien sous le QR | « Le client voit le commerçant et le montant relus par le serveur. À droite, un simulateur de signaux : en production ces signaux viennent du téléphone. » |
| 1:20 | Onglet 2 | Confirmer | « Le serveur valide le jeton, le moteur décide : AUTHORIZE. Débit et crédit sont atomiques, dans une seule transaction SQL, avec un grand livre. » Montrer l'onglet 1 : « Utilisé · Payé ». |
| 1:50 | Onglet 2 | Recharger le même lien | « Le même QR ne peut pas être payé deux fois : anti-rejeu. Un double clic renvoie la même réponse : idempotence. » |
| 2:10 | Onglet 1 → 2 | 60000 → Confirmer | « Environ 190 fois le montant habituel de ce client : REVIEW. Aucun solde ne bouge. La raison est écrite en clair. » |
| 2:40 | Onglet 2 → Mon portefeuille | Rejouer le cas difficile | « Le cas difficile officiel : une rafale de petits paiements depuis un nouvel appareil. Chaque paiement est petit, donc invisible pour une règle de montant. Le moteur bloque la rafale et explique pourquoi : appareil vu pour la première fois il y a moins d'une minute, N paiements en moins d'une heure. » |
| 3:20 | Onglet 3 → Investigation Center → File de revue | Ouvrir l'alerte REVIEW | « Chaque alerte arrive dans la file. L'analyste voit les raisons, le contexte du client, ses derniers paiements. » Cliquer **Légitime**. |
| 3:50 | Onglet 3 | Ouvrir une alerte BLOCK → **Fraude confirmée** | « Une alerte n'est jamais une fraude confirmée. Seul l'analyste la qualifie. » |
| 4:10 | Tableau de bord | Montrer les 3 cartes | « Fraudes confirmées, fausses alertes et en attente sont présentées séparément. Les verdicts simulés, s'il y en a, sont comptés à part. » |
| 4:40 | Detection Engine → Modèle | Encadré configuration + tableau + matrice | « Modèle supervisé XGBoost, baseline HistGradientBoosting, deux seuils choisis sur la validation. Split temporel : entraînement jours 1-42, validation 43-50, test 51-60. Trois garde-fous bloquants ; nous avons retiré le pouvoir de bloquer de la règle « mule », qui déclenchait trop de fausses alertes : 73 % de précision en validation, 30 fausses alertes sur le test ; elle reste un signal d'enquête. Sur le test, données synthétiques : 313 fraudes signalées sur 376, 22 paiements légitimes signalés à tort sur 18 249, précision 0,93, rappel 0,83 — chiffres gonflés par une fuite connue, la distance au commerçant. Le « montant extrême » est un garde-fou métier : il n'attrape aucune fraude chez nous, il impose un examen. » |
| 5:20 | Modèle → compromis, puis simulateur | Pointer 0,02 et 0,95 ; (si le temps) « Remplir avec un exemple » | « Baisser le seuil attrape plus de fraudes mais dérange plus de clients ; le monter fait l'inverse. Le simulateur applique VOS hypothèses de coût à nos comptes mesurés : c'est illustratif, sur données synthétiques, ce n'est pas un gain. » |
| 5:40 | Fraud Intelligence Lab | Scénario « Rafale lente » → Lancer | « Le Lab, séparé de la file de revue, rejoue des attaques modifiées sur le même pipeline que la production. Rafale ralentie : XGBoost seul signale 46 % des paiements de la rafale, la production 75 %, grâce à la règle rafale. Par attaque, l'écart est plus petit : 36 sur 40 contre 40 sur 40, et ce scénario est construit juste à la limite de la règle. Et voici où nous échouons : montants modérément inhabituels, trajet impossible depuis l'appareil habituel. » Montrer la matrice de robustesse. |
| 6:30 | Lab | (si le temps le permet) Référence + candidat → contrôle réussi | « Le Lab ne touche jamais la production. Un candidat doit passer un contrôle automatique, puis un humain valide en signant de son nom. » Ne pas promouvoir, ou promouvoir puis **Restaurer**. |
| 7:00 | — | Conclusion | « Paiement sécurisé, détection expliquée, analyste dans la boucle, limites mesurées. Données synthétiques : les chiffres valident la mécanique, pas une performance réelle. » |

## Plans de secours

- Le navigateur plante : `scripts\demo_hard_case.bat` montre le cas difficile en console.
- Plus de temps : sauter le Lab, montrer `docs\captures\10_lab.png`.
- Question « et les mules à 100 % ? » : dire que c'est un artefact du générateur (aucun paiement légitime à plus de
  0,71 km du commerçant, toutes les mules au-delà) — voir `docs/METRICS.md`, section fuite.
- Question « montrez un QR détourné » : il n'est pas jouable dans l'interface (le serveur fixe le
  bénéficiaire, c'est voulu) ; il est démontré hors ligne (familles QR statique détourné et
  bénéficiaire différent : 100 % détectées, par une règle qui encode exactement ce mécanisme).
- Après la démo, `reset_demo.bat` avant tout nouveau passage.
