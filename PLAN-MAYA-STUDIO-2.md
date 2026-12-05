# Maya Studio 2 — plan corrigé

> **Version 2.1**, écrite le 2 décembre 2026 après vérification du dépôt réel
> (`project-maya` : v1.1.94 en local, **v1.2.0** sur le distant) et de la machine.
> Remplace la v2.0, conservée dans `PLAN-MAYA-STUDIO-2.original.md`.
> **Cible : Ubuntu 26.04 LTS** (décision du 2/12/2026).
> **Aucun code de la v2 n'est commencé.**
>
> L'audit détaillé qui justifie chaque correction est dans `ANALYSE-PLAN-MAYA-STUDIO-2.md`.

---

## État d'avancement (3 décembre 2026)

Dépôt : `https://github.com/vingaut/maya-studio`, branche `main`, binaire onedir 177 Mo (PySide6), `.deb` 55 Mo, **128 tests**.

| Phase | État | Livré |
| --- | --- | --- |
| P0 — Socle | ✅ | package, XDG, settings/state, `gpus.py` (UUID), catalogue 55, compat |
| P1 — Détection | ✅ | `repo.py`, `toolchain.py`, `probe.py` |
| P2 — Bootstrap headless | ✅ | `bootstrap.py` : dry-run, reprise, faux `maya.sh` testé |
| P3 — Serveur | ✅ | `process.py`, `server.py`, `/health`, `--start/--stop/--health` |
| P4 — Assistant Qt | ✅ | 7 onglets, workers, token opt-in, découverte dépôt/modèles |
| P5 — Toolchain install | ✅ | corrections packages/CUDA/driver/limits/oomd, `pkexec` en streaming, dry-run |
| P6 — Modèles/HF | ⏳ | catalogue v1.2.0 + token opt-in ; téléchargement non lancé |
| P7 — Mises à jour | ✅ | dépôt + binaire, SHA256, symlink atomique, rollback, UI ; signature minisign à clé |
| P8 — Empaquetage | ✅ | onedir 177 Mo, `.deb` 55 Mo, CI, scan anti-secret |
| P9 — Finitions | ⏳ | — |

Sécurité : token HF **opt-in**, scanner `security.py`, CI, binaire scanné (aucun secret).

---

## 0. Ce qui change par rapport à la v2.0

| # | v2.0 | v2.1 corrigé |
| --- | --- | --- |
| 1 | `maya.sh --diag` | **`--report`** (écrit `maya-report.txt`) |
| 2 | `--plan` (démarrage à blanc) | **n'existe pas** : `--check` + validation + démarrage réel chronométré |
| 3 | Piège `--maj` | **n'existe pas** : retiré |
| 4 | `--safe` | **n'existe pas** : `--context` réduit ou `--force-fit` |
| 5 | `VERSION` contient `\r` | corrigé amont depuis ~1.1.5x ; garder `tr -d '\r'` seulement pour les vieux tags |
| 6 | `git pull --ff-only` après checkout d'un tag | **échoue** (HEAD détaché) → `git fetch --tags` + `git checkout <tag>` |
| 7 | `--rebuild` compile « tous les moteurs » | compile **le modèle choisi + les moteurs déjà utilisés** |
| 8 | Build (étape 7) avant le modèle (étape 10) | **modèle d'abord**, puis un **seul appel `--setup`** fait build + téléchargement + config |
| 9 | `--model <id>` du catalogue | **mapping explicite** catalogue → CLI (§8.2) |
| 10 | 4 GPU (2× RTX 5000 + 2× RTX 6000) | **3 GPU** aujourd'hui (1× RTX 5000 + 2× RTX 6000) ; le matériel bouge → re-détecter |
| 11 | Clone 250–400 Mo | **82 Mo** (2,2 Mo de `.git` au clone, 29 Mo après checkout) |
| 12 | 32 entrées de catalogue | **33** entrées, 7 familles |
| 13 | « tests existants » | **aucun test** dans la v1 → à écrire en P0 |
| 14 | 99 Mo, démarrage 1,5–2,5 s | **103,4 Mo**, onefile **3,6 s** → préférer onedir |
| 15 | `inkling-2-mini-maya-l` | ids réels : `inkling-2-mini`, `inkling-2-small` |
| 16 | `ubuntu-drivers autoinstall` suffit | CUDA 13.1 exige **driver ≥ 590.44.01** ; matrice explicite (§7.3) |
| 17 | Critère « VM vierge ⇒ Maya répond » | reformulé : **session guidée + 2 mots de passe + 1 redémarrage** (§16) |
| 18 | Cible générique Ubuntu | **Ubuntu 26.04**, glibc 2.43, driver 595, CUDA 13.1 |

---

## 1. Résumé exécutif

La v1 (4 516 lignes, binaire 103,4 Mo) **suppose** le dépôt, les moteurs, CUDA, Python et les modèles déjà installés. Elle édite les réglages, lance/arrête le serveur, suit le journal, télécharge des modèles.

La v2 doit supprimer cette hypothèse. Sur **Ubuntu 26.04 Desktop**, avec un GPU NVIDIA et un accès réseau, le binaire seul doit :

1. créer ses dossiers XDG ;
2. détecter le matériel et **re-détecter à chaque lancement** (les cartes changent : cette machine est passée de 4 à 3) ;
3. installer ce qui manque (apt via `pkexec`), vérifier le couple **driver ↔ CUDA**, et gérer le redémarrage ;
4. cloner `https://github.com/mw00/project-maya.git` (82 Mo) ou adopter un dépôt existant ;
5. laisser `maya.sh` créer son `.venv`, puis **un seul appel `--setup`** compile, télécharge, packe et écrit la config ;
6. proposer un dossier de modèles et un token HF (keyring, fallback 0600) ;
7. démarrer, vérifier `/health`, afficher l'URL ;
8. se mettre à jour : `git fetch` + `checkout <tag>`, rebuild incrémental au démarrage, rollback.

**Critère d'acceptation réaliste** : sur une 26.04 fraîche, **une session guidée** (deux mots de passe root, un redémarrage, plusieurs heures de téléchargement) aboutit à un serveur qui répond sur `/v1`. Pas un double-clic, mais **aucune commande manuelle hors mots de passe**.

---

## 2. État des lieux vérifié

### 2.1 La v1 (mesurée)

```
/home/vincent/Apps/maya-gui/
├── maya_gui/
│   ├── __init__.py           4 l.
│   ├── main.py              69 l.   entrée Qt, QLocale FR, --screenshot
│   ├── core.py             559 l.   dépôt, matériel, configs, catalogue (33 entrées)
│   ├── params.py         1 142 l.   12–33 paramètres par famille
│   ├── runner.py           236 l.   QProcess, setsid + killpg
│   ├── hf.py               181 l.   API HF, DownloadTask
│   └── ui/                          theme 171, widgets 454, dialogs 572, main_window 1 127
├── launcher.py, build.sh, maya-studio.spec
├── dist/maya-studio        103 382 984 octets (onefile)
└── .venv/                  Python 3.14.9, PySide6 6.12.0, PyInstaller 6.22.3
```

