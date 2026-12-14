# Questions probables du jury — réponses honnêtes

QR Sentinel, premier module de BANK SENTINEL. Chiffres : configuration de production v1.1, données
synthétiques (`docs/METRICS.md`). Une alerte n'est jamais une fraude confirmée.

**Vos chiffres sont-ils réels ?** Non. Toutes les données sont synthétiques ; les fraudes sont injectées
par notre générateur. Les métriques valident la mécanique (pipeline, seuils, explications), pas une
performance réelle. Nous ne connaissons aucune source publique de taux de fraude QR en Algérie : le taux
de 1-2 % est une hypothèse d'équipe.

**Pourquoi la production a 5 fausses alertes de plus que XGBoost seul (22 contre 17) ?** Ce sont les
5 déclenchements du garde-fou « montant extrême », un choix MÉTIER : un plafond de montant par rapport aux
habitudes du client, qui impose un examen humain. Sur nos données, il n'attrape aucune fraude (0 sur 5 en
validation, 0 sur 5 en test) : nous ne le présentons pas comme performant. Il ne détecte pas l'ingénierie
sociale ; il signale un paiement atypique.

**Vous aviez 52 fausses alertes, pourquoi 22 maintenant ?** Après analyse (`docs/ANALYSE_GARDE_FOUS.md`),
nous avons retiré le pouvoir de bloquer d'une règle qui déclenchait trop de fausses alertes (MULE_FANIN : précision de 73 % en validation, 30 fausses alertes de test).
Ses 30 fausses alertes visaient des nouveaux commerces populaires ; sur le test comme dans les 7 scénarios du
Lab, le rappel est resté identique sans elle. Elle reste affichée comme signal d'enquête. Modèle et seuils
inchangés, rien n'a été réentraîné. Chiffres sur données synthétiques.

**Alors à quoi servent les garde-fous ?** Sur le test, à rien de mesurable en rappel : ils rendent le blocage
lisible (bénéficiaire différent du QR, rafale depuis un appareil neuf). Le seul gain mesuré est la rafale
ralentie du Lab : 107 paiements signalés sur 142 au lieu de 65, mais 40 attaques sur 40 au lieu de 36, et ce
scénario a été construit juste à la limite de la règle. Nous ne le présentons pas comme une robustesse générale.

**Vos 100 % sur les mules sont-ils crédibles ?** Non, et nous le disons : notre générateur ne place jamais un
paiement légitime à plus de 0,71 km du commerçant, alors que toutes les transactions de mule sont au-delà. La
distance sépare donc parfaitement cette famille : c'est un artefact, documenté dans METRICS et la data card.
De plus, il n'y a que 3 attaques de mule dans le test : aucune conclusion possible.

**Comment évitez-vous la fuite de données ?** Split temporel, état calculé uniquement sur les paiements
strictement antérieurs, étiquettes dans un fichier séparé que le moteur n'ouvre jamais. Testé : ajouter
des transactions futures ne change aucune feature ; les features calculées en base (production) et en
mémoire (entraînement) sont identiques sur 400 transactions.

**Le modèle généralise-t-il ?** Partiellement. Deux familles n'ont jamais été vues à l'entraînement :
le QR dynamique altéré est attrapé à 100 % (mais par une règle qui encode exactement ce mécanisme) ;
le trajet impossible seulement à 33 %, et à 7 % si l'appareil est habituel (Lab).
Par famille, les effectifs sont faibles (3 attaques de mule, 5 de QR statique détourné en test) :
nous ne tirons pas de conclusion en dessous de 10 attaques.

**Détectez-vous la fraude au président ou au faux conseiller ?** Non. Le client y paie lui-même, depuis son
appareil habituel, à un bénéficiaire qui peut sembler normal : rien dans nos signaux ne le distingue d'un
paiement voulu. Au mieux, un montant très inhabituel part en examen.

**Combien la banque économiserait-elle ?** Nous ne le savons pas et ne l'affirmons pas. Le simulateur de coût
applique des hypothèses saisies par l'utilisateur aux comptes mesurés sur données synthétiques : il est
illustratif, ce n'est pas un gain réel.

**Que se passe-t-il pour un client bloqué à tort ?** Aucun argent ne bouge ; l'alerte part en file ;
l'analyste la qualifie « légitime ». En V1, le paiement n'est pas rejoué automatiquement : le client
recommence (choix prudent, documenté).

**Pourquoi pas de deep learning / graphe ?** Contrainte du brief et du temps ; un modèle à arbres sur des
features lisibles s'explique transaction par transaction, ce qui compte pour un analyste.

**Sécurité du paiement ?** Jeton aléatoire de 192 bits, expiration 5 min, usage unique verrouillé en base,
idempotence, montant et commerçant relus côté serveur, débit/crédit atomiques avec grand livre, audit.
Testé jusqu'à 10 confirmations simultanées du même QR (un seul débit) et une panne au milieu du transfert
(rollback complet).

**Qu'est-ce qui manque pour un vrai déploiement ?** Vraie authentification, intégration bancaire, données
réelles et étiquettes réelles, surveillance de dérive, recalibrage des seuils sur une période jamais vue,
revue juridique (protection des données).
