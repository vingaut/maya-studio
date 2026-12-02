# Maya Studio

Bootstrap et interface de lancement pour [Project Maya](https://github.com/mw00/project-maya).

Maya Studio installe, configure et lance Maya sur une machine Ubuntu : détection du matériel,
clone du dépôt, toolchain CUDA, choix et téléchargement du modèle, écriture de la config,
démarrage du serveur et vérification de `/health`.

> **État : P0 (socle).** Le noyau, la détection matérielle dynamique, les préférences, l'état et
> la couche de compatibilité sont en place et testés. L'assistant graphique complet, le bootstrap
> et les mises à jour arrivent dans les phases suivantes (voir `PLAN-MAYA-STUDIO-2.md`).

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

## Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# interface graphique (optionnelle en P0)
.venv/bin/pip install -e ".[gui]"
```

## Utilisation

```bash
# Détection matérielle, JSON sur stdout (lecture seule)
maya-studio --detect

# Vérification de démarrage : détecte, compare au dernier état, résout la sélection
# et enregistre le nouveau snapshot
maya-studio --startup

# État courant
maya-studio --status

# Rapport de diagnostic (zip)
maya-studio --report /tmp/maya-report.zip

# Interface minimale
maya-studio --gui
```

`--detect` produit un JSON stable, consommable par l'interface ou par un script :

```json
{
  "hardware": {
    "gpus": [
      {"index": 0, "uuid": "GPU-…", "pci": "00000000:3B:00.0",
       "name": "Quadro RTX 5000", "vram_mib": 16384, "compute_cap": "7.5"}
    ],
    "ram_gib": 750.0,
    "cuda": {"version": "13.1", "nvcc": "/usr/local/cuda/bin/nvcc"},
    "driver": "595.99.02"
  },
  "selection": {
    "mode": "auto",
    "uuids": ["GPU-…"],
    "indices": [0],
    "missing": [],
    "added": [],
    "warnings": []
  }
}
```

## Tests

```bash
.venv/bin/pytest
```

Les tests couvrent notamment le décalage d'index après ajout/retrait de GPU, la migration des
configs v1 (index → UUID), le mapping catalogue → CLI et les préférences.

## Arborescence

```
src/maya_studio/
├── paths.py          répertoires XDG
├── util.py           écriture atomique, JSON, merge
├── cli.py            --detect, --startup, --status, --report, --gui
├── core/
│   ├── gpus.py       identité UUID, sélection, diff
│   ├── hardware.py   nvidia-smi, CUDA, RAM, disques, oomd
│   ├── settings.py   settings.json, schéma, migration
│   ├── state.py      machine à états, snapshot matériel
│   ├── startup.py    détection + diff + résolution à chaque démarrage
│   ├── catalog.py    33 modèles, 7 familles
│   ├── compat.py     catalogue → CLI Maya, détection de drapeaux
│   ├── secrets.py    token HF (keyring, fallback 0600)
│   └── diagnostics.py rapport expurgé
└── ui/app.py         interface minimale PySide6 (optionnelle)
```

## Licence

MIT. Project Maya est sous MIT ; les modèles ont leurs propres licences (certaines non
commerciales), affichées dans l'assistant.
