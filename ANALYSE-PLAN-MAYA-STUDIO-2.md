# Analyse du plan Maya Studio 2

**Date** : 2 décembre 2026
**Objet** : vérifier, avant d'écrire la v2, ce qui est faisable dans `PLAN-MAYA-STUDIO-2.md`, ce qui est faux, et ce qui doit être repensé.
**Base vérifiée** :

- dépôt `mw00/project-maya` : `v1.1.89` en local, `v1.1.91` sur le distant (2 versions de retard dans le plan) ;
- application v1 `~/Apps/maya-gui` : 4 516 lignes, binaire onefile de 103,4 Mo ;
- machine : Ubuntu 26.04, 3 GPU visibles, driver 595.99.02, CUDA 13.1, 750 Go de RAM, disque rotatif 6,5 To ;
- sondes non destructives : `maya.sh --check`, `/health`, `/v1/models`, `--help` des moteurs, clone blobless dans `/tmp`.

**Non testé** (pas disponible ici) : VM vierge, dialogue `pkexec`, build CUDA complet, AppImage. Ces points sont signalés comme tels.

---

## 1. Verdict en une page

| Partie du plan | Verdict | Commentaire |
| --- | --- | --- |
| §2–4 Architecture, XDG, `settings.json`, `state.json`, verrou | ✅ **solide** | Rien à redire sur le principe. À implémenter tel quel. |
| §5 Assistant de premier lancement | ⚠️ **faisable, ordre à revoir** | L'ordre « build → modèle » est inversé par rapport à `maya.py`. |
| §6 Gestion du dépôt (clone, update, rollback) | ⚠️ **faisable, commandes fausses** | `git pull` sur un tag détaché échoue ; taille de clone surestimée 3–5×. |
| §7 Toolchain et compilation | ⚠️ **faisable, mais mal compris** | `--rebuild` ne compile pas « tous les moteurs » ; le couple driver/CUDA est le vrai point dur. |
| §8 Modèles, token HF, dossier | ✅ **faisable** | Mapping entre les ids du catalogue et les ids CLI à écrire noir sur blanc. |
| §9 Mises à jour | ⚠️ **faisable, à découper** | Update du dépôt : oui, tout de suite. Auto-update signé : P7, pas avant. |
| §10–12 Configs, sécurité, UX | ✅ **faisable** | Bonnes idées ; quelques détails (keyring, `ulimit -l`, oomd) à corriger. |
| §13–20 Code, schémas, phases | ⚠️ **estimations optimistes** | Il n'y a **aucun test** dans la v1, contrairement à ce qu'écrit le plan. |
| Critère d'acceptation « VM vierge + binaire ⇒ Maya répond » | ❌ **pas tel quel** | Vrai seulement après 2–3 mots de passe root, **un redémarrage** et plusieurs heures de téléchargement/build. |

**En résumé** : l'architecture est la bonne, et environ 85 % du plan est réalisable. Mais le plan a été écrit de mémoire : il cite des options qui n'existent pas (`--diag`, `--plan`, `--maj`, `--safe`), se trompe sur l'ordre du bootstrap, sur la taille du clone et sur le matériel de cette machine. Ces erreurs coûteraient plusieurs jours si on codait le plan à la lettre. Elles sont toutes corrigeables.

**La correction la plus importante** : le plan traite le build comme une étape autonome avant le choix du modèle. Dans `maya.py`, c'est l'inverse : **modèle → outils → build → téléchargement → pack → config**. Il n'existe aucune commande « compile les 6 moteurs ». Il faut donc inverser la séquence et supprimer l'écran « Build » séparé (ou n'en faire qu'un affichage du journal).

---

## 2. Ce que le plan voit juste (vérifié)

