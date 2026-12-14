# Questions probables du jury — réponses honnêtes

**Vos chiffres sont-ils réels ?** Non. Toutes les données sont synthétiques ; les fraudes sont injectées
par notre générateur. Les métriques valident la mécanique (pipeline, seuils, explications), pas une
performance réelle. Nous ne connaissons aucune source publique de taux de fraude QR en Algérie : le taux
de 1-2 % est une hypothèse d'équipe.

**Pourquoi la production a un F1 plus bas que XGBoost seul (0,845 contre 0,887) ?** Les garde-fous
ajoutent 35 fausses alertes sur le test, surtout la règle « mule » sur des nouveaux commerces populaires.
Nous les gardons parce qu'ils garantissent un blocage lisible et rendent la production robuste à la rafale
ralentie (Lab : 75 % contre 46 %). C'est un compromis assumé et mesuré, pas caché.

**Comment évitez-vous la fuite de données ?** Split temporel, état calculé uniquement sur les paiements
strictement antérieurs, étiquettes dans un fichier séparé que le moteur n'ouvre jamais. Testé : ajouter
des transactions futures ne change aucune feature ; les features calculées en base (production) et en
mémoire (entraînement) sont identiques sur 400 transactions.

**Le modèle généralise-t-il ?** Partiellement. Deux familles n'ont jamais été vues à l'entraînement :
le QR dynamique altéré est attrapé à 100 % (mais par une règle qui encode exactement ce mécanisme) ;
le trajet impossible seulement à 33 %, et à 7 % si l'appareil est habituel (Lab).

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
