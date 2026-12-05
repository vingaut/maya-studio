# Maya Studio

Bootstrap et interface de lancement pour [Project Maya](https://github.com/mw00/project-maya).

Maya Studio installe, configure et lance Maya sur une machine Ubuntu : détection du matériel,
clone du dépôt, toolchain CUDA, choix et téléchargement du modèle, écriture de la config,
démarrage du serveur et vérification de `/health`.

![Maya Studio — onglet Matériel](docs/screenshot.png)

[Dépôt GitHub](https://github.com/vingaut/maya-studio) · [Dernière release](https://github.com/vingaut/maya-studio/releases/latest)

> **État : P0 à P5, P7 et P8.** Le noyau, la détection matérielle dynamique, le dépôt, la
> toolchain, la sonde `--check`, le bootstrap headless, le serveur (`/health`, start/stop),
> l'interface graphique (7 onglets), les corrections toolchain et les mises à jour SHA256 sont
> livrés. Le binaire onedir (177 Mo) et le `.deb` (55 Mo) sont construits et scannés. P6
> (téléchargement guidé) n'est pas branché ; P9 (finitions) reste à faire.

## Le principe qui compte : les GPU ne sont pas figés

Le nombre et l'ordre des cartes changent (ajout, retrait, remplacement). `nvidia-smi` énumère les
GPU par bus PCI : **ajouter une carte décale les index**. Maya Studio ne stocke donc jamais
`--gpus 1,2` ; il stocke des **UUID** (`GPU-…`) et les résout en index à chaque démarrage.

| Événement | Comportement |
| --- | --- |
| Ajout d'une carte | détectée, proposée ; `--gpus` recalculé |
| Retrait | UUID absent → carte retirée, avertissement, pas de crash |
| Réordonnancement | mêmes UUID, nouveaux index → `--gpus` réécrit silencieusement |
| Remplacement | retrait + ajout |
| Plus aucune carte | blocage avec message clair |

Le `--gpus` passé à `maya.sh` est **toujours** généré depuis la sélection résolue, jamais recopié
d'une config.

## Token Hugging Face

Le token n'est **jamais** versionné et **jamais** embarqué dans le binaire :

- aucune valeur par défaut dans le code ;
- sources, dans l'ordre : `HF_TOKEN` (environnement), GNOME Keyring, fichier 0600 ;
- le token de `hf auth login` n'est lu que sur demande explicite : `maya-studio --import-hf-token` ;
- jamais en argument de commande, masqué dans les rapports ;
- `.gitignore`, `tests/test_no_secrets.py`, `scripts/check_no_secrets.py` et le build PyInstaller
  (`datas=[]` + scan du binaire) empêchent toute fuite.

Voir [SECURITY.md](SECURITY.md).

## Installation

Depuis la [release](https://github.com/vingaut/maya-studio/releases/latest) :

```bash
sudo dpkg -i maya-studio_<version>_amd64.deb
maya-studio --gui
```

Ou depuis les sources :

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# interface graphique (optionnelle)
.venv/bin/pip install -e ".[gui]"
```

## Utilisation

```bash
# Matériel, GPU, CUDA (lecture seule)
maya-studio --detect
maya-studio --startup          # détecte, compare au dernier état, enregistre
maya-studio --status

# Toolchain
maya-studio --toolchain        # paquets, CUDA, driver, corrections proposées
maya-studio --toolchain --fix packages --dry-run
maya-studio --toolchain --fix packages        # pkexec apt-get
maya-studio --toolchain --fix cuda            # dépôt NVIDIA + cuda-toolkit
maya-studio --toolchain --fix driver          # ubuntu-drivers, redémarrage requis
maya-studio --toolchain --fix memlock         # limits.d, reconnexion requise
maya-studio --toolchain --fix oomd            # arrêt (non persistant)

# Dépôt et sonde
maya-studio --probe --repo ~/IA/project-maya
maya-studio --catalog

# Bootstrap headless (clone/adoption → check → setup → config)
maya-studio --bootstrap --model glm-maya-xs --dry-run
maya-studio --bootstrap --model glm-maya-xs --context 131072

# Serveur
maya-studio --start --config ~/IA/project-maya/maya-ds4.json
maya-studio --health
maya-studio --stop

# Rapport / interface
maya-studio --report /tmp/maya-report.zip
maya-studio --gui
```

`--bootstrap` exige `--model` : l'id du catalogue (`--catalog`). Le setup reçoit toujours
explicitement le quant et le contexte — les défauts de `--yes` sont dangereux (DeepSeek = UD-Q8,
467 Go).

## Ce que fait le bootstrap

```
repo    : adopte le dépôt existant ou clone --filter=blob:none, checkout du tag
probe   : maya.sh --check --yes --plain  (ne compile, ne télécharge, ne lance rien)
setup   : maya.sh --setup --model … --download-model --no-start --yes --plain
          (build + téléchargement + pack + config, en un seul appel)
config  : lit la config maya-*.json écrite par le setup
start   : optionnel ; maya.sh --config … puis attente de /health
```

Chaque étape écrit `state.json` ; une interruption reprend sans tout refaire.

## Tests

```bash
.venv/bin/pytest
```

Les tests couvrent notamment le décalage d'index après ajout/retrait de GPU, la migration des
configs v1 (index → UUID), le clone/checkout/rollback, la toolchain, le parsing de `--check`,
le bootstrap avec un faux `maya.sh`, le serveur (`/health`), et l'absence de secret dans le dépôt.

## Mises à jour

```bash
maya-studio --check-updates          # dépôt + Studio
maya-studio --update-repo            # fetch + checkout du tag (rebuild au démarrage)
maya-studio --update-studio          # manifeste + SHA256 + bascule atomique
maya-studio --rollback-studio --to 2.0.0
```

Le Studio s'installe dans `~/.local/share/maya-studio/studio/versions/<version>/` ;
`current` est un lien symbolique basculé par `os.replace` (atomique), et
`~/.local/bin/maya-studio` pointe dessus. N-1 et N-2 sont conservés. Le manifeste est
`releases/latest/download/update-manifest.json` : SHA256 obligatoire, signature minisign
optionnelle (`--require-signature`). Une installation `.deb` n'est pas auto-modifiée :
elle se met à jour par `dpkg`/`apt`.

## Empaquetage

```bash
./packaging/build-onedir.sh     # dist/maya-studio/ (177 Mo) + scan anti-secret
./packaging/build-deb.sh        # dist/maya-studio_<version>_amd64.deb (55 Mo)
```

Le `.deb` installe `/opt/maya-studio`, `/usr/bin/maya-studio`, le `.desktop` et le service
systemd utilisateur. L'icône est embarquée ; aucun fichier de configuration n'est copié.

## Interface

Sept onglets : **Matériel** (GPU par UUID, sélection auto ou épinglée), **Dépôt** (adoption,
clone, fetch, mise à jour, rollback), **Toolchain** (paquets, CUDA/driver, `pkexec`),
**Modèle** (55 modèles, filtre famille/espace, contexte, token HF), **Installation** (plan,
bootstrap, journal), **Serveur** (config, port, `/health`, start/stop, garde-fou port occupé),
**Réglages** (chemins, port, rapport).

## Arborescence

```
src/maya_studio/
├── paths.py          répertoires XDG
├── util.py           écriture atomique, JSON, merge
├── security.py       détection de secrets (dépôt, binaires)
├── cli.py            --detect, --toolchain, --probe, --bootstrap, --start, --stop, --health…
├── core/
│   ├── gpus.py       identité UUID, sélection, diff
│   ├── hardware.py   nvidia-smi, CUDA, RAM, disques, oomd
│   ├── settings.py   settings.json, schéma, migration
│   ├── state.py      machine à états, snapshot matériel
│   ├── startup.py    détection + diff + résolution à chaque démarrage
│   ├── catalog.py    55 modèles, 8 familles (v1.2.0)
│   ├── compat.py     catalogue → CLI Maya, détection de drapeaux
│   ├── repo.py       clone, adoption, fetch/checkout, rollback
│   ├── toolchain.py  paquets, CUDA/driver, installation pkexec
│   ├── probe.py      maya.sh --check, parsing du verdict
│   ├── process.py    groupes de processus, sortie en flux, SIGTERM/SIGKILL
│   ├── server.py     commande, /health, start/stop
│   ├── bootstrap.py  orchestration headless
│   ├── secrets.py    token HF (keyring, fallback 0600, opt-in)
│   └── diagnostics.py rapport expurgé
└── ui/app.py         interface minimale PySide6
```

## Licence

MIT. Project Maya est sous MIT ; les modèles ont leurs propres licences (certaines non
commerciales), affichées dans l'assistant.