1. **`maya.sh` est bien un lanceur mince** (31 lignes) qui crée le `.venv` puis exécute `maya.py`. Le vrai CLI est `maya.py` (840 Ko, un seul fichier).
2. **Les options du plan existent** : `--check`, `--setup`, `--rebuild`, `--no-start`, `--yes`, `--plain`, `--download-model`, `--models-dir`, `--model`, `--config`, `--gpus`, `--host`, `--port`, `--context`, `--api-key`, `--report`, `--bench`, `--compare`, `--calibrate`, `--speed-calibration`, `--env`, `--mmap-experts`, `--vram-reserve-mib`, `--ablation`, `--import-model`, `--repack`.
3. **`maya.sh --check --yes --plain </dev/null` est non interactif et sans effet de bord** : testé, sortie 0, 25 lignes, verdict « This PC can run Maya ». Il détecte même CUDA hors `PATH` (le plan le pressentait, §17.16).
4. **Le setup est pilotable sans TTY** : avec `--yes`, `ask()` renvoie la valeur par défaut ; sans `--yes`, un `EOF` renvoie aussi la valeur par défaut. `--plain` désactive l'écran Textual. Donc un `QProcess` avec `stdin` fermé fonctionne.
5. **Les moteurs `maya-hy4` et `maya-ik2` n'ont pas de `--help`** : confirmé (`unknown argument --help`). Le plan a raison (§17.4).
6. **Les drapeaux par famille sont réels** : `maya-ds4` expose `--reserve-mib`, `--tp`, `--threads`, `--dspark` ; `maya-mm3` expose `--reserve-gb`, `--tp 1|2|4`. Le plan a raison (§17.3).
7. **`--gpus` pour ik2 est bien un nombre** : le code construit `",".join(str(i) for i in range(len(gpus)))`, donc `0` ou `0,1` selon le nombre de cartes, pas les index réels.
8. **Le serveur expose `/health` et `/v1/models`** : `{"status": "ok", "model": "...", "version": "1.1.89", "api_key": false, ...}`. Parfait pour la vérification de démarrage.
9. **`--api-key` est stocké dans la config** (`cfg["api_key"]`), donc la clé générée par le Studio peut être écrite dans le JSON, pas seulement passée en argv.
10. **Le clone partiel fonctionne** : `git clone --filter=blob:none` + `git checkout v1.1.91` = **2,2 Mo de `.git` au clone, 82 Mo après checkout**, en 3,6 s. `git fsck` passe (sortie 0). Le plan est trop pessimiste sur la taille.
11. **Les dépôts Hugging Face du catalogue existent** : `peasantsmith/GLM-5.3-Flash-Maya-GGUF`, `unsloth/DeepSeek-V4.1-Flash-1017-GGUF`, `peasantsmith/DeepSeek-V4.1-Flash-1017-Maya-GGUF` répondent 200.
12. **Le matériel du plan est globalement là** : 750 Go de RAM, `ulimit -l` = unlimited, systemd-oomd actif, disque `ROTA=1`, CUDA 13.1 dans `/usr/local/cuda-13.1` (4,8 Go), 498 Go de modèles.
13. **L'infrastructure de bureau existe** : `pkexec` 127, polkitd + GNOME Shell, `ubuntu-drivers`, `systemd-run`, session systemd utilisateur `running`.
14. **Les dépôts CUDA NVIDIA existent pour Ubuntu 24.04 et 26.04** (HTTP 200 sur les deux).

---

## 3. Erreurs factuelles à corriger avant d'écrire une ligne

