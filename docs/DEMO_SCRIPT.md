# Script de démonstration — QR Sentinel (≈ 7 minutes)

**Préparation (10 min avant)** : `scripts\reset_demo.bat`, `scripts\run_lab.bat`, puis
`scripts\start_demo.bat`. Ouvrir 3 onglets sur http://localhost:8000 et se connecter :
onglet 1 *Commerçant habituel* (M00248), onglet 2 *Client habituel* (P00404), onglet 3 *Analyste* (A0001).
Garder ce script imprimé. Si le modèle a été réentraîné sur votre machine, **remplacer les chiffres
ci-dessous par ceux de la page Modèle** (ils peuvent différer légèrement). Phrase d'ouverture obligatoire : **« Toutes les données sont synthétiques. »**

| Temps | Écran | Action | À dire |
|---|---|---|---|
| 0:00 | Accueil | Montrer le bandeau jaune | « QR Sentinel est un prototype de paiement QR instantané avec détection de fraude intégrée. Toutes les données sont synthétiques : portefeuilles simulés, aucun vrai virement. » |
| 0:30 | Onglet 1 | Saisir 1850 → Générer le QR | « Le commerçant crée une demande. Le QR est dynamique, unique, valable 5 minutes, à usage unique. Le montant est enregistré côté serveur. » |
| 1:00 | Onglet 2 | Ouvrir le lien sous le QR | « Le client voit le commerçant et le montant relus par le serveur. À droite, un simulateur de signaux : en production ces signaux viennent du téléphone. » |
| 1:20 | Onglet 2 | Confirmer | « Le serveur valide le jeton, le moteur décide : AUTHORIZE. Débit et crédit sont atomiques, dans une seule transaction SQL, avec un grand livre. » Montrer l'onglet 1 : « Utilisé · Payé ». |
| 1:50 | Onglet 2 | Recharger le même lien | « Le même QR ne peut pas être payé deux fois : anti-rejeu. Un double clic renvoie la même réponse : idempotence. » |
| 2:10 | Onglet 1 → 2 | 60000 → Confirmer | « Environ 190 fois le montant habituel de ce client : REVIEW. Aucun solde ne bouge. La raison est écrite en clair. » |
| 2:40 | Onglet 2 → Mon portefeuille | Rejouer le cas difficile | « Le cas difficile officiel : une rafale de petits paiements depuis un nouvel appareil. Chaque paiement est petit, donc invisible pour une règle de montant. Le moteur bloque la rafale et explique pourquoi : appareil vu pour la première fois il y a moins d'une minute, N paiements en moins d'une heure. » |
| 3:20 | Onglet 3 → File de revue | Ouvrir l'alerte REVIEW | « Chaque alerte arrive dans la file. L'analyste voit les raisons, le contexte du client, ses derniers paiements. » Cliquer **Légitime**. |
| 3:50 | Onglet 3 | Ouvrir une alerte BLOCK → **Fraude confirmée** | « Une alerte n'est jamais une fraude confirmée. Seul l'analyste la qualifie. » |
| 4:10 | Tableau de bord | Montrer les 3 cartes | « Fraudes confirmées, fausses alertes et en attente sont présentées séparément. Les verdicts simulés, s'il y en a, sont comptés à part. » |
| 4:40 | Modèle | Tableau + courbe PR + matrice | « Modèle supervisé XGBoost, baseline HistGradientBoosting, règles lisibles, deux seuils choisis sur la validation. Split temporel : entraînement jours 1-42, validation 43-50, test 51-60. Sur le test synthétique : 313 fraudes signalées sur 376, 52 paiements légitimes signalés à tort sur 18 249, précision 0,86, rappel 0,83. » |
| 5:20 | Modèle → tableau du compromis | Pointer 0,02 et 0,95 | « Baisser le seuil attrape plus de fraudes mais dérange plus de clients ; le monter fait l'inverse. » |
| 5:40 | Lab | Scénario « Rafale lente » → Lancer | « Le Lab rejoue des attaques modifiées sur le même pipeline que la production. Quand la rafale ralentit, XGBoost seul tombe à 46 % ; grâce à la règle, la production tient à 75 %. Et voici où nous échouons : montants modérément inhabituels, trajet impossible depuis l'appareil habituel. » Montrer la matrice de robustesse. |
| 6:30 | Lab | (si le temps le permet) Référence + candidat → contrôle réussi | « Le Lab ne touche jamais la production. Un candidat doit passer un contrôle automatique, puis un humain valide en signant de son nom. » Ne pas promouvoir, ou promouvoir puis **Restaurer**. |
| 7:00 | — | Conclusion | « Paiement sécurisé, détection expliquée, analyste dans la boucle, limites mesurées. Données synthétiques : les chiffres valident la mécanique, pas une performance réelle. » |

## Plans de secours

- Le navigateur plante : `scripts\demo_hard_case.bat` montre le cas difficile en console.
- Plus de temps : sauter le Lab, montrer `docs\captures\10_lab.png`.
- Question « montrez un QR détourné » : il n'est pas jouable dans l'interface (le serveur fixe le
  bénéficiaire, c'est voulu) ; il est démontré hors ligne (familles QR statique détourné et
  bénéficiaire différent : 100 % détectées, par une règle qui encode exactement ce mécanisme).
- Après la démo, `reset_demo.bat` avant tout nouveau passage.
