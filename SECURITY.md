# Sécurité

## Token Hugging Face

Le token n'est **jamais** versionné, ni embarqué dans le binaire.

- Il n'existe **aucune valeur par défaut** dans le code : `maya_studio/core/secrets.py` ne contient
  que des noms de variables d'environnement et des chemins.
- Ordre de résolution, au moment de l'exécution uniquement :
  1. `HF_TOKEN` / `HUGGING_FACE_HUB_TOKEN` dans l'environnement (priorité, jamais stocké) ;
  2. Secret Service (GNOME Keyring) via `secret-tool` ;
  3. `~/.config/maya-studio/secrets/hf_token`, permissions **0600** ;
  4. le token de `hf auth login` (`~/.cache/huggingface/token`) **seulement sur demande
     explicite** (`--import-hf-token`), jamais lu par défaut.
- Il n'est jamais passé en argument de commande (visible dans `ps`) : il va dans l'environnement
  du seul sous-processus, ou sur `stdin` de `secret-tool`.
- Il est masqué dans les journaux et les rapports (`maya_studio/security.py`,
  `diagnostics.redact`).

## Ce qui protège le dépôt et le binaire

| Garde-fou | Où |
| --- | --- |
| `.gitignore` couvre `.env`, `secrets/`, `*.token`, `settings.json`, `state.json` | racine |
| Test `test_repo_has_no_secrets` : scanne l'arbre de travail à chaque `pytest` | `tests/test_no_secrets.py` |
| `scripts/check_no_secrets.py` : CI et build | `scripts/` |
| Le build PyInstaller n'embarque **aucun** fichier utilisateur (`datas=[]`) | `packaging/maya-studio.spec` |
| Le build scanne le binaire produit | `packaging/build-onedir.sh` |

Un secret détecté fait échouer la CI et le build.

## Signaler un problème

Ouvrez une *security advisory* sur <https://github.com/vingaut/maya-studio/security/advisories>
plutôt qu'une issue publique.
