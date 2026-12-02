from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Chaque test a ses propres répertoires XDG et aucun token HF hérité."""
    home = tmp_path / "home"
    monkeypatch.setenv("MAYA_STUDIO_HOME", str(home))
    for variable in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    yield home