Total **4 516 lignes**. Démarrage onefile mesuré : **3,6 s**, RSS 217 Mo. Aucun test. Deux chemins en dur dans `core.py` (`DEFAULT_REPO`, `DEFAULT_MODELS`) à supprimer en P0.

### 2.2 Le dépôt Maya (mesuré)

| Élément | Valeur |
| --- | --- |
| Remote | `https://github.com/mw00/project-maya.git`, **public**, MIT |
| Version locale | `v1.1.94` ; **distant : v1.2.0** |
| Historique | 1 545 commits, 1 892 fichiers suivis |
| Clone blobless | **2,2 Mo** de `.git` ; **82 Mo** après checkout ; `git fsck` OK ; ~4 s |
| `.git` après checkout | 29 Mo |
| Sous-modules | aucun |
| `maya.sh` | 31 lignes : crée `.venv`, puis `exec .venv/bin/python maya.py "$@"` |
| `maya.py` | 840 Ko, 54 options argparse |
| `setup.py` | 51 Ko, helpers d'installation (téléchargement llama.cpp épinglé) |
| Moteurs | `build/maya`, `maya-ds4`, `maya-mm3`, `maya-hy4`, `maya-ik2`, `maya-ling` |
| `build/` | 1,1 Go ; `.venv` 272 Mo |

### 2.3 La machine (re-mesurée le 2/12)

| Élément | Valeur | Écart avec la v2.0 |
| --- | --- | --- |
| OS | Ubuntu **26.04.1** LTS, glibc 2.43, GNOME/Wayland | cible confirmée |
| GPU | **3** : `0` RTX 5000 16 Go (CC 7.5), `1` et `2` RTX 6000 24 Go (CC 7.5) | le plan disait 4 |
| Driver | 595.99.02 (`nvidia-driver-595-open`, dépôt Ubuntu) | — |
| CUDA | 13.1, `/usr/local/cuda-13.1` (**4,8 Go**) ; `nvcc` **hors PATH** | — |
| RAM | 750 Go, 2 sockets Xeon Gold 6242 | — |
| Disque | `/dev/sda2`, 6,5 To, 5,1 To libres, **ROTA=1** | — |
| `ulimit -l` | `unlimited` | — |
| systemd-oomd | **actif** | — |
| Modèles | `/home/vincent/IA/lm_modeles`, **498 Go** | — |
| Python | 3.14.9 dans le `.venv` | — |
| Outils | `pkexec` 127, polkitd + GNOME, `ubuntu-drivers`, `systemd-run`, `git` 2.53 | — |

> **Leçon** : le journal de setup du 5/11/2026 montre **4 cartes** (RTX 5000, **3090 Ti**, 2× RTX 6000) ; il n'en reste que 3. Le matériel change, les cartes fantômes existent. `state.json` ne doit jamais servir de vérité pour le matériel.

### 2.4 Ce qui manque sur une machine neuve

| Élément | Nécessaire à | Taille | Installable par l'app ? |
| --- | --- | --- | --- |
| Dépôt Maya | tout | **82 Mo** | oui, `git clone` |
| Python 3.10+ + venv | Maya | ~50 Mo | oui, apt |
| Build tools | compilation | ~300 Mo | oui, apt |
| CUDA toolkit 13.1 | compilation | **4,8 Go** | oui, dépôt NVIDIA + `pkexec` |
| Driver NVIDIA | GPU | ~1 Go | oui, apt, **redémarrage** |
| `libsecret-tools` | token | ~1 Mo | oui, apt (optionnel) |
| Modèles | inférence | 20–508 Go | oui, HF |
| Drafters / vision | vitesse/qualité | 0,9–8 Go | oui, `--setup` |
| Espace disque | modèles | ≥ 40 Go, confort 1 To | vérification |

### 2.5 Vérifications faites (à préserver en v2)

- `./maya.sh --check --yes --plain --no-start </dev/null` : **exit 0**, 25 lignes, verdict clair, **aucun effet de bord**. Détecte CUDA hors `PATH`.
- `GET /health` : `{"status":"ok","model":"...","version":"1.1.89","api_key":false,...}`.
- `GET /v1/models` : liste OpenAI-compatible.
- `maya-hy4 --help` et `maya-ik2 --help` : **pas de `--help`**.
- `git clone --filter=blob:none` + `checkout v1.1.91` + `git fsck` : OK.
- `git pull --ff-only` sur tag détaché : **échec**.
- `libfuse2` **absent** (seuls `fuse3`/`libfuse3-4`).
- Dépôts CUDA NVIDIA `ubuntu2404` et `ubuntu2604` : HTTP 200.
- Dépôts HF du catalogue : HTTP 200.
- `tools/maya_quants.py` s'importe seul : 18 `QUANTS` + 22 `OTHERS`.

### 2.6 Checklist des téléchargements (26.04)

| # | Élément | Source | Taille | Qui |
| --- | --- | --- | --- | --- |
| 1 | Maya Studio | `.deb` ou tarball onedir | ~100 Mo | utilisateur |
| 2 | Dépôt Maya | `git clone --filter=blob:none` | 82 Mo | app |
| 3 | Paquets apt | `python3 python3-venv python3-pip build-essential cmake ninja-build git curl jq pciutils libsecret-tools` | ~350 Mo | app (pkexec) |
| 4 | CUDA 13.1 | dépôt `ubuntu2604` + `cuda-keyring` | 4,8 Go | app (pkexec) |
| 5 | Driver 595 | `nvidia-driver-595-open` (déjà là sur 26.04) | ~1 Go | app (pkexec) + reboot |
| 6 | Modèle | catalogue / HF | 20–508 Go | app |
| 7 | Drafter / vision | `--setup` | 0,9–8 Go | app |

Disque : **minimum 40 Go**, confortable 1 To. Build + venv + dépôt : ~2 Go.

### 2.7 Glossaire

| Sigle | Sens |
| --- | --- |
| **ds4** | DeepSeek-V4.1-Flash-1017, moteur `maya-ds4` |
| **glm** | GLM-5.3-Flash, moteur `maya` |
| **mm3** | MiniMax-M3.1-Flash, moteur `maya-mm3` |
| **hy4** | Hy4-Flash, moteur `maya-hy4` |
| **ik2** | Inkling 2, moteur `maya-ik2` |
| **ling** | Ling-3.2-air, moteur `maya-ling` |
| **qwen** | Qwen-3.8-Flash-Next / CYBER-FROST, moteur `maya` |
| **TP** | tensor parallel |
| **BAR1** | fenêtre PCIe mappable ; conditionne le peer-to-peer |
| **Engram** | tables n-gram de DeepSeek (202,76 Go), lues par petits `pread` |
| **prefill / decode** | lecture du prompt / génération token par token |

---

## 3. Cible et principes

### 3.1 Principes

1. **Idempotence** : chaque étape vérifie son état avant d'agir.
2. **Reprise** : `state.json` + journal permettent de reprendre.
3. **Non destructif** : jamais d'écrasement silencieux ; sauvegardes et rollback.
4. **Moindre privilège** : `pkexec` uniquement pour apt et `limits.d`, commande affichée.
5. **Hors ligne** : tout ce qui est déjà fait fonctionne sans réseau.
6. **Traçabilité** : journal rotatif, rapport exportable, secrets masqués.
7. **Re-détection** : le matériel et les versions sont relus à chaque lancement ; `state.json` est un cache, pas une vérité. Les GPU sont identifiés par **UUID**, jamais par index.

