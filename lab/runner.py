"""Run a trusted pair of decoder commands on one local or remote device."""
from __future__ import annotations

import hashlib
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from .device import Device


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def file_at(base: Path, raw: str) -> Path:
    if not isinstance(raw, str) or not raw:
        raise ValueError("Expected a nonempty file path")
    path = (base / raw).resolve()
    if not path.is_file():
        raise ValueError(f"File not found: {path}")
    return path


def read_plan(config: dict, base: Path, platform: str):
    if not isinstance(config, dict):
        raise ValueError("Config must be a JSON object")
    source = file_at(base, config["input"])
    expected = config.get("expected_frames")
    if expected is not None and (type(expected) is not int or expected < 1):
        raise ValueError("expected_frames must be a positive integer")
    commands = {}
    for key in "ab":
        item = config[key]
        if not isinstance(item, dict):
            raise ValueError(f"Expected an object for {key}")
        args = item["args"]
        if (not isinstance(args, list) or not all(isinstance(arg, str) and
                not any(ch in arg for ch in "\r\n\0") for arg in args)
                or not any("{input}" in arg for arg in args)):
            raise ValueError(f"{key}.args must be a list of strings containing {{input}}")
        program = item["executable"]
        if platform == "local" and program == "{python}":
            commands[key] = Path(sys.executable)
        else:
            commands[key] = file_at(base, program)
    return source, commands, expected


@contextmanager
def stage(device: Device | None, source: Path, commands: dict):
    if device is None:
        yield str(source), {k: str(v) for k, v in commands.items()}
        return

    # Create an exclusive workspace. Never reuse a device directory or run rm -rf.
    directory = "/data/local/tmp/mmbench-" + uuid.uuid4().hex
    suffix = source.suffix if source.suffix[1:].isascii() and source.suffix[1:].isalnum() else ""
    media = directory + "/sample" + suffix
    paths = {key: directory + "/decoder-" + key for key in commands}
    device.run(["mkdir", directory])
    try:
        device.push(source, media)
        for key, path in paths.items():
            device.push(commands[key], path)
            device.run(["chmod", "700", path])
        yield media, paths
    finally:
        try:
            device.run(["rm", "-f", media, *paths.values()])
            device.run(["rmdir", directory])
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            print(f"Check leftover device files in {directory}", file=sys.stderr)


def execute(exp, config, source, commands, opts):
    device = None
    if opts.platform != "local":
        device = Device(opts.platform, opts.serial, opts.timeout)
    exp.data["source_sha256"] = digest(source)
    exp.data["variants"] = {
        k: {"executable_sha256": digest(commands[k]), "args": config[k]["args"]}
        for k in "ab"
    }
    exp.data["warmup_pairs"] = opts.warmup
    exp.data["timing_scope"] = config.get("timing_scope", "Decoder-reported time")
    with stage(device, source, commands) as (media, binaries):
        last_end = None

        def capture(key):
            nonlocal last_end
            if last_end is not None:
                remaining = opts.cooldown - (time.monotonic() - last_end)
                if remaining > 0:
                    time.sleep(remaining)
            argv = [binaries[key], *(s.replace("{input}", media) for s in config[key]["args"])]
            if device:
                raw = device.run(argv)
            else:
                result = subprocess.run(argv, cwd=opts.config.resolve().parent,
                                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        encoding="utf-8", errors="replace", timeout=opts.timeout)
                raw = result.stdout
                if result.returncode:
                    raise RuntimeError(f"Decoder {key.upper()} exited {result.returncode}: {raw[-500:]}")
            last_end = time.monotonic()
            return raw

        for _ in range(opts.warmup):
            print("Warm-up A/B (excluded)", flush=True)
            for key in "ab":
                warm = exp.analyzer.parse(capture(key), exp.expected)
                exp.expected = warm["frames"]
        for i in range(opts.pairs):
            exp.pair(i + 1, "AB" if i % 2 == 0 else "BA", capture)
