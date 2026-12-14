# Trame du pitch (5 minutes + démo)

0. **Identité** : QR Sentinel, premier module de BANK SENTINEL (le seul construit ; les autres ne sont pas développés).
1. **Problème** (30 s) : le paiement QR instantané est irréversible ; la fraude (QR détourné, compte volé,
   mule) doit être arrêtée *avant* le transfert, sans bloquer les clients honnêtes.
2. **Solution** (45 s) : QR Sentinel — un vrai flux de paiement QR (jeton unique, transfert atomique) avec
   un moteur qui décide AUTORISER / EXAMINER / BLOQUER en expliquant pourquoi, et un analyste dans la boucle.
3. **Démo** (≈ 7 min) : voir `docs/DEMO_SCRIPT.md`.
4. **Méthode et chiffres** (60 s) : données synthétiques algériennes (le dire), split temporel, XGBoost +
   3 garde-fous + deux seuils. Test : précision 0,93, rappel 0,83, 313 fraudes signalées sur 376, 22 légitimes
   signalés à tort sur 18 249. Le compromis est montré, pas caché ; nos chiffres sont gonflés par un artefact
   connu du générateur (mules), que nous montrons nous-mêmes.
5. **Lab et limites** (45 s) : robustesse mesurée ; nos deux faiblesses connues (montant modéré, trajet
   impossible depuis l'appareil habituel) ; ce qu'il faudrait pour un déploiement réel.
6. **Équipe et suite** (30 s) : à compléter par l'équipe.
