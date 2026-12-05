"""État partagé de l'interface : préférences, état, derniers rapports."""

from __future__ import annotations

from dataclasses import dataclass

from ..core import bootstrap, probe, toolchain
from ..core.repo import Repo, RepoStatus
from ..core.settings import Settings
from ..core.startup import StartupReport, startup_check
from ..core.state import State


@dataclass
class AppContext:
    settings: Settings
    state: State
    startup: StartupReport | None = None
    toolchain: toolchain.ToolchainReport | None = None
    repo: RepoStatus | None = None
    probe: probe.ProbeResult | None = None

    @classmethod
    def load(cls) -> "AppContext":
        return cls(settings=Settings.load(), state=State.load())

    def refresh_startup(self) -> StartupReport:
        self.startup = startup_check(self.settings, self.state)
        return self.startup

    def refresh_toolchain(self) -> toolchain.ToolchainReport:
        self.toolchain = toolchain.detect()
        return self.toolchain

    def refresh_repo(self) -> RepoStatus:
        self.repo = Repo(self.settings.repo_path, url=str(self.settings.get("repo.url"))).status()
        return self.repo

    def refresh_probe(self) -> probe.ProbeResult:
        self.probe = probe.run_check(self.settings.repo_path)
        return self.probe

    @property
    def gpu_indices(self) -> tuple[int, ...]:
        if self.startup is None or not self.startup.resolution.ok:
            return ()
        return tuple(self.startup.resolution.indices)

    def configs(self) -> list:
        if not self.settings.repo_path.is_dir():
            return []
        return sorted(
            path
            for path in self.settings.repo_path.glob("maya-*.json")
            if not any(token in path.name for token in bootstrap.CONFIG_EXCLUDE)
        )