### 3.2 Trois niveaux de « neuf »

| Niveau | Départ | Ce que fait le binaire |
| --- | --- | --- |
| **A. Machine neuve** | rien | assistant complet : toolchain → clone → setup → modèle → config → test |
| **B. Dépôt existant** | `project-maya` cloné/compilé | adoption, détection des moteurs, assistant modèle + config |
| **C. Installation v1** | configs, modèles, préférences | migration, aucune recompilation inutile |

### 3.3 Cycle de vie

```
Lancement
  ├─ verrou (flock)
  ├─ settings.json + state.json (migration)
  ├─ re-détection matériel + dépôt + versions
  ├─ READY ? ── oui → fenêtre principale
  │            non → assistant (reprend à l'étape)
  ├─ vérification de mise à jour (non bloquante)
  └─ vérification /health (port, serveur)
```

États : `NEW → HARDWARE_CHECKED → REPO_READY → TOOLCHAIN_READY → MODEL_READY → BUILT → READY`.
Chaque transition écrit `state.json` (étape, horodatage, résultat, erreur).

---

## 4. Architecture

### 4.1 Composants

```
┌──────────────────────────────────────────────────────────────┐
│ Maya Studio                                                  │
│  ┌────────┐ ┌────────┐ ┌──────────┐ ┌─────────────────────┐  │
│  │ UI Qt  │ │ CLI    │ │ Updater  │ │ Diagnostics         │  │
│  └───┬────┘ └───┬────┘ └────┬─────┘ └──────────┬──────────┘  │
│      └──────────┴───────────┴──────────────────┘             │
│  ┌────────────────────────────────────────────────────────┐  │
│  │ Noyau : Settings · Secrets · State · Hardware · Repo   │  │
│  │ Toolchain · Models · HF · Compat · Config · Process    │  │
│  └───┬──────────┬──────────┬──────────┬───────────────────┘  │
└──────┼──────────┼──────────┼──────────┼──────────────────────┘
   git clone   maya.sh     hf / API     pkexec
   fetch       --check     HF           apt / limits.d
   checkout    --setup
               --report
```

### 4.2 Processus

- **GUI** : binaire gelé, aucun privilège.
- **Maya** : `maya.sh` → `.venv/bin/python maya.py` → `serve/server.py` → moteur. `setsid` + `killpg(SIGTERM)`, 90 s, puis `SIGKILL`.
- **git / hf / apt** : sous-processus, sortie capturée, jamais de shell interpolé.
- **pkexec** : apt et `limits.d` uniquement, commande exacte affichée.

### 4.3 Modules

| Module | Rôle | Reprend |
| --- | --- | --- |
| `core/hardware.py` | GPU, RAM/NUMA, disques ROTA, CUDA, driver, `ulimit -l`, oomd | `core.detect_gpus` |
| `core/settings.py` | `settings.json`, schéma, migrations | nouveau |
| `core/secrets.py` | token HF : Secret Service → fichier 0600 | `hf.hf_token` |
| `core/state.py` | machine à états, reprise | nouveau |
| `core/repo.py` | clone, adoption, fetch/checkout, vérif, rollback | nouveau |
| `core/toolchain.py` | détection, apt/pkexec, CUDA/driver, build | nouveau |
| `core/models.py` | catalogue, scan disque, espace | `core.scan_model_dirs` |
| `core/hfclient.py` | API HF, token, gated, reprise | `hf.py` |
| `core/maya_config.py` | lecture/écriture `maya-*.json`, diff, backups | `params.py` |
| `core/process.py` | QProcess/Job, groupes, logs | `runner.py` |
| `core/updater.py` | dépôt + binaire | nouveau |
| `core/diagnostics.py` | `--report`, export zip, redaction | nouveau |
| `core/compat.py` | **mapping ids + détection de drapeaux** | nouveau |
| `core/probe.py` | `--check`, parsing du journal `--setup` | nouveau |
| `ui/…` | assistant + fenêtre principale | v1 à adapter |
| `cli.py` | `--detect`, `--bootstrap`, `--status`, `--update` | nouveau |

### 4.4 La couche `compat.py` (nouveau, critique)

Trois espaces de noms coexistent et **ne sont pas interchangeables** :

1. ids du catalogue v1 (`gguf-q8`, `exl3-2.25`, `minimax-exl3`, …) ;
2. ids `--model` de `maya.py` (`glm-maya-s`, `deepseek-maya-s`, `hy4-flash-maya-s`, `ling-3.2-air-maya-s`, `cyber-frost`, `inkling-2-mini`, `DeepSeek-V4.1-Flash-1017`, …) ;
3. ids `installer.quant` / `installer.ds4_quant` écrits dans les configs.

`compat.py` contient une table explicite et des tests. C'est la source de bugs la plus probable du projet.

### 4.5 Identité des GPU et adaptation au démarrage

**Le nombre et l'ordre des GPU ne sont pas fixes.** `nvidia-smi` énumère les cartes par bus PCI : ajouter une carte décale les index, en retirer une les compresse. Un choix `--gpus 1,2` peut donc désigner d'autres cartes après un ajout. C'est le cas d'usage explicite de Vincent (essais avec ajout/retrait de cartes).

Règles :

- **identité stable = `uuid`** (`GPU-…`), avec `pci.bus_id` en secours ; **jamais l'index** ;
- la sélection est stockée en **UUID** dans `settings.json` (`server.gpus: ["GPU-…", …]` ou `"auto"`) ;
- à chaque démarrage : détecter → résoudre les UUID → index actuels → générer `--gpus` ;
- **carte absente** : la retirer avec un avertissement ; s'il n'en reste aucune, bloquer avec un message clair ;
- **carte ajoutée** : ne pas l'inclure silencieusement ; proposer « inclure la nouvelle carte ? » ;
- **simple réordonnancement** (mêmes UUID, index différents) : réécrire `--gpus` sans rien demander ;
- **remplacement** (UUID inconnu, VRAM/arch différentes) : traiter comme retrait + ajout ;
- **rebuild** : seulement si l'architecture cible change (`compute_cap`), pas sur le nombre de cartes ;
- `state.json` garde le dernier snapshot pour le **diff**, mais n'est jamais la vérité ;
- migration v1 : les configs stockent `gpu: [1,2]` (index) → convertir une fois en UUID au premier lancement, avec avertissement.

| Événement | Détection | Action |
| --- | --- | --- |
| Ajout d'une carte | UUID inconnu | proposer de l'inclure ; rebuild seulement si nouvelle arch |
| Retrait | UUID absent | retirer, recalculer `--gpus`, avertir |
| Réordonnancement | index changés, UUID identiques | réécrire `--gpus` silencieusement |
| Remplacement | UUID inconnu + VRAM/arch différentes | retrait + ajout |
| Carte occupée | `memory.used` élevé | avertir, proposer de l'exclure |
| Plus aucune carte | liste vide | bloquer, proposer `--check` |

