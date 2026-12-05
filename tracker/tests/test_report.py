import csv
import json
import math
from datetime import datetime, timezone

import pytest

from brace_tracker.cli import main
from brace_tracker.records import write_json_atomic
from brace_tracker.report import build_report, render_text, summary_rows, write_reports
from conftest import raw, sigma_for

H = 3_600
NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


@pytest.fixture
def data_dir(tmp_path, t0):
    """Synthetic SOL history: a post every 10 minutes for 3 hours, price stepping 0.5%."""
    sigma = sigma_for(H, 0.01)
    rows = [raw(t0 + 600 * i, 100.0 * math.exp(0.005 * (i % 3)), sigma) for i in range(19)]
    write_json_atomic(tmp_path / "SOL.json", rows)
    (tmp_path / "BTC.json").write_text("{ not json", encoding="utf-8")
    return tmp_path


def test_build_report_counts_and_errors(data_dir):
    report = build_report(data_dir, ["SOL", "BTC", "ETH"], {"1H": H}, now=NOW)
    assert report.assets["SOL"]["valid"] == 19
    assert set(report.errors) == {"BTC", "ETH"}
    (summary,) = report.to_dict()["results"]
    assert summary["asset"] == "SOL" and summary["horizon"] == "1H"
    assert summary["evaluated"] == 13
    assert summary["pending"] == 6
    assert summary["evaluated_non_overlapping"] == 3


def test_write_reports_produces_valid_json_and_csv(data_dir, tmp_path):
    report = build_report(data_dir, ["SOL", "ETH"], {"1H": H, "24H": 86_400}, now=NOW)
    paths = write_reports(report, tmp_path / "out")
    payload = json.loads(paths["json"].read_text(encoding="utf-8"))
    assert payload["generated_utc"] == NOW.isoformat()
    assert payload["errors"] == {"ETH": "missing data file ETH.json"}
    # The 24H horizon has no mature forecasts: nan values become null, never invented numbers.
    day = next(r for r in payload["results"] if r["horizon"] == "24H")
    assert day["evaluated"] == 0 and day["coverage"]["1sigma"]["all"]["rate"] is None

    with paths["summary_csv"].open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 4  # 2 horizons x 2 bands
    with paths["forecasts_csv"].open(encoding="utf-8") as handle:
        forecasts = list(csv.DictReader(handle))
    assert len(forecasts) == 13
    assert {f["hit_1sigma"] for f in forecasts} <= {"0", "1"}
    assert "SOL" in paths["text"].read_text(encoding="utf-8")


def test_summary_rows_match_results(data_dir):
    report = build_report(data_dir, ["SOL"], {"1H": H}, now=NOW)
    rows = summary_rows(report)
    assert [r["band"] for r in rows] == ["1sigma", "2sigma"]
    assert all(r["evaluated"] == 13 for r in rows)


def test_render_text_mentions_missing_maturity(tmp_path, t0):
    write_json_atomic(tmp_path / "SOL.json", [raw(t0, 70.0, 0.5)])
    text = render_text(build_report(tmp_path, ["SOL"], {"1H": H}, now=NOW))
    assert "Not enough mature forecasts yet." in text


def test_cli_report_and_plots(data_dir, tmp_path, capsys):
    out = tmp_path / "reports"
    code = main(
        ["--data-dir", str(data_dir), "--assets", "SOL", "report", "--out", str(out), "--plots"]
    )
    assert code == 0
    assert (out / "report.json").exists() and (out / "summary.csv").exists()
    assert (out / "coverage.png").stat().st_size > 0
    assert (out / "z_histogram.png").stat().st_size > 0
    assert "wrote json" in capsys.readouterr().out


def test_cli_analyze_prints_summary(data_dir, capsys):
    assert main(["--data-dir", str(data_dir), "--assets", "SOL", "analyze"]) == 0
    assert "BRACE - FORECAST VALIDATION REPORT" in capsys.readouterr().out


def test_cli_rejects_unknown_asset(capsys):
    with pytest.raises(SystemExit):
        main(["--assets", "DOGE", "analyze"])