| # | Le plan dit | Réalité vérifiée | Impact | Correction |
| --- | --- | --- | --- | --- |
| 1 | `maya.sh --diag` (§7.4, §18) | **N'existe pas**, ni en 1.1.89 ni en 1.1.91 (jamais existé) | Le diagnostic échoue au premier essai | Utiliser `--report` (écrit `maya-report.txt`) |
| 2 | `--plan` pour un « démarrage à blanc » (§5.1 étape 13) | **N'existe pas** | Étape 13 infaisable telle quelle | `--check` + validation des drapeaux + démarrage réel avec timeout |
| 3 | Piège « `--maj` » (§6.2) | **N'existe pas** dans ce dépôt | Fausse piste | Garder le piège `git stash` (valable en général), retirer la référence à `--maj` |
| 4 | `--safe` (§7.5) | **N'existe pas** | Message d'erreur trompeur | Proposer `--context` réduit ou `--force-fit`, pas `--safe` |
| 5 | `VERSION` contient un `\r` (§17.2) | **Corrigé depuis ~1.1.5x** : `1.1.89\n` et `1.1.91\n`. Le `\r\n` n'existe que sur les vieux tags (ex. 1.1.50) | Bénin | Garder `tr -d '\r'` par prudence, mais ce n'est plus un piège |
| 6 | `git pull --ff-only` après `git checkout <tag>` (§6.2) | **Échoue** : « Vous n'êtes actuellement sur aucune branche » (testé) | Mise à jour cassée | `git fetch --tags` puis `git checkout <nouveau-tag>` ; ou suivre une branche locale |
| 7 | `--rebuild` compile « tous les moteurs » (§7.3) | Compile **le moteur du modèle choisi + les moteurs déjà utilisés** (`engines_in_use`). Sur une machine neuve : **un seul** | L'étape « build » ne remplit pas `state.toolchain.built` avec 6 entrées | Compiler par modèle, paresseusement ; ne pas promettre « tous les moteurs » |
| 8 | Ordre : build (étape 7) puis modèle (étape 10) | `set_up()` fait **modèle → outils → build → téléchargement → pack → config** | L'assistant doit être réordonné | Fusionner build + téléchargement + config en **un seul appel `--setup`** |
| 9 | `--model <id>` du catalogue (§5.1 étape 12) | Les ids du catalogue v1 (`gguf-q8`, `exl3-3.5`, …) **ne sont pas** des ids `--model` | `--model gguf-q8` → erreur argparse | Couche de mapping : `gguf-q8` → `--model DeepSeek-V4.1-Flash-1017 --ds4-quant gguf-q8` |
| 10 | 4 GPU : 2× RTX 5000 + 2× RTX 6000 (§1.3) | **3 GPU** : 1× RTX 5000 16 Go + 2× RTX 6000 24 Go. Le journal de setup du 5/11 montre 4 cartes (dont une **3090 Ti**) | L'« optimum » et les tableaux du plan sont faux | Ne jamais figer le matériel : re-détecter à chaque lancement |
| 11 | Clone de 250–400 Mo (§1.4) | **82 Mo** après checkout, 2,2 Mo de `.git` au clone, 29 Mo de `.git` après checkout | Surestimation 3–5× | Corriger les textes et les jauges de l'assistant |
| 12 | « 32 entrées » de catalogue (§1.2) | **33 entrées**, 7 familles | Bénin | 33 |
| 13 | « tests existants » (P0, §15) | **Aucun test** dans la v1 | P0 plus long que prévu | Écrire les tests en P0, pas les « reprendre » |
| 14 | Binaire 99 Mo, démarrage 1,5–2,5 s (§1.1) | **103,4 Mo**, démarrage onefile mesuré **3,6 s** (RSS 217 Mo) | UX | Onedir (≈1 s) plutôt que onefile pour l'installation locale |
| 15 | Exemple d'id `inkling-2-mini-maya-l` (§14.2) | N'existe pas : les ids sont `inkling-2-mini`, `inkling-2-small` | Schéma faux | Corriger l'exemple |
| 16 | `ubuntu-drivers autoinstall` suffit pour CUDA 13.1 (§7.2) | CUDA 13.1 exige **driver ≥ 590.44.01** ; Ubuntu 24.04 livre 550 (CUDA 12.4 max) | Boucle d'échec sur 24.04 | Matrice explicite driver ↔ CUDA (voir §7) |

---

## 4. Pièges structurels (le plan ne les voit pas)

### 4.1 Le bootstrap est « modèle d'abord », pas « build d'abord »

`set_up()` (maya.py:7789) enchaîne : choix de la famille/modèle → `tools_step` (venv, llama.cpp) → `build_step` → `model_step` (téléchargement) → `pack_step` → `vision_step` → config. Il n'y a **pas** de chemin « compile tout, on choisira le modèle après ». Conséquence : l'assistant doit demander le modèle **avant** de lancer le build, et un seul appel `--setup` fait build + téléchargement + config. L'écran « Build » du plan devient un simple affichage du journal de cet appel.

### 4.2 `--yes` a des défauts dangereux

