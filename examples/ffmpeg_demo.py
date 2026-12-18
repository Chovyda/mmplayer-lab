"""Generate a synthetic H.264 clip and benchmark FFmpeg's CPU decoder."""

import argparse
from pathlib import Path
import re
import subprocess

FRAMES = 300


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-nostats", "-xerror", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise SystemExit(result.stderr.strip() or f"FFmpeg exited with {result.returncode}")
    return result


def generate(path: Path) -> None:
    if path.exists():
        raise SystemExit(f"Refusing to overwrite {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg("-n", "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30",
           "-frames:v", str(FRAMES), "-c:v", "libx264", "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-bf", "3", "-x264-params", "b-adapt=0", str(path))


def decode(path: Path, threads: str) -> None:
    result = ffmpeg("-benchmark", "-progress", "pipe:1", "-hwaccel", "none",
                    "-c:v", "h264", "-threads:v", threads, "-i", str(path),
                    "-map", "0:v:0", "-fps_mode", "passthrough", "-f", "null", "-")
    # Each progress block overwrites the previous block. Require final EOF status.
    progress = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    if progress.get("progress") != "end" or progress.get("frame", "").strip() != str(FRAMES):
        raise SystemExit(f"Expected {FRAMES} output frames, got {progress.get('frame', 'unknown')}")

    # FFmpeg's elapsed real time includes demuxing and null output, not just codec calls.
    times = re.findall(r"^bench:.*\brtime=\s*(\d+(?:\.\d+)?)s\b", result.stderr, re.M)
    if len(times) != 1 or float(times[0]) <= 0:
        raise SystemExit("Missing or invalid FFmpeg benchmark rtime")
    print(f"Total frames: {FRAMES}")
    print(f"Decoding time: {times[0]} s")
    print(f"FPS: {FRAMES / float(times[0]):.6f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("generate").add_argument("path", type=Path)
    run = commands.add_parser("decode")
    run.add_argument("path", type=Path)
    run.add_argument("threads", choices=("1", "4"))
    options = parser.parse_args()
    try:
        if options.command == "generate":
            generate(options.path.resolve())
        else:
            decode(options.path.resolve(), options.threads)
    except OSError as error:
        parser.error(str(error))
