# Guide Git sous Windows — récupérer la livraison et la publier sans risque

Le ZIP contient le projet **et son dépôt Git** (dossier caché `.git`) : branche `qr-sentinel-v1`,
tags locaux, historique. Rien n'a été publié sur GitHub : c'est toi qui publies, depuis ton PC.

## 0. Sauvegarde (avant toute opération)

Copie ton dossier actuel `C:\Users\MicroMedia\Desktop\fraude` vers
`C:\Users\MicroMedia\Desktop\fraude_SAUVEGARDE` (clic droit → Copier, puis Coller). Il contient ton
commit local **`a8f6c17` (« save baseline »)**, absent de GitHub : ne le supprime pas. Il est aussi
conservé dans la livraison sous le tag `sauvegarde-pc-a8f6c17` (local seulement, à ne pas publier).

## 1. Extraire le ZIP dans un NOUVEAU dossier

1. Crée un dossier vide, par exemple `C:\hackathon_v1\`.
2. Clic droit sur le ZIP → **Extraire tout…** → choisir `C:\hackathon_v1\` → Extraire.
   On obtient `C:\hackathon_v1\fraude\`. **Ne pas** extraire par-dessus un ancien dossier.
3. Afficher les éléments masqués pour voir `.git` : Explorateur → menu **Affichage** →
   **Afficher** → cocher **Éléments masqués** (Windows 11) ; ou onglet **Affichage** → cocher
   **Éléments masqués** (Windows 10). Le dossier `.git` doit apparaître dans `fraude\`.

## 2. Ouvrir un terminal dans le dossier

Dans l'Explorateur, ouvrir `C:\hackathon_v1\fraude`, cliquer dans la barre d'adresse, taper `cmd`,
Entrée. (Ou : clic droit dans le dossier → **Ouvrir dans le Terminal**.)
Git doit être installé (`git --version`) ; sinon : git-scm.com → Download for Windows.

## 3. Vérifier ce que tu as reçu (rien n'est modifié par ces commandes)

```bat
git status
git log --oneline -8
git tag
git branch
git remote -v
```

Attendu :
- `git status` : `On branch qr-sentinel-v1` et `nothing to commit, working tree clean`.
- `git log --oneline -8` : les commits listés dans la livraison, le plus récent en haut.
- `git tag` : `base-origine`, `p0-gel`, `p0-stable`, `p1-analyse`, `p1-avant-regles`, `p1-docs`,
  `p1-final`, `p1-garde-fous`, `p1-stable`, `p2-avant-ui`, `p2-final`, `p2-phase1` à `p2-phase4`, `p3-avant-render`, `p3-render`, `sauvegarde-pc-a8f6c17`, `v1-ref` (ordre alphabétique).
- `git branch` : `main` et `* qr-sentinel-v1`.
- `git remote -v` : `origin  https://github.com/ouizahammoutene/AI-PRENEUR.git` (fetch et push).

Si `git status` affiche des fichiers modifiés juste après l'extraction (souvent à cause des fins de
ligne), **ne rien committer** : copie-moi la sortie.

## 4. Tester AVANT de publier

Suivre `docs/CHECKLIST_WINDOWS.md` : `scripts\install_backend.bat`, `scripts\run_tests.bat`
(attendu `136 passed`), `scripts\diagnostic.bat`, `scripts\start_demo.bat`. Ne publie que si tout est
conforme ; sinon copie-moi les sorties.

## 5. Publier sur une NOUVELLE branche (jamais sur main, jamais --force)

```bat
git push -u origin qr-sentinel-v1
git push origin base-origine v1-ref p0-gel p0-stable p1-analyse p1-avant-regles p1-garde-fous p1-docs p1-stable p1-final p2-avant-ui p2-phase1 p2-phase2 p2-phase3 p2-phase4 p2-final p3-avant-render p3-render
```

- **Ne pousse PAS `sauvegarde-pc-a8f6c17`** (décision d'équipe) : il reste uniquement en local. Contenu vérifié
  en lecture seule : les 4 CSV du jeu v1 d'origine (110 725 transactions, 0 fraude), sans code.
  N'utilise **jamais** `git push --tags` (il pousserait tous les tags).
- N'utilise **jamais** `--force`, et ne pousse jamais sur `main`.

## 6. Ouvrir une Pull Request (plutôt que fusionner directement)

Sur github.com/ouizahammoutene/AI-PRENEUR, GitHub propose « Compare & pull request » pour
`qr-sentinel-v1` : base `main`, compare `qr-sentinel-v1`. Relire, puis fusionner depuis GitHub
quand l'équipe est d'accord. Si `a8f6c17` a été poussé sur `main` entre-temps, GitHub signalera un
conflit sur les 4 fichiers `data/raw/*.csv` : garder la version de `qr-sentinel-v1` (celle du
modèle et des métriques).

## 7. Si quelque chose bloque

| Message | Que faire |
|---|---|
| Fenêtre de connexion GitHub / demande d'identifiants | Se connecter avec le compte GitHub qui a accès au dépôt (navigateur ou jeton personnel). Ne jamais coller un mot de passe ou un jeton dans un fichier du projet. |
| `! [rejected] ... (fetch first)` ou `non-fast-forward` | **Ne pas forcer.** Quelqu'un a poussé une branche du même nom. Copie-moi le message complet. |
| `Permission denied` / `403` | Le compte connecté n'a pas les droits d'écriture : demander l'accès au propriétaire du dépôt. |
| `fatal: not a git repository` | Le terminal n'est pas dans `C:\hackathon_v1\fraude` (ou `.git` n'a pas été extrait). |

## 8. Ton coéquipier récupère la branche

```bat
git fetch origin
git checkout qr-sentinel-v1
```

(S'il n'a pas encore le dépôt : `git clone https://github.com/ouizahammoutene/AI-PRENEUR.git`, puis
`cd AI-PRENEUR` et les deux commandes ci-dessus.) Ensuite : `scripts\install_backend.bat`.
