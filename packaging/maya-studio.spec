# -*- mode: python ; coding: utf-8 -*-
"""Spec PyInstaller (onedir).

Aucun fichier utilisateur n'est embarqué : `datas=[]`, et le build scanne le binaire produit
pour vérifier qu'aucun token n'y a été copié.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821 - fourni par PyInstaller

a = Analysis(
    [str(ROOT / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (
            str(ROOT / "src" / "maya_studio" / "resources" / "icon.png"),
            "maya_studio/resources",
        )
    ],  # jamais de settings.json, state.json, secrets/ ou .env
    hiddenimports=collect_submodules("maya_studio"),
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="maya-studio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="maya-studio",
)
