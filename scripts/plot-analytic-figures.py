"""Draw docs/figures/*.svg from the JSON written by the analytic_figures example.

Usage: python3 scripts/plot-analytic-figures.py target/analytic.json docs/figures
Uses only the standard library so the figures can be regenerated anywhere.
"""
import json
import math
import sys
from pathlib import Path

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, MUTED, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
W, H = 640, 400
LEFT, RIGHT, TOP, BOTTOM = 64, 96, 56, 52


def chart(title, xlabel, ylabel, xrange, yrange, xticks, yticks, series, references, note, direct=True):
    (x0, x1), (y0, y1) = xrange, yrange
    sx = lambda x: LEFT + (x - x0) / (x1 - x0) * (W - LEFT - RIGHT)
    sy = lambda y: H - BOTTOM - (y - y0) / (y1 - y0) * (H - TOP - BOTTOM)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="system-ui, sans-serif" role="img" aria-label="{title}">',
        f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
        f'<text x="{LEFT}" y="22" font-size="15" font-weight="600" fill="{TEXT}">{title}</text>',
        f'<text x="{LEFT}" y="40" font-size="12" fill="{MUTED}">{note}</text>',
    ]
    for t in yticks:
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{sy(t):.1f}" y2="{sy(t):.1f}" stroke="{GRID}"/>')
        out.append(f'<text x="{LEFT - 8}" y="{sy(t) + 4:.1f}" font-size="11" text-anchor="end" fill="{MUTED}">{t:g}</text>')
    for t in xticks:
        out.append(f'<text x="{sx(t):.1f}" y="{H - BOTTOM + 18}" font-size="11" text-anchor="middle" fill="{MUTED}">{t:g}</text>')
    out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{sy(y0):.1f}" y2="{sy(y0):.1f}" stroke="{MUTED}"/>')
    out.append(f'<text x="{(LEFT + W - RIGHT) / 2}" y="{H - 12}" font-size="12" text-anchor="middle" fill="{TEXT}">{xlabel}</text>')
    out.append(f'<text transform="translate(16 {(TOP + H - BOTTOM) / 2}) rotate(-90)" font-size="12" text-anchor="middle" fill="{TEXT}">{ylabel}</text>')
    for ref in references:
        if ref.get("vertical") is not None:
            x = sx(ref["vertical"])
            out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{TOP}" y2="{H - BOTTOM}" stroke="{TEXT}" stroke-width="1.5" stroke-dasharray="5 4"/>')
            anchor, dx = ("end", -4) if ref.get("left") else ("start", 4)
            out.append(f'<text x="{x + dx:.1f}" y="{TOP + 12}" font-size="11" text-anchor="{anchor}" fill="{TEXT}">{ref["label"]}</text>')
            continue
        path = " ".join(f"{'M' if i == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for i, (x, y) in enumerate(ref["points"]))
        out.append(f'<path d="{path}" fill="none" stroke="{TEXT}" stroke-width="1.5" stroke-dasharray="5 4"/>')
        lx, ly = ref["points"][-1]
        out.append(f'<text x="{sx(lx) + 6:.1f}" y="{sy(ly) + 4:.1f}" font-size="11" fill="{TEXT}">{ref["label"]}</text>')
    for i, s in enumerate(series):
        color = SERIES[i]
        pts = s["points"]
        path = " ".join(f"{'M' if j == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for j, (x, y) in enumerate(pts))
        if s.get("line", True):
            out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
        for x, y in pts if s.get("markers") else []:
            out.append(f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="4.5" fill="{color}" stroke="{SURFACE}" stroke-width="2"/>')
        if direct and len(series) > 1:
            lx, ly = pts[-1]
            out.append(f'<text x="{sx(lx) + 6:.1f}" y="{sy(ly) + 4 + s.get("dy", 0):.1f}" font-size="11" fill="{TEXT}">{s["name"]}</text>')
    # Legend row above the plot.
    lx = W - RIGHT
    for i, s in reversed(list(enumerate(series))):
        width = 7 * len(s["name"]) + 24
        lx -= width
        out.append(f'<rect x="{lx}" y="{TOP - 14}" width="12" height="3" rx="1.5" fill="{SERIES[i]}"/>')
        out.append(f'<text x="{lx + 16}" y="{TOP - 9}" font-size="11" fill="{TEXT}">{s["name"]}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(source, target):
    data = json.loads(Path(source).read_text())
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)

    walks = data["random_walk"]
    (target / "random-walk-msd.svg").write_text(chart(
        "Random walk: mean squared displacement", "step t", "mean |X_t|^2",
        (0, 200), (0, 220), range(0, 201, 50), range(0, 201, 50),
        [{"name": f"d = {w['dimensions']}", "points": w["points"], "dy": 10 * (w["dimensions"] - 2)} for w in walks],
        [{"points": [(0, 0), (200, 200)], "label": "theory t"}],
        "10,000 walkers each, seed 1; curves overlap", direct=False))

    (target / "voter-consensus.svg").write_text(chart(
        "Voter model: probability of consensus on opinion 1", "initial density of opinion 1", "share of runs",
        (0, 1), (0, 1), [0, 0.2, 0.4, 0.6, 0.8, 1], [0, 0.2, 0.4, 0.6, 0.8, 1],
        [{"name": "5 x 5 torus", "points": data["voter"], "markers": True, "line": False}],
        [{"points": [(0, 0), (1, 1)], "label": "theory"}],
        "400 runs per density, seeds 0-399"))

    tc = 2 / math.log(1 + math.sqrt(2))
    yang = [(t / 100, (1 - math.sinh(2 / (t / 100)) ** -4) ** 0.125) for t in range(100, int(tc * 100) + 1)]
    yang.append((tc, 0.0))
    yang.append((4.0, 0.0))
    (target / "ising-magnetization.svg").write_text(chart(
        "Ising model: spontaneous magnetization", "temperature T", "mean |m|",
        (1, 4), (0, 1.05), [1, 1.5, 2, 2.5, 3, 3.5, 4], [0, 0.25, 0.5, 0.75, 1],
        [{"name": "32 x 32", "points": data["ising"], "markers": True}],
        [{"points": yang, "label": "Yang"}, {"vertical": tc, "label": "T_c"}],
        "Heat-bath sweeps from all spins up: 500 discarded, 2,000 averaged"))

    perc = data["percolation"]
    (target / "percolation-spanning.svg").write_text(chart(
        "Site percolation: probability of a top-to-bottom path", "occupation p", "spanning probability",
        (0, 1), (0, 1), [0, 0.2, 0.4, 0.6, 0.8, 1], [0, 0.25, 0.5, 0.75, 1],
        [{"name": f"L = {p['size']}", "points": p["points"], "dy": 12 * i - 18} for i, p in enumerate(perc)],
        [{"vertical": 0.592746, "label": "p_c = 0.5927", "left": True}],
        "1,000 runs per lattice size", direct=False))


if __name__ == "__main__":
    main(*sys.argv[1:3])