---

## 5. Emplacements et fichiers

### 5.1 Arborescence XDG

```
~/.config/maya-studio/
├── settings.json
├── settings.schema.json
├── profiles/
└── secrets/                 (fallback 0600)

~/.local/share/maya-studio/
├── state.json
├── repo/                    clone géré
├── models/
├── downloads/
├── logs/                    studio.log, build-<date>.log, engine-<date>.log
├── backups/
│   ├── configs/<date>/
│   ├── repo/<tag>/
│   └── studio/
├── cache/
│   ├── catalog.json
│   └── hf/
└── run/studio.lock

~/.cache/maya-studio/        caches jetables
```

### 5.2 `settings.json`

```json
{
  "schema_version": 2,
  "app": { "language": "fr", "theme": "dark", "check_updates_on_start": true, "channel": "stable" },
  "paths": {
    "repo": "~/.local/share/maya-studio/repo",
    "models": "~/IA/lm_modeles",
    "logs": "~/.local/share/maya-studio/logs"
  },
  "repo": { "url": "https://github.com/mw00/project-maya.git", "managed": true, "allow_local_patches": true },
  "toolchain": { "cuda_dir": "/usr/local/cuda-13.1", "jobs": 32, "auto_install_packages": false },
  "server": { "host": "127.0.0.1", "port": 8080, "api_key_source": "generated", "open_browser": true },
  "hf": { "endpoint": "https://huggingface.co", "token_source": "keyring" },
  "logging": { "level": "info", "redact": true }
}
```

Règles : écriture atomique (`os.replace`), 0600, schéma, clés inconnues conservées, aucun secret dedans.

### 5.3 `state.json` (cache + journal)

```json
{
  "schema_version": 2,
  "step": "MODEL_READY",
  "completed": ["HARDWARE_CHECKED", "REPO_READY", "TOOLCHAIN_READY", "MODEL_READY"],
  "hardware": {
    "seen_at": "2026-12-02T23:10:00+01:00",
    "gpus": [
      {"uuid": "GPU-f957…", "pci": "00000000:3B:00.0", "name": "Quadro RTX 5000", "vram_mib": 16384, "cc": "7.5", "index": 0},
      {"uuid": "GPU-53cb…", "pci": "00000000:AF:00.0", "name": "Quadro RTX 6000", "vram_mib": 24576, "cc": "7.5", "index": 1},
      {"uuid": "GPU-04ff…", "pci": "00000000:D8:00.0", "name": "Quadro RTX 6000", "vram_mib": 24576, "cc": "7.5", "index": 2}
    ]
  },
  "gpu_selection": ["GPU-53cb…", "GPU-04ff…"],
  "repo": { "path": "...", "tag": "v1.1.91", "commit": "ecda34a", "version": "1.1.91", "dirty": false },
  "toolchain": { "cuda": "13.1", "driver": "595.99.02", "archs": "75", "built": ["maya-ds4"] },
  "model": { "setup_id": "gguf-q8", "path": "...", "size_gb": 467.0 },
  "server": { "port": 8080, "pid": null, "url": "" },
  "last_error": null
}
```

**Ne jamais** décider qu'un build est valide à partir de ce fichier seul : revalider binaire, source hash et version.

### 5.4 Catalogue (`cache/catalog.json`)

Champs : `setup_id`, `family`, `label`, `size_gb`, `min_vram_gb`, `min_ram_gb`, `repo`, `gated`, `draft`, `vision_gb`, `notes`, **`maya_model`**, **`quant_flag`**.

Source : `tools/maya_quants.py` (importable seul : 18 `QUANTS` + 22 `OTHERS`), `maya.py:MODELS` (9 clés GLM), `docs/MODELS.md`. Embarqué à la compilation, rafraîchi après chaque mise à jour du dépôt.

### 5.5 Secrets

Ordre : `HF_TOKEN` env → Secret Service (`secret-tool`) → fichier 0600 → `~/.cache/huggingface/token`.

Règles : jamais en argv (visible dans `ps`), jamais dans les logs, redaction (`hf_…`, `Bearer …`, `api_key`), bouton *Tester* (`GET /api/whoami-v2`), bouton *Révoquer*.

### 5.6 Verrou

`~/.local/share/maya-studio/run/studio.lock`, `flock(LOCK_EX|LOCK_NB)`. Déjà pris → lire le PID, tenter le focus, sinon message. `--new-instance` pour les tests.

### 5.7 Bureau

`.desktop` avec `StartupWMClass=maya-studio`, icône hicolor, service systemd user optionnel, `Restart=on-failure`.

---

## 6. Premier lancement (ordre corrigé)

### 6.1 Étapes

1. **Accueil** — résumé de ce qui sera téléchargé, tailles, boutons *Continuer* / *Expert* / *Quitter*.
2. **Licences** — MIT de Maya, licences des modèles (certaines non commerciales).
3. **Matériel** — GPU, VRAM, CC, BAR1, RAM/NUMA, disques ROTA, CUDA, driver, `ulimit -l`, oomd. Verdict + *Exporter le rapport*.
4. **Emplacement du dépôt** — défaut XDG, ou adopter un dépôt existant.
5. **Clone** — `git clone --filter=blob:none` puis `git checkout <tag stable>` ; vérifier `VERSION` et `git fsck`.
6. **Toolchain** — paquets manquants, commande exacte, *Installer* (`pkexec`) ; CUDA/driver, matrice (§7.3), redémarrage si besoin.
7. **Token HF** — champ masqué, *Tester*, option « continuer sans token ».
8. **Dossier des modèles** — règle §6.3, espace libre, test d'écriture, avertissement HDD.
9. **Modèle** — catalogue filtré par le matériel, contexte, GPUs. **Toujours** passer explicitement le quant et le contexte.
10. **Installation** — **un seul appel `--setup`** (§6.4) : build + téléchargement + pack + config. Progression par étapes, pause/reprise.
11. **Démarrage + test** — `maya.sh --config …`, attente `/health` (timeout adapté), journal, diagnostic.
12. **Fin** — URL locale/LAN, *Ouvrir le chat*, *Réglages*, *Terminer*.

> **Changement clé** : il n'y a plus d'écran « Build » séparé. Le build est une phase de l'appel `--setup`, affichée dans le journal. `maya.py` choisit le modèle **avant** de compiler ; on ne peut pas compiler « tous les moteurs » d'abord.

### 6.2 Détection matérielle

- **GPU** : `nvidia-smi --query-gpu=index,name,memory.total,memory.used,compute_cap --format=csv,noheader,nounits`, recoupé avec `nvidia-smi -L` et `lspci -nn | grep -i nvidia` (cartes fantômes).
- **BAR1 / peer** : `nvidia-smi -i N -q`, `nvidia-smi topo -m`.
- **RAM/NUMA** : `/proc/meminfo`, `/sys/devices/system/node/node*/meminfo`.
- **Disques** : `lsblk -J -o NAME,ROTA,SIZE,MOUNTPOINT,FSTYPE`, exclure réseau.
- **CUDA** : `nvcc --version`, `CUDA_PATH`, `/usr/local/cuda*` ; **ne pas exporter `PATH`**.
- **Divers** : `ulimit -l`, `systemctl is-active systemd-oomd`, `gcc`, `cmake`, `ninja`, `git`, `python3 -m venv`.
- **Verdict** : `maya.sh --check --yes --plain --no-start </dev/null` (texte, exit 0) en complément, pas en remplacement.