Pour DeepSeek, `choose_ds4_quant()` recommande **UD-Q8_K_XL (467 Go)** par défaut. Un `--setup --model DeepSeek-V4.1-Flash-1017 --yes` sur une machine à 64 Go de RAM tenterait donc 467 Go. Le Studio doit **toujours** passer explicitement `--ds4-quant`, `--mm3-quant` ou `--hy4-quant`, et `--context`. Ne jamais compter sur les défauts de `--yes`.

### 4.3 Les ids du catalogue ne sont pas les ids CLI

Trois espaces de noms coexistent :

- ids du catalogue v1 (`gguf-q8`, `exl3-2.25`, `minimax-exl3`, `inkling-2-mini`, …) ;
- ids `--model` de `maya.py` (`glm-maya-s`, `deepseek-maya-s`, `hy4-flash-maya-s`, `ling-3.2-air-maya-s`, `cyber-frost`, `inkling-2-mini`, `DeepSeek-V4.1-Flash-1017`, …) ;
- ids `installer.quant` / `installer.ds4_quant` écrits dans les configs (`DeepSeek-V4.1-Flash-1017` + `gguf-q8`).

C'est la source de bugs la plus probable de tout le projet. Il faut un module unique `compat.py` avec une table explicite et des tests.

### 4.4 Mise à jour : tag détaché + serveur en cours

