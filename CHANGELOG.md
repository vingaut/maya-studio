# Changelog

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
