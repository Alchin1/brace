"""Build validation reports (JSON, CSV and plain text) from collected history files.

Reports are computed only from the data files on disk. Nothing is estimated, filled in or
copied from elsewhere: an asset with no mature forecasts reports zero evaluated forecasts.
"""

from __future__ import annotations

import csv
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .config import ASSETS, BAND_MULTIPLIERS, DEFAULT_TOLERANCE_SECS, HORIZONS, YEAR_SECONDS
from .records import asset_path, clean_records, load_raw
from .validation import HorizonEvaluation, evaluate

SUMMARY_FIELDS = [
    "asset",
    "horizon",
    "evaluated",
    "evaluated_non_overlapping",
    "pending",
    "skipped_gap",
    "excluded_unconfident",
    "band",
    "nominal",
    "hits",
    "rate",
    "wilson95_low",
    "wilson95_high",
    "binomial_p_vs_nominal",
    "hits_non_overlapping",
    "rate_non_overlapping",
    "wilson95_low_non_overlapping",
    "wilson95_high_non_overlapping",
    "binomial_p_non_overlapping",
    "z_mean",
    "z_std",
    "z_rms",
    "first_forecast_utc",
    "last_forecast_utc",
]

FORECAST_FIELDS = [
    "asset",
    "horizon",
    "forecast_ts",
    "realised_ts",
    "spot",
    "realised",
    "sigma_annual",
    "sigma_h",
    "log_return",
    "z",
    *[f"hit_{k}sigma" for k in BAND_MULTIPLIERS],
]


@dataclass
class Report:
    generated_utc: str
    settings: dict[str, Any]
    assets: dict[str, dict[str, Any]] = field(default_factory=dict)
    evaluations: list[HorizonEvaluation] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "generated_utc": self.generated_utc,
            "tracker_version": __version__,
            "settings": self.settings,
            "assets": self.assets,
            "results": [e.summary() for e in self.evaluations],
            "errors": self.errors,
        }


def build_report(
    data_dir: Path,
    assets: Sequence[str] = ASSETS,
    horizons: Mapping[str, int] = HORIZONS,
    *,
    tolerance_secs: int = DEFAULT_TOLERANCE_SECS,
    confident_only: bool = True,
    now: datetime | None = None,
) -> Report:
    """Evaluate every asset and horizon from ``data_dir``. Unreadable files are reported
    under ``errors`` instead of stopping the whole report."""
    generated = (now or datetime.now(timezone.utc)).isoformat()
    report = Report(
        generated_utc=generated,
        settings={
            "data_dir": str(data_dir),
            "horizons": dict(horizons),
            "tolerance_secs": tolerance_secs,
            "confident_only": confident_only,
            "year_seconds": YEAR_SECONDS,
            "bands": [f"{k}sigma" for k in BAND_MULTIPLIERS],
        },
    )
    for asset in assets:
        path = asset_path(data_dir, asset)
        if not path.exists():
            report.errors[asset] = f"missing data file {path.name}"
            continue
        try:
            raw = load_raw(path)
        except (OSError, ValueError) as error:
            report.errors[asset] = f"cannot read {path.name}: {error}"
            continue
        cleaned = clean_records(raw)
        report.assets[asset] = {
            "records": len(raw),
            "valid": len(cleaned.observations),
            "invalid": cleaned.invalid,
            "duplicates": cleaned.duplicates,
            "confident": sum(1 for o in cleaned.observations if o.confident),
        }
        for label, secs in horizons.items():
            report.evaluations.append(
                evaluate(
                    cleaned.observations,
                    secs,
                    asset=asset,
                    horizon_label=label,
                    tolerance_secs=tolerance_secs,
                    confident_only=confident_only,
                )
            )
    return report


def summary_rows(report: Report) -> list[dict[str, Any]]:
    """One row per asset, horizon and band, flattened for CSV."""
    rows: list[dict[str, Any]] = []
    for summary in report.to_dict()["results"]:
        for band, cov in summary["coverage"].items():
            all_, ind = cov["all"], cov["non_overlapping"]
            rows.append(
                {
                    "asset": summary["asset"],
                    "horizon": summary["horizon"],
                    "evaluated": summary["evaluated"],
                    "evaluated_non_overlapping": summary["evaluated_non_overlapping"],
                    "pending": summary["pending"],
                    "skipped_gap": summary["skipped_gap"],
                    "excluded_unconfident": summary["excluded_unconfident"],
                    "band": band,
                    "nominal": cov["nominal"],
                    "hits": all_["hits"],
                    "rate": all_["rate"],
                    "wilson95_low": all_["wilson95_low"],
                    "wilson95_high": all_["wilson95_high"],
                    "binomial_p_vs_nominal": all_["binomial_p_vs_nominal"],
                    "hits_non_overlapping": ind["hits"],
                    "rate_non_overlapping": ind["rate"],
                    "wilson95_low_non_overlapping": ind["wilson95_low"],
                    "wilson95_high_non_overlapping": ind["wilson95_high"],
                    "binomial_p_non_overlapping": ind["binomial_p_vs_nominal"],
                    "z_mean": summary["z_mean"],
                    "z_std": summary["z_std"],
                    "z_rms": summary["z_rms"],
                    "first_forecast_utc": summary["first_forecast_utc"],
                    "last_forecast_utc": summary["last_forecast_utc"],
                }
            )
    return rows


