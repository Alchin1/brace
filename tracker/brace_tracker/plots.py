"""Optional charts for a validation report (needs matplotlib: ``pip install -e .[plot]``)."""

from __future__ import annotations

import math
from pathlib import Path

from .config import BAND_MULTIPLIERS
from .report import Report
from .stats import nominal_coverage


def _pyplot():
    try:
        import matplotlib
    except ImportError as error:  # pragma: no cover - exercised only without matplotlib
        raise RuntimeError(
            "Plots need matplotlib. Install it with: pip install -e '.[plot]'"
        ) from error
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def plot_coverage(report: Report, path: Path) -> Path | None:
    """Bar chart of non-overlapping hit rates with Wilson 95% intervals against nominal
    coverage, one panel per band. Returns None when nothing has been evaluated yet."""
    results = [r for r in report.to_dict()["results"] if r["evaluated_non_overlapping"]]
    if not results:
        return None
    plt = _pyplot()
    bands = [f"{k}sigma" for k in BAND_MULTIPLIERS]
    fig, axes = plt.subplots(1, len(bands), figsize=(5 * len(bands), 4), squeeze=False)
    labels = [f"{r['asset']} {r['horizon']}" for r in results]
    for ax, band, k in zip(axes[0], bands, BAND_MULTIPLIERS, strict=True):
        rates, low_err, high_err = [], [], []
        for r in results:
            cov = r["coverage"][band]["non_overlapping"]
            rate = cov["rate"]
            rates.append(rate)
            low_err.append(rate - cov["wilson95_low"])
            high_err.append(cov["wilson95_high"] - rate)
        ax.bar(labels, rates, yerr=[low_err, high_err], capsize=4, color="#7c5cff")
        ax.axhline(nominal_coverage(k), color="#222", linestyle="--", label="nominal")
        ax.set_ylim(0, 1)
        ax.set_title(f"{k}-sigma band coverage (non-overlapping)")
        ax.set_ylabel("hit rate")
        ax.tick_params(axis="x", rotation=45)
        ax.legend(loc="lower right")
    fig.tight_layout()
    path = Path(path)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def plot_z_histogram(report: Report, path: Path, bins: int = 40) -> Path | None:
    """Histogram of standardised moves (all evaluated forecasts) with the N(0, 1) density.
    Returns None when nothing has been evaluated yet."""
    zs = [o.z for ev in report.evaluations for o in ev.outcomes if math.isfinite(o.z)]
    if not zs:
        return None
    plt = _pyplot()
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(zs, bins=bins, density=True, alpha=0.7, color="#7c5cff", label="observed z")
    span = max(4.0, max(abs(z) for z in zs))
    xs = [-span + 2 * span * i / 200 for i in range(201)]
    ax.plot(
        xs,
        [math.exp(-x * x / 2) / math.sqrt(2 * math.pi) for x in xs],
        color="#222",
        label="N(0, 1)",
    )
    ax.set_xlabel("z = ln(realised / spot) / sigma_h")
    ax.set_ylabel("density")
    ax.set_title("Standardised moves, all assets and horizons")
    ax.legend()
    fig.tight_layout()
    path = Path(path)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
