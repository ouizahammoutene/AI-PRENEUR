# 15 questions probables du jury — réponses honnêtes en 3 lignes

QR Sentinel, premier module de BANK SENTINEL. Tous les chiffres viennent de la configuration de
production v1.1, sur **données synthétiques** (`docs/METRICS.md`, généré par script). Une alerte n'est
jamais une fraude confirmée.

## Questions bancaires

**1. Vos chiffres sont-ils réels ?**
Non. Toutes les données sont synthétiques : les fraudes sont injectées par notre générateur, sans aucune donnée bancaire.
Sur le test (10 jours, 18 625 paiements) : 313 fraudes signalées sur 376, 22 fausses alertes sur 18 249 légitimes.
Ces chiffres valident la mécanique, pas une performance réelle. Le taux de fraude de 1-2 % est une hypothèse d'équipe.

**2. Combien la banque économiserait-elle ?**
Nous ne le savons pas et ne l'affirmons pas : aucun coût réel n'est connu.
Le simulateur de la page Modèle applique VOS hypothèses de coût aux comptes mesurés (TP, FP, FN).
Il est marqué « illustratif, données synthétiques » : ce n'est jamais un gain ni une économie.

**3. Un client honnête bloqué à tort récupère-t-il son paiement ?**
Aucun argent ne bouge sur un REVIEW ou un BLOCK, et l'alerte part dans la file de l'analyste.
Le verdict « légitime » ne libère PAS le paiement en V1 : le client doit recommencer (choix prudent, documenté).
C'est une limite assumée. Un vrai déploiement demanderait une reprise automatique, sous contrôle.

**4. Détectez-vous la fraude au président ou au faux conseiller ?**
Non. Le client paie lui-même, depuis son appareil habituel, à un bénéficiaire qui peut sembler normal.
Aucun de nos signaux ne distingue ce paiement d'un paiement voulu.
Au mieux, un montant extrême (au moins 50 fois le montant habituel et au moins 50 000 DZD) part en examen humain.

**5. Pourquoi garder « montant extrême » s'il n'attrape aucune fraude ?**
C'est un garde-fou MÉTIER : un plafond par rapport aux habitudes du client, qui impose un examen humain.
Il n'a détecté aucune fraude : 0 sur 5 déclenchements en validation, 0 sur 5 en test. Il ajoute 5 fausses alertes de test.
Nous ne le présentons pas comme performant : c'est une décision de politique de risque.

**6. Pourquoi êtes-vous passés de 52 à 22 fausses alertes ?**
Sans réentraîner, nous avons retiré le pouvoir de bloquer d'une règle qui déclenchait trop de fausses alertes (MULE_FANIN : précision de 73 % en validation, 30 fausses alertes de test).
Le rappel est resté identique sur le test et dans les 7 scénarios du Lab, et la règle reste un signal d'enquête.
Analyse complète : `docs/ANALYSE_GARDE_FOUS.md`, avec les seuils choisis sur la validation.

**7. Qui décide qu'un paiement est une fraude ?**
Uniquement un analyste humain : verdicts fraude confirmée, légitime ou transmis, tous tracés au journal d'audit.
Le tableau de bord présente séparément les fraudes confirmées, les fausses alertes et les alertes en attente.
Les verdicts simulés (scripts de démo) sont comptés à part, jamais mélangés aux décisions humaines.

**8. Est-ce prêt pour la production ?**
Non. Il n'y a pas de vraie authentification (connexion de démo par choix de compte), pas d'intégration bancaire, ni de données réelles.
Il manque aussi une surveillance de dérive, un recalibrage sur une période réelle jamais vue et une revue juridique (protection des données).
Le prototype démontre la mécanique complète, de bout en bout, sur un jeu simulé.

## Questions techniques

**9. Comment évitez-vous la fuite de données ?**
Split temporel (jours 1-42, 43-50, 51-60). L'état n'est calculé que sur les paiements antérieurs, et les étiquettes ne sont jamais lues par le moteur.
Des tests le vérifient : des transactions futures ne changent aucune feature, et les features de la base et de l'entraînement sont identiques.
Il reste une fuite indirecte, que nous montrons nous-mêmes : la distance au commerçant (question 10).

**10. Vos 100 % sur les mules sont-ils crédibles ?**
Non. Aucun paiement légitime n'a lieu à plus de 0,71 km du commerçant, alors que les 314 transactions de mule sont au-delà.
La distance sépare donc parfaitement cette famille : c'est un artefact du générateur, documenté dans METRICS et la data card.
Le corriger demande de régénérer les données et de réentraîner : ce n'est pas fait, car le dataset est figé.

**11. Le modèle généralise-t-il à une fraude nouvelle ?**
Mal. Sur le trajet impossible, famille jamais vue, il détecte 33 % des transactions et 20 attaques sur 60 en test. Depuis l'appareil habituel (Lab), ce chiffre tombe à 7 %.
Le QR dynamique altéré est attrapé à 100 %, mais par une règle qui encode exactement le mécanisme injecté.
Les montants modérément inhabituels (5 à 10 fois l'habitude) passent aussi : 10,5 % de rappel dans le Lab.

**12. Vos pourcentages par famille sont-ils fiables ?**
Pas pour les petites familles : il n'y a que 3 attaques de mule et 5 de QR statique détourné dans le test.
En dessous de 10 attaques, nous l'écrivons et nous ne tirons aucune conclusion.
Tout repose sur un seul tirage (graine 42), sans intervalle de confiance.

**13. À quoi servent les règles si XGBoost seul fait aussi bien ?**
Sur le test, les garde-fous n'ajoutent aucune fraude détectée : XGBoost seul en a 17 fausses alertes, la production 22.
Leur seul gain mesuré est la rafale lente du Lab : 107 paiements signalés sur 142 au lieu de 65, et 40 attaques sur 40 au lieu de 36.
Ce scénario est construit à la limite de la règle « 3 paiements en 1 h » : ce n'est pas une preuve de robustesse.

**14. Pourquoi pas de deep learning ou d'analyse de graphe ?**
Le temps était court et le brief demandait un modèle simple. Des arbres sur des features lisibles s'expliquent paiement par paiement.
C'est ce qui compte pour un analyste : chaque alerte affiche ses raisons en français.
Le jeu n'a pas d'appareil partagé, et en démo le bénéficiaire est toujours le commerçant : un graphe y aurait peu de matière.

**15. Comment sécurisez-vous le paiement lui-même ?**
Le jeton est aléatoire (192 bits), valable 5 minutes et à usage unique, verrouillé en base. Les confirmations sont idempotentes.
Le montant et le commerçant sont relus côté serveur. Débit et crédit sont atomiques dans une seule transaction SQL, avec un grand livre et un journal d'audit.
Des tests le vérifient : 10 confirmations simultanées ne débitent qu'une fois, et une panne en plein transfert annule tout.
