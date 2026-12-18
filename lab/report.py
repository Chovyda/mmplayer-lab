"""Self-contained, printable benchmark reports. No scripts or network access."""

from html import escape
import math


_MODES = {
    "demo": "Synthetic demo · no device measurements",
    "import": "Imported logs",
    "android": "Android · ADB",
    "harmony": "HarmonyOS · HDC",
    "local": "Local run",
}


def _text(value) -> str:
    return escape(str(value)) if value is not None else "Unknown"


def _fps(value: float) -> str:
    return f"{value:,.3f}" if value >= 0.001 else f"{value:.3g}"


def _delta(value: float) -> str:
    css = "gain" if value > 0 else "loss" if value < 0 else ""
    sign = "+" if value > 0 else ""
    return f'<span class="{css}">{sign}{value:.2f}%</span>'


def _chart(rounds: list[dict]) -> str:
    """Plot all pairs on one linear scale. Keep axis text outside the scaled SVG."""
    values = [r[k]["fps"] for r in rounds for k in ("a", "b")]
    low, high = min(values), max(values)
    pad = max((high - low) * 0.12, high * 0.02)
    lower, upper = max(0, low - pad), high + pad
    step = (upper - lower) / 4
    digits = max(0, min(6, 1 - math.floor(math.log10(step))))
    grid = []
    for tick in range(5):
        value = upper - step * tick
        label = f"{value:.{digits}f}" if 0.001 <= step and high < 10000 else f"{value:.3g}"
        grid.append(f'<div class="grid" style="top:{tick * 25}%"><span>{label}</span></div>')

    count = len(rounds)
    xs = [50] if count == 1 else [i * 100 / (count - 1) for i in range(count)]
    # Sparse ticks keep labels distinct even for long sweeps or phone screens.
    stride = max(1, math.ceil((count - 1) / 5))
    labels = [
        f'<span class="tick" style="left:{xs[i]:.5f}%">{i + 1}</span>'
        for i in range(0, count, stride)
    ]
    traces = []
    for key in ("a", "b"):
        points = []
        for x, row in zip(xs, rounds):
            y = (upper - row[key]["fps"]) * 100 / (upper - lower)
            points.append(f"{x:.5f},{y:.5f}")
        traces.append(f'<polyline class="{key}" points="{" ".join(points)}"/>')
        if count <= 32:
            # Zero-length strokes with round caps stay circular at any aspect ratio.
            marks = "".join(f"M{point}h0" for point in points)
            traces.append(f'<path class="{key} dots" d="{marks}"/>')
    return f"""
    <div class="plot">
      {''.join(grid)}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img"
           aria-label="A and B throughput in frames per second by pair. Values in table below.">
        {''.join(traces)}
      </svg>
      {''.join(labels)}
    </div>"""


def _metric(key: str, name: str, stats: dict) -> str:
    return f"""
    <div>
      <div class="metric-name"><b class="{key}">{key.upper()}</b>{_text(name)}</div>
      <div class="metric">{_fps(stats['median'])} <small>FPS</small></div>
      <div class="note">Range &nbsp;{_fps(stats['min'])} – {_fps(stats['max'])}</div>
    </div>"""


def _row(i: int, pair: dict) -> str:
    a, b = pair["a"], pair["b"]
    change = (b["fps"] / a["fps"] - 1) * 100
    order = {"AB": "A → B", "BA": "B → A"}.get(pair["order"], _text(pair["order"]))
    return f"""
    <tr><th scope="row">{i:02}</th><td>{order}</td>
      <td>{a['seconds']:.6g}</td><td>{_fps(a['fps'])}</td>
      <td>{b['seconds']:.6g}</td><td>{_fps(b['fps'])}</td>
      <td>{_delta(change)}</td></tr>"""


def _provenance(data: dict) -> str:
    if "source_sha256" not in data or "variants" not in data:
        return ""
    # Decoder arguments can contain local paths. Keep them in the run manifest.
    return f"""
  <details>
    <summary>Reproducibility</summary>
    <p>Warm-up pairs excluded &nbsp;{_text(data.get('warmup_pairs', 0))}.
      See results.json for exact argument lists.</p>
    <dl>
      <dt>Input SHA-256</dt><dd>{_text(data['source_sha256'])}</dd>
      <dt>Launcher A SHA-256</dt><dd>{_text(data['variants']['a']['executable_sha256'])}</dd>
      <dt>Launcher B SHA-256</dt><dd>{_text(data['variants']['b']['executable_sha256'])}</dd>
    </dl>
  </details>"""


