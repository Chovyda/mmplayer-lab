"""Shared analysis path for captured logs and live runs."""
from __future__ import annotations

import csv
import json
import math
import os
import subprocess
from pathlib import Path

from .report import render

ROOT = Path(__file__).resolve().parents[1]


def find_engine() -> Path:
    name = "mmbench.exe" if os.name == "nt" else "mmbench"
    for parent in (ROOT / "build" / "Release", ROOT / "build"):
        if (parent / name).is_file():
            return parent / name
    raise RuntimeError("Build mmbench first (see README) or pass --engine PATH.")


class Analyzer:
    def __init__(self, engine: Path | None):
        self.engine = (engine or find_engine()).resolve()

    def call(self, *argv: str | Path, text: str | None = None) -> dict:
        result = subprocess.run([self.engine, *argv], input=text, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=30)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "Analyzer failed")
        return json.loads(result.stdout)

    def parse(self, raw: str, expected: int | None) -> dict:
        metrics = self.call("parse", "-", text=raw)
        if expected is not None and metrics["frames"] != expected:
            raise ValueError(f"Expected {expected} frames, got {metrics['frames']}")
        return metrics


class Experiment:
    """Keep raw logs even on failure. Only a complete experiment gets a report."""

    def __init__(self, analyzer: Analyzer, dest: Path, meta: dict, expected: int | None):
        self.analyzer = analyzer
        self.dest = dest
        self.expected = expected
        self.data = {**meta, "rounds": []}
        self.logs: list[Path] = []

    def start(self):
        self.dest.mkdir(parents=True, exist_ok=False)
        (self.dest / "logs").mkdir()

    def pair(self, index: int, order: str, capture):
        row = {"order": order}
        for key in ("ba" if order == "BA" else "ab"):
            raw = capture(key)
            path = self.dest / "logs" / f"{index:03d}-{key}.log"
            path.write_text(raw, encoding="utf-8")
            try:
                row[key] = self.analyzer.parse(raw, self.expected)
            except ValueError as error:
                raise ValueError(f"{path}: {error}") from error
            self.expected = row[key]["frames"]
            print(f"Pair {index:02d}  {key.upper()}  {row[key]['fps']:.3f} fps", flush=True)
        self.data["rounds"].append(row)
        self.logs.extend(self.dest / "logs" / f"{index:03d}-{key}.log" for key in "ab")

    def finish(self):
        summary = self.analyzer.call("compare", *self.logs)
        if not math.isfinite(summary["delta_pct"]):
            raise ValueError("Invalid summary")
        self.data["summary"] = summary
        with (self.dest / "rounds.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["pair", "order", "variant", "frames", "seconds", "fps"])
            for i, row in enumerate(self.data["rounds"], 1):
                for key in ("ba" if row["order"] == "BA" else "ab"):
                    metrics = row[key]
                    writer.writerow([i, row["order"], key.upper(), metrics["frames"],
                                     metrics["seconds"], metrics["fps"]])
        (self.dest / "results.json").write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        report = self.dest / "report.html"
        report.write_text(render(self.data), encoding="utf-8")
        print(f"B vs A: {summary['delta_pct']:+.2f}% median FPS   |   {report.resolve()}")