### 6.3 Dossier des modèles

1. `~/IA/lm_modeles` (ou `$MAYA_MODELES`) s'il est inscriptible ;
2. plus grand montage local **non rotatif** avec `libre ≥ besoin × 1,15 + 20 Go` ;
3. plus grand montage local avec assez d'espace (même rotatif, averti) ;
4. `~/.local/share/maya-studio/models`.

Vérifier : écriture réelle (1 Mo), gros fichiers, quota, espace après téléchargement, chemin sans espaces si possible. Déplacement : `rsync -a --info=progress2` + mise à jour du `--pack` avec sauvegarde.

### 6.4 L'appel `--setup` unique

```bash
cd <repo>
./maya.sh --setup \
  --model <maya-id> [--ds4-quant <q> | --mm3-quant <q> | --hy4-quant <q>] \
  --models-dir <dir> --context <ctx> --gpus <liste> \
  --download-model --no-start --yes --plain
```

- fait : choix du modèle → `tools_step` → **build** → **téléchargement** → pack → vision → **config** ;
- ne démarre pas (`--no-start`) ;
- ne pose aucune question (`--yes`) ; `--plain` évite le TUI ;
- progression : lignes `=== Step N: titre ===`, `[ok]`, `[!]`, `> commande` ;
- **toujours** passer le quant et le contexte : le défaut `--yes` pour DeepSeek est **UD-Q8 (467 Go)**.

### 6.5 Reprise

`state.json` après chaque étape. Au relancement : clone partiel → `git fetch` + `checkout` ; build interrompu → `ninja` reprend ; téléchargement → `.part` conservé.

---

## 7. Dépôt Maya

### 7.1 Clone

```bash
git clone --filter=blob:none https://github.com/mw00/project-maya.git <repo>
cd <repo>
git checkout v1.1.91          # tag stable ; HEAD détaché, c'est normal
```

- vérifier `VERSION` (`tr -d '\r'` par prudence) ;
- `git fsck --no-progress` (OK sur un clone partiel) ;
- refuser un dépôt sans `maya.sh` / `VERSION` ;
- dossier existant et dépôt valide → **adoption**, pas de clone.

### 7.2 Mise à jour

```bash
git fetch --tags --prune
git describe --tags --always          # version locale
git checkout <nouveau-tag>            # PAS de git pull (HEAD détaché)
```

Puis :

1. comparer `VERSION` et le changelog ;
2. arrêter le serveur s'il tourne ;
3. vérifier les modifications locales (`git status --porcelain`) ; stash sécurisé seulement si nécessaire (comparer `refs/stash` avant/après) ;
4. au démarrage suivant, `refresh_engine` recompile **ce qui a changé** ;
5. valider les drapeaux des configs contre les nouveaux `--help` ;
6. réécrire `lib_dirs` si CUDA a changé ;
7. test `/health` ; rollback si échec.

> `git pull --ff-only` **échoue** sur un tag détaché : testé. Ne pas le remettre.

### 7.3 Rollback

- `backups/repo/<tag>/` : patch local, liste des moteurs, `state.json` ;
- `git checkout <tag précédent>` puis démarrage (rebuild incrémental) ;
- configs d'avant migration dans `backups/configs/<date>/` ;
- bouton « Revenir à la version précédente ».

### 7.4 Géré vs utilisateur

- `managed: true` : fetch/checkout autorisés, jamais `reset --hard` sans confirmation ;
- `managed: false` : lecture seule, avertir quand une mise à jour existe ;
- ne jamais supprimer un fichier non suivi.

---

## 8. Toolchain et compilation (Ubuntu 26.04)

### 8.1 Dépendances

```
git curl ca-certificates jq build-essential cmake ninja-build
python3 python3-venv python3-pip pciutils libsecret-tools
nvidia-driver-595-open      (déjà là sur 26.04)
cuda-toolkit-13-1           (dépôt NVIDIA ubuntu2604)
```

### 8.2 Installation

- **détecter d'abord** : `maya.sh --check` ; ne rien installer s'il passe ;
- **apt** : construire la liste exacte, l'afficher, puis
  `pkexec env DEBIAN_FRONTEND=noninteractive apt-get install -y <liste>` ;
- journaliser la sortie ; ne jamais installer sans afficher la commande ;
- `pkexec` exige un agent polkit graphique (présent sous GNOME ; **échoue en SSH**) : le dire.

### 8.2.1 Application des corrections (P5)

`maya-studio --toolchain` liste les corrections ; `--fix <clé> [--dry-run]` les applique :
`packages` (apt), `cuda` (dépôt NVIDIA + toolkit), `driver` (`ubuntu-drivers`, **redémarrage**
→ état `NEEDS_REBOOT`), `memlock` (`/etc/security/limits.d/99-maya.conf`, **reconnexion**),
`oomd` (arrêt, optionnel et non persistant). Les commandes exactes sont affichées avant
exécution ; `pkexec` ouvre le dialogue polkit.

### 8.3 CUDA et driver : la matrice

| Ubuntu | Driver par défaut | CUDA max avec ce driver | CUDA recommandé |
| --- | --- | --- | --- |
| 22.04 | 535/550 | 12.4 | 12.4 |
| 24.04 | 550 (typique) | 12.4 | 12.4, ou 13.x + driver ≥ 590 |
| **26.04** | **595** | **13.x** | **13.1** |

Règles :

- CUDA 13.1 exige **driver ≥ 590.44.01** (CUDA 13.x : compatibilité mineure ≥ 580) ;
- CC < 7.5 (Pascal, Volta) → **CUDA 12.x obligatoire** (13.x a supprimé ces architectures) ;
- `nvcc` absent mais `/usr/local/cuda*` présent → ne pas exporter `PATH`, `maya.py` trouve ;
- driver trop ancien → soit toolkit plus ancien, soit dépôt NVIDIA + `cuda-drivers`.

Installation CUDA (26.04) :

```bash
wget https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2604/x86_64/cuda-keyring_1.1-1_all.deb
pkexec dpkg -i cuda-keyring_1.1-1_all.deb
pkexec apt-get update
pkexec apt-get install -y cuda-toolkit-13-1
```

≈ 4,8 Go installés. Vérifier ensuite `nvidia-smi` (driver) et `nvcc --version`.

### 8.4 Build

- `--setup` compile ; `refresh_engine` recompile au démarrage après une mise à jour (`git fetch` + `checkout`) ;
- `--setup --rebuild` force la recompilation du modèle choisi + moteurs déjà utilisés ;
- parallélisme : `min(nproc, 32)` ; option « limiter à N » ;
- progression : parsing de `[N/M]` et du journal ;
- pause/reprise : `ninja` reprend seul ;
- surveiller température GPU et RAM ;
- à la fin : binaire présent, exécutable, plus récent que `VERSION`.

