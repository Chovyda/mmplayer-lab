"""Host-side ADB/HDC transport. No Python runtime is required on the phone."""

import math
import re
import secrets
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path


def _tool(platform: str) -> str:
    if platform == "android":
        return "adb"
    if platform == "harmony":
        return "hdc"
    raise RuntimeError(f"Unsupported platform: {platform!r}")


def _host(args: list[str], timeout: float) -> str:
    try:
        process = subprocess.run(
            args, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"{args[0]} timed out after {timeout:g}s. Check for a still-running "
            "remote decoder before retrying."
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Cannot run {args[0]}: {exc}") from exc
    if process.returncode:
        raise RuntimeError(f"{args[0]} exited {process.returncode}: {process.stdout.strip()}")
    return process.stdout


def _check_transport(tool: str, output: str) -> None:
    # Some HDC versions signal transfer errors in text with a zero exit code.
    if re.search(r"(?im)^\s*(?:\[(?:fail|error)\]|error:|filetransfer failed)", output):
        raise RuntimeError(f"{tool} failed: {output.strip()}")


def _valid_id(value: str) -> bool:
    return bool(value and not value.startswith("-") and value.isprintable()
                and not any(c.isspace() for c in value))


def list_devices(platform: str) -> list[str]:
    """Return connected serials only. Ignore headers, daemon notices and offline ADB entries."""
    tool = _tool(platform)
    cmd = ["adb", "devices"] if platform == "android" else ["hdc", "list", "targets"]
    output = _host(cmd, 15)
    _check_transport(tool, output)
    devices = []
    for line in output.splitlines():
        fields = line.split()
        if platform == "android":
            if len(fields) < 2 or fields[1] != "device":
                continue
        elif len(fields) != 1 or fields[0] == "[Empty]":
            continue
        if _valid_id(fields[0]):
            devices.append(fields[0])
    return devices


def _safe_arg(value: str) -> bool:
    return isinstance(value, str) and not any(c in value for c in "\r\n\0")


@dataclass(frozen=True)
class Device:
    platform: str
    serial: str
    timeout: float = 120

    def __post_init__(self) -> None:
        _tool(self.platform)
        if not _valid_id(self.serial):
            raise RuntimeError("An explicit device ID is required")
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise RuntimeError("Timeout must be finite and positive")

    def _execute(self, *args: str) -> str:
        selector = "-s" if self.platform == "android" else "-t"
        return _host([_tool(self.platform), selector, self.serial, *args], self.timeout)

    def run(self, argv: list[str]) -> str:
        """Execute a single argv on the remote POSIX shell, preserving stderr."""
        if (not isinstance(argv, list) or not argv or not all(map(_safe_arg, argv))
                or not argv[0] or argv[0].startswith("-")):
            raise RuntimeError("Expected a nonempty argv list without NULs or line breaks")

        # HDC can exit successfully even if the decoder failed. Put both streams
        # on one channel before writing the final status, including for ADB.
        marker = f"__mmbench_{secrets.token_hex(12)}__"
        script = f"( command {shlex.join(argv)} ) 2>&1; printf '\\n{marker}%d\\n' \"$?\""
        output = self._execute("shell", script)
        status = re.search(rf"\r?\n{marker}([0-9]+)\s*\Z", output)
        if not status:
            raise RuntimeError(f"{self.serial}: missing remote exit status: {output[-500:]}")
        log = output[:status.start()]
        code = int(status.group(1))
        if code:
            raise RuntimeError(f"{self.serial}: remote exit {code}: {log[-500:]}")
        return log

    def _transfer(self, local: Path, remote: str, *, upload: bool) -> None:
        host_path = str(local.absolute())
        if not _safe_arg(host_path) or not _safe_arg(remote) or not remote.startswith("/"):
            raise RuntimeError("Use an absolute remote path and avoid NULs or line breaks")
        if self.platform == "android":
            action = ["push" if upload else "pull"]
        else:
            action = ["file", "send" if upload else "recv"]
        paths = [host_path, remote] if upload else [remote, host_path]
        _check_transport(_tool(self.platform), self._execute(*action, *paths))

    def push(self, local: Path, remote: str) -> None:
        self._transfer(local, remote, upload=True)

    def pull(self, remote: str, local: Path) -> None:
        self._transfer(local, remote, upload=False)
