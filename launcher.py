#!/usr/bin/env python3
"""Point d'entrée PyInstaller (imports absolus)."""

from __future__ import annotations

import sys

from maya_studio.cli import main

if __name__ == "__main__":
    sys.exit(main())
