from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

ALLOWED_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ")


@dataclass(frozen=True)
class SandboxResult:
    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str
    duration_s: float
    network_isolated: bool
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def output_tail(self, limit: int = 1200) -> str:
        combined = (self.stdout + self.stderr).strip()
        return combined[-limit:]


def _clean_env(home: str) -> dict[str, str]:
    env = {key: os.environ[key] for key in ALLOWED_ENV if key in os.environ}
    env["HOME"] = home
    env["TMPDIR"] = home
    env["PYTHONHASHSEED"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class LocalSandbox:
    """Run commands in a scratch directory with a scrubbed environment.

    On Linux the command is wrapped in a user+network namespace when user
    namespaces are available, which removes network access without root.
    """

    mode = "local"

    def __init__(self, isolate_network: bool | None = None) -> None:
        self._home = tempfile.mkdtemp(prefix="reviewer-sandbox-")
        if isolate_network is None:
            isolate_network = self._unshare_works()
        self.network_isolated = bool(isolate_network and shutil.which("unshare"))

    def _unshare_works(self) -> bool:
        if not shutil.which("unshare"):
            return False
        try:
            result = subprocess.run(
                ["unshare", "--user", "--map-root-user", "--net", "--", "true"],
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0

    def _wrap(self, command: list[str]) -> list[str]:
        if self.network_isolated:
            return ["unshare", "--user", "--map-root-user", "--net", "--", *command]
        return command

    def run(
        self,
        command: list[str],
        cwd: str | Path,
        timeout: float = 60.0,
        extra_env: dict[str, str] | None = None,
    ) -> SandboxResult:
        env = _clean_env(self._home)
        if extra_env:
            env.update(extra_env)
        wrapped = self._wrap(command)
        started = time.monotonic()
        try:
            completed = subprocess.run(
                wrapped,
                cwd=str(cwd),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            duration = time.monotonic() - started
            return SandboxResult(
                command=tuple(command),
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
                duration_s=duration,
                network_isolated=self.network_isolated,
            )
        except subprocess.TimeoutExpired as exc:
            duration = time.monotonic() - started
            return SandboxResult(
                command=tuple(command),
                returncode=124,
                stdout=exc.stdout or "",
                stderr=exc.stderr or "",
                duration_s=duration,
                network_isolated=self.network_isolated,
                timed_out=True,
            )


class DockerSandbox:
    """Run commands in a container with ``--network none`` and no host env."""

    mode = "docker"
    network_isolated = True

    def __init__(self, image: str = "python:3.12-slim") -> None:
        self.image = image

    @staticmethod
    def available() -> bool:
        if not shutil.which("docker"):
            return False
        try:
            result = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0

    def run(
        self,
        command: list[str],
        cwd: str | Path,
        timeout: float = 60.0,
        extra_env: dict[str, str] | None = None,
    ) -> SandboxResult:
        env_args = []
        for key, value in (extra_env or {}).items():
            env_args.extend(["-e", f"{key}={value}"])
        docker_command = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-v",
            f"{Path(cwd).resolve()}:/work",
            "-w",
            "/work",
            *env_args,
            self.image,
            *command,
        ]
        started = time.monotonic()
        try:
            completed = subprocess.run(
                docker_command, capture_output=True, text=True, timeout=timeout
            )
            duration = time.monotonic() - started
            return SandboxResult(
                command=tuple(command),
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
                duration_s=duration,
                network_isolated=True,
            )
        except subprocess.TimeoutExpired as exc:
            return SandboxResult(
                command=tuple(command),
                returncode=124,
                stdout=exc.stdout or "",
                stderr=exc.stderr or "",
                duration_s=time.monotonic() - started,
                network_isolated=True,
                timed_out=True,
            )


def make_sandbox(mode: str = "auto") -> LocalSandbox | DockerSandbox:
    if mode == "docker":
        return DockerSandbox()
    if mode == "local":
        return LocalSandbox()
    if DockerSandbox.available():
        return DockerSandbox()
    return LocalSandbox()


_NETWORK_PROBE = (
    "import socket,sys\n"
    "s=socket.socket(); s.settimeout(2)\n"
    "try:\n"
    "    s.connect(('1.1.1.1', 80))\n"
    "except OSError as exc:\n"
    "    print('blocked', exc); sys.exit(0)\n"
    "print('reachable'); sys.exit(1)\n"
)


def probe_network(sandbox, cwd: str | Path) -> bool:
    """Return True when the sandbox can reach the network. For tests only."""
    result = sandbox.run(["python3", "-c", _NETWORK_PROBE], cwd=cwd, timeout=15)
    return result.returncode == 1
