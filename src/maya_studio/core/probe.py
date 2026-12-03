"""Sonde `maya.sh --check` : parse le verdict et les avertissements.

`--check` ne compile, ne télécharge et ne lance rien. C'est la seule commande de diagnostic
sûre à exécuter à tout moment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .exec import Runner, run

STEP_RE = re.compile(r"^=== Step (\d+): (.+?) ===$", re.MULTILINE)
GPU_RE = re.compile(r"GPU (\d+) \((.+?), ([\d.]+) GB\)")
CUDA_RE = re.compile(r"CUDA toolkit ([\d.]+): (\S+)")
DRIVER_RE = re.compile(r"NVIDIA driver ([\d.]+)")
RAM_RE = re.compile(r"RAM: ([\d.]+) GB")
WARN_RE = re.compile(r"\[!\]\s+(.+)")


@dataclass
class ProbeResult:
    ok: bool
    verdict: str | None
    gpus: list[dict[str, Any]] = field(default_factory=list)
    cuda: str | None = None
    nvcc: str | None = None
    driver: str | None = None
    ram_gb: float | None = None
    warnings: list[str] = field(default_factory=list)
    steps: list[tuple[int, str]] = field(default_factory=list)
    raw: str = ""
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "verdict": self.verdict,
            "gpus": self.gpus,
            "cuda": self.cuda,
            "nvcc": self.nvcc,
            "driver": self.driver,
            "ram_gb": self.ram_gb,
            "warnings": self.warnings,
            "steps": [{"number": number, "title": title} for number, title in self.steps],
            "error": self.error,
        }


def parse_check(text: str) -> ProbeResult:
    gpus: list[dict[str, Any]] = []
    seen: set[int] = set()
    for match in GPU_RE.finditer(text):
        index = int(match.group(1))
        if index in seen:
            continue
        seen.add(index)
        gpus.append(
            {
                "index": index,
                "name": match.group(2).strip(),
                "vram_gb": float(match.group(3)),
            }
        )
    cuda = CUDA_RE.search(text)
    driver = DRIVER_RE.search(text)
    ram = RAM_RE.search(text)
    warnings = [match.group(1).strip() for match in WARN_RE.finditer(text)]
    steps = [
        (int(match.group(1)), match.group(2).strip()) for match in STEP_RE.finditer(text)
    ]
    cannot = "cannot run" in text.lower()
    ok = "This PC can run Maya" in text and not cannot
    verdict = "ok" if ok else "cannot" if cannot else "unknown"
    return ProbeResult(
        ok=ok,
        verdict=verdict,
        gpus=gpus,
        cuda=cuda.group(1) if cuda else None,
        nvcc=cuda.group(2) if cuda else None,
        driver=driver.group(1) if driver else None,
        ram_gb=float(ram.group(1)) if ram else None,
        warnings=warnings,
        steps=steps,
        raw=text,
    )


def run_check(
    repo: Path | str,
    timeout: float = 300.0,
    runner: Runner = run,
) -> ProbeResult:
    repo = Path(repo)
    script = repo / "maya.sh"
    if not script.is_file():
        return ProbeResult(
            ok=False,
            verdict=None,
            error=f"{script} absent : ce n'est pas un dépôt Maya",
        )
    code, out, err = runner(
        [str(script), "--check", "--yes", "--plain", "--no-start"], repo
    )
    result = parse_check(f"{out}\n{err}")
    if code != 0:
        result.ok = False
        result.error = f"maya.sh --check a échoué (code {code})"
    return result