def render(data: dict) -> str:
    """Render normalized, validated comparison data from mmbench."""
    summary, rounds = data["summary"], data["rounds"]
    title, mode = _text(data["title"]), data["mode"]
    pairs = summary["pairs"]
    metadata = [
        ("Pairs", f"{pairs:,}"),
        ("Frames per run", f"{summary['frames']:,}"),
        ("Cooldown", f"{data['cooldown_s']:g} s" if data["cooldown_s"] is not None else "Unknown"),
        ("Screen", data["screen"]),
        ("Thermal state", data["thermal"]),
    ]
    details = "".join(f"<dt>{k}</dt><dd>{_text(v)}</dd>" for k, v in metadata)
    table = "".join(_row(i, row) for i, row in enumerate(rounds, 1))
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title} · MMPlayer Lab</title>
<style>{_CSS}</style>
</head>
<body>
<main>
  <header>
    <strong><svg width="28" height="28" viewBox="0 0 28 28" aria-hidden="true">
      <rect width="28" height="28" rx="7" fill="#162e50"/>
      <path d="M7 7l10 7-10 7z" fill="#84b9ff"/><path d="M15 7l9 7-9 7z" fill="#64e4c6"/>
    </svg>MMPlayer Lab</strong>
    <span class="badge{' demo' if mode == 'demo' else ''}">{_MODES[mode]}</span>
  </header>
  <div class="eyebrow">Decoder benchmark &nbsp; / &nbsp; A &amp; B</div>
  <h1>{title}</h1>
  <section class="summary" aria-label="Median throughput">
    {_metric("a", data["label_a"], summary["a"])}
    {_metric("b", data["label_b"], summary["b"])}
    <div>
      <div class="metric-name">Median FPS change</div>
      <div class="metric">{_delta(summary['delta_pct'])}</div>
      <div class="note">B relative to A</div>
    </div>
  </section>
  <div class="columns">
    <section>
      <div class="chart-header"><h2>Throughput by pair</h2>
        <div class="legend"><span class="a">A</span><span class="b">B</span></div>
      </div>
      <p>Frames per second</p>
      {_chart(rounds)}
    </section>
    <section><h2>Test conditions</h2><dl>{details}</dl></section>
  </div>
  <section class="results">
    <h2>Paired runs</h2>
    <div class="scroll">
      <table aria-label="Individual benchmark results">
        <thead><tr><th>Pair</th><th>Order</th><th>A time (s)</th><th>A FPS</th>
          <th>B time (s)</th><th>B FPS</th><th>Change</th></tr></thead>
        <tbody>{table}</tbody>
      </table>
    </div>
    <p>Each row compares B with A within one pair. The headline compares their median FPS across all pairs.</p>
  </section>
  {_provenance(data)}
  <footer>MMPlayer Lab &nbsp; / &nbsp; {_text(data.get("timing_scope", "Decoder-reported timing"))} · Matching frame counts do not verify pixel accuracy.</footer>
</main>
</body>
</html>
"""
    return "\n".join(line.rstrip() for line in html.splitlines()) + "\n"


_CSS = """
* { box-sizing: border-box }
body { margin: 0; background: #f3f6fa; color: #142945;
  font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
  font-variant-numeric: tabular-nums }
