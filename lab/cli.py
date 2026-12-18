"""MMPlayer Lab CLI. Run with python -m lab from the repository root."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from .analysis import Analyzer, Experiment
from .device import list_devices
from .runner import execute, read_plan


def arguments():
    cli = argparse.ArgumentParser(description="Compare decoder throughput on one input.")
    cli.add_argument("--engine", type=Path, help="Override the path to mmbench")
    sub = cli.add_subparsers(dest="action", required=True)
    devices = sub.add_parser("devices", help="List available device IDs")
    devices.add_argument("platform", choices=["android", "harmony"])
    demo = sub.add_parser("demo", help="Build an offline report from synthetic data")
    logs = sub.add_parser("compare", help="Import pairs of existing UTF-8 logs")
    logs.add_argument("files", type=Path, nargs="+", metavar="LOG")
    logs.add_argument("--title", default="Imported decoder logs")
    logs.add_argument("--expected-frames", type=int)
    run = sub.add_parser("run", help="Execute a trusted JSON experiment plan")
    run.add_argument("config", type=Path)
    run.add_argument("--platform", required=True, choices=["android", "harmony", "local"])
    run.add_argument("--serial", help="Required for android and harmony")
    run.add_argument("--pairs", type=int, default=4)
    run.add_argument("--warmup", type=int, default=1, help="Unmeasured A/B pairs")
    run.add_argument("--cooldown", type=float, default=0, help="Minimum seconds between runs")
    run.add_argument("--timeout", type=float, default=120, help="Per-command timeout, seconds")
    run.add_argument("--screen", choices=["on", "off", "unknown"], default="unknown",
                     help="Operator-reported state. Does not change the device.")
    for command in (demo, logs, run):
        command.add_argument("--out", type=Path, help="New output directory")
    return cli.parse_args()


def main() -> int:
    opts = arguments()
    try:
        if opts.action == "devices":
            for serial in list_devices(opts.platform):
                print(serial)
            return 0
        engine = Analyzer(opts.engine)
        dest = opts.out or Path("results") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        if opts.action == "run":
            if opts.platform != "local" and not opts.serial:
                raise ValueError("Specify --serial using an ID from 'devices'")
            if not (1 <= opts.pairs <= 50 and 0 <= opts.warmup <= 50):
                raise ValueError("Use 1–50 pairs and 0–50 warm-up pairs")
            if not (math.isfinite(opts.cooldown) and opts.cooldown >= 0
                    and math.isfinite(opts.timeout) and opts.timeout > 0):
                raise ValueError("Invalid timeout or cooldown")
            config = json.loads(opts.config.read_text(encoding="utf-8-sig"))
            source, commands, expected = read_plan(config, opts.config.resolve().parent, opts.platform)
            meta = dict(mode=opts.platform, title=config.get("title", "Decoder throughput"),
                        label_a=config["a"].get("label", "Baseline"),
                        label_b=config["b"].get("label", "Candidate"),
                        screen=opts.screen.capitalize(), cooldown_s=opts.cooldown, thermal="Unknown")
            exp = Experiment(engine, dest, meta, expected)
            exp.start()
            execute(exp, config, source, commands, opts)
        elif opts.action == "compare":
            if len(opts.files) % 2 or len(opts.files) > 100:
                raise ValueError("Pass 1–50 log pairs as A1 B1 A2 B2 ...")
            meta = dict(mode="import", title=opts.title, label_a="Baseline", label_b="Candidate",
                        screen="Unknown", thermal="Unknown", cooldown_s=None)
            exp = Experiment(engine, dest, meta, opts.expected_frames)
            exp.start()
            for i in range(0, len(opts.files), 2):
                files = dict(zip("ab", opts.files[i:i + 2]))
                exp.pair(i // 2 + 1, "Unknown", lambda k: files[k].read_text(encoding="utf-8-sig"))
        else:
            meta = dict(mode="demo", title="VP9 decode · 1080p", label_a="Baseline",
                        label_b="Candidate", cooldown_s=15, screen="Simulated", thermal="Simulated")
            exp = Experiment(engine, dest, meta, 300)
            exp.start()
            for i, (a, b) in enumerate([(5.236, 4.63), (5.31, 4.52), (5.17, 4.61),
                                        (5.43, 4.73), (5.29, 4.56), (5.24, 4.59)]):
                def sample(k):
                    seconds = a if k == "a" else b
                    return f"Total frames: 300\nDecoding time: {seconds:.3f} s\nFPS: {300 / seconds:.3f}\n"
                exp.pair(i + 1, "AB" if i % 2 == 0 else "BA", sample)
        exp.finish()
        return 0
    except (KeyError, ValueError, OSError, RuntimeError, subprocess.SubprocessError) as err:
        print(f"Lab: {err}", file=sys.stderr)
        return 1
