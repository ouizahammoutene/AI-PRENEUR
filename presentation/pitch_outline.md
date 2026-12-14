# Trame du pitch (5 minutes + démo)

0. **Identité** : QR Sentinel, premier module de BANK SENTINEL (le seul construit ; les autres ne sont pas développés).
1. **Problème** (30 s) : le paiement QR instantané est irréversible ; la fraude (QR détourné, compte volé,
   mule) doit être arrêtée *avant* le transfert, sans bloquer les clients honnêtes.
2. **Solution** (45 s) : QR Sentinel — un vrai flux de paiement QR (jeton unique, transfert atomique) avec
   un moteur qui décide AUTORISER / EXAMINER / BLOQUER en expliquant pourquoi, et un analyste dans la boucle.
3. **Démo** (≈ 7 min) : voir `docs/DEMO_SCRIPT.md`.
4. **Méthode et chiffres** (60 s) : données synthétiques algériennes (le dire), split temporel, XGBoost +
   3 garde-fous + deux seuils. Sur le test, **sur données synthétiques** : précision 0,93, rappel 0,83, 313 fraudes
   signalées sur 376, 22 légitimes signalés à tort sur 18 249. Fuite connue : aucun paiement légitime à plus de
   0,71 km du commerçant, toutes les mules au-delà, ce qui gonfle les chiffres. Après analyse, nous avons retiré le pouvoir de bloquer d'une règle qui déclenchait trop de fausses alertes (MULE_FANIN : précision de 73 % en validation, 30 fausses alertes de test) ;
   elle reste un signal d'enquête. Le compromis est montré, pas caché.
5. **Lab et limites** (45 s) : robustesse mesurée ; nos deux faiblesses connues (montant modéré, trajet
   impossible depuis l'appareil habituel) ; ce qu'il faudrait pour un déploiement réel.
6. **Équipe et suite** (30 s) : à compléter par l'équipe.

## Résumé en 10 lignes (configuration v1.1)

1. QR Sentinel, premier module de BANK SENTINEL : paiement QR instantané avec détection de fraude avant tout transfert.
2. Flux réel : QR à usage unique valable 5 min, montant relu côté serveur, transfert atomique, journal d'audit.
3. Le moteur décide Autoriser, Examiner ou Bloquer, et explique chaque décision en français.
4. L'analyste qualifie chaque alerte : une alerte n'est jamais une fraude confirmée.
5. Toutes les données sont synthétiques, et nous le disons dès la première phrase.
6. XGBoost avec deux seuils choisis sur la validation, plus 3 garde-fous lisibles ; split temporel strict.
7. Sur le test, sur données synthétiques : 313 fraudes signalées sur 376, 22 fausses alertes sur 18 249 légitimes (précision 0,93, rappel 0,83) ; chiffres gonflés par une fuite connue (distance au commerçant : les mules sont toutes à plus de 0,71 km, aucun légitime).
8. Sans réentraîner, nous avons retiré le pouvoir de bloquer d'une règle qui déclenchait trop de fausses alertes (MULE_FANIN : précision de 73 % en validation, 30 fausses alertes de test).
9. Nos limites sont mesurées et montrées : trajet impossible (33 %), montant modéré, ingénierie sociale, petits effectifs par famille.
10. Le Lab rejoue des attaques modifiées et rien ne passe en production sans validation humaine.
