from __future__ import annotations

import pytest

from maya_studio.core import catalog


def test_catalog_size() -> None:
    assert len(catalog.all_entries()) == 55


def test_ids_unique() -> None:
    ids = catalog.ids()
    assert len(ids) == len(set(ids))


def test_families() -> None:
    assert catalog.families() == {
        "glm": 8,
        "ds4": 8,
        "mm3": 3,
        "hy4": 5,
        "ik2": 4,
        "ling": 3,
        "qwen": 2,
        "qwen4moe": 22,
    }


def test_sizes_positive() -> None:
    assert all(entry.size_gb > 0 for entry in catalog.all_entries())


def test_installable_count() -> None:
    assert len(catalog.installable()) == 55


def test_by_id_unknown() -> None:
    with pytest.raises(KeyError):
        catalog.by_id("nope")


def test_qwen4_default_quant_is_listed() -> None:
    entry = catalog.by_id("qwen4-ud-q4_k_xl")
    assert entry.family == "qwen4moe"
    assert entry.maya_model == "qwen4-ud-q4_k_xl"
    assert entry.repo == "unsloth/Qwen4-35B-A3B-GGUF"
    assert "défaut" in entry.note


def test_qwen4_quants_are_all_installable() -> None:
    entries = catalog.for_family("qwen4moe")
    assert len(entries) == 22
    assert all(entry.installable for entry in entries)
    assert {entry.id for entry in entries} >= {"qwen4-ud-iq1_s", "qwen4-q8_0"}
