# Brace accuracy tracker

Collects Brace's onchain implied-volatility posts from the relayer's `/history` feed and
measures how often the realised price stayed inside the 1-sigma and 2-sigma bands those
forecasts implied, over **1-hour** and **24-hour** horizons.

The method, statistics and limitations are documented in
[`docs/accuracy-tracker.md`](../docs/accuracy-tracker.md).

> This repository does not ship collected data or results. Reports are produced only from data
> you collect. The test suite uses synthetic price series generated inside the tests.

## Requirements

* Python 3.10 or newer. No runtime dependencies (standard library only).
* Optional: `matplotlib` for charts.

## Install

```bash
cd tracker
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[plot]"           # or ".[dev]" for tests and linting
```

Without installing, the scripts also run directly from `tracker/` with plain `python`.

## Usage

```bash
# Collect: poll every 60 s (Ctrl+C to stop), or once
python -m brace_tracker collect
python -m brace_tracker collect --once --assets SOL,BTC

# Print a coverage summary
python -m brace_tracker analyze

# Write reports/report.json, summary.csv, forecasts.csv, report.txt (+ PNG charts)
python -m brace_tracker report --plots
```

Common options (before the sub-command): `--data-dir PATH`, `--assets SOL,BTC,ETH,XRP,ZEC`,
`-v`. For `analyze` and `report`: `--tolerance SECONDS` (default 600) and
`--include-unconfident` (comparison only; see the methodology).

The original entry points still work: `python tracker.py` (collect), `python analytics.py`
(analyze) and `python report.py` (report).

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `BRACE_RELAYER_URL` | `https://brace-relayer.ohjaye0.workers.dev` | Relayer that serves `/history` |

The default is the original hackathon relayer, which this fork does not operate; it may stop
updating. Point `BRACE_RELAYER_URL` at your own deployment if you run one.

## Outputs

| File | Contents |
|---|---|
| `data/<ASSET>.json` | Raw `/history` records, de-duplicated, oldest first (git-ignored) |
| `reports/report.json` | Settings, per-asset record counts, every horizon's summary, errors |
| `reports/summary.csv` | One row per asset × horizon × band: hit rates, Wilson intervals, p-values, z statistics |
| `reports/forecasts.csv` | Every scored forecast: times, prices, `sigma_h`, log return, `z`, hit flags |
| `reports/report.txt` | Human-readable summary |
| `reports/coverage.png`, `reports/z_histogram.png` | Charts (`--plots`) |

Undefined statistics (for example a hit rate with zero evaluated forecasts) are `null` in JSON
and empty in CSV. They are never filled with estimates.

## Layout

```
tracker/
├── brace_tracker/
│   ├── config.py      assets, horizons, tolerance, relayer URL
│   ├── records.py     record validation, de-duplication, atomic JSON storage
│   ├── collect.py     incremental /history collector with retries
│   ├── validation.py  forecast scoring (bands, z, non-overlapping subsample)
│   ├── stats.py       Wilson interval, exact binomial test, moments
│   ├── report.py      JSON / CSV / text reports
│   ├── plots.py       optional matplotlib charts
│   └── cli.py         `python -m brace_tracker ...`
├── tests/             pytest suite (synthetic data only)
├── tracker.py, analytics.py, report.py   original entry points
└── pyproject.toml
```

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check . && ruff format --check .
```

CI runs the same commands on every push (`.github/workflows/ci.yml`).

## Authorship

The tracker was originally written by Alchin Daryabarijavad during the UBC 2026 hackathon
(the `brace-tracker` branch history) and reworked into this package in the portfolio fork.
