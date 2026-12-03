#!/usr/bin/env python3
"""Échoue si un secret potentiel est trouvé dans le dépôt ou dans un binaire.

    python scripts/check_no_secrets.py              # scanne le dépôt
    python scripts/check_no_secrets.py dist/maya-studio   # scanne un binaire
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from maya_studio.security import main  # noqa: E402

if __name__ == "__main__":
    arguments = sys.argv[1:] or [str(ROOT)]
    raise SystemExit(main(arguments))