main { max-width: 1140px; margin: auto; padding: 26px 32px }
header, header strong, .chart-header, .metric-name, .legend { display: flex; align-items: center; gap: 10px }
header, .chart-header { justify-content: space-between; flex-wrap: wrap }
header { border-bottom: 1px solid #dce4ee; padding-bottom: 20px }
header strong { font-size: 18px; letter-spacing: -.5px }
.badge { background: #deedfc; color: #204f87; padding: 5px 12px; border-radius: 6px;
  font-size: 13px; font-weight: 600 }
.demo { background: #fff0ce; color: #80520c }
.eyebrow { text-transform: uppercase; letter-spacing: 1.7px; color: #506a86;
  font-weight: 650; font-size: 11px; margin-top: 25px }
h1, h2, p { margin: 0 }
h1 { font-size: clamp(26px, 4vw, 38px); line-height: 1.2; letter-spacing: -.035em;
  margin: 6px 0 22px; overflow-wrap: anywhere }
h2 { font-size: 18px; letter-spacing: -.35px }
p, footer { font-size: 13px; color: #586e85 }
section, details { background: white; border: 1px solid #dae3ed; border-radius: 14px; padding: 22px 24px;
  min-width: 0; break-inside: avoid }
details { margin-top: 16px }
summary { cursor: pointer; font-weight: 600 }
details p { margin-top: 8px }
details dd { font: 13px/1.5 monospace; text-align: left }
.summary { background: #142945; border: 0; color: white; display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr)); padding: 24px 0 }
.summary > div { padding: 0 26px; overflow-wrap: anywhere }
.summary > div + div { border-left: 1px solid #38506d }
.metric-name { font-weight: 600; font-size: 14px; color: #f1f6ff; min-height: 22px }
.metric-name b { padding: 0 6px; border-radius: 5px; color: #142945; font-size: 13px; flex-shrink: 0 }
.metric-name b.a { background: #8fbcff }
.metric-name b.b { background: #6ae2cb }
.metric { font-size: clamp(25px, 3.4vw, 38px); letter-spacing: -.04em; font-weight: 650; margin: 4px 0 }
.metric small { font-size: 13px; color: #bbcce2; letter-spacing: 0 }
.note { font-size: 13px; color: #c1d1e5 }
.gain { color: #05705b }
.loss { color: #b53836 }
.metric .gain { color: #74ead1 }
.metric .loss { color: #ffb6a9 }
.columns { display: grid; grid-template-columns: minmax(0, 2.2fr) minmax(260px, 1fr);
  gap: 16px; margin: 16px 0 }
.a { color: #305dce }
.b { color: #008676 }
.legend { gap: 18px; font-weight: 650; font-size: 14px }
.legend span::before { display: inline-block; content: ""; background: currentColor;
  width: 15px; height: 3px; margin: 0 5px 4px 0 }
.plot { position: relative; height: 160px; margin: 24px 12px 31px 66px; color: #52657f; font-size: 12px }
.grid { position: absolute; width: 100%; border-top: 1px dashed #dce3ee }
.grid span { position: absolute; right: calc(100% + 12px); transform: translateY(-55%); white-space: nowrap }
.tick { position: absolute; top: calc(100% + 10px); transform: translateX(-50%) }
.plot svg { width: 100%; height: 100%; position: absolute; overflow: visible }
.plot svg * { fill: none; stroke: currentColor; stroke-width: 2.5; vector-effect: non-scaling-stroke;
  stroke-linejoin: round; stroke-linecap: round }
.plot .a { stroke-dasharray: 6 4 }
.plot .dots { stroke-width: 8; stroke-dasharray: none }
.plot .a.dots { stroke-width: 11 }
dl { display: grid; grid-template-columns: auto 1fr; font-size: 14px; margin: 12px 0 0 }
dt, dd { border-bottom: 1px solid #e3e9f1; padding: 12px 0 }
dt:last-of-type, dd:last-of-type { border: 0 }
dt { color: #586e85 }
dd { margin: 0; font-weight: 600; padding-left: 12px; text-align: right; overflow-wrap: anywhere }
.results { break-inside: auto }
.scroll { overflow-x: auto; margin: 14px 0 }
table { width: 100%; text-align: right; font-size: 14px; border-collapse: collapse; white-space: nowrap }
thead { background: #f1f5fa; color: #455f7d; font-size: 13px }
th, td { padding: 10px 12px; border-bottom: 1px solid #e3e9f1 }
th:first-child, td:nth-child(2), th:nth-child(2) { text-align: left }
td:nth-child(4), td:nth-child(6), td:last-child { font-weight: 600 }
tbody tr:hover { background: #f7faff }
footer { margin: 20px 0 }
@media (max-width: 800px) {
  main { padding: 18px 16px }
  .columns { grid-template-columns: 1fr }
  section { padding: 18px 16px }
  .summary > div { padding: 0 16px }
}
@media (max-width: 570px) {
  .summary { grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 16px 0 }
  .summary > div:last-child { grid-column: span 2; border: 0; border-top: 1px solid #38506d;
    margin-top: 16px; padding-top: 12px; display: grid; grid-template-columns: auto auto }
  .summary > div:last-child .metric { grid-column: 2; grid-row: 1 / 3; text-align: right; align-self: center }
  .metric-name, .metric small, .note { font-size: 12px }
  .metric { font-size: 22px }
  .plot { margin-left: 54px; font-size: 11px }
}
@media print {
  body { background: white; print-color-adjust: exact; -webkit-print-color-adjust: exact }
  main { padding: 0 }
  .scroll { overflow: visible }
  th, td { padding: 5px; font-size: 11px }
  tr { break-inside: avoid }
}
"""
