from __future__ import annotations

import subprocess
from pathlib import Path

from helpers import gpu, snapshot
from maya_studio.core import bootstrap
from maya_studio.core.gpus import GpuDiff, Resolution
from maya_studio.core.settings import Settings
from maya_studio.core.startup import StartupReport
from maya_studio.core.state import State

FAKE_SCRIPT = r"""#!/bin/sh
case "$1" in
  --check)
    cat <<'EOF'
=== Step 1: checking this PC ===
  NVIDIA GPUs:
    GPU 0 (Quadro RTX 5000, 16 GB) - can be used
  [ok] CUDA toolkit 13.1: /usr/local/cuda/bin/nvcc
  [ok] NVIDIA driver 595.99.02
  [ok] RAM: 750 GB, 700 GB available now
This PC can run Maya.
EOF
    exit 0;;
  --setup)
    echo "=== Step 2: your choices ==="
    echo "=== Step 4: the engine ==="
    echo "=== Step 5: the model ==="
    printf '{"exe":"/bin/true","args":["--max-context","4096"],"gpu":[0]}\n' > maya-ds4.json
    exit 0;;
esac
exit 0
"""


def git(path: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *args],
        cwd=path,
        check=True,
        capture_output=True,
    )


def make_repo(path: Path, fail: bool = False) -> Path:
    path.mkdir(parents=True)
    script = path / "maya.sh"
    if fail:
        script.write_text("#!/bin/sh\necho 'This PC cannot run Maya.'\nexit 1\n")
    else:
        script.write_text(FAKE_SCRIPT)
    script.chmod(0o755)
    (path / "VERSION").write_text("1.1.91\n")
    git(path, "init", "-q")
    git(path, "add", ".")
    git(path, "commit", "-qm", "init")
    git(path, "tag", "v1.1.91")
    return path


def fake_startup(indices=(0,)):
    resolution = Resolution(mode="uuids", selection=("GPU-a",), indices=tuple(indices))
    return StartupReport(
        snapshot=snapshot(gpu(0, "GPU-a")),
        resolution=resolution,
        diff=GpuDiff(),
        warnings=[],
        state_step="HARDWARE_CHECKED",
        saved=False,
        first_run=False,
    )


def test_plan() -> None:
    options = bootstrap.BootstrapOptions(
        catalog_id="glm-maya-xs", repo=Path("/r"), models=Path("/m")
    )
    steps = bootstrap.plan(options, fake_startup())
    assert [step.name for step in steps] == ["repo", "probe", "setup", "config"]
    assert "--setup" in steps[2].detail


def test_dry_run_does_nothing(tmp_path: Path) -> None:
    target = tmp_path / "absent"
    options = bootstrap.BootstrapOptions(
        catalog_id="glm-maya-xs",
        repo=target,
        models=tmp_path / "models",
        dry_run=True,
    )
    report = bootstrap.run(options, Settings.load(), State.load(), fake_startup())
    assert report.ok
    assert report.dry_run
    assert not target.exists()
    assert all(step.status == "planned" for step in report.steps)


def test_adopt_and_setup(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo")
    options = bootstrap.BootstrapOptions(
        catalog_id="glm-maya-xs", repo=repo, models=tmp_path / "models"
    )
    report = bootstrap.run(options, Settings.load(), State.load(), fake_startup())
    assert report.ok, report.error
    assert report.config is not None
    assert (repo / "maya-ds4.json").is_file()
    assert State.load().step == "BUILT"


def test_probe_failure(tmp_path: Path) -> None:
    repo = make_repo(tmp_path / "repo", fail=True)
    options = bootstrap.BootstrapOptions(
        catalog_id="glm-maya-xs", repo=repo, models=tmp_path / "models"
    )
    report = bootstrap.run(options, Settings.load(), State.load(), fake_startup())
    assert not report.ok
    assert "check" in (report.error or "")


def test_clone_local(tmp_path: Path) -> None:
    origin = make_repo(tmp_path / "origin")
    target = tmp_path / "clone"
    options = bootstrap.BootstrapOptions(
        catalog_id="glm-maya-xs",
        repo=target,
        models=tmp_path / "models",
        url=str(origin),
        filter_blobs=False,
    )
    report = bootstrap.run(options, Settings.load(), State.load(), fake_startup())
    assert report.ok, report.error
    assert (target / "maya.sh").is_file()
    assert (target / "maya-ds4.json").is_file()
