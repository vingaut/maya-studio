"""Catalogue des modèles téléchargeables.

Les ids de ce catalogue sont ceux de la v1 ; `maya_model` est l'id réellement accepté par
`maya.py --model`, et `quant_flag` / `quant_value` sélectionnent les fichiers quand la famille en
a besoin (`--ds4-quant`, `--mm3-quant`, `--hy4-quant`).

Une entrée `manual_reason` non nulle n'a pas d'id `--model` : il faut passer par `--model-dir`
(ou un téléchargement manuel).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class CatalogEntry:
    id: str
    family: str
    label: str
    size_gb: float
    note: str
    repo: str
    maya_model: str | None = None
    quant_flag: str | None = None
    quant_value: str | None = None
    manual_reason: str | None = None

    @property
    def installable(self) -> bool:
        return self.maya_model is not None and self.manual_reason is None

    def as_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "family": self.family,
            "label": self.label,
            "size_gb": self.size_gb,
            "note": self.note,
            "repo": self.repo,
            "maya_model": self.maya_model,
            "quant_flag": self.quant_flag,
            "quant_value": self.quant_value,
            "manual_reason": self.manual_reason,
        }


FAMILIES: dict[str, str] = {
    "glm": "GLM-5.3-Flash",
    "ds4": "DeepSeek-V4.1-Flash-1017",
    "mm3": "MiniMax-M3.1-Flash",
    "hy4": "Hy4-Flash",
    "ik2": "Inkling 2",
    "ling": "Ling-3.2-air",
    "qwen": "Qwen-3.8-Flash-Next",
    "qwen4moe": "Qwen4-35B-A3B",
}


def _e(
    id: str,
    family: str,
    label: str,
    size_gb: float,
    note: str,
    repo: str = "",
    maya_model: str | None = None,
    quant_flag: str | None = None,
    quant_value: str | None = None,
    manual_reason: str | None = None,
) -> CatalogEntry:
    return CatalogEntry(
        id=id,
        family=family,
        label=label,
        size_gb=size_gb,
        note=note,
        repo=repo,
        maya_model=maya_model or id,
        quant_flag=quant_flag,
        quant_value=quant_value,
        manual_reason=manual_reason,
    )


# Qwen4-35B-A3B (v1.2.0) : unsloth's GGUF quants, ids `qwen4-<quant>` acceptés par --model.
QWEN4_SIZES: tuple[tuple[str, str, float], ...] = (
    ("ud-iq1_s", "UD-IQ1_S", 21.3),
    ("ud-iq1_m", "UD-IQ1_M", 22.3),
    ("ud-iq2_xxs", "UD-IQ2_XXS", 23.4),
    ("ud-iq2_xs", "UD-IQ2_XS", 24.5),
    ("ud-iq2_s", "UD-IQ2_S", 25.5),
    ("ud-iq2_m", "UD-IQ2_M", 26.6),
    ("ud-q2_k_xl", "UD-Q2_K_XL", 27.7),
    ("ud-iq3_xxs", "UD-IQ3_XXS", 28.7),
    ("ud-iq3_s", "UD-IQ3_S", 29.8),
    ("ud-q3_k_xl", "UD-Q3_K_XL", 30.9),
    ("ud-iq4_xs", "UD-IQ4_XS", 32.0),
    ("ud-iq4_nl", "UD-IQ4_NL", 33.1),
    ("ud-q4_k_s", "UD-Q4_K_S", 34.2),
    ("ud-q4_k_m", "UD-Q4_K_M", 35.2),
    ("ud-q4_k_xl", "UD-Q4_K_XL", 36.2),
    ("ud-q5_k_s", "UD-Q5_K_S", 41.3),
    ("ud-q5_k_m", "UD-Q5_K_M", 42.4),
    ("ud-q5_k_xl", "UD-Q5_K_XL", 43.2),
    ("ud-q6_k", "UD-Q6_K", 50.9),
    ("ud-q6_k_xl", "UD-Q6_K_XL", 52.2),
    ("q8_0", "Q8_0", 60.0),
    ("ud-q8_k_xl", "UD-Q8_K_XL", 62.3),
)

QWEN4_ENTRIES: tuple[CatalogEntry, ...] = tuple(
    _e(
        f"qwen4-{key}",
        "qwen4moe",
        f"Qwen4-35B-A3B · {name}",
        size,
        "unsloth · quant par défaut du setup"
        if key == "ud-q4_k_xl"
        else "unsloth · lu en place par maya-qwen4moe",
        "unsloth/Qwen4-35B-A3B-GGUF",
        maya_model=f"qwen4-{key}",
    )
    for key, name, size in QWEN4_SIZES
)


ENTRIES: tuple[CatalogEntry, ...] = (
    # ---------------------------------------------------------------- GLM-5.3-Flash
    _e("glm-maya-s", "glm", "GLM-5.3-Flash · Maya-S", 96.5,
       "Défaut GLM, 97,9 % de la précision FP8", "peasantsmith/GLM-5.3-Flash-Maya-GGUF"),
    _e("glm-maya-s24", "glm", "GLM-5.3-Flash · Maya-S24", 94.7,
       "Cartes ≤ 24 Go, décodage +14 % vs S", "peasantsmith/GLM-5.3-Flash-Maya-GGUF"),
    _e("glm-maya-xs", "glm", "GLM-5.3-Flash · Maya-XS", 73.4,
       "Le plus petit GLM-Flash (1,6 bit)", "peasantsmith/GLM-5.3-Flash-Maya-GGUF"),
    _e("glm-maya-m", "glm", "GLM-5.3-Flash · Maya-M", 116.0,
       "Plus de bits, orienté outils/code", "peasantsmith/GLM-5.3-Flash-Maya-GGUF"),
    _e("glm-maya-m-derisked", "glm", "GLM-5.3-Flash · Maya-M Derisked", 116.0,
       "Maya-M sans refus systématiques (exp.)", "peasantsmith/GLM-5.3-Flash-Maya-M-Derisked-IQ2_S-GGUF"),
    _e("glm-maya-l", "glm", "GLM-5.3-Flash · Maya-L", 156.3,
       "Le plus fidèle (99,2 %)", "peasantsmith/GLM-5.3-Flash-Maya-GGUF"),
    # GLM-5.3 (744B) : ids distincts des précédents
    _e("glm-5.3-maya-xs", "glm", "GLM-5.3 (744B) · Maya-XS", 170.0,
       "Le GLM 744B, ~192 Go VRAM+RAM", "peasantsmith/GLM-5.3-Maya-GGUF",
       maya_model="GLM-5.3-Maya-XS"),
    _e("GLM-5.3-UD-IQ2_M", "glm", "GLM-5.3 (744B) · UD-IQ2_M", 238.6,
       "unsloth, ~256 Go VRAM+RAM", "unsloth/GLM-5.3-GGUF",
       maya_model="GLM-5.3-UD-IQ2_M"),

    # ---------------------------------------------------------------- DeepSeek V4.1
    _e("deepseek-maya-xs", "ds4", "DeepSeek V4.1 · Maya-XS", 277.0,
       "Tout le modèle dans 128 Go de RAM", "peasantsmith/DeepSeek-V4.1-Flash-1017-Maya-GGUF"),
    _e("deepseek-maya-s", "ds4", "DeepSeek V4.1 · Maya-S", 340.0,
       "Défaut Maya, 92,6 % du token suivant", "peasantsmith/DeepSeek-V4.1-Flash-1017-Maya-GGUF"),
    _e("gguf-q8", "ds4", "DeepSeek V4.1 · UD-Q8_K_XL", 467.0,
       "Le plus proche de l'original", "unsloth/DeepSeek-V4.1-Flash-1017-GGUF",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="gguf-q8"),
    _e("gguf-iq3_s", "ds4", "DeepSeek V4.1 · UD-IQ3_S", 424.0,
       "Proche du Q8, ~270 Go VRAM+RAM", "unsloth/DeepSeek-V4.1-Flash-1017-GGUF",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="gguf-iq3_s"),
    _e("gguf-iq1_m", "ds4", "DeepSeek V4.1 · UD-IQ1_M", 301.0,
       "~150 Go VRAM+RAM", "unsloth/DeepSeek-V4.1-Flash-1017-GGUF",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="gguf-iq1_m"),
    _e("exl3-2.25", "ds4", "DeepSeek V4.1 · EXL3 2.25 bpw", 362.0,
       "Le plus petit EXL3 (~160 Go)", "turboderp/DeepSeek-V4.1-Flash-1017-exl3",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="exl3-2.25"),
    _e("exl3-3.5", "ds4", "DeepSeek V4.1 · EXL3 3.5 bpw", 461.0,
       "EXL3 plus fidèle (~280 Go)", "LibertAIDAI/DeepSeek-V4.1-Flash-1017-EXL3-3.5bpw",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="exl3-3.5"),
    _e("abliterated-128g", "ds4", "DeepSeek V4.1 · Abliterated Mix-128G", 275.0,
       "Sans refus, ~114 Go VRAM+RAM (repo sous licence)",
       "orcarouter/DeepSeek-V4.1-Flash-1017-abliterated-GGUF",
       maya_model="DeepSeek-V4.1-Flash-1017", quant_flag="--ds4-quant", quant_value="abliterated-128g"),

    # ---------------------------------------------------------------- MiniMax M3.1
    _e("minimax-maya-xs", "mm3", "MiniMax M3.1 · Maya-XS", 93.0, "~1,6 bit"),
    _e("minimax-maya-s", "mm3", "MiniMax M3.1 · Maya-S", 122.0,
       "Défaut MiniMax, 87,6 % du même token"),
    _e("minimax-exl3", "mm3", "MiniMax M3.1 · EXL3 3.5 bpw", 194.4,
       "Le plus fidèle, vision incluse",
       maya_model="MiniMax-M3.1-Flash", quant_flag="--mm3-quant", quant_value="exl3"),

    # ---------------------------------------------------------------- Hy4-Flash
    _e("hy4-flash-maya-xs", "hy4", "Hy4-Flash · Maya-XS", 110.0, "52 Go VRAM+RAM"),
    _e("hy4-flash-maya-s", "hy4", "Hy4-Flash · Maya-S", 116.0, "64 Go VRAM+RAM"),
    _e("hy4-flash-maya-m", "hy4", "Hy4-Flash · Maya-M", 132.0, "76 Go VRAM+RAM"),
    _e("hy4-flash-maya-l", "hy4", "Hy4-Flash · Maya-L", 153.0, "100 Go VRAM+RAM"),
    _e("hy4-flash-q4_k_m", "hy4", "Hy4-Flash · Q4_K_M (Tencent)", 170.0,
       "Avec son bloc MTP, RTX 30+",
       maya_model="Hy4-Flash", quant_flag="--hy4-quant", quant_value="q4_k_m"),

    # ---------------------------------------------------------------- Inkling 2
    _e("inkling-2-mini-maya-l", "ik2", "Inkling 2 Mini · Maya-L", 20.0,
       "Tient sur une carte de 24 Go", maya_model="inkling-2-mini-maya-l"),
    _e("inkling-2-mini-ud-q4_k_xl", "ik2", "Inkling 2 Mini · UD-Q4_K_XL", 20.0,
       "unsloth, tient sur 24 Go", "unsloth/Inkling-2-Mini-GGUF",
       maya_model="inkling-2-mini-ud-q4_k_xl"),
    _e("inkling-2-small-iq2_xxs-mix", "ik2", "Inkling 2 Small · IQ2_XXS-mix", 150.0,
       "594 B, ~150 Go", "peasantsmith/Inkling-2-Small-GGUF",
       maya_model="inkling-2-small-iq2_xxs-mix"),
    _e("inkling-2-small-iq1_s-mix", "ik2", "Inkling 2 Small · IQ1_S-mix", 129.7,
       "594 B, ~130 Go (le plus petit)", "peasantsmith/Inkling-2-Small-GGUF",
       maya_model="inkling-2-small-iq1_s-mix"),

    # ---------------------------------------------------------------- Ling-3.2-air
    _e("ling-3.2-air-maya-s", "ling", "Ling-3.2-air · Maya-S", 36.9, "Le plus petit Ling"),
    _e("ling-3.2-air-maya-m", "ling", "Ling-3.2-air · Maya-M", 46.0, "Intermédiaire"),
    _e("ling-3.2-air-maya-l", "ling", "Ling-3.2-air · Maya-L", 59.2, "Le plus fidèle"),

    # ---------------------------------------------------------------- Qwen / CYBER-FROST
    _e("cyber-frost", "qwen", "CYBER-FROST-3.8-PS (Q5_K_M)", 112.5,
       "Fine-tune cybersécurité, vision", maya_model="cyber-frost"),
    _e("qwen-ud-iq2_xs", "qwen", "Qwen3.8-Flash-Next · UD-IQ2_XS", 78.0,
       "Le modèle de base, plus petit", "unsloth/Qwen3.8-Flash-Next-GGUF"),
    *QWEN4_ENTRIES,
)

_BY_ID: dict[str, CatalogEntry] = {entry.id: entry for entry in ENTRIES}


def all_entries() -> tuple[CatalogEntry, ...]:
    return ENTRIES


def by_id(catalog_id: str) -> CatalogEntry:
    try:
        return _BY_ID[catalog_id]
    except KeyError as exc:
        raise KeyError(f"modèle inconnu : {catalog_id}") from exc


def ids() -> tuple[str, ...]:
    return tuple(entry.id for entry in ENTRIES)


def families() -> dict[str, int]:
    counts: dict[str, int] = {}
    for entry in ENTRIES:
        counts[entry.family] = counts.get(entry.family, 0) + 1
    return counts


def installable() -> tuple[CatalogEntry, ...]:
    return tuple(entry for entry in ENTRIES if entry.installable)


def for_family(family: str) -> tuple[CatalogEntry, ...]:
    return tuple(entry for entry in ENTRIES if entry.family == family)


def fits(entry: CatalogEntry, memory_gib: float, margin: float = 1.15) -> bool:
    """Filtrage provisoire : le modèle doit tenir dans VRAM + RAM avec une marge."""
    if memory_gib <= 0:
        return False
    return entry.size_gb * margin <= memory_gib


def candidates(memory_gib: float, family: str | None = None) -> Iterable[CatalogEntry]:
    for entry in ENTRIES:
        if family is not None and entry.family != family:
            continue
        if fits(entry, memory_gib):
            yield entry