Estimation (ordre de grandeur) : 20–60 min sur un 16 cœurs, davantage sur un 4 cœurs ; le premier build télécharge llama.cpp (commit épinglé).

### 8.5 Vérification post-build

- `build/<moteur> --help` : drapeaux attendus (sauf hy4/ik2, court-circuités) ;
- `--report` : `ldd` sans « not found », packs, flags ;
- démarrage réel avec timeout + `GET /health` ;
- petit test sans GPU si possible (`--pack-info` n'existe pas : ne pas l'inventer).

### 8.6 Échecs courants

| Symptôme | Cause | Action |
| --- | --- | --- |
| `nvcc is not installed` alors que CUDA est là | `PATH`/environnement | relancer le check, ne pas exporter `PATH` |
| `unknown option --xxx` | config d'une autre version | retirer le drapeau, montrer le diff |
| `the engine exited before it was ready` | drapeau, VRAM, RAM, port | lire le log, réduire le contexte |
| `ninja: build stopped: interrupted` | cgroup tué | relancer en `systemd-run --user` |
| OOM au chargement | Engram + experts > RAM | baisser `SLOT_RAM_GB`, contexte, `DS4_ENGRAM_RAM=0` |
| carte occupée | autre serveur/ComfyUI | arrêter, changer de port, exclure la carte |

---

## 9. Modèles, token, dossier

### 9.1 Catalogue

- source : `tools/maya_quants.py` + `maya.py:MODELS` + `docs/MODELS.md` ;
- 55 entrées, 8 familles (v1.2.0 : Qwen4-35B-A3B) ; embarquer, rafraîchir après chaque mise à jour ;
- filtrer par matériel, laisser « afficher tout ».

### 9.2 Mapping catalogue → CLI (obligatoire)

| Catalogue v1 | `--model` | Quant |
| --- | --- | --- |
| `gguf-q8` | `DeepSeek-V4.1-Flash-1017` | `--ds4-quant gguf-q8` |
| `deepseek-maya-xs` | `deepseek-maya-xs` | — |
| `deepseek-maya-s` | `deepseek-maya-s` | — |
| `glm-maya-s` | `glm-maya-s` | — |
| `glm-maya-xs` | `glm-maya-xs` | — |
| `Maya-S-v2-IQ2_XXS` | `Maya-S-v2-IQ2_XXS` | — |
| `minimax-maya-xs` | `minimax-maya-xs` | — |
| `hy4-flash-maya-xs` | `hy4-flash-maya-xs` | — |
| `inkling-2-mini` | `inkling-2-mini` | — |
| `ling-3.2-air-maya-s` | `ling-3.2-air-maya-s` | — |
| `cyber-frost` | `cyber-frost` | — |

Règle : `compat.py` refuse toute entrée sans mapping ; test unitaire sur les 55.

### 9.3 Token HF

Champ masqué, *Tester* / *Enregistrer* / *Supprimer*, lien de création ; keyring puis 0600 ; passage par environnement ; `HF_ENDPOINT`, `HF_HOME`, proxy ; erreurs 401/403/404/quota ; journaliser `whoami`, jamais le token.

### 9.4 Téléchargement

Deux voies :

1. **catalogue** → `--setup --download-model` (recommandé : SHA, drafters, vision, pack) ;
2. **dépôt HF quelconque** → listing API + `hf download` avec reprise.

Suivi : taille sur disque, débit, ETA, espace **avant**, `.part` conservés, vérification finale.

### 9.5 Après téléchargement

- config écrite par le setup ; proposer « optimum Studio » ou garder ;
- test de démarrage avec timeout + `/health` ;
- si ça ne tient pas : VRAM/RAM manquante + alternative plus petite.

### 9.6 Nettoyage

Lister, supprimer (fichiers + pack + config + `installer`), quota optionnel, ne jamais supprimer un modèle utilisé sans le dire.

---

## 10. Mises à jour

### 10.1 Maya (dépôt + moteurs)

Déclencheurs : au lancement, menu, timer systemd optionnel.

1. `git fetch --tags --prune` ; comparer `VERSION` ;
2. afficher les nouveautés ;
3. snapshot (`state.json`, configs, patch) ;
4. **arrêter le serveur** ;
5. `git checkout <tag>` (pas `pull`) ;
6. rebuild incrémental au démarrage suivant ;
7. valider les drapeaux, migrer les configs, réécrire `lib_dirs` ;
8. test `/health` ; rollback si échec.

### 10.2 Maya Studio (binaire)

- manifeste JSON : `{version, url, sha256, min_maya, notes, channel}` ;
- SHA256 vérifié ; signature (minisign/cosign) en **P7**, pas avant ;
- téléchargement dans `backups/studio/<version>/`, remplacement **atomique** ;
- conserver N-1 et N-2 ; relance proposée ; rollback si le nouveau binaire ne démarre pas ;
- canaux `stable` / `beta` ; `--no-self-update`.

### 10.3 Hors ligne

- `--export-bundle <dir>` : **clone complet** (`--no-filter`) pour le `git bundle`, `.deb` mis en cache, manifeste des modèles ;
- `--import-bundle <dir>` : installe sans réseau ;
- checksums du bundle.

> Un `git bundle` depuis un clone `--filter=blob:none` est **incomplet** : le préciser et refuser.

---

## 11. Configuration, profils, presets

- **Profils** : un fichier par machine/modèle, exportable, sans chemins absolus.
- **Presets** : `optimum-vitesse`, `equilibre`, `economie-vram`, `exactitude`, `turbo` (averti).
- **Migration** : `schema_version`, sauvegarde, validation des drapeaux, `.orig` + `.bak-gui-*`.
- **Import v1** : reprendre `maya-*.json`, lire `installer`, ne pas réécrire sans demande.
- **Export** : `--export-settings` (sans secrets), `--export-diagnostics` (zip).

---

## 12. Sécurité

- moindre privilège ; `pkexec` affiché ;
- secrets : keyring/0600, redaction, jamais argv ;
- téléchargements HTTPS, SHA256 quand disponible ;
- dépôt : `checkout` de tags, jamais `reset --hard` silencieux, vérifier l'URL du remote ;
- serveur : clé API générée (`secrets.token_urlsafe(24)`) si écoute `0.0.0.0`, avertissement LAN ;
- mises à jour : SHA256, remplacement atomique, rollback ;
- logs : rotation, 0600, aucun secret.

---

## 13. UX (sélection)

1. Assistant avec reprise et mode expert.
2. Rapport de diagnostic exportable (`--report` + zip).
3. Benchmark (`--bench`, `--compare`) avec export CSV.
4. Cartographie matérielle (NUMA, PCIe, BAR1, peer) et recommandation de placement.
5. Détection des cartes fantômes avant de conclure à un changement.
6. Multi-instance (ports et cartes disjoints).
7. Service systemd user + démarrage au login.
8. Icône de zone de notification, notifications bureau.
9. CLI headless (`--detect`, `--bootstrap`, `--status`, `--update`).
10. Pause/reprise et limitation de débit.
11. Miroir HF, proxy, cache.
12. Vérification d'espace avant chaque téléchargement.
13. Avertissement HDD.
14. Surveillance thermique avant benchmark.
15. Rollback en un clic.
16. Profils machine import/export.
17. Mode portable (`--portable`).
18. i18n FR puis EN ; thème clair/sombre ; accessibilité.
19. Journal avec recherche, filtres, export.
20. Nettoyage automatique (logs, backups, slots).
21. Vérification d'intégrité du pack avant lancement.
22. Assistant de migration quand un flag disparaît.
23. Mode « ne pas déranger ».

