#!/usr/bin/env bash
# Construit l'arborescence onedir dans dist/ et vérifie qu'aucun secret n'y a été copié.
set -euo pipefail
cd "$(dirname "$0")/.."

PYINSTALLER="${PYINSTALLER:-.venv/bin/pyinstaller}"
"$PYINSTALLER" --noconfirm --clean packaging/maya-studio.spec
python3 scripts/check_no_secrets.py dist/maya-studio

echo
echo "Binaire : $(pwd)/dist/maya-studio/maya-studio"
