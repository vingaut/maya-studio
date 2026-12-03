# Changelog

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
