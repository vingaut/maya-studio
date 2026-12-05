# Changelog

## 2.0.0.dev0 — 5 décembre 2026

### Project Maya v1.2.0

- **Qwen4-35B-A3B** (`qwen4moe`, moteur `maya-qwen4moe`) : 22 quants unsloth, ids
  `qwen4-ud-…` acceptés par `--model` ; `--qwen4moe-quant` aussi reconnu.
- **Qwen3.8-Flash-Next** de base (`qwen-ud-iq2_xs`) devient installable.
- Catalogue : **55 modèles, 8 familles**. `compat.ENGINE_TARGETS` inclut `maya-qwen4moe`.

### P4 — interface graphique

- 7 onglets : Matériel, Dépôt, Toolchain, Modèle, Installation, Serveur, Réglages.
- Sélection GPU par UUID (auto ou épinglée), avertissements d'ajout/retrait.
- Découverte du dépôt `~/IA/project-maya` et des modèles `~/IA/lm_modeles` au premier lancement.
- Modèle : 55 entrées, filtre famille/espace, contexte, commande `--setup` prévisualisée,
  token HF (test `whoami`, enregistrement keyring, import `hf auth` explicite).
- Installation : plan, bootstrap en worker, journal en direct, pas de démarrage implicite.
- Serveur : config, port, `/health`, start/stop, refus si le port est déjà occupé.
- Workers Qt pour toutes les opérations longues ; capture hors écran pour les tests.

### P5 — toolchain

- Plan de corrections : `packages`, `cuda`, `driver`, `memlock`, `oomd`.
- `--fix <clé> [--dry-run]` ; `pkexec` en streaming (sortie dans le journal).
- CUDA : `cuda-keyring` du dépôt `ubuntu<version>` + `cuda-toolkit-X-Y`.
- Driver : `ubuntu-drivers devices` parsé, paquet recommandé, état `NEEDS_REBOOT`.
- `limits.d/99-maya.conf` (memlock) avec reconnexion ; `systemd-oomd` arrêt optionnel.
- UI : tableau « Corrections » avec bouton *Appliquer* par correction.
- Fermeture/capture : attente des workers Qt pour éviter un `abort`.

### P7 — mises à jour

- `updater.py` : manifeste JSON (`version`, `url`, `sha256`, `channel`, `min_maya`, `notes`),
  vérification SHA256, téléchargement avec reprise (`.part`).
- Installation atomique du binaire onedir : `versions/<version>/`, bascule du lien `current`
  par `os.replace`, `~/.local/bin/maya-studio`, conservation N-1/N-2, rollback.
- `--check-updates`, `--update-repo`, `--update-studio`, `--rollback-studio --to`.
- UI : carte « Mises à jour » dans Réglages (vérification au démarrage, progression,
  installation, rollback), refus si installation `.deb`.
- Signature minisign : hook `verify_signature` et `--require-signature` ; le manifeste publié
  n'est pas signé (pas de clé configurée), SHA256 sur HTTPS fait foi.

### P8 — empaquetage

- onedir **177 Mo** (PySide6 inclus), `.deb` **55 Mo** (`/opt/maya-studio`, `/usr/bin`,
  `.desktop`, service systemd utilisateur, icône).
- Scan anti-secret du binaire et du paquet : aucun token.

## 2.0.0.dev0 — 3 décembre 2026

### P0 — Socle

- package `maya_studio`, `pyproject.toml`, répertoires XDG, écriture atomique.
- **identité des GPU par UUID** : `GpuSet.resolve`, `diff`, migration des sélections par index.
- `settings.json` (schéma 2, migration v1), `state.json` (machine à états).
- catalogue 33 modèles / 7 familles, mapping catalogue → CLI `maya.py`.
- token HF : keyring, fallback 0600, jamais en argv.
- CLI `--detect`, `--startup`, `--status`, `--report` ; UI minimale PySide6.

### P1 — Détection

- `repo.py` : adoption, clone `--filter=blob:none`, `fetch` + `checkout` (jamais `git pull`),
  rollback, garde-fou sur les modifications locales.
- `toolchain.py` : paquets, CUDA, driver, matrice driver ↔ CUDA, commande `pkexec`.
- `probe.py` : `maya.sh --check`, parsing des GPU, CUDA, driver, RAM, avertissements, verdict.

### P2 — Bootstrap headless

- `bootstrap.py` : dépôt → sonde → **un seul `--setup`** (build + téléchargement + config) →
  lecture de la config → démarrage optionnel.
- `--dry-run`, reprise par `state.json`, journal des étapes.

### P3 — Serveur

- `process.py` : groupe de processus (`setsid`), sortie en flux, SIGTERM puis SIGKILL.
- `server.py` : commande `maya.sh --config … --gpus …`, `/health`, attente, start/stop.
- `--start`, `--stop`, `--health`.

### Sécurité

- token HF **jamais** versionné ni embarqué : aucune valeur par défaut, lecture de
  `~/.cache/huggingface/token` uniquement via `--import-hf-token`.
- `security.py` + `scripts/check_no_secrets.py` + test `test_repo_has_no_secrets`.
- spec PyInstaller avec `datas=[]` ; le build scanne le binaire produit.
- `SECURITY.md`, `.gitignore` durci, CI qui échoue sur un secret.

### Tests

- 103 tests : GPU (décalage d'index, ajout/retrait), dépôt, toolchain, sonde, processus,
  serveur, bootstrap avec un faux `maya.sh`, secrets.
