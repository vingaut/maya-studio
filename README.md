# Maya Studio

Lanceur graphique pour [Project Maya](https://github.com/mw00/project-maya) : il détecte le
matériel, prépare le dépôt et la toolchain, télécharge un modèle, écrit la configuration, démarre
le serveur et mesure/calibre les réglages.

[Dépôt](https://github.com/vingaut/maya-studio) · [Dernière release](https://github.com/vingaut/maya-studio/releases/latest)

![Maya Studio — onglet Matériel](docs/screenshot.png)

## Téléchargement

Depuis la [release](https://github.com/vingaut/maya-studio/releases/latest) :

- `maya-studio_<version>_amd64.deb` — paquet Debian (recommandé) ;
- `maya-studio-<version>-linux-x86_64.tar.gz` — archive portable.

## Installation

### Debian / Ubuntu

```bash
sudo dpkg -i maya-studio_<version>_amd64.deb
maya-studio --gui
```

### Archive

```bash
tar xzf maya-studio-<version>-linux-x86_64.tar.gz
./maya-studio/maya-studio --gui
```

### Sources

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pip install -e ".[gui]"
.venv/bin/maya-studio --gui
```

## Prérequis

- Ubuntu 24.04 ou 26.04, GPU NVIDIA (CC ≥ 6.0 ; CC ≥ 7.0 pour DeepSeek) ;
- driver ≥ 590 pour CUDA 13.1, ou CUDA 12.4 avec un driver 550 ;
- ~2 Go pour le dépôt, le venv et le build, plus l'espace du modèle choisi ;
- un accès réseau pour le clone, les paquets et les modèles.

## Premier lancement

1. **Matériel** — GPU, VRAM, CUDA, driver, disques. Les cartes sont identifiées par UUID :
   ajouter ou retirer une carte ne casse pas la sélection. La colonne **Ordre** et les boutons
   **Monter** / **Descendre** fixent l'ordre d'utilisation (celui de `--gpus`).
2. **Dépôt** — adopte `~/IA/project-maya` s'il existe, sinon clone le dépôt.
3. **Toolchain** — paquets, CUDA, driver. Chaque correction affiche sa commande exacte ;
   `pkexec` demande le mot de passe administrateur.
4. **Modèle** — 55 modèles, 8 familles, avec recherche et filtre « Qwen4 ». Le dossier des
   modèles et le token Hugging Face (facultatif) se règlent ici ; « Installer ce modèle… »
   passe le modèle choisi à l'onglet Installation.
5. **Installation** — un seul appel `maya.sh --setup` fait le build, le téléchargement, le pack
   et la configuration.
6. **Serveur** — choisit la config et le port, démarre, attend `/health`. Si le port est occupé,
   en choisir un autre (par exemple 8081).

## Onglets

| Onglet | Rôle |
| --- | --- |
| Matériel | GPU (UUID), sélection auto ou épinglée, **ordre d'utilisation**, CUDA, driver, RAM, disques |
| Dépôt | adoption, clone, fetch, mise à jour, rollback |
| Toolchain | paquets, CUDA, driver, `limits.d`, `oomd` |
| Modèle | catalogue, contexte, dossier des modèles, token |
| Installation | plan, bootstrap, journal |
| Calibration | mesure, réglage manuel, assisté, full auto |
| Serveur | config, port, `/health`, démarrage, arrêt, chat et API, **partage réseau**, **clé API**, mesure/calibration |
| Réglages | chemins, port, mises à jour, rapport |

### Chat et API

Le serveur Maya expose **deux adresses différentes** :

- la **page de chat** est à la racine, `http://127.0.0.1:8080/` — c'est ce qu'ouvre le bouton
  « Ouvrir le chat » ;
- l'**API OpenAI-compatible** est sous `/v1`, `http://127.0.0.1:8080/v1` — le bouton
  « Copier l'URL API » la met dans le presse-papiers.

Maya imprime `ready: http://…:8080/v1` au démarrage : c'est l'adresse de l'API, pas celle du
chat. Ouvrir `/v1` dans un navigateur renvoie une page d'erreur ; Maya Studio ouvre donc
toujours la racine.

### Partager sur le réseau local

Cocher **Partager sur le réseau local (0.0.0.0)** dans l'onglet Serveur : le serveur écoute
alors sur toutes les interfaces, et l'interface affiche l'adresse à donner aux autres appareils,
par exemple `http://192.168.1.170:8080/` (API : `http://192.168.1.170:8080/v1`). Les boutons
**Copier l'URL réseau**, **Copier l'API réseau** et **Tester le réseau** sont là pour vérifier.

Une **clé API** est conseillée dès que le serveur est partagé : le champ de l'onglet Serveur
permet de la générer, de l'afficher et de la copier. Sans clé, Maya Studio demande une
confirmation avant de démarrer, car n'importe qui sur le réseau pourrait utiliser le modèle.

![Onglet Serveur — partage sur le réseau local](docs/screenshot-server.png)

Si un autre appareil ne répond pas alors que le test local passe, ouvrir le port dans le pare-feu :

```bash
sudo ufw allow 8080/tcp
```

### Ordre des GPU

L'ordre de la colonne **Ordre** est celui passé à `--gpus` : Maya y découpe les couches du
modèle, donc les premières cartes reçoivent les premières couches. Le tableau liste les cartes
retenues dans cet ordre ; sélectionner une ligne puis **Monter** / **Descendre** la déplace.
Le passage en mode **Épinglée** fige la sélection ; le mode **Auto** reprend l'ordre par VRAM
décroissante. L'onglet Serveur rappelle l'ordre utilisé (`GPU utilisés, dans l'ordre : …`).

## Calibration

Trois modes, pour chaque config et chaque moteur :

- **Manuel** — mesure la config telle quelle ; les paramètres du moteur (contexte, tensor
  parallel, réserve VRAM, threads, drafting…) s'éditent dans le tableau et s'appliquent avec
  sauvegarde.
- **Assisté** — mesure, lance `maya.sh --calibrate`, montre le diff et attend la validation.
- **Full auto** — mesure, calibre, re-mesure et garde les réglages si le décodage progresse d'au
  moins 2 %, sinon restaure la configuration précédente.

La mesure utilise `maya.sh --bench` (décodage et lecture de prompt). Le serveur de la config doit
être arrêté. Les boutons « Mesurer » et « Calibrer… » sont aussi dans l'onglet **Serveur** : ils
ouvrent l'onglet Calibration avec la config déjà sélectionnée.

Hy4, Inkling 2 et Qwen4 n'ont pas de calibration automatique : la mesure reste disponible et le
mode manuel permet de régler leurs paramètres (pour Qwen4 : `--kv`, `--reserve-gb`, `--gpus`,
`--drafting`, `--cpu-threads`, `--prefill-chunk`).

```bash
maya-studio --bench --config ~/IA/project-maya/maya-ds4.json
maya-studio --calibrate --config ~/IA/project-maya/maya-ds4.json --mode auto
```

## Ligne de commande

```bash
maya-studio --detect
maya-studio --toolchain
maya-studio --toolchain --fix packages
maya-studio --probe
maya-studio --bootstrap --model glm-maya-xs --dry-run
maya-studio --start --config ... --port 8081
maya-studio --start --lan --api-key ma-cle --port 8080   # partage réseau local
maya-studio --health
maya-studio --stop
maya-studio --check-updates
maya-studio --update-repo
maya-studio --update-studio
maya-studio --rollback-studio --to 2.0.0
```

## Token Hugging Face

Facultatif : les modèles publics se téléchargent sans token. Le champ est dans l'onglet Modèle ;
il est conservé dans le keyring (ou un fichier 0600) et n'est jamais écrit dans le dépôt.

## Mises à jour

`--check-updates` compare le dépôt Maya et le Studio. Le Studio s'installe dans
`~/.local/share/maya-studio/studio/versions/<version>/` ; `current` est un lien symbolique
basculé atomiquement, et `~/.local/bin/maya-studio` pointe dessus. N-1 et N-2 sont conservés.
Une installation `.deb` se met à jour par `dpkg`/`apt`.

## Licence

MIT. Project Maya est sous MIT ; le moteur Qwen4 est sous Project Maya Attribution License 1.0
(il doit être crédité dans l'interface, ce que Maya Studio fait). Les modèles ont leurs propres
licences, certaines non commerciales.