def forecast_rows(report: Report) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ev in report.evaluations:
        for o in ev.outcomes:
            row: dict[str, Any] = {
                "asset": ev.asset,
                "horizon": ev.horizon_label,
                "forecast_ts": o.ts,
                "realised_ts": o.realised_ts,
                "spot": o.spot,
                "realised": o.realised,
                "sigma_annual": o.sigma_annual,
                "sigma_h": o.sigma_h,
                "log_return": o.log_return,
                "z": o.z,
            }
            for k in BAND_MULTIPLIERS:
                row[f"hit_{k}sigma"] = int(o.hit(k))
            rows.append(row)
    return rows


def _json_safe(value: Any) -> Any:
    """Replace nan/inf (not valid JSON) with null, recursively."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _write_csv(path: Path, fields: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "" if _json_safe(v) is None else v for k, v in row.items()})


def _pct(value: float) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.2%}"


def _num(value: float, digits: int = 3) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.{digits}f}"


def render_text(report: Report) -> str:
    """Human-readable summary of a report."""
    data = report.to_dict()
    lines = [
        "BRACE - FORECAST VALIDATION REPORT",
        "=" * 45,
        f"Generated: {data['generated_utc']}",
        f"Settings: tolerance {report.settings['tolerance_secs']}s, "
        f"confident posts only: {report.settings['confident_only']}",
    ]
    for asset, counts in data["assets"].items():
        lines += [
            "",
            f"========== {asset} ==========",
            f"Records: {counts['records']} (valid {counts['valid']}, invalid {counts['invalid']}, "
            f"duplicates {counts['duplicates']}, confident {counts['confident']})",
        ]
        for summary in (r for r in data["results"] if r["asset"] == asset):
            lines += [
                f"--- {summary['horizon']} ---",
                f"Evaluated: {summary['evaluated']} "
                f"(non-overlapping {summary['evaluated_non_overlapping']}), "
                f"pending {summary['pending']}, skipped (data gap) {summary['skipped_gap']}",
            ]
            if not summary["evaluated"]:
                lines.append("Not enough mature forecasts yet.")
                continue
            for band, cov in summary["coverage"].items():
                a, i = cov["all"], cov["non_overlapping"]
                ci = f"{_pct(i['wilson95_low'])}-{_pct(i['wilson95_high'])}"
                lines.append(
                    f"{band}: {a['hits']}/{a['n']} = {_pct(a['rate'])} "
                    f"(nominal {_pct(cov['nominal'])}); non-overlapping {i['hits']}/{i['n']} = "
                    f"{_pct(i['rate'])}, 95% CI {ci}"
                )
            lines.append(
                f"z: mean {_num(summary['z_mean'])}, std {_num(summary['z_std'])}, "
                f"rms {_num(summary['z_rms'])} (1.0 = calibrated)"
            )
            lines.append(
                f"Window: {summary['first_forecast_utc']} to {summary['last_realised_utc']}"
            )
    for asset, error in data["errors"].items():
        lines += ["", f"[ERROR] {asset}: {error}"]
    return "\n".join(lines) + "\n"


def write_reports(report: Report, out_dir: Path) -> dict[str, Path]:
    """Write report.json, summary.csv, forecasts.csv and report.txt into ``out_dir``."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": out_dir / "report.json",
        "summary_csv": out_dir / "summary.csv",
        "forecasts_csv": out_dir / "forecasts.csv",
        "text": out_dir / "report.txt",
    }
    paths["json"].write_text(
        json.dumps(_json_safe(report.to_dict()), indent=2) + "\n", encoding="utf-8"
    )
    _write_csv(paths["summary_csv"], SUMMARY_FIELDS, summary_rows(report))
    _write_csv(paths["forecasts_csv"], FORECAST_FIELDS, forecast_rows(report))
    paths["text"].write_text(render_text(report), encoding="utf-8")
    return paths