- `git checkout <tag>` met en **HEAD détaché** : `git pull` échoue (testé). Utiliser `git fetch --tags` + `git checkout <tag>`.
- Un rebuild pendant que le serveur tourne est possible sur Linux (l'inode reste ouvert), mais il faut **arrêter le serveur** avant, sinon on remplace le binaire sous un processus en cours et on fausse les mesures.
- Les configs contiennent `lib_dirs` pointant vers `/usr/local/cuda-13.1/...`. Une montée de CUDA casse les configs existantes : il faut les réécrire après tout changement de toolchain.

### 4.5 `--export-bundle` depuis un clone partiel

Un `git bundle` créé depuis un clone `--filter=blob:none` est **incomplet** : les blobs historiques manquent. Pour le mode hors ligne, il faut un clone complet (`--no-filter`) ou un `git bundle` créé après `git fetch --refetch`. Le plan ne le dit pas.

### 4.6 `ulimit -l` et systemd-oomd

- Écrire `/etc/security/limits.d/99-maya.conf` ne prend effet qu'à la **prochaine session** (pas au prochain lancement). L'assistant doit le dire et proposer de relancer la session, pas seulement `pkexec`.
- `systemctl stop systemd-oomd` n'est **pas persistant** et peut être réactivé par un update. Mieux : un drop-in `/etc/systemd/system/user@.service.d/oomd.conf` ou `ManagedOOMPreference=avoid` sur la session, avec explication.

### 4.7 AppImage : deux murs

1. **`libfuse2` n'est pas installé** sur Ubuntu 24.04+ (vérifié ici : seuls `fuse3` et `libfuse3-4` sont présents). Une AppImage échoue avec `dlopen(): error loading libfuse.so.2`. Il faut `--appimage-extract-and-run` ou un wrapper.
2. **glibc** : un binaire construit sur 26.04 (glibc 2.43) ne tourne pas sur 24.04 (2.39). Il faut construire sur la **plus vieille** cible (conteneur 24.04).

Conclusion : pour Ubuntu, viser **`.deb` + tarball onedir** en priorité ; l'AppImage en option, avec le wrapper.

### 4.8 Le cgroup

Le plan cite le piège du cgroup 4 Go (§17.11) mais ne l'intègre pas. Pour le Studio, lancer les processus longs sous `systemd-run --user --scope -p MemoryMax=infinity` évite qu'un build ou un téléchargement soit tué par un cgroup hérité.

---

## 5. Ce qui n'est pas possible tel qu'écrit

1. **« Machine neuve + binaire + réseau ⇒ Maya répond, sans commande manuelle autre que les mots de passe système. »**
   Faux si « machine neuve » veut dire « rien » : il faut le driver NVIDIA (root + **redémarrage**), le toolkit CUDA (≈5 Go, root), les paquets apt, puis 20–500 Go de modèles et 20–60 min de build. C'est un **assistant guidé de plusieurs heures**, pas un double-clic.
   Formulation honnête : *« une session guidée, deux ou trois mots de passe, un redémarrage, puis Maya répond »*.
2. **CUDA 13.1 automatique sur Ubuntu 24.04.** Impossible sans ajouter le dépôt NVIDIA et un driver ≥ 590. Sur 24.04, le driver par défaut (550) plafonne à CUDA 12.4. Il faut choisir : CUDA 12.4 + driver 550 (simple), ou driver ≥ 590 + CUDA 13.x (plus lourd).
3. **« Aucun fichier préexistant » au sens strict.** Le binaire onefile extrait dans `/tmp` : si `/tmp` est `noexec`, il ne démarre pas. Onedir ou `TMPDIR` explicite règle le problème.
4. **Auto-update silencieuse et signée dès la v2.** Faisable techniquement, mais il faut une infrastructure de clés (minisign/cosign), un pipeline GitHub Actions, et un emplacement d'installation inscriptible. À repousser en P7 ; en attendant, `git fetch` + SHA256 GitHub suffisent.
5. **i18n FR/EN dès P0.** La v1 a ~4 500 lignes de français en dur. Extraire toutes les chaînes en P0 est un chantier à lui seul. Recommandation : une fonction `tr()` et un catalogue FR en v2.0, EN en v2.1.
6. **`maya.sh --diag` et `--plan`.** N'existent pas. Voir §3.
7. **Bundles hors ligne complets.** Un bundle qui contient « la liste des paquets » ne suffit pas hors ligne : il faut les `.deb` et les fichiers de modèles. Le plan sous-estime ce mode.

---

## 6. Architecture recommandée (écarts par rapport au plan)

Le plan est bon ; je propose cinq ajustements.

### 6.1 Headless d'abord, UI ensuite

Inverser P2 et P3. Écrire d'abord un **noyau + CLI** qui fait tout le parcours sans interface :

```
maya-studio --detect            # JSON matériel + verdict
maya-studio --bootstrap --yes   # clone, setup, config, start, health
maya-studio --status            # état + santé
maya-studio --update            # fetch + checkout + rebuild
```

Ce noyau est testable en CI, sur cette machine, sans Qt. L'UI ne fait plus qu'appeler ce noyau et afficher son état. C'est aussi ce qui permet de livrer vite un outil utile, et de valider le critère d'acceptation **avant** d'écrire 3 000 lignes de Qt.

### 6.2 Un seul appel `--setup` par modèle

Remplacer les étapes séparées « build », « téléchargement », « config » par un appel unique :

```bash
./maya.sh --setup --model <maya-id> [--ds4-quant X|--mm3-quant X|--hy4-quant X] \
  --models-dir <dir> --context <ctx> --gpus <liste> \
  --download-model --no-start --yes --plain
```

Le Studio suit le journal (`=== Step N: ...`), affiche une progression, et lit la config écrite à la fin. Le build et le téléchargement ne sont plus des étapes de l'assistant, seulement des phases de cet appel.

### 6.3 Détection par features, pas par version

Ne jamais coder en dur « `--diag` existe » ou « `--tp` vaut 2 ». Au démarrage :

- `maya.py --help` → liste des options réelles ;
- `build/<moteur> --help` → drapeaux réels (sauf hy4/ik2, à traiter à part) ;
- `VERSION` + `git describe` → version ;
- `/health` → version du serveur.

Et une table `compat.py` : version de Maya → options supportées → commande à générer. Si la version n'est pas dans la table, avertir et proposer « tester quand même ».

### 6.4 `state.json` = cache + journal, pas porte d'entrée

Le matériel change (cette machine est passée de 4 à 3 cartes). `state.json` doit être relu, mais **revalidé** à chaque lancement : si `step=READY` et que le GPU a disparu, on repasse en `HARDWARE_CHECKED` avec un message. Ne jamais faire confiance à l'état persisté pour décider qu'un build est valide.

### 6.5 Supervision des processus

- `setsid` + `killpg` (déjà en v1) : bon.
- Ajouter `systemd-run --user --scope -p MemoryMax=infinity` pour échapper aux cgroups hérités.
- Ne jamais lancer `maya.sh` avec un `PATH` modifié : il trouve CUDA tout seul (vérifié).
- Arrêt : SIGTERM au groupe, attente 90 s, SIGKILL. La v1 le fait ; garder.

---

## 7. Matrice de compatibilité (à mettre dans l'assistant)

| Ubuntu | Driver dispo par défaut | CUDA max sans dépôt NVIDIA | CUDA recommandé | Remarque |
| --- | --- | --- | --- | --- |
| 22.04 | 535 / 550 | 12.4 | 12.4 | Fin de vie proche |
| 24.04 | 550 | 12.4 | **12.4** (simple) ou 13.x + driver ≥ 590 | Le piège : 13.1 exige 590.44.01 |
| 26.04 | 595 (open) | 13.x | **13.1** | Vérifié ici : 595.99.02 |

Règles de calcul :

- CC GPU < 7.5 (Pascal, Volta) → **CUDA 12.x obligatoire** (13.x a supprimé ces architectures).
- CC ≥ 7.5 (Turing, Ampere, Ada, Hopper, Blackwell) → 12.x ou 13.x.
- `nvcc` absent mais `/usr/local/cuda*` présent → ne pas exporter `PATH`, laisser `maya.py` trouver (vérifié).
- Driver < minimum du toolkit choisi → proposer soit un toolkit plus ancien, soit le dépôt NVIDIA + `cuda-drivers`.

---

## 8. Plan de phases révisé

| Phase | Contenu | Estimation | Critère de sortie |
| --- | --- | --- | --- |
| **P0 — Socle** | package `maya_studio`, `pyproject`, chemins XDG, `settings.json`, `state.json`, `compat.py`, tests | 3–4 j | `pip install -e .` + `pytest` vert ; aucune chaîne en dur |
| **P1 — Détection** | `hardware.py`, `repo.py` (clone/adoption), `probe.py` (`--check`), JSON de diagnostic | 2–3 j | `maya-studio --detect` sur cette machine et sur un dépôt absent |
| **P2 — Bootstrap headless** | `setup.py` (orchestration `--setup`), suivi de journal, reprise, `state` | 4–5 j | clone + `--setup` d'un petit modèle + config, sans UI |
| **P3 — Serveur** | lancement, arrêt, `/health`, logs, port, clé API | 2 j | `--start` puis `--status` OK ; arrêt propre |
| **P4 — Assistant Qt** | écrans, reprise, mode expert, migration v1 | 5–7 j | parcours complet sur VM |
| **P5 — Toolchain** | apt/pkexec, CUDA, driver, `limits.d`, oomd | 3–4 j | installation réelle sur VM 24.04 |
| **P6 — Modèles/HF** | catalogue, token keyring, téléchargement, espace disque | 3–4 j | petit modèle + `/health` |
| **P7 — Mises à jour** | dépôt + rollback ; binaire signé plus tard | 3 j | update + rollback testés |
| **P8 — Empaquetage** | `.deb`, onedir, AppImage optionnelle, `.desktop`, service | 3 j | 24.04 et 26.04 |
| **P9 — Finitions** | diagnostics, bench, i18n, thème | 3 j | rapport exportable |

Total réaliste : **28–35 jours** à temps partiel, contre 13–17 dans le plan. La différence vient surtout des tests, du packaging multi-distro et de la matrice CUDA/driver.

---

## 9. Décisions à trancher (recommandations)

| # | Décision | Recommandation |
| --- | --- | --- |
| 1 | Distribution | **`.deb` + tarball onedir** d'abord ; AppImage en option avec wrapper `--appimage-extract-and-run` |
| 2 | Cible | Ubuntu 24.04 LTS en priorité, 26.04 en second ; construire le binaire sur 24.04 |
| 3 | Dépôt par défaut | `~/.local/share/maya-studio/repo` ; adopter `~/IA/project-maya` s'il existe |
| 4 | CUDA | Choisir **12.4** sur 24.04 si le driver est 550 ; ne jamais imposer 13.x |
| 5 | Token HF | keyring (`secret-tool`) + fallback 0600 ; jamais bloquant |
| 6 | Auto-update | vérifier au démarrage, **installer sur clic** ; signature en P7 |
| 7 | Canal | tags stables par défaut, `main` en opt-in |
| 8 | i18n | `tr()` + FR en v2.0, EN en v2.1 |
| 9 | Licence du Studio | MIT (comme Maya), mention des licences modèles |
| 10 | Nom du dépôt | `maya-studio` sur `vingaut` (libre : vérifié, 404) |

---

## 10. Première étape proposée : un spike headless de 2 jours

Avant l'UI, prouver le parcours de bout en bout avec un CLI :

```bash
maya-studio --detect                 # JSON : GPU, RAM, disques, CUDA, driver, verdict
maya-studio --bootstrap --dry-run    # ce qui serait fait, sans rien faire
maya-studio --bootstrap --model hy4-flash-maya-xs --models-dir /tmp/models
maya-studio --status                 # état, port, /health, version
maya-studio --stop
```

Critères d'acceptation du spike :

1. sur un clone neuf dans `/tmp`, `--bootstrap --dry-run` liste les étapes réelles et ne modifie rien ;
2. `--bootstrap` lance le clone, le `--setup` (avec un petit modèle ou `--check` seulement), écrit la config, démarre, attend `/health` ;
3. `--status` renvoie un JSON stable ;
4. `--stop` arrête le groupe de processus et ne laisse pas de moteur orphelin ;
5. tout est testé par `pytest` avec un faux `maya.sh` (pas besoin de GPU en CI).

Ce spike valide les trois choses les plus risquées (mapping des ids, orchestration `--setup`, santé/arrêt) **avant** d'investir dans Qt.

---

## 11. Annexe : commandes et sorties vérifiées

```bash
# Version et état du dépôt
git -C ~/IA/project-maya describe --tags --always     # v1.1.89
git ls-remote --tags https://github.com/mw00/project-maya.git | tail
#   -> v1.1.90, v1.1.91 (le plan est en retard de 2 versions)

# Sonde non destructive (25 lignes, exit 0)
cd ~/IA/project-maya && ./maya.sh --check --yes --plain --no-start </dev/null

# Clone partiel (2,2 Mo de .git, 82 Mo après checkout, fsck OK)
git clone --filter=blob:none --no-checkout https://github.com/mw00/project-maya.git /tmp/pm
cd /tmp/pm && git checkout v1.1.91 && git fsck --no-progress

# Mise à jour : ceci échoue sur un tag détaché
git pull --ff-only        # -> "Vous n'êtes actuellement sur aucune branche"

# Options réellement présentes
grep -oE 'add_argument\("--[a-z0-9-]+"' maya.py | sort -u
#   --diag, --plan, --maj, --safe : absents

# Moteurs sans --help
./build/maya-hy4 --help    # unknown argument --help
./build/maya-ik2 --help    # maya-ik2: unknown argument --help

# Santé du serveur en cours
curl -s http://127.0.0.1:8080/health
#   {"status":"ok","model":"DeepSeek-V4.1-Flash-1017-UD-Q8_K_XL","version":"1.1.89",...}

# Matériel réel (3 cartes, pas 4)
nvidia-smi --query-gpu=index,name,memory.total,compute_cap --format=csv
#   0, Quadro RTX 5000, 16384 MiB, 7.5
#   1, Quadro RTX 6000, 24576 MiB, 7.5
#   2, Quadro RTX 6000, 24576 MiB, 7.5

# CUDA 13.1 exige un driver >= 590.44.01
#   https://docs.nvidia.com/cuda/archive/13.1.0/cuda-toolkit-release-notes/index.html

# AppImage : libfuse2 absent
dpkg -l | grep -E "libfuse2|fuse3"   # -> fuse3, libfuse3-4 seulement

# v1 : 4 516 lignes, 103,4 Mo, démarrage onefile 3,6 s
find maya_gui -name '*.py' | xargs wc -l | tail -1
```

---

## 12. Conclusion

Le plan est **bon sur l'architecture** et **faux sur les détails d'exécution**. Il ne faut ni le jeter ni le suivre à la lettre : il faut le corriger sur les 16 points du §3, inverser l'ordre du bootstrap (§4.1), ajouter la couche de mapping des ids (§4.3), et remplacer le critère d'acceptation par une formulation réaliste (§5.1).

La suite logique : **spike headless** (§10), puis P0. L'UI Qt viendra après, sur un noyau déjà prouvé.
