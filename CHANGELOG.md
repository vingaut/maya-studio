# Changelog

## 2.3.0 — 2026-12-06

- **Ordre des GPU** : colonne « Ordre » dans l'onglet Matériel, tableau trié par ordre
  d'utilisation, boutons « Monter » / « Descendre ». L'ordre choisi est celui passé à `--gpus`
  (Maya découpe les couches dans cet ordre) et il est affiché dans l'onglet Serveur.
- **Partage sur le réseau local** : case « Partager sur le réseau local (0.0.0.0) », adresses
  LAN affichées, boutons « Copier l'URL réseau », « Copier l'API réseau » et « Tester le
  réseau ». Le serveur écoute sur toutes les interfaces et reste joignable en local.
- **Clé API** : champ dédié dans l'onglet Serveur, boutons « Générer » / « Copier » / « Afficher ».
  Le partage sans clé demande une confirmation (n'importe qui sur le réseau pourrait utiliser le
  modèle).
- **CLI** : `--lan` (écoute sur 0.0.0.0) et `--api-key`.
- Suppression d'une classe `ToolchainPage` dupliquée.
- Tests : ordre explicite des GPU, commande `--gpus` / `--api-key`, URLs réseau.

## 2.2.0 — 2026-12-05

- **Chat et API séparés dans l'interface** : le bouton « Ouvrir le chat » ouvre la racine du
  serveur (`http://…:port/`), jamais `/v1`. L'URL API (`/v1`) est affichée à côté et copiable.
  Corrige la page d'erreur quand Maya imprime `ready: http://…:8080/v1` au démarrage.
- **Mesure et calibration accessibles depuis l'onglet Serveur** : boutons « Mesurer » et
  « Calibrer… » sur la config choisie ; ils ouvrent l'onglet Calibration avec la bonne config.
- **Qwen4-35B-A3B** : bouton de filtre « Qwen4 » dans le catalogue, recherche par nom, compteur
  de résultats et bouton « Installer ce modèle… ». Les 22 quants unsloth restent tous offerts ;
  UD-Q4_K_XL (le défaut du setup) est signalé.
- **Réglage manuel Qwen4 corrigé** : le tableau écrit les drapeaux du moteur (`--kv`,
  `--reserve-gb`, `--gpus`, `--drafting`, `--cpu-threads`, `--prefill-chunk`) au lieu des
  drapeaux du setup (`--qwen4moe-kv`, `--qwen4moe-mtp`). Hy4, Inkling 2 et Qwen4 affichent
  « mesure seule » : la calibration automatique y est désactivée proprement.
- **Réglages** : suppression d'une classe `SettingsPage` dupliquée (la première était morte).
- Raccourcis et installation : `~/.local/bin/maya-studio` et le menu applications pointent vers
  la version installée, plus vers l'ancienne interface v1.

## 2.1.0 — 2026-12-05

- **Calibration par moteur** : mesure (`--bench`) et trois modes de réglage — manuel, assisté,
  full auto — avec diff, sauvegarde et restauration si la mesure n'est pas meilleure.
- Tableau de réglage manuel par famille (contexte, TP, réserve VRAM, threads, drafting…).
- **Project Maya v1.2.0** : Qwen4-35B-A3B (22 quants), Qwen3.8 de base, 55 modèles, 8 familles.
- **Corrections toolchain** : paquets, CUDA, driver, `limits.d`, `oomd`, commandes affichées et
  `pkexec` en streaming.
- **Mises à jour** : dépôt Maya et Studio, manifeste SHA256, installation atomique, rollback.
- Interface : 8 onglets, vérification des mises à jour au démarrage.
- Documentation du dépôt réduite au nécessaire (installation et utilisation).

## 2.0.0 — 2026-12-05

- Première version publique : détection matérielle, dépôt, toolchain, catalogue, installation,
  serveur, 7 onglets, paquet `.deb` et archive portable.