---

## 14. Arborescence cible du code

```
maya-studio/
├── pyproject.toml
├── README.md
├── PLAN-MAYA-STUDIO-2.md
├── ANALYSE-PLAN-MAYA-STUDIO-2.md
├── src/maya_studio/
│   ├── __init__.py
│   ├── main.py                 # Qt + argparse
│   ├── cli.py                  # --detect, --bootstrap, --status, --update
│   ├── core/
│   │   ├── hardware.py
│   │   ├── settings.py
│   │   ├── secrets.py
│   │   ├── state.py
│   │   ├── repo.py
│   │   ├── toolchain.py
│   │   ├── models.py
│   │   ├── hfclient.py
│   │   ├── maya_config.py
│   │   ├── process.py
│   │   ├── updater.py
│   │   ├── diagnostics.py
│   │   ├── compat.py           # mapping ids + drapeaux
│   │   └── probe.py            # --check, parsing du journal
│   ├── ui/
│   │   ├── theme.py
│   │   ├── widgets.py
│   │   ├── wizard.py
│   │   ├── main_window.py
│   │   └── dialogs.py
│   └── resources/
│       ├── catalog.json
│       ├── settings.schema.json
│       ├── icon.png
│       └── maya-studio.desktop
├── tests/
│   ├── test_settings_migration.py
│   ├── test_repo_update.py
│   ├── test_catalog_mapping.py
│   ├── test_secrets.py
│   ├── test_bootstrap_state.py
│   └── test_probe_parsing.py
├── packaging/
│   ├── maya-studio.spec
│   ├── build-deb.sh
│   ├── build-onedir.sh
│   ├── build-appimage.sh
│   └── maya-studio.service
└── tools/
    ├── shots.py
    └── make_icon.py
```

---

## 15. Schémas de données

### 15.1 Manifeste de mise à jour

```json
{
  "schema": 1,
  "channel": "stable",
  "version": "2.0.0",
  "released_at": "2026-12-15T12:00:00Z",
  "min_maya": "1.1.91",
  "url": "https://github.com/vingaut/maya-studio/releases/download/v2.0.0/maya-studio_2.0.0_amd64.deb",
  "sha256": "…",
  "notes": "Premier bootstrap autonome."
}
```

### 15.2 Bundle hors ligne

```json
{
  "schema": 1,
  "created_at": "…",
  "maya": { "version": "1.1.91", "bundle": "project-maya.bundle", "commit": "ecda34a", "full_clone": true },
  "packages": ["build-essential", "cmake", "ninja-build", "python3-venv"],
  "debs": ["…"],
  "models": [{ "setup_id": "hy4-flash-maya-xs", "files": ["…"], "sha256": { "…": "…" } }]
}
```

---

## 16. Plan par phases

| Phase | Livrable | Critère de sortie | Est. |
| --- | --- | --- | --- |
| **P0 — Socle** | package, `pyproject`, XDG, settings/state, `compat.py`, **`gpus.py` (identité UUID + résolution)**, tests | `pip install -e .`, `pytest` vert, `--detect` JSON stable | 3–4 j |
| **P1 — Détection** | `hardware.py`, `repo.py`, `probe.py`, `--detect` | JSON stable sur cette machine et sur dépôt absent | 2–3 j |
| **P2 — Bootstrap headless** | orchestration `--setup`, suivi de journal, reprise | clone + setup d'un petit modèle + config, sans UI | 4–5 j |
| **P3 — Serveur** | lancement, arrêt, `/health`, logs, port, clé API | `--start` / `--status` / `--stop` propres | 2 j |
| **P4 — Assistant Qt** | écrans, reprise, mode expert, migration v1 | parcours complet sur 26.04 | 5–7 j |
| **P5 — Toolchain** | apt/pkexec, CUDA/driver, `limits.d`, oomd | installation réelle sur 26.04 | 3–4 j |
| **P6 — Modèles/HF** | catalogue, token, téléchargement, espace | petit modèle + `/health` | 3–4 j |
| **P7 — Mises à jour** | dépôt + rollback ; binaire signé | update + rollback testés | 3 j |
| **P8 — Empaquetage** | `.deb`, onedir, AppImage optionnelle, `.desktop`, service | 26.04 | 3 j |
| **P9 — Finitions** | diagnostics, bench, i18n, thème | rapport exportable, bench reproductible | 3 j |

Total réaliste : **28–35 jours** à temps partiel.

---

## 17. Tests et matrice d'acceptation (26.04)

| Scénario | Attendu |
| --- | --- |
| 26.04 fraîche, driver 595, réseau | assistant → clone → CUDA → setup → `/health` |
| Sans CUDA | détection, guide, bouton revérifier, pas de crash |
| Sans driver | message clair, installation, redémarrage |
| Driver < 590 avec CUDA 13.1 | refus expliqué, proposition CUDA 12.4 |
| Dépôt existant compilé | adoption, aucune recompilation inutile |
| Installation v1 | migration, modèles conservés |
| Pas de réseau | étapes faites OK, réseau avec message et réessai |
| Token invalide | 401 expliqué, non loggé |
| Dépôt gated | 403 expliqué |
| Disque plein | refus avant téléchargement |
| Deux instances | verrou |
| Build interrompu | reprise `ninja` |
| Update avec flag supprimé | détection, migration, rollback |
| Binaire corrompu | SHA refusé, ancien conservé |
| Arrêt pendant chargement | pas de moteur orphelin |
| Sans keyring | fallback 0600 |
| Ajout d'un GPU | détecté, proposé, `--gpus` recalculé |
| Retrait d'un GPU | retiré, averti, pas de crash |
| Réordonnancement | mêmes UUID, nouveaux index, `--gpus` réécrit |

---

## 18. Pièges connus (corrigés)

