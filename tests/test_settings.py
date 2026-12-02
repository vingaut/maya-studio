from __future__ import annotations

import json
import os
import stat

import pytest

from maya_studio.core.settings import SCHEMA_VERSION, Settings, SettingsError


def write_settings(home, payload: dict) -> None:
    path = home / "config" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_defaults_created() -> None:
    settings = Settings.load()
    assert settings.data["schema_version"] == SCHEMA_VERSION
    assert settings.gpu_selection == "auto"
    assert settings.port == 8080
    assert settings.repo_path.name == "repo"


def test_save_permissions() -> None:
    settings = Settings.load()
    settings.save()
    assert stat.S_IMODE(os.stat(settings.path).st_mode) == 0o600


def test_unknown_keys_preserved(isolated_home) -> None:
    write_settings(isolated_home, {"schema_version": 2, "custom": {"x": 1}})
    settings = Settings.load()
    assert settings.data["custom"] == {"x": 1}


def test_migration_v1(isolated_home) -> None:
    write_settings(
        isolated_home,
        {"schema_version": 1, "server": {"gpu": [1, 2], "port": 9000}},
    )
    settings = Settings.load()
    assert settings.data["schema_version"] == 2
    assert settings.gpu_selection == [1, 2]
    assert "gpu" not in settings.data["server"]
    assert settings.port == 9000


def test_dotted_access() -> None:
    settings = Settings.load()
    settings.set("server.port", 9090)
    assert settings.get("server.port") == 9090


def test_invalid_port(isolated_home) -> None:
    write_settings(isolated_home, {"schema_version": 2, "server": {"port": 0}})
    with pytest.raises(SettingsError):
        Settings.load()


def test_too_new_schema(isolated_home) -> None:
    write_settings(isolated_home, {"schema_version": 99})
    with pytest.raises(SettingsError):
        Settings.load()