1. **`git pull` sur tag détaché échoue** → `git fetch` + `checkout`.
2. **`--rebuild`** ne compile pas tous les moteurs.
3. **`--yes`** prend UD-Q8 pour DeepSeek → toujours passer le quant.
4. **Ids catalogue ≠ ids CLI** → `compat.py`.
5. **Drapeaux par famille** : `--reserve-mib` (ds4), `--reserve-gb` (mm3/hy4), `--vram-reserve-mib` (glm) ; `--tp` (ds4/mm3), `--threads` (ds4) ; `--gpus` = nombre pour ik2.
6. **`maya-hy4` et `maya-ik2` n'ont pas de `--help`** → court-circuiter.
7. **Flags qui changent entre versions** → valider chaque config après update.
8. **BAR1/peer** : `DS4_AR_P2P` exige ≥ 1 Go de BAR1 par carte ; sinon `MAYA_DS4_HIP_PEER_AR=auto` ou `MAYA_DS4_PEER_VMM=1`.
9. **Cartes fantômes** : recouper `nvidia-smi` et `lspci` ; le matériel change.
10. **`ulimit -l`** : `limits.d` exige une **nouvelle session**.
11. **systemd-oomd** : peut tuer un chargement de 500 Go ; stop non persistant, préférer un drop-in.
12. **HDD** : lectures aléatoires d'experts coûteuses.
13. **Cgroup** : lancer les charges longues sous `systemd-run --user --scope`.
14. **PyInstaller** : onefile extrait dans `/tmp` (noexec possible) ; préférer onedir.
15. **AppImage** : `libfuse2` absent sur 24.04+ (vérifié sur 26.04) ; glibc 2.43 sur 26.04 → binaire non portable vers 24.04.
16. **Secrets** : jamais argv ; `HF_TOKEN` dans l'environnement du seul sous-processus.
17. **`--check`** est la sonde sûre : ne compile, ne télécharge, ne lance rien.
18. **Ne pas exporter `PATH` CUDA** : `maya.py` trouve le toolkit.
19. **Port** : vérifier avant un long chargement.
20. **Serveur en cours** : ne jamais l'arrêter sans confirmation.
21. **`lib_dirs`** dans les configs pointent vers une version de CUDA → réécrire après changement.
22. **Clone partiel + bundle** : `git bundle` incomplet ; clone complet requis.
23. **`--diag`, `--plan`, `--maj`, `--safe` n'existent pas**.
24. **`VERSION`** : `\r` historique, corrigé depuis ~1.1.5x ; garder `tr` par prudence.
25. **Index GPU instables** : ajouter/retirer une carte décale les index `nvidia-smi`. Toujours stocker et résoudre des **UUID**, jamais des index ; convertir les configs v1 (`gpu: [1,2]`) une seule fois.

---

## 19. Commandes utiles

```bash
# Détection
nvidia-smi --query-gpu=index,name,memory.total,memory.used,compute_cap --format=csv,noheader,nounits
nvidia-smi topo -m
lsblk -J -o NAME,ROTA,SIZE,MOUNTPOINT,FSTYPE
ulimit -l
systemctl is-active systemd-oomd

# Sonde Maya (sûre)
cd <repo> && ./maya.sh --check --yes --plain --no-start </dev/null

# Clone
git clone --filter=blob:none https://github.com/mw00/project-maya.git <repo>
cd <repo> && git checkout v1.1.91 && git fsck --no-progress

# Mise à jour (pas de git pull)
git fetch --tags --prune && git checkout <tag>

# Setup complet (build + download + config), sans démarrer
./maya.sh --setup --model <maya-id> [--ds4-quant q] \
  --models-dir <dir> --context <ctx> --gpus <liste> \
  --download-model --no-start --yes --plain

# Lancement
./maya.sh --config maya-ds4.json --gpus 1,2 --host 0.0.0.0 --port 8080 --plain

# Diagnostic / bench
./maya.sh --report
./maya.sh --bench

# Santé
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/v1/models
```

Service systemd user :

```ini
[Unit]
Description=Maya Studio (Project Maya)
After=network-online.target

[Service]
Type=simple
ExecStart=%h/.local/bin/maya-studio --headless --config %h/.local/share/maya-studio/repo/maya-ds4.json
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

---

## 20. Décisions

| # | Décision | Choix |
| --- | --- | --- |
| 1 | Cible | **Ubuntu 26.04 LTS** (24.04 en second, build séparé) |
| 2 | Distribution | **`.deb` + tarball onedir** ; AppImage optionnelle |
| 3 | Dépôt par défaut | `~/.local/share/maya-studio/repo` ; adopter l'existant |
| 4 | CUDA | **13.1** sur 26.04 (driver 595) ; 12.4 si driver < 590 |
| 5 | Token | keyring + fallback 0600, jamais bloquant |
| 6 | Auto-update | vérifier au démarrage, installer sur clic ; signature en P7 |
| 7 | Canal | tags stables par défaut |
| 8 | i18n | `tr()` + FR en v2.0, EN en v2.1 |
| 9 | Télémétrie | aucune |
| 10 | Licence | MIT, mention des licences modèles |

---

## 21. Reprise rapide (future session)

- Lire ce document, puis `ANALYSE-PLAN-MAYA-STUDIO-2.md`.
- Vérifier : `git -C ~/IA/project-maya describe --tags`, `VERSION`, binaires.
- Vérifier le distant : `git ls-remote --tags https://github.com/mw00/project-maya.git | tail`.
- Lancer la v1 : `~/Apps/maya-gui/dist/maya-studio`.
- Tests hors écran : `QT_QPA_PLATFORM=offscreen .venv/bin/python tools/shots.py /tmp/shots`.
- Base de P0 : `core.py`, `params.py`, `runner.py`, `hf.py`, `ui/`.
- Ne pas oublier les pièges du §18, en particulier : `git pull` détaché, `--rebuild`, `--yes` + UD-Q8, mapping des ids, CUDA/driver, `ulimit -l`, oomd, HDD.

---

## Annexe A — Corrections apportées (traçabilité)

| # | v2.0 | v2.1 | Preuve |
| --- | --- | --- | --- |
| 1 | `--diag` | `--report` | absent de `maya.py` 1.1.89 et 1.1.91 |
| 2 | `--plan` | `--check` + démarrage réel | absent |
| 3 | `--maj` | retiré | absent |
| 4 | `--safe` | `--context` / `--force-fit` | absent |
| 5 | `VERSION` `\r` | historique | `1.1.89\n`, `1.1.91\n` ; `1.1.50` avait `\r\n` |
| 6 | `git pull` | `fetch` + `checkout` | testé : échec HEAD détaché |
| 7 | `--rebuild` = tous | modèle + moteurs utilisés | `engines_in_use()` |
| 8 | build avant modèle | modèle d'abord | `set_up()` |
| 9 | `--model <id>` | mapping | argparse : ids différents |
| 10 | 4 GPU | 3 GPU | `nvidia-smi` ; journal 5/11 : 4 cartes |
| 11 | 250–400 Mo | 82 Mo | clone mesuré |
| 12 | 32 entrées | 33 | `_CATALOG` |
| 13 | tests existants | aucun | pas de dossier `tests/` |
| 14 | 99 Mo / 1,5–2,5 s | 103,4 Mo / 3,6 s | mesuré |
| 15 | `inkling-2-mini-maya-l` | `inkling-2-mini` | liste argparse |
| 16 | `ubuntu-drivers` | matrice driver/CUDA | CUDA 13.1 ≥ 590.44.01 |
| 17 | critère « VM vierge » | session guidée + reboot | analyse §5 |
| 18 | Ubuntu générique | 26.04 | décision |

## Annexe B — Ce qui n'est pas possible tel qu'écrit

1. Zéro-touch sans root (driver, CUDA, apt).
2. CUDA 13.1 automatique sur 24.04 avec le driver 550.
3. AppImage universelle sans `libfuse2` ni build sur la plus vieille glibc.
4. Auto-update signée sans infrastructure de clés (P7).
5. i18n complet dès P0.
6. Bundle hors ligne avec seulement une liste de paquets.
7. `git bundle` depuis un clone partiel.
8. Build « tous les moteurs » en une commande.
